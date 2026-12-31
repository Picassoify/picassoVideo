"""Cut a local film to an exact time range. Originals stay untouched."""

import argparse
import json
import subprocess
from pathlib import Path


def cut(film, start, end, out):
    source = Path(film).resolve(strict=True)
    dest = Path(out).resolve()
    if dest == source:
        raise ValueError("Write the cut to a new --out path")
    if start < 0 or end <= start:
        raise ValueError("Use --start and --end with end after start")
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-y",
        "-ss", f"{start:.3f}", "-to", f"{end:.3f}", "-i", str(source),
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
        str(dest),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(result.stderr.strip() or "ffmpeg cut failed")
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(dest)],
        capture_output=True, text=True, check=True,
    )
    duration = float(json.loads(probe.stdout)["format"]["duration"])
    return {"ok": True, "source": str(source), "out": str(dest), "start": start, "end": end, "duration": duration}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--film", type=Path, required=True)
    parser.add_argument("--start", type=float, required=True)
    parser.add_argument("--end", type=float, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(cut(args.film, args.start, args.end, args.out), indent=2))
