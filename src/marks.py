#!/usr/bin/env python3
"""Draw authored marks, masks and crops on measurable proxies."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from footage import video_frame
from matchcut import read_plan, validate


def proxy_image(path, width, asset=None):
    with (Image.fromarray(video_frame(path, asset)) if asset and "video" in asset else Image.open(path)) as original:
        image = ImageOps.exif_transpose(original).convert("RGB")
    height = max(1, round(width * image.height / image.width))
    return image.resize((width, height), Image.Resampling.LANCZOS)


def circle_box(x, y, span):
    radius = span / 2
    return [x - radius, y - radius, x + radius, y + radius]


def inspect_asset(key, asset, source, canvas=None, pose=None):
    width = asset.get("width") or 1000
    image = proxy_image(source, width, asset)
    warnings = []
    x, y, span = asset["mark"]
    radius = span / 2
    if x - radius < 0 or y - radius < 0 or x + radius > image.width or y + radius > image.height:
        warnings.append("mark circle leaves the proxy")
    if "crop" in asset:
        left, top, right, bottom = asset["crop"]
        if asset.get("mask"):
            mx, my, diameter = asset["mark"] if asset["mask"] == "circle" else asset["mask"]
            mr = diameter / 2
            if not (left <= mx - mr and mx + mr <= right and top <= my - mr and my + mr <= bottom):
                warnings.append("crop clips the circular mask")
    cover = None
    if canvas and pose:
        cover = source_covers(asset, image.size, pose, canvas)
        if cover and asset.get("mask"):
            warnings.append("source can cover the canvas; a circle mask will stamp the subject on a flat field")
        if not cover and not asset.get("mask"):
            warnings.append("source cannot cover the canvas at this pose; expect bars or a field")
    return image, warnings, cover


def source_covers(asset, proxy_size, pose, canvas):
    width, height = canvas
    proxy_w, proxy_h = proxy_size
    mark_x, mark_y, mark_span = asset["mark"]
    scale = (pose[2] * height) / mark_span
    disp_w, disp_h = proxy_w * scale, proxy_h * scale
    center_x, center_y = pose[0] * width, pose[1] * height
    left = center_x - mark_x * scale
    top = center_y - mark_y * scale
    return left <= 0.5 and top <= 0.5 and left + disp_w >= width - 0.5 and top + disp_h >= height - 0.5


def draw_marks(image, asset):
    canvas = image.copy()
    draw = ImageDraw.Draw(canvas, "RGBA")
    if "crop" in asset:
        left, top, right, bottom = asset["crop"]
        draw.rectangle([left, top, right, bottom], outline=(80, 180, 255, 230), width=2)
    x, y, span = asset["mark"]
    draw.ellipse(circle_box(x, y, span), outline=(80, 255, 140, 240), width=3)
    draw.line([(x - 10, y), (x + 10, y)], fill=(255, 80, 80, 255), width=2)
    draw.line([(x, y - 10), (x, y + 10)], fill=(255, 80, 80, 255), width=2)
    if asset.get("mask") and asset["mask"] != "circle":
        mx, my, diameter = asset["mask"]
        draw.ellipse(circle_box(mx, my, diameter), outline=(255, 210, 70, 240), width=2)
    label = f"mark {x:g},{y:g} span {span:g}"
    draw.rectangle([6, 6, 8 + 7 * len(label), 24], fill=(0, 0, 0, 160))
    draw.text((10, 8), label, fill=(255, 255, 255, 255))
    return canvas


def first_pose(plan, key):
    for shot in plan["shots"]:
        for layer in shot["layers"]:
            if layer.get("asset") == key:
                return layer["to"][:3]
            if layer.get("sequence"):
                poses = plan.get("sequences", {}).get(layer["sequence"], {}).get("poses", [])
                if key in poses:
                    return layer["to"][:3]
    return None


def render_marks(plan_path, out):
    plan = read_plan(plan_path)
    root = Path(plan_path).parent / plan.get("root", ".")
    sources = validate(plan, root)
    canvas = plan.get("canvas")
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    report = []
    for key, source in sources.items():
        asset = plan["assets"][key]
        pose = first_pose(plan, key)
        image, warnings, cover = inspect_asset(key, asset, source, canvas, pose)
        drawn = draw_marks(image, asset)
        path = out / f"{key}.jpg"
        drawn.save(path, quality=94)
        report.append({
            "asset": key,
            "proof": path.name,
            "mark": asset["mark"],
            "mask": asset.get("mask"),
            "crop": asset.get("crop"),
            "cover": cover,
            "warnings": warnings,
        })
    payload = {"directory": str(out), "assets": report}
    (out / "marks.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    render_marks(args.plan, args.out)


if __name__ == "__main__":
    main()
