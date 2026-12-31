#!/usr/bin/env python3
"""Cheap gate for a match-cut plan: validate, probe audio, write review stills."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from matchcut import (blend_frames, output_geometry, plan_warnings, proof_tile, read_plan,
                      source_credits, validate, write_stills)
from soundtrack import audio_sources, decode, effect_path, plan_click, voice_samples
from verify import verify
from voice_sync import check_speakers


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


def probe_plan_audio(plan, root, dialogue=None):
    errors, warnings = [], []
    spec = plan.get("audio") or {}
    music = spec.get("music")
    for cue in spec.get("effects", []):
        try:
            probe_duration(effect_path(root, cue["file"]))
        except ValueError as error:
            errors.append(str(error))
    for cue in spec.get("voice", []):
        try:
            decoded = voice_samples(cue, root, plan["fps"])
            if dialogue is not None:
                dialogue.append(decoded)
        except (ValueError, subprocess.CalledProcessError) as error:
            errors.append(f"{cue['file']}: {error}")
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
    return errors, warnings


def compare_film(plan, film, stills_dir):
    """Compare the encoded active picture at each proof, including both sides of cuts."""
    width, total_height, top, height = output_geometry(plan)
    report = verify(film, fps=plan["fps"], frames=sum(s["frames"] for s in plan["shots"]),
                    size=f"{width}x{total_height}", require_audio=bool(plan.get("audio") or plan.get("score")))
    warnings = list(report.get("warnings") or [])
    stills_dir = Path(stills_dir)
    shots = json.loads((stills_dir / "stills.json").read_text(encoding="utf-8"))["shots"]
    targets = {}
    for shot in shots:
        for key, file in (("frame", "file"), ("mid", "midFile"), ("last", "lastFile")):
            targets[shot[key]] = shot[file]

    # One forward pass. Seeking to individual H.264 frames can land on a nearby keyframe.
    # Keep only reduced proofs so long edits do not cache decoded frames in memory.
    tiles, samples = {}, []
    scale = min(1, 480 / max(width, height))
    size = (max(1, round(width * scale)), max(1, round(height * scale)))
    cap = cv2.VideoCapture(str(film))
    try:
        for frame in range(report["frames"]):
            if not cap.grab():
                raise ValueError(f"could not read encoded frame {frame} for comparison")
            if frame not in targets:
                continue
            ok, image = cap.retrieve()
            if not ok or image.shape[:2] != (total_height, width):
                raise ValueError(f"could not compare encoded frame {frame} at delivery size")
            # Square archive stills contain only the active band. Never stretch
            # them over the title and footer or compare those areas as content.
            actual = cv2.resize(image[top:top+height], size, interpolation=cv2.INTER_AREA)
            actual = cv2.cvtColor(actual, cv2.COLOR_BGR2RGB)
            with Image.open(stills_dir / targets[frame]) as proof:
                planned = cv2.resize(np.asarray(proof.convert("RGB")), size, interpolation=cv2.INTER_AREA)
            diff = cv2.absdiff(actual, planned)
            delta = float(diff.mean())
            # Local disagreement also catches a small subject on an empty field.
            grid = cv2.resize(diff.astype(np.float32), (8, 8), interpolation=cv2.INTER_AREA)
            local = float(grid.mean(axis=2).max())
            samples.append({"frame": frame, "meanError": round(delta, 3), "maxTileError": round(local, 3)})
            if delta > 12 or local > 48:
                warnings.append(f"encoded frame {frame} drifts from {targets[frame]} "
                                f"(mean {delta:.1f}, worst tile {local:.1f})")
            tiles[frame] = proof_tile(actual, 180, 320) if height > width else proof_tile(actual, 320, 180)
    finally:
        cap.release()

    rows = []
    for i, shot in enumerate(shots):
        left, right = shot["last"], shots[(i+1) % len(shots)]["frame"]
        a, b = tiles[left], tiles[right]
        row = np.hstack([a, blend_frames(a, b), b])
        for ink, thickness in (((0, 0, 0), 3), ((255, 222, 150), 1)):
            cv2.putText(row, f"{left} > {right}", (6, 20), 0, .5, ink, thickness, cv2.LINE_AA)
        rows.append(row)
    pages = []
    for i in range(0, len(rows), 6):
        path = stills_dir.parent / f"encoded-cuts-{i//6:02d}.jpg"
        Image.fromarray(np.vstack(rows[i:i+6])).save(path, quality=94)
        pages.append(str(path))
    report["comparisons"] = samples
    report["encodedCuts"] = pages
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
    return not any(layer_moves(layer) or "video" in plan.get("assets", {}).get(layer.get("asset"), {})
                   for shot in shots for layer in shot.get("layers", []))


def run_check(plan_path, out, strict=False, film=None):
    plan_path = Path(plan_path)
    out = Path(out)
    errors, warnings = [], []
    payload = {"ok": False, "plan": str(plan_path), "errors": errors, "warnings": warnings}
    try:
        plan = read_plan(plan_path)
        from direction import bound_report
        editorial = bound_report(plan_path,plan)
        if editorial:
            payload['direction'] = editorial
            errors.extend(editorial['errors'])
            warnings.extend(editorial['notes'])
        root = plan_path.parent / plan.get("root", ".")
        sources = validate(plan, root)
        sound = audio_sources(plan, root, plan_click(plan))
        credits = source_credits(dict(enumerate([*sources.values(), *sound])))
        width, _, _, height = output_geometry(plan)
        warnings.extend(plan_warnings(plan, sources, credits, width, height))
        sync = any(plan["assets"][key].get("video", {}).get("syncVoice") for key in sources)
        dialogue = [] if sync else None
        audio_errors, audio_warnings = probe_plan_audio(plan, root, dialogue)
        errors.extend(audio_errors)
        warnings.extend(audio_warnings)
        if sync and not audio_errors:
            speakers = check_speakers(plan, root, dialogue)
            if speakers:
                payload["speakerChecks"] = speakers
                errors.extend(row["error"] for row in speakers if "error" in row)
        del dialogue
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
