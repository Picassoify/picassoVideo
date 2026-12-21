#!/usr/bin/env python3
"""Build a side-by-side sheet of the reference reel and our render."""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np


def grab(path: str, times: list[float], size: int = 200) -> list[np.ndarray]:
    cap = cv2.VideoCapture(path)
    frames = []
    for t in times:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, frame = cap.read()
        if not ok:
            frame = np.zeros((size, size, 3), dtype=np.uint8)
            cv2.putText(frame, "END", (70, 100), 0, .7, (160, 160, 160), 1, 16)
        frames.append(cv2.resize(frame, (size, size), interpolation=cv2.INTER_AREA))
    cap.release()
    return frames


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", required=True)
    parser.add_argument("--render", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--count", type=int, default=24)
    args = parser.parse_args()

    ref_cap = cv2.VideoCapture(args.reference)
    our_cap = cv2.VideoCapture(args.render)
    ref_dur = (ref_cap.get(cv2.CAP_PROP_FRAME_COUNT) or 1) / (ref_cap.get(cv2.CAP_PROP_FPS) or 25)
    our_dur = (our_cap.get(cv2.CAP_PROP_FRAME_COUNT) or 1) / (our_cap.get(cv2.CAP_PROP_FPS) or 25)
    ref_cap.release()
    our_cap.release()

    if min(our_dur, ref_dur) <= 0 or args.count < 1:
        parser.error("Both clips must be readable and count must be positive")
    times = [max(our_dur, ref_dur) * (i + 0.5) / args.count for i in range(args.count)]
    left = grab(args.reference, times)
    right = grab(args.render, times)
    rows = []
    for t, a, b in zip(times, left, right):
        pair = np.full((230, 420, 3), 28, np.uint8)
        pair[24:224, 6:206] = a
        pair[24:224, 212:412] = b
        for x, label in [(6, f"{t:.2f}s   REFERENCE"), (212, "RENDER")]:
            cv2.putText(pair, label, (x, 16), 0, .42, (220, 220, 220), 1, 16)
        rows.append(pair)
    rows.extend([np.zeros_like(rows[0])] * (-len(rows) % 3))
    sheet = np.vstack([np.hstack(rows[i:i+3]) for i in range(0, len(rows), 3)])
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(args.out, sheet)
    print(args.out)


if __name__ == "__main__":
    main()
