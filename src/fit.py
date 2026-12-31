"""Crop, scale, or retime a local film. Originals stay untouched."""

import argparse
import json
import subprocess
from pathlib import Path


def parse_crop(value):
    if not value:
        return None
    parts = [int(part) for part in str(value).replace(" ", "").split(",")]
    if len(parts) != 4:
        raise ValueError("Use --crop x,y,width,height")
    x, y, width, height = parts
    if min(x, y) < 0 or min(width, height) < 2 or width % 2 or height % 2:
        raise ValueError("Crop must use even width and height")
    return x, y, width, height


def parse_size(value):
    if not value:
        return None
    text = str(value).lower().replace(" ", "")
    if "x" not in text:
        raise ValueError("Use --size WIDTHxHEIGHT")
    width, height = (int(part) for part in text.split("x", 1))
    if min(width, height) < 16 or width % 2 or height % 2:
        raise ValueError("Size must be even pixels")
    return width, height


def atempo(rate):
    filters = []
    remain = rate
    while remain > 2.0:
        filters.append("atempo=2.0")
        remain /= 2.0
    while remain < 0.5:
        filters.append("atempo=0.5")
        remain /= 0.5
    filters.append(f"atempo={remain:.4f}")
    return ",".join(filters)


def fit(film, out, crop=None, size=None, speed=None):
    source = Path(film).resolve(strict=True)
    dest = Path(out).resolve()
    if dest == source:
        raise ValueError("Write the fitted film to a new --out path")
    crop_box = parse_crop(crop)
    frame = parse_size(size)
    rate = float(speed) if speed is not None else 1.0
    if rate <= 0 or rate > 8:
        raise ValueError("speed must be greater than 0 and at most 8")
    if not crop_box and not frame and rate == 1.0:
        raise ValueError("Supply --crop, --size, or --speed")
    filters = []
    if crop_box:
        x, y, width, height = crop_box
        filters.append(f"crop={width}:{height}:{x}:{y}")
    if frame:
        filters.append(f"scale={frame[0]}:{frame[1]}")
    if rate != 1.0:
        filters.append(f"setpts=PTS/{rate}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-y", "-i", str(source)]
    if filters:
        cmd += ["-vf", ",".join(filters)]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type", "-of", "json", str(source)],
        capture_output=True, text=True, check=True,
    )
    has_audio = bool(json.loads(probe.stdout).get("streams"))
    if has_audio:
        if rate != 1.0:
            cmd += ["-af", atempo(rate)]
        cmd += ["-c:a", "aac"]
    else:
        cmd += ["-an"]
    cmd.append(str(dest))
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(result.stderr.strip() or "ffmpeg fit failed")
    info = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height,nb_frames", "-of", "json", str(dest)],
        text=True,
    ))
    stream = info["streams"][0]
    return {
        "ok": True,
        "source": str(source),
        "out": str(dest),
        "crop": list(crop_box) if crop_box else None,
        "size": [int(stream["width"]), int(stream["height"])],
        "speed": rate,
        "frames": int(stream["nb_frames"]) if stream.get("nb_frames") else None,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--film", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--crop")
    parser.add_argument("--size")
    parser.add_argument("--speed", type=float)
    args = parser.parse_args()
    print(json.dumps(fit(args.film, args.out, args.crop, args.size, args.speed), indent=2))
