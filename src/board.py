"""Give a visual editor numbered, measurable proxies of the actual source files."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps


def board(files, out, width):
    if any(path.resolve().parent == out.resolve() for path in files):
        raise ValueError("Choose a separate board folder so numbered proxies cannot overwrite inputs")
    out.mkdir(parents=True, exist_ok=True)
    index = {}
    for i, path in enumerate(files):
        with Image.open(path) as original:
            image = ImageOps.exif_transpose(original).convert("RGBA")
        height = max(1,round(width * image.height / image.width))
        if height > width * 5:
            raise ValueError(f"Crop the long strip before measuring {path}")
        scaled = image.resize((width, height), Image.Resampling.LANCZOS)
        if scaled.getchannel("A").getextrema()[0]<255:
            y,x = np.ogrid[:height,:width]
            grid = ((x//24+y//24)%2).astype(np.uint8)*40+134
            preview = Image.fromarray(grid).convert("RGB")
            preview.paste(scaled,(0,0),scaled)
        else:
            preview = scaled.convert("RGB")
        preview.save(out / f"{i:03}.jpg", quality=95)
        clean = preview.copy()
        grid = ImageDraw.Draw(preview, "RGBA")
        for axis in (0, 1):
            for n in range(0, preview.size[axis], 50):
                line = (n, 0, n, height) if axis == 0 else (0, n, width, n)
                grid.line(line, fill=(85, 240, 255, 90))
                if n % 100 == 0:
                    pos = (n + 2, 3) if axis == 0 else (2, n + 3)
                    grid.text(pos, str(n), "white", stroke_width=1, stroke_fill="black")
        preview.save(out / f"{i:03}-grid.jpg", quality=94)
        index[str(i)] = {"file": str(path.resolve()), "width": width, "mark": None}
        if i % 24 == 0:
            sheet = Image.new("RGB", (4 * 320, 6 * 250), "#151515")
        x, y = i % 4 * 320, i % 24 // 4 * 250
        clean.thumbnail((316, 222))
        sheet.paste(clean, (x, y))
        ImageDraw.Draw(sheet).text((x + 3, y + 224), f"{i:03}  {path.name[:41]}", "white")
        if i % 24 == 23 or i == len(files) - 1:
            sheet.crop((0, 0, sheet.width, y + 250)).save(out / f"board-{i // 24:02}.jpg", quality=93)
    (out / "sources.json").write_text(json.dumps(index, indent=2), encoding="utf-8")
    print(json.dumps({"directory": str(out), "sources": len(files)}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("images", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--width", type=int, default=1000)
    args = parser.parse_args()
    files = [file for source in args.images
             for file in (sorted(source.iterdir()) if source.is_dir() else [source])
             if file.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff"}]
    if not files or not 200 <= args.width <= 4096:
        parser.error("Supply stills or a folder and a proxy width of 200 to 4096 pixels")
    board(files, args.out, args.width)
