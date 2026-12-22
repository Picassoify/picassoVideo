#!/usr/bin/env python3
"""Cheap gate for a match-cut plan: validate, probe audio, write review stills."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

from matchcut import output_geometry, plan_warnings, source_credits, validate, write_stills
from soundtrack import audio_sources, decode
from verify import verify


def probe_duration(path):
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if result.returncode:
        raise ValueError(f"unreadable audio: {path}")
    duration = float(json.loads(result.stdout).get("format", {}).get("duration") or 0)
    if duration <= 0:
        raise ValueError(f"unreadable audio duration: {path}")
    return duration


def probe_plan_audio(plan, root):
    errors, warnings = [], []
    spec = plan.get("audio") or {}
    music = spec.get("music")
    if not music:
        return errors, warnings
    path = (root / music["file"]).resolve()
    try:
        duration = probe_duration(path)
    except ValueError as error:
        errors.append(str(error))
        return errors, warnings
    start = float(music.get("start", 0))
    frames = sum(shot["frames"] for shot in plan["shots"])
    need = frames / plan["fps"] + (music.get("loopFade", 0.12) if music.get("loop") else 0)
    if start >= duration:
        errors.append(f"{path.name}: start {start:g}s is past the source end {duration:.3f}s")
    elif start + need > duration + 0.05:
        errors.append(
            f"{path.name}: bed covers {duration:.3f}s, edit needs {start + need:.3f}s from start {start:g}s"
        )
    else:
        window = min(1.0, max(0.05, duration - start))
        samples = decode(path, window, start)
        rms = float(np.sqrt(np.mean(samples ** 2)))
        if rms < 1e-4:
            warnings.append(f"{path.name}: bed is silent at the authored start")
        peak = float(np.max(np.abs(samples)))
        if peak >= 1:
            warnings.append(f"{path.name}: source peaks at or above full scale")
    for cue in spec.get("effects", []):
        effect = (root / cue["file"]).resolve()
        try:
            probe_duration(effect)
        except ValueError as error:
            errors.append(str(error))
    return errors, warnings


def compare_film(plan, film, stills_dir):
    width, total_height, _, _ = output_geometry(plan)
    report = verify(film, fps=plan["fps"], frames=sum(s["frames"] for s in plan["shots"]),
                    size=f"{width}x{total_height}", require_audio=bool(plan.get("audio") or plan.get("score")))
    warnings = list(report.get("warnings") or [])
    raw = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(film), "-vf", "select=eq(n\\,0)", "-fps_mode", "vfr",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ])
    encoded = np.frombuffer(raw, np.uint8)
    if encoded.size != width * total_height * 3:
        warnings.append("encoded first frame could not be compared to the plan")
        return report, warnings
    encoded = encoded.reshape(total_height, width, 3)
    from PIL import Image
    planned = np.array(Image.open(Path(stills_dir) / "shot-00-f000.jpg").convert("RGB"))
    if planned.shape != encoded.shape:
        planned = np.array(Image.fromarray(planned).resize((width, total_height)))
    delta = float(np.mean(np.abs(encoded.astype(np.int16) - planned.astype(np.int16))))
    if delta > 12:
        warnings.append(f"encoded first frame drifts from the plan still by {delta:.1f}")
    return report, warnings


def layer_moves(layer):
    if "sequence" in layer:
        return True
    end = layer.get("end")
    return bool(end) and end != layer.get("to")


def film_is_still_screenshots(plan):
    shots = plan.get("shots") or []
    if len(shots) < 2:
        return False
    return not any(layer_moves(layer) for shot in shots for layer in shot.get("layers", []))


def run_check(plan_path, out, strict=False, film=None):
    plan_path = Path(plan_path)
    out = Path(out)
    errors, warnings = [], []
    payload = {"ok": False, "plan": str(plan_path), "errors": errors, "warnings": warnings}
    try:
        plan = json.loads(plan_path.read_text(encoding="utf-8-sig"))
        root = plan_path.parent / plan.get("root", ".")
        sources = validate(plan, root)
        sound = audio_sources(plan, root, None)
        credits = source_credits(dict(enumerate([*sources.values(), *sound])))
        width, _, _, height = output_geometry(plan)
        warnings.extend(plan_warnings(plan, sources, credits, width, height))
        audio_errors, audio_warnings = probe_plan_audio(plan, root)
        errors.extend(audio_errors)
        warnings.extend(audio_warnings)
        stills = write_stills(plan_path, out / "stills")
        payload["stills"] = stills
        if stills.get("firstFrameEmpty"):
            warnings.append("first frame is nearly empty; social players will thumbnail a blank open")
        if film_is_still_screenshots(plan):
            warnings.append(
                "film is a chain of still screenshots with no motion in the scene; "
                "carry a push, drift, rotation or sequence through the shots"
            )
        if film:
            delivery, film_warnings = compare_film(plan, Path(film), out / "stills")
            payload["delivery"] = delivery
            warnings.extend(film_warnings)
    except Exception as error:
        errors.append(str(error))
    payload["errors"] = errors
    payload["warnings"] = warnings
    payload["ok"] = not errors and (not strict or not warnings)
    out.mkdir(parents=True, exist_ok=True)
    (out / "check.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--film", type=Path)
    args = parser.parse_args()
    payload = run_check(args.plan, args.out, strict=args.strict, film=args.film)
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
