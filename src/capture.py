"""Capture a real page or local HTML. The browser is the camera."""

import argparse
import json
from pathlib import Path

from PIL import Image

from browser import need_playwright, parse_size


def shot(page, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(path), animations="disabled", timeout=20000)
    return path


def sheet(images, out, width=1400):
    tiles = [Image.open(path).convert("RGB") for path in images]
    if not tiles:
        raise ValueError("No captures to sheet")
    cols = min(2, len(tiles))
    rows = (len(tiles) + cols - 1) // cols
    tile_w = width // cols
    tile_h = max(1, round(tile_w * tiles[0].height / tiles[0].width))
    canvas = Image.new("RGB", (tile_w * cols, tile_h * rows), (247, 246, 241))
    for index, tile in enumerate(tiles):
        fitted = tile.copy()
        fitted.thumbnail((tile_w, tile_h))
        x = (index % cols) * tile_w + (tile_w - fitted.width) // 2
        y = (index // cols) * tile_h + (tile_h - fitted.height) // 2
        canvas.paste(fitted, (x, y))
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out, quality=90)
    for tile in tiles:
        tile.close()
    return out


def capture(url=None, html=None, out=None, size="1920x1080", mobile=False):
    if bool(url) == bool(html):
        raise ValueError("Supply --url or --html")
    target = url or Path(html).resolve().as_uri()
    dest = Path(out or "scratch/capture").resolve()
    dest.mkdir(parents=True, exist_ok=True)
    desktop = parse_size(size)
    views = [("desktop", desktop)]
    if mobile:
        views.append(("mobile", (390, 844)))
    sync_playwright = need_playwright()
    files = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        for name, viewport in views:
            page = browser.new_page(viewport={"width": viewport[0], "height": viewport[1]}, device_scale_factor=1)
            page.goto(target, wait_until="networkidle", timeout=30000)
            page.evaluate("document.fonts.ready")
            files.append(shot(page, dest / f"{name}.png"))
            page.close()
        browser.close()
    board = sheet(files, dest / "sheet.jpg")
    report = {
        "ok": True,
        "source": url or str(Path(html).resolve()),
        "out": str(dest),
        "desktop": str(files[0]),
        "sheet": str(board),
        "size": list(desktop),
    }
    if mobile:
        report["mobile"] = str(files[1])
    (dest / "meta.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url")
    parser.add_argument("--html", type=Path)
    parser.add_argument("--out", type=Path, default=Path("scratch/capture"))
    parser.add_argument("--size", default="1920x1080")
    parser.add_argument("--mobile", action="store_true")
    args = parser.parse_args()
    print(json.dumps(capture(args.url, args.html, args.out, args.size, args.mobile), indent=2))
