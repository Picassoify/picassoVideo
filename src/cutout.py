#!/usr/bin/env python3
"""Export straight-alpha artwork and registered cycles from the film's own mattes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from matchcut import Compositor, exposure_times, pose, source_credits, transform, validate_assets


def cutout(image: np.ndarray) -> np.ndarray:
    """Legacy image-only rough selection. Authored plans use Compositor.isolate."""
    h, w = image.shape[:2]
    mask = np.zeros((h, w), np.uint8)
    inset_x = max(4, int(w * 0.06))
    inset_y = max(4, int(h * 0.06))
    rect = (inset_x, inset_y, w - 2 * inset_x, h - 2 * inset_y)
    bgd = np.zeros((1, 65), np.float64)
    fgd = np.zeros((1, 65), np.float64)
    cv2.grabCut(image, mask, rect, bgd, fgd, 5, cv2.GC_INIT_WITH_RECT)
    keep = np.where((mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0).astype("uint8")
    keep = cv2.medianBlur(keep, 5)
    rgba = cv2.cvtColor(image, cv2.COLOR_BGR2BGRA)
    rgba[:, :, 3] = keep
    return rgba


def straight_alpha(pixels):
    """Undo the compositor's premultiplication once, after registration."""
    alpha = pixels[:, :, 3:4].astype(np.float32)
    rgb = np.rint(pixels[:, :, :3].astype(np.float32) * 255 / np.maximum(alpha, 1))
    rgb[alpha[:, :, 0] == 0] = 0
    return np.dstack((np.clip(rgb, 0, 255).astype(np.uint8), pixels[:, :, 3]))


def inspect_alpha(image, label):
    alpha = image.getchannel("A")
    bounds = alpha.getbbox()
    if not bounds:
        raise ValueError(f"{label}: empty matte, inspect mark, crop and levels")
    if alpha.getextrema()[0] == 255:
        raise ValueError(f"{label}: opaque rectangle, supply an alpha channel or an authored matte")
    return bounds


def check_cutout_fit(comp, asset, target):
    """Check before warping: a detached piece can vanish without touching an edge."""
    levels, mark = comp.prepare(asset)
    alpha = levels[0][:, :, 3]
    inspect_alpha(Image.fromarray(levels[0]), asset)
    # Project actual alpha outlines, not the corners of a rotated bounding box.
    contours, _ = cv2.findContours(alpha, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    matrix = transform(mark, target, comp.w, comp.h)
    points = cv2.transform(np.vstack(contours).astype(np.float64), matrix).reshape(-1, 2)
    if (points < 0).any() or (points >= (comp.w, comp.h)).any():
        raise ValueError(f"{asset}: extends past canvas edge; reduce sequence to[2] or enlarge canvas")


def proof(images, out, columns, tile):
    """Identical artwork over light and dark stock makes halos visible."""
    w, h = tile
    rows = (len(images) + columns - 1) // columns
    sheet = Image.new("RGB", (columns*w, rows*h*2), "#202022")
    for i, image in enumerate(images):
        thumb = image.copy()
        thumb.thumbnail((w-12, h-12), Image.Resampling.LANCZOS)
        for j, color in enumerate(("#f5f1e9", "#23252b")):
            cell = Image.new("RGB", tile, color)
            cell.paste(thumb, ((w-thumb.width)//2, (h-thumb.height)//2), thumb)
            if len(images) > 1:
                ImageDraw.Draw(cell).text((5, 4), str(i+1), "#888888")
            sheet.paste(cell, (i % columns*w, (2*(i//columns)+j)*h))
    sheet.save(out)


def save_still(pixels, out, mark=None, credits=None):
    if out.suffix.lower() != ".png":
        raise ValueError("Use a .png destination for transparent stills")
    image = Image.fromarray(pixels)
    bounds = inspect_alpha(image, out.name)
    out.parent.mkdir(parents=True, exist_ok=True)
    image.save(out)
    review = out.with_suffix(".proof.png")
    proof([image], review, 1, (640, 380))
    info = dict(out=str(out), proof=str(review), bounds=bounds, mark=mark,
                coverage=round(float((pixels[:, :, 3] > 12).mean()), 4))
    if credits:
        info.update(credits[0])
        Path(str(out)+".json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    return info


def export_cycle(plan, root, name, out):
    sequences = plan.get("sequences")
    if not isinstance(sequences, dict) or name not in sequences:
        raise ValueError(f"Unknown sequence {name}")
    seq = sequences[name]
    ends = exposure_times(seq)
    fps = plan.get("fps")
    if type(fps) is not int or not 1 <= fps <= 120:
        raise ValueError("Specify integer fps in 1..120")
    canvas = seq.get("canvas", [640, 480])
    if (not isinstance(canvas, list) or len(canvas) != 2
            or any(type(n) is not int or not 2 <= n <= 16383 for n in canvas)):
        raise ValueError("canvas needs two integer pixel dimensions in 2..16383 for WebP")
    w, h = canvas
    target = pose(seq.get("to", [.5, .5, .8]))
    mode = seq.get("mode", "cutout")
    if mode not in ("cutout", "plate"):
        raise ValueError("Sequence mode must be cutout or plate")
    sources = validate_assets(plan.get("assets"), root, dict.fromkeys(seq["poses"]))
    comp = Compositor(plan["assets"], sources, w, h, root=root)
    images, frames = [], []
    for i, asset in enumerate(seq["poses"]):
        if mode == "cutout":
            check_cutout_fit(comp, asset, target)
        image = Image.fromarray(straight_alpha(comp.warp(asset, target)))
        if mode == "plate":
            if image.getchannel("A").getextrema()[0] < 254:
                raise ValueError(f"{asset}: uncovered canvas in plate mode; increase sequence to[2]")
            bounds = (0, 0, w, h)
        else:
            bounds = inspect_alpha(image, asset)
            if bounds[0] == 0 or bounds[1] == 0 or bounds[2] == w or bounds[3] == h:
                raise ValueError(f"{asset}: touches canvas edge; reduce sequence to[2] or enlarge canvas")
        start = ends[i-1] if i else 0
        frames.append(dict(asset=asset, file=f"pose-{i+1:03}.png", start=start,
                           hold=ends[i]-start, bounds=bounds))
        images.append(image)
    out.mkdir(parents=True, exist_ok=True)
    for item, image in zip(frames, images):
        image.save(out / item["file"])
    # Round cumulative time so fractional-millisecond frame rates do not drift.
    ms = [0] + [round(n * 1000 / fps) for n in ends]
    images[0].save(out / "loop.webp", save_all=True, append_images=images[1:],
                   duration=[b-a for a, b in zip(ms, ms[1:])], loop=0, lossless=True)
    proof(images, out / "proof.png", min(5, len(images)), (222, 158))
    manifest = dict(fps=fps, mode=mode, canvas=[w, h], mark=[w*target[0], h*target[1], h*target[2]],
                    cycleFrames=ends[-1], poses=frames, credits=source_credits(sources))
    (out / "frames.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return dict(folder=str(out), animated=str(out / "loop.webp"), proof=str(out / "proof.png"),
                manifest=str(out / "frames.json"), poses=len(images), cycleFrames=ends[-1], fps=fps)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("image", nargs="?")
    parser.add_argument("--plan", type=Path)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--asset")
    choice.add_argument("--sequence")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.plan:
        if args.image or not (args.asset or args.sequence):
            parser.error("Use --plan with --asset or --sequence")
        plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
        root = args.plan.parent / plan.get("root", ".")
        if args.sequence:
            result = export_cycle(plan, root, args.sequence, args.out)
        else:
            sources = validate_assets(plan["assets"], root, [args.asset])
            comp = Compositor(plan["assets"], sources, 0, 0, root=root)
            pixels, mark = comp.isolate(args.asset)
            result = save_still(pixels, args.out, mark, source_credits(sources))
    else:
        if not args.image or args.asset or args.sequence:
            parser.error("Use --plan with --asset or --sequence, or pass an image for a rough draft")
        image = cv2.imread(args.image, cv2.IMREAD_COLOR)
        if image is None:
            raise SystemExit(f"could not read {args.image}")
        result = save_still(cv2.cvtColor(cutout(image), cv2.COLOR_BGRA2RGBA), args.out)
        result["draft"] = True
    print(json.dumps(result))


if __name__ == "__main__":
    main()
