#!/usr/bin/env python3
"""Write delivery-size shot stills and cut overlays from a match-cut plan."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from matchcut import write_stills


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--at", help="comma-separated zero-based frames")
    args = parser.parse_args()
    frames = [int(part) for part in args.at.split(",")] if args.at else None
    print(json.dumps(write_stills(args.plan, args.out, preview=args.preview, at=frames), indent=2))


if __name__ == "__main__":
    main()
