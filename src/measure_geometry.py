#!/usr/bin/env python3
"""Measure letterbox bands and circular subject size on a match-cut frame."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np


def band_rows(gray: np.ndarray) -> tuple[int, int]:
    # Title ink is bright, so a dark-row test mistakes the header for picture.
    # The picture band is the longest run of rows with full-width coverage.
    h = gray.shape[0]
    cover = [(gray[y] > 24).mean() > 0.55 for y in range(h)]
    best = (0, 0, -1)
    start = None
    for y, filled in enumerate(cover + [False]):
        if filled:
            if start is None:
                start = y
        elif start is not None:
            if y - start > best[0]:
                best = (y - start, start, y - 1)
            start = None
    if best[2] < 0:
        row = gray.mean(axis=1)
        dark = row < 18
        top = 0
        while top < h and dark[top]:
            top += 1
        bot = h - 1
        while bot > 0 and dark[bot]:
            bot -= 1
        return top, bot
    return best[1], best[2]


def disk_diameter(frame: np.ndarray, top: int, bot: int) -> dict | None:
    band = frame[top : bot + 1]
    gray = cv2.cvtColor(band, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    # Isolated disks sit on near-black. Measure the bright/colored blob.
    mask = (gray > 22).astype(np.uint8) * 255
    if float((gray < 18).mean()) < 0.35:
        return None
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    contour = max(contours, key=cv2.contourArea)
    (x, y), r = cv2.minEnclosingCircle(contour)
    return {
        "cx": round(float(x), 1),
        "cy": round(float(y + top), 1),
        "diameter": round(float(r * 2), 1),
        "diameterOverBand": round(float((r * 2) / max(h, 1)), 3),
        "diameterOverFrame": round(float((r * 2) / frame.shape[0]), 3),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("frames", nargs="+")
    args = parser.parse_args()
    rows = []
    for path in args.frames:
        frame = cv2.imread(path)
        if frame is None:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        top, bot = band_rows(gray)
        h, w = gray.shape
        rows.append(
            {
                "file": Path(path).name,
                "size": [w, h],
                "header": top,
                "footer": h - 1 - bot,
                "band": bot - top + 1,
                "headerFrac": round(top / h, 3),
                "footerFrac": round((h - 1 - bot) / h, 3),
                "bandFrac": round((bot - top + 1) / h, 3),
                "disk": disk_diameter(frame, top, bot),
            }
        )
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
