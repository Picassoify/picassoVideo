"""Create a small, verified timing reference. Originals are read-only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from verify import probe, verify
from receipts import review_receipt

CACHE = Path(__file__).resolve().parents[1] / "scratch" / "proxies"


def digest(file):
    h = hashlib.sha256()
    with file.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def proxy_receipt(report, target):
    check = report["verification"]
    return review_receipt("proxy", target, check["width"], check["height"], report["proxyHash"],
                          ["sha256:" + report["sourceHash"]], "frame")


def proxy(film, edge=768, cache=CACHE):
    if edge < 128 or edge > 2160 or edge % 2:
        raise ValueError("Use an even --edge between 128 and 2160 pixels")
    source = Path(film).resolve(strict=True)
    video, audio, _ = probe(source)
    fingerprint = digest(source)
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / f"{fingerprint[:24]}-{edge}-v1.mp4"
    metadata = target.with_suffix(".json")
    if target.is_symlink() or metadata.is_symlink() or target == source:
        raise ValueError("Use an independent proxy cache")
    if target.exists() or metadata.exists():
        if target.is_file() and metadata.is_file():
            report = json.loads(metadata.read_text(encoding="utf-8"))
            if (report.get("sourceHash") == fingerprint and report.get("proxyHash") == digest(target)
                    and report.get("edge") == edge):
                return {**report, "cached": True, "out": str(target), "receipt": proxy_receipt(report, target)}
        raise ValueError(f"Unexpected or damaged proxy cache entry at {target}. Preserve it and move it aside to rebuild.")

    with TemporaryDirectory(dir=cache) as work:
        stage = Path(work) / "review.mp4"
        # Bound both dimensions, keep portrait orientation, and retain every frame.
        scale = f"scale=w='min({edge},iw)':h='min({edge},ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"
        cmd = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(source),
               "-map", f"0:{video['index']}", "-map_metadata", "-1", "-map_chapters", "-1",
               "-vf", scale, "-fps_mode", "passthrough", "-c:v", "libx264", "-pix_fmt", "yuv420p",
               "-crf", "26", "-preset", "veryfast", "-movflags", "+faststart"]
        if audio:
            cmd.extend(["-map", f"0:{audio['index']}"])
            cmd.extend(["-c:a","copy"] if audio.get("codec_name") == "aac" else ["-c:a","aac","-b:a","128k"])
        result = subprocess.run([*cmd, str(stage)], capture_output=True, text=True, errors="replace")
        if result.returncode:
            raise ValueError(result.stderr.strip() or "FFmpeg proxy failed")
        check = verify(stage, frames=int(video["nb_frames"]) if video.get("nb_frames") else None,
                       require_audio=bool(audio))
        if video.get("duration") and abs(float(video["duration"])-check["video_duration_s"]) > max(.05,1/check["fps"]):
            raise ValueError("Proxy duration changed")
        if digest(source) != fingerprint:
            raise ValueError("Source changed during encoding")
        report = {"edge": edge, "sourceHash": fingerprint, "proxyHash": digest(stage),
                  "sourceBytes": source.stat().st_size, "bytes": stage.stat().st_size, "verification": check}
        report["receipt"] = proxy_receipt(report, target)
        receipt = Path(work) / "review.json"
        receipt.write_text(json.dumps(report,allow_nan=False), encoding="utf-8")
        # Exclusive publication. A competing writer cannot replace the source or any existing file.
        os.link(stage, target)
        try:
            os.link(receipt, metadata)
        except OSError:
            target.unlink()
            raise
        return {**report, "cached": False, "out": str(target)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--film", type=Path, required=True)
    parser.add_argument("--edge", type=int, default=768)
    args = parser.parse_args()
    try:
        print(json.dumps(proxy(args.film, args.edge)))
    except (ValueError, OSError) as error:
        sys.exit(f"proxy: {error}")
