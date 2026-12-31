"""Check a finished video independently of its renderer or style."""

import argparse
import json
import math
import re
import subprocess
import sys
from collections import deque
from fractions import Fraction
from pathlib import Path


def frame_rate(value):
    try:
        rate = float(Fraction(value))
    except (ValueError, ZeroDivisionError, OverflowError):
        raise ValueError(f"invalid frame rate: {value}") from None
    if rate <= 0:
        raise ValueError("frame rate must be positive")
    return rate


def probe(path):
    if not path.is_file() or not path.stat().st_size:
        raise ValueError(f"missing or empty file: {path}")
    result = subprocess.run([
        "ffprobe", "-v", "error", "-of", "json", "-show_entries",
        "stream=index,codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate,nb_frames,"
        "duration,sample_rate,start_time:stream_disposition=attached_pic:format=duration",
        str(path),
    ], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode or result.stderr.strip():
        raise ValueError(f"ffprobe failed: {result.stderr.strip() or 'unreadable media'}")
    data = json.loads(result.stdout)
    streams = data.get("streams", [])
    video = [s for s in streams if s["codec_type"] == "video"
             and not s.get("disposition", {}).get("attached_pic")]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if len(video) != 1 or len(audio) > 1:
        raise ValueError(f"expected one video and at most one audio stream; "
                         f"found {len(video)} video, {len(audio)} audio")
    return video[0], audio[0] if audio else None, data.get("format", {})


def decode(path, video, audio, fps):
    # Count frames before output synchronization. Keep only timing endpoints and
    # meter summaries, never the raw frames or the complete per-frame log.
    cmd = ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-loglevel", "level+info",
           "-xerror", "-err_detect", "explode", "-i", str(path),
           "-map", f"0:{video['index']}", "-vf", "showinfo=checksum=0"]
    if audio:
        cmd += ["-map", f"0:{audio['index']}", "-af",
                "astats=measure_perchannel=none:measure_overall=Number_of_samples,"
                "ebur128=peak=sample+true:framelog=verbose"]
    cmd += ["-fps_mode", "passthrough", "-f", "null", "-"]
    frames = samples = 0
    peak = true_peak = loudness = None
    reading_true_peak = False
    errors = deque(maxlen=4)
    recent = deque(maxlen=4)
    with subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                          text=True, encoding="utf-8", errors="replace") as proc:
        for line in proc.stderr:
            recent.append(line.strip())
            if re.search(r"\[(error|fatal|panic)\]|file ended prematurely|packet corrupt", line, re.I):
                errors.append(line.strip())
            if "Parsed_showinfo_" in line and "pts_time:" in line:
                pts = float(line.split("pts_time:", 1)[1].split()[0])
                if not frames:
                    first = pts
                frames += 1
                duration = re.search(r"duration_time:([\d.e+-]+)", line)
                last = pts + ((float(duration[1]) if duration else 0) or 1 / fps)
            elif "Parsed_astats_" in line and "Number of samples:" in line:
                samples = int(line.split()[-1])
            elif match := re.match(r"\s*I:\s+(\S+) LUFS", line):
                loudness = float(match[1])
            elif line.strip() in ("Sample peak:", "True peak:"):
                reading_true_peak = line.strip() == "True peak:"
            elif match := re.match(r"\s*Peak:\s+(\S+) dB(?:FS|TP)", line):
                if reading_true_peak:
                    true_peak = float(match[1])
                else:
                    peak = float(match[1])
    if proc.returncode or errors:
        raise ValueError("ffmpeg decode failed: " + " ".join(errors or recent))
    if not frames:
        raise ValueError("no video frames decoded")
    if audio and (not samples or peak is None or true_peak is None or loudness is None):
        raise ValueError("no decoded audio samples or missing FFmpeg audio measurements")
    return frames, last - first, samples, peak, true_peak, loudness


def verify(path, *, fps=None, size=None, frames=None, require_audio=False):
    path = Path(path).resolve()
    video, audio, container = probe(path)
    if require_audio and not audio:
        raise ValueError("missing required audio stream")
    width, height = video.get("width", 0), video.get("height", 0)
    if not width or not height:
        raise ValueError("invalid video dimensions")
    if size and size != f"{width}x{height}":
        raise ValueError(f"expected size {size}, got {width}x{height}")
    rate = video.get("avg_frame_rate", "0/0")
    if rate in ("0/0", "0/1"):
        rate = video.get("r_frame_rate", "0/0")
    actual_fps = frame_rate(rate)
    if fps is not None and not math.isclose(actual_fps, float(fps), abs_tol=0.001):
        raise ValueError(f"expected {fps} fps, got {actual_fps:g} fps")

    count, video_s, samples, peak, true_peak, loudness = decode(path, video, audio, actual_fps)
    if video_s <= 0:
        raise ValueError("invalid decoded video duration")
    if frames is not None and count != frames:
        raise ValueError(f"expected {frames} frames, decoded {count}")
    if video.get("nb_frames") and int(video["nb_frames"]) != count:
        raise ValueError(f"container declares {video['nb_frames']} frames, decoded {count}")

    # Allow one frame or 50 ms for timebase rounding and codec padding.
    tolerance = max(1 / actual_fps, 0.05)
    audio_s = drift = None
    warnings = []
    if audio:
        sample_rate = int(audio.get("sample_rate", 0))
        if sample_rate <= 0:
            raise ValueError("invalid audio sample rate")
        audio_s = samples / sample_rate
        drift = audio_s - video_s
        offset = float(audio.get("start_time", 0)) - float(video.get("start_time", 0))
        if max(abs(drift), abs(offset), abs(offset + drift)) > tolerance + 1e-6:
            raise ValueError(f"audio/video drift {drift:+.4f}s, start offset {offset:+.4f}s "
                             f"(limit {tolerance:.4f}s)")
        if peak >= 0:
            warnings.append(f"Possible audio clipping: sample peak {peak:.1f} dBFS")
        elif true_peak >= 0:
            warnings.append(f"Possible intersample clipping: true peak {true_peak:.1f} dBTP")
        if peak == -math.inf:
            peak = true_peak = loudness = None  # Digital silence, not a JSON infinity.
        elif loudness is not None and loudness < -24:
            warnings.append(f"Quiet mix: {loudness:.1f} LUFS; phone playback will bury this bed")
    for stream, seconds, label in ((video, video_s, "video"), (audio, audio_s, "audio"),
                                   (container, max(video_s, audio_s or 0), "container")):
        if stream and float(stream.get("duration", 0)) - seconds > tolerance + 1e-6:
            raise ValueError(f"possibly truncated {label}: declared {stream['duration']}s, "
                             f"decoded {seconds:.4f}s")
    return {"width": width, "height": height, "fps": actual_fps, "frames": count,
            "video_duration_s": round(video_s, 6), "has_audio": bool(audio),
            "audio_duration_s": round(audio_s, 6) if audio else None,
            "drift_s": round(drift, 6) if audio else None, "peak_dbfs": peak,
            "true_peak_dbtp": true_peak, "loudness_lufs": loudness, "warnings": warnings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--fps", type=frame_rate, help="expected frame rate, e.g. 60 or 30000/1001")
    parser.add_argument("--size", help="expected WIDTHxHEIGHT")
    parser.add_argument("--frames", type=int, help="expected decoded video frame count")
    parser.add_argument("--require-audio", action="store_true", help="require an audio stream")
    args = parser.parse_args()
    try:
        report = verify(args.file, fps=args.fps, size=args.size, frames=args.frames,
                        require_audio=args.require_audio)
        print(json.dumps(report, allow_nan=False))
    except (OSError, ValueError) as exc:
        print(f"verify: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
