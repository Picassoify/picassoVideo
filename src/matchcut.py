"""Execute an editor's landmarks and shot list. All coordinates come from the plan."""

import argparse
import html
import json
import math
import re
import subprocess
from argparse import Namespace
from tempfile import TemporaryDirectory
from bisect import bisect_right
from functools import lru_cache
from itertools import accumulate
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
from footage import Clip, video_frame


def vector(value, lengths, label):
    if not isinstance(value, list) or len(value) not in lengths or not all(
        type(n) in (int, float) and math.isfinite(n) for n in value
    ):
        raise ValueError(f"{label}: expected {lengths} finite coordinates")
    return value


def pose(coords):
    x, y, span, *angle = vector(coords, (3, 4), "target [x, y, span, degrees?]")
    if span <= 0:
        raise ValueError("Target span must be positive")
    return x, y, span, angle[0] if angle else 0


def exposure_times(sequence):
    """Exclusive end frame for each drawing. A hold never changes the pose."""
    poses = sequence.get("poses") if isinstance(sequence, dict) else None
    if not isinstance(poses, list) or not poses or not all(isinstance(p, str) and p.strip() for p in poses):
        raise ValueError("A sequence requires a nonempty list of asset names in poses")
    holds = sequence.get("hold", 2)
    if not isinstance(holds, list):
        holds = [holds] * len(poses)
    if len(holds) != len(poses) or any(type(n) is not int or n < 1 for n in holds):
        raise ValueError("hold must be a positive integer or one positive frame count per pose")
    return list(accumulate(holds))


def check_locks(shots, aspect=16/9):
    """Fixed handoffs compare exits. Travel constraints also cover the whole layer."""
    previous = {}
    for index, shot in enumerate(shots, 1):
        current = {}
        for layer in shot["layers"]:
            start = pose(layer.get("to"))
            end = pose(layer["end"]) if "end" in layer else start
            # A single-frame shot displays only its entry, even with an authored end.
            exit_pose = end if shot["frames"] > 1 else start
            for field, axis in (("level", 1), ("constantSpan", 2)):
                tag = layer.get(field, False)
                if tag is False:
                    continue
                if tag is not True and (not isinstance(tag, str) or not tag.strip()):
                    raise ValueError(f"Shot {index}: {field} needs a boolean or nonempty name")
                if start[axis] != exit_pose[axis]:
                    raise ValueError(f"Shot {index}: {field} {tag!r} changes from "
                                     f"{start[axis]} to {exit_pose[axis]}")
                if tag is True:
                    continue
                key = (field, tag)
                if key in current:
                    raise ValueError(f"Shot {index}: duplicate {field} '{tag}'")
                if key in previous and previous[key] != start[axis]:
                    raise ValueError(f"Shots {index-1} > {index}: {field} '{tag}' changes from "
                                     f"{previous[key]} to {start[axis]}")
                current[key] = exit_pose[axis]
            if "lock" not in layer:
                continue
            tag = layer["lock"]
            if not isinstance(tag, str) or not tag.strip() or tag in current:
                raise ValueError(f"Shot {index}: use one layer per named lock")
            if tag in previous:
                x, y, d, _ = previous[tag]
                u, v, span, _ = start
                shift = math.hypot((x-u)*aspect, y-v)
                if shift > .01 + 1e-12 or abs(d/span - 1) > .02 + 1e-12:
                    raise ValueError(f"Shots {index-1} > {index}: '{tag}' drifts by "
                                     f"{shift:.1%} of band height, {abs(d/span-1):.1%} in span")
            current[tag] = exit_pose
        previous = current


def output_geometry(plan, preview=False):
    """An explicit canvas is full bleed; old plans keep their square archive mount."""
    if "canvas" not in plan:
        size = plan.get("size", 1080)
        if type(size) is not int or size < 240 or size % 2:
            raise ValueError("Specify an even size of at least 240")
        size = min(540,size) if preview else size
        return size, size, round(size*.24), round(size*9/16)
    if any(key in plan for key in ("size","title","subtitle","credit")):
        raise ValueError("Full-bleed canvas replaces the square card; omit size, title, subtitle and credit")
    w,h = vector(plan["canvas"], (2,), "canvas [width,height]")
    if any(type(dim) is not int or dim%2 or not 16 <= dim <= 8192 for dim in (w,h)):
        raise ValueError("canvas dimensions must be even integers from 16 to 8192")
    if preview:
        factor = min(1, 720/max(w,h))
        w,h = max(1,round(w*factor)), max(1,round(h*factor))
    return w,h,0,h


def validate(plan, root):
    width,_,_,height = output_geometry(plan)
    if type(plan.get("fps")) is not int or not 1 <= plan["fps"] <= 120:
        raise ValueError("Specify integer fps in 1..120")
    if not isinstance(plan.get("shots"), list) or not plan["shots"]:
        raise ValueError("An edit needs shots")
    if not isinstance(plan.get("sequences", {}), dict):
        raise ValueError("sequences must map names to sequences")
    used, video_ends = {}, {}
    for index, shot in enumerate(plan["shots"], 1):
        if (not isinstance(shot, dict) or type(shot.get("frames")) is not int or shot["frames"] < 1
                or not isinstance(shot.get("layers"), list) or not shot["layers"]):
            raise ValueError(f"Shot {index}: supply positive integer frames and layers")
        if "background" in shot:
            color = vector(shot["background"],(3,),f"Shot {index}: background")
            if any(type(v) is not int or not 0 <= v <= 255 for v in color):
                raise ValueError(f"Shot {index}: background needs three RGB bytes")
        for layer in shot["layers"]:
            if not isinstance(layer, dict) or ("asset" in layer) == ("sequence" in layer):
                raise ValueError(f"Shot {index}: each layer needs exactly one asset or sequence")
            name = layer.get("sequence", layer.get("asset"))
            if not isinstance(name, str) or not name.strip():
                raise ValueError(f"Shot {index}: expected an asset or sequence name")
            if type(layer.get("ease", True)) is not bool:
                raise ValueError(f"Shot {index}: ease must be a boolean")
            if "sequence" in layer:
                sequence = plan.get("sequences", {}).get(name)
                if not sequence or type(layer.get("offset", 0)) is not int:
                    raise ValueError(f"Shot {index}: check sequence {name} and integer offset")
                if layer.get("clock", "shot") not in ("shot", "timeline"):
                    raise ValueError(f"Shot {index}: sequence clock must be shot or timeline")
                exposure_times(sequence)
                keys = sequence["poses"]
            else:
                if "clock" in layer or "offset" in layer:
                    raise ValueError(f"Shot {index}: clock and offset require a sequence")
                keys = [name]
            for key in keys:
                used.setdefault(key, index)
                asset = (plan.get("assets") or {}).get(key)
                if isinstance(asset, dict) and "video" in asset:
                    if "sequence" in layer:
                        raise ValueError(f"Shot {index}: use {key} as a video layer, not a sequence pose")
                    video_ends[key] = max(video_ends.get(key, 0), (shot["frames"]-1) / plan["fps"])
    aspect = width/height if "canvas" in plan else 16/9
    if plan.get("loop") not in (None, False, True):
        raise ValueError("loop must be true or false")
    sequence = plan["shots"]
    if plan.get("loop"):
        if not any("lock" in layer for shot in (plan["shots"][0], plan["shots"][-1]) for layer in shot["layers"]):
            raise ValueError("A loop needs a named lock on the opening and closing shots")
        sequence = [*plan["shots"], plan["shots"][0]]
    check_locks(sequence, aspect)
    check_locked_rims(plan, width, height)
    return validate_assets(plan.get("assets"), root, used, video_ends)


def layer_has_circle_mask(plan, layer):
    assets = plan.get("assets", {})
    if "asset" in layer:
        return bool(assets.get(layer["asset"], {}).get("mask"))
    poses = plan.get("sequences", {}).get(layer.get("sequence"), {}).get("poses", [])
    return any(assets.get(name, {}).get("mask") for name in poses)


def check_locked_rims(plan, width, height):
    """A locked circular handoff is useless if the canvas crops the rim."""
    for index, shot in enumerate(plan["shots"], 1):
        for layer in shot["layers"]:
            if "lock" not in layer or not layer_has_circle_mask(plan, layer):
                continue
            exit_pose = layer["to"] if shot["frames"] == 1 else layer.get("end", layer["to"])
            for label, coords in (("entry", layer["to"]), ("exit", exit_pose)):
                u, v, span, _ = pose(coords)
                radius_x = (span * height / 2) / width
                radius_y = span / 2
                if (u - radius_x < -1e-6 or u + radius_x > 1 + 1e-6
                        or v - radius_y < -1e-6 or v + radius_y > 1 + 1e-6):
                    raise ValueError(
                        f"Shot {index}: locked rim is cropped by the canvas at {label}. "
                        f"At {width}x{height} a centered disk fills the width at span="
                        f"{width / height:.4f}"
                    )


def validate_assets(assets, root, used, video_ends=None):
    if not isinstance(assets, dict):
        raise ValueError("assets must map names to sources")
    sources = {}
    for key in used:
        asset = assets.get(key)
        if not isinstance(asset, dict) or not asset:
            raise ValueError(f"Unknown asset {key}")
        try:
            x, y, span = vector(asset.get("mark"), (3,), f"{key} mark [x, y, span]")
            path = (root / asset["file"]).resolve()
            if not path.is_file():
                raise FileNotFoundError(f"{key}: missing source {path}")
            if "video" in asset:
                if video_ends is None:
                    raise ValueError(f"{key}: use still assets for cutouts and pose exports")
                # Decode the last requested sample, including fractional in-points.
                h, w = video_frame(path, asset, video_ends[key]).shape[:2]
            else:
                with Image.open(path) as original:
                    w, h = original.size
                    if original.getexif().get(274, 1) in (5, 6, 7, 8):
                        w, h = h, w
            width = asset.get("width", w)
            if type(width) not in (int, float) or not math.isfinite(width) or width <= 0:
                raise ValueError(f"{key}: width must be a positive finite number")
            proxy_h = width * h / w
            if not (0 <= x < width and 0 <= y < proxy_h and span > 0):
                raise ValueError(f"{key}: mark outside source or invalid span")
            if asset.get("mask") not in (None, "circle"):
                vector(asset["mask"], (3,), key + " circular matte [x,y,diameter]")
                if asset["mask"][2] <= 0:
                    raise ValueError(f"{key}: invalid matte diameter")
            if asset.get("mask"):
                mx, my, diameter = (x, y, span) if asset["mask"] == "circle" else asset["mask"]
                radius = diameter / 2
                if mx - radius < -1 or my - radius < -1 or mx + radius > width + 1 or my + radius > proxy_h + 1:
                    raise ValueError(f"{key}: circular mask leaves the source")
            if "polygon" in asset:
                if len(asset["polygon"]) < 3:
                    raise ValueError(f"{key}: a matte requires three or more points")
                for point in asset["polygon"]:
                    vector(point, (2,), key + " matte vertex")
            if "crop" in asset:
                a, b, c, d = vector(asset["crop"], (4,), key + " crop")
                if not (0 <= a <= x < c <= width and 0 <= b <= y < d <= proxy_h + 1):
                    raise ValueError(f"{key}: crop must contain mark and fit the source")
                if asset.get("mask"):
                    mx, my, diameter = (x, y, span) if asset["mask"] == "circle" else asset["mask"]
                    radius = diameter / 2
                    if not (a <= mx - radius and mx + radius <= c and b <= my - radius and my + radius <= d):
                        raise ValueError(f"{key}: crop must contain the full circular mask")
            if "ink" in asset:
                lo, hi = vector(asset["ink"], (2,), key + " ink")
                if not 0 <= lo < hi <= 255:
                    raise ValueError(f"{key}: invalid ink levels")
                color = vector(asset.get("color", [12, 10, 16]), (3,), key + " color")
                if not all(0 <= channel <= 255 for channel in color):
                    raise ValueError(f"{key}: RGB values must be in 0..255")
            if type(asset.get("median", 1)) is not int or asset.get("median", 1) not in (1, 3, 5, 7):
                raise ValueError(f"{key}: median must be 1, 3, 5 or 7 source pixels")
            for field in ("holes", "fill"):
                for region in asset.get(field, []):
                    if len(region) < 3:
                        raise ValueError(f"{key}: {field} requires at least three vertices")
                    for point in region:
                        vector(point, (2,), key + " " + field + " vertex")
            if "matte" in asset:
                with Image.open(root / asset["matte"]) as matte:
                    if ImageOps.exif_transpose(matte).size != (w, h):
                        raise ValueError(f"{key}: grayscale matte must match oriented source dimensions")
            sources[key] = path
        except KeyError as error:
            raise ValueError(f"{key}: missing asset field {error}") from error
    return sources


def transform(mark, target, width, height):
    """Uniform similarity transform; the mark is the rotation and scale pivot."""
    x, y, span = mark
    u, v, diameter, degrees = target
    m = cv2.getRotationMatrix2D((float(x), float(y)), degrees, diameter * height / span)
    # OpenCV rounds its center to float32. Anchor fractional proxy marks in
    # double precision so a deep push doesn't amplify that rounding error.
    m[:, 2] = (u * width, v * height) - m[:, :2] @ (x, y)
    return m


def interpolate(layer, t):
    start = pose(layer["to"])
    if "end" not in layer:
        return start
    end = pose(layer["end"])
    if t == 0 or t == 1:
        return list(start if t == 0 else end)
    if layer.get("ease", True):
        t = t * t * (3 - 2 * t)
    # Geometric zoom gives a constant perceived rate even across large changes.
    result = [a + (b - a) * t for a, b in zip(start, end)]
    result[2] = start[2] * (end[2] / start[2]) ** t
    return result


def timed_shots(plan):
    """One film clock for the encoder, contact sheets and random seeks."""
    start = 0
    for shot in plan["shots"]:
        yield {**shot, "startFrame": start, "start": start / plan["fps"]}
        start += shot["frames"]


def read_plan(path):
    """Resolve named constant-speed moves to ordinary layer targets before validation."""
    plan = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    moves = plan.get("moves", {})
    if not isinstance(moves, dict):
        raise ValueError("moves must map names to start and end targets")
    runs = {}
    for i, shot in enumerate(plan.get("shots") or []):
        if not isinstance(shot, dict):
            continue  # validate() reports malformed shots.
        for layer in shot.get("layers") or []:
            if not isinstance(layer, dict) or "move" not in layer:
                continue
            name = layer.pop("move")
            if not isinstance(name, str) or not name.strip() or name not in moves:
                raise ValueError(f"Shot {i+1}: unknown move {name!r}")
            if any(k in layer for k in ("to", "end", "ease")):
                raise ValueError(f"Shot {i+1}: move {name!r} supplies to, end and ease")
            run = runs.setdefault(name, [])
            if run and run[-1][0] != i - 1:
                raise ValueError(f"Move {name!r} needs one layer per consecutive shot")
            if type(shot.get("frames")) is not int or shot["frames"] < 1:
                raise ValueError(f"Shot {i+1}: supply positive integer frames")
            run.append((i, shot["frames"], layer))
    for name, run in runs.items():
        move = moves[name]
        if not isinstance(move, dict) or set(move) != {"to", "end"}:
            raise ValueError(f"Move {name!r} needs exactly to and end")
        path_layer = {**move, "ease": False}
        intervals = sum(n for _, n, _ in run) - 1
        if intervals < 1:
            raise ValueError(f"Move {name!r} needs at least two displayed frames")
        cursor = 0
        for _, n, layer in run:
            # Sample the two *visible* endpoints. The next entry advances one
            # frame, including across a single-frame insert or an uneven cut.
            layer["to"] = interpolate(path_layer, cursor / intervals)
            layer["end"] = interpolate(path_layer, (cursor + n - 1) / intervals)
            layer["ease"] = False
            cursor += n
    return plan


@lru_cache(maxsize=4)
def read_image(path):
    with Image.open(path) as image:
        return np.array(ImageOps.exif_transpose(image).convert("RGBA"))


class Compositor:
    def __init__(self, assets, sources, width, height, sequences=None, root=Path("."), fps=60):
        self.assets, self.sources = assets, sources
        self.root = root
        self.sequences = sequences or {}
        self.times = {name: exposure_times(seq) for name, seq in self.sequences.items()}
        self.w, self.h = width, height
        self.fps = fps
        self.clips = {}
        self.prepare = lru_cache(maxsize=14)(self.prepare)

    def close_clips(self):
        for clip in self.clips.values():
            clip.close()
        self.clips.clear()

    def exposure(self, layer, frame, start_frame=0):
        if "sequence" not in layer:
            return layer["asset"]
        name = layer["sequence"]
        times = self.times[name]
        if layer.get("clock") == "timeline":
            frame += start_frame
        phase = (frame + layer.get("offset", 0)) % times[-1]
        return self.sequences[name]["poses"][bisect_right(times, phase)]

    def isolate(self, name, rgba=None):
        """Straight alpha for source PNGs, before any animation transforms."""
        asset = self.assets[name]
        if rgba is None:
            rgba = read_image(self.sources[name])
        h, w = rgba.shape[:2]
        ratio = w / asset.get("width", w)
        x, y, span = (n * ratio for n in asset["mark"])
        left, top = 0, 0
        if "crop" in asset:
            left, top, right, bottom = (round(n * ratio) for n in asset["crop"])
            rgba = rgba[top:bottom, left:right]
            x, y = x - left, y - top
        rgba = rgba.copy()
        if not rgba.size:
            raise ValueError(f"{name}: empty crop at source resolution")
        original_alpha = rgba[:, :, 3].copy()
        if "ink" in asset:
            lo, hi = asset["ink"]
            gray = cv2.cvtColor(rgba, cv2.COLOR_RGBA2GRAY).astype(np.float32)
            if asset.get("invert"):
                gray = 255 - gray
            rgba[:, :, 3] = rgba[:, :, 3] * np.clip((hi - gray) / (hi - lo), 0, 1)
            rgba[:, :, :3] = asset.get("color", [12, 10, 16])
        if asset.get("median", 1) > 1:
            rgba[:, :, 3] = cv2.medianBlur(rgba[:, :, 3], asset["median"])
        for region in asset.get("fill", []):
            points = np.asarray(region) * ratio - [left, top]
            alpha = rgba[:, :, 3].copy()
            cv2.fillPoly(alpha, [np.rint(points).astype(np.int32)], 255, cv2.LINE_AA)
            rgba[:, :, 3] = alpha
        if "fill" in asset or "median" in asset:
            rgba[:, :, 3] = cv2.min(rgba[:, :, 3], original_alpha)
        if "matte" in asset:
            with Image.open(self.root / asset["matte"]) as matte:
                alpha = np.array(ImageOps.exif_transpose(matte).convert("L"))
            alpha = alpha[top:top+rgba.shape[0], left:left+rgba.shape[1]]
            rgba[:, :, 3] = cv2.multiply(rgba[:, :, 3], alpha, scale=1/255)
        if "polygon" in asset:
            points = np.asarray(asset["polygon"]) * ratio - [left, top]
            alpha = np.zeros(rgba.shape[:2], np.uint8)
            cv2.fillPoly(alpha, [np.rint(points).astype(np.int32)], 255, cv2.LINE_AA)
            rgba[:, :, 3] = cv2.min(rgba[:, :, 3], alpha)
        if asset.get("mask"):
            circle = asset["mark"] if asset["mask"] == "circle" else asset["mask"]
            cx, cy, diameter = (n * ratio for n in circle)
            alpha = np.zeros(rgba.shape[:2], np.uint8)
            cv2.circle(alpha, (round(cx)-left, round(cy)-top), round(diameter / 2), 255, -1, cv2.LINE_AA)
            rgba[:, :, 3] = cv2.min(rgba[:, :, 3], alpha)
        for hole in asset.get("holes", []):
            points = np.asarray(hole) * ratio - [left, top]
            alpha = rgba[:, :, 3].copy()
            cv2.fillPoly(alpha, [np.rint(points).astype(np.int32)], 0, cv2.LINE_AA)
            rgba[:, :, 3] = alpha
        return rgba, (x, y, span)

    def prepare(self, name):
        return self.premultiply(*self.isolate(name))

    @staticmethod
    def premultiply(rgba, mark):
        # Premultiply before resampling. A transparent edge must never bring
        # the white paper around a cutout back into the picture.
        rgb = rgba[:, :, :3]
        rgb[:] = cv2.multiply(rgb, cv2.cvtColor(rgba[:, :, 3], cv2.COLOR_GRAY2RGB), scale=1/255)
        return [rgba], mark

    def warp(self, name, target, frame=0):
        if "video" in self.assets[name]:
            if name not in self.clips:
                self.clips[name] = Clip(self.sources[name], self.assets[name])
            image = self.clips[name].read(frame / self.fps)
            # The still-image cache is keyed only by asset name. A live frame
            # gets its own pyramid so a previous exposure cannot leak through.
            levels, mark = self.premultiply(*self.isolate(name, image))
        else:
            levels, mark = self.prepare(name)
        # Prefilter reductions, but always push in from the source scan.
        level = max(0, int(math.log2(mark[2] / (self.h * target[2]))))
        level = min(level, int(math.log2(min(levels[0].shape[:2]))))
        while len(levels) <= level:
            levels.append(cv2.pyrDown(levels[-1]))
        m = transform([v / 2**level for v in mark], target, self.w, self.h)
        border = cv2.BORDER_WRAP if self.assets[name].get("tile") else cv2.BORDER_CONSTANT
        warped = cv2.warpAffine(levels[level], m, (self.w, self.h), flags=cv2.INTER_CUBIC, borderMode=border)
        # Cubic lobes can overshoot alpha at a high-contrast edge. Such pixels
        # would add light even over black, unlike the exported straight PNG.
        warped[:, :, :3] = cv2.min(warped[:, :, :3], cv2.cvtColor(warped[:, :, 3], cv2.COLOR_GRAY2RGB))
        return warped

    def picture(self, shot, frame):
        t = frame / max(1, shot["frames"] - 1)
        result = np.zeros((self.h, self.w, 3), np.uint8)
        if "background" in shot:
            result[:] = shot["background"]
        for layer in shot["layers"]:
            name = self.exposure(layer, frame, shot.get("startFrame", 0))
            warped = self.warp(name, interpolate(layer, t), frame)
            inv = cv2.cvtColor(255 - warped[:, :, 3], cv2.COLOR_GRAY2RGB)
            result = cv2.add(warped[:, :, :3], cv2.multiply(result, inv, scale=1/255))
        if self.clips and frame == shot["frames"] - 1:
            self.close_clips()
        return result


def card(size, plan, font):
    canvas = Image.new("RGB", (size, size))
    draw = ImageDraw.Draw(canvas)
    for key, text, y, height, weight, value in [
        ("title", "Match cut", .104, .067, 700, 249),
        ("subtitle", "Public archive stills", .176, .030, 400, 189),
        ("credit", "Using Images from Public Archives", .899, .028, 400, 209),
    ]:
        label = plan.get(key, text)
        if not label:
            continue
        if not font:
            raise ValueError("A labeled card requires --font; use canvas for full-bleed video")
        face = ImageFont.truetype(str(font), round(size * height / .73))
        face.set_variation_by_axes([weight])
        left, top, right, bottom = draw.textbbox((0, 0), label, font=face)
        if right - left > size * .96:
            raise ValueError(f"Shorten {key} so it fits the card")
        draw.text(((size-left-right)/2, size*y-(top+bottom)/2), label, (value,)*3, font=face)
    return np.array(canvas)


def proof_tile(image, width, height):
    """Fit the actual aspect inside a review cell without stretching the subject."""
    h,w = image.shape[:2]
    scale = min(width/w,height/h)
    tw,th = max(1,round(w*scale)),max(1,round(h*scale))
    tile = np.full((height,width,3),22,np.uint8)
    x,y = (width-tw)//2,(height-th)//2
    tile[y:y+th,x:x+tw] = cv2.resize(image,(tw,th),interpolation=cv2.INTER_AREA)
    return tile


def proofs(pairs, work):
    """Actual outgoing and incoming images, with a midpoint overlay for drift."""
    pages = []
    pairs = [*pairs, pairs[0]]
    for i, ((_, before), (after, _)) in enumerate(zip(pairs, pairs[1:])):
        if i % 12 == 0:
            rows = []
        blend = cv2.addWeighted(before, .5, after, .5, 0)
        row = np.hstack((before, blend, after))
        cv2.putText(row, f"{i+1} > {(i+1) % (len(pairs)-1)+1}", (5, 16), 0, .46, (255, 215, 88), 1, 16)
        rows.append(row)
        if i % 12 == 11 or i == len(pairs)-2:
            file = work / f"cuts-{i//12:02}.jpg"
            Image.fromarray(np.vstack(rows)).save(file, quality=94)
            pages.append(str(file))
    if pairs:
        before, after = pairs[-1][0][1], pairs[0][1][0]
        path = work / "loop.jpg"
        Image.fromarray(np.hstack((before, cv2.addWeighted(before, .5, after, .5, 0), after))).save(path, quality=94)
        pages.append(str(path))
    return pages


def plan_warnings(plan, sources, credits, width, height):
    """Surface the failures that thumbnails and a clean decode hide."""
    from marks import first_pose, source_covers
    warnings = []
    canvas = [width, height]
    stamped = 0
    masked = 0
    for key, source in sources.items():
        asset = plan["assets"][key]
        if not asset.get("mask"):
            continue
        masked += 1
        pose = first_pose(plan, key)
        if not pose:
            continue
        with (Image.fromarray(video_frame(source, asset)) if "video" in asset else Image.open(source)) as original:
            image = ImageOps.exif_transpose(original)
            proxy_w = asset.get("width") or image.width
            proxy_h = max(1, round(proxy_w * image.height / image.width))
        if source_covers(asset, (proxy_w, proxy_h), pose, canvas):
            stamped += 1
            warnings.append(
                f"{key}: source can cover the canvas; a circle mask will stamp the subject on a flat field"
            )
    if masked and stamped == masked and all("background" in shot for shot in plan["shots"]):
        warnings.append("every masked shot sits on a flat field; prefer full-bleed surroundings when the source can cover")
    for entry in credits:
        if not entry.get("license"):
            warnings.append(f"{entry['source']}: missing license in the sidecar")
    if plan.get("loop") and plan.get("audio", {}).get("music", {}).get("fadeOut"):
        warnings.append("loop films should not fade the bed out")
    return warnings


def blend_frames(a, b):
    return ((a.astype(np.uint16) + b.astype(np.uint16)) // 2).astype(np.uint8)


def write_seam(out, index, outgoing, incoming):
    """Build one full-resolution overlay while both sides of a cut are in memory."""
    height, width = outgoing.shape[:2]
    tile = (270, 480) if height > width else (360, 202)
    overlay = blend_frames(outgoing, incoming)
    overlay_path = out / f"overlay-{index:02d}.jpg"
    seam_path = out / f"seam-{index:02d}.jpg"
    Image.fromarray(overlay).save(overlay_path, quality=92)
    row = np.hstack([proof_tile(frame, *tile) for frame in (outgoing, overlay, incoming)])
    Image.fromarray(row).save(seam_path, quality=94)
    return overlay_path.name, seam_path.name


def write_stills(plan_path, out, preview=False, at=None):
    """Delivery-size beat frames, true cut seams, loop and phone sheets."""
    plan_path = Path(plan_path)
    plan = read_plan(plan_path)
    root = plan_path.parent / plan.get("root", ".")
    sources = validate(plan, root)
    width, total_height, header, height = output_geometry(plan, preview)
    compositor = Compositor(plan["assets"], sources, width, height, plan.get("sequences"), root, plan["fps"])
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cuts, mids = [], []
    phone_w = 360
    phone_h = max(1, round(phone_w * height / width))
    shots = list(timed_shots(plan))
    report = []
    for index, shot in enumerate(shots):
        start = shot["startFrame"]
        last = shot["frames"] - 1
        mid = last // 2
        opened = compositor.picture(shot, 0)
        if index == 0:
            first = opened
        else:
            cuts.append(write_seam(out, index-1, closed, opened))
        middle = compositor.picture(shot, mid) if mid else opened
        closed = compositor.picture(shot, last) if last else opened
        open_path = out / f"shot-{index:02d}-f{start:03d}.jpg"
        mid_path = out / f"shot-{index:02d}-mid-f{start + mid:03d}.jpg"
        last_path = out / f"shot-{index:02d}-last-f{start + last:03d}.jpg"
        Image.fromarray(opened).save(open_path, quality=92)
        Image.fromarray(middle).save(mid_path, quality=92)
        Image.fromarray(closed).save(last_path, quality=92)
        mids.append(proof_tile(middle, phone_w, phone_h))
        report.append({
            "shot": index,
            "frame": start,
            "mid": start + mid,
            "last": start + last,
            "file": open_path.name,
            "midFile": mid_path.name,
            "lastFile": last_path.name,
        })
    cuts.append(write_seam(out, len(shots)-1, closed, first))
    overlays = [pair[0] for pair in cuts]
    seams = [pair[1] for pair in cuts]
    (out / "loop.jpg").write_bytes((out / seams[-1]).read_bytes())
    phone = np.hstack(mids)
    Image.fromarray(phone).save(out / "phone.jpg", quality=92)
    at_files = []
    if at:
        ends = [shot["startFrame"] + shot["frames"] for shot in shots]
        for frame in at:
            if type(frame) is not int or not 0 <= frame < ends[-1]:
                raise ValueError(f"stills --at frame {frame} is outside the edit")
            shot = shots[bisect_right(ends, frame)]
            picture = compositor.picture(shot, frame - shot["startFrame"])
            path = out / f"at-f{frame:03d}.jpg"
            Image.fromarray(picture).save(path, quality=92)
            at_files.append(path.name)
    compositor.close_clips()
    empty = float(first.std()) < 2.0
    payload = {
        "directory": str(out),
        "size": f"{width}x{total_height}",
        "shots": report,
        "overlays": overlays,
        "seams": seams,
        "loop": str(out / "loop.jpg"),
        "phone": str(out / "phone.jpg"),
        "at": at_files,
        "loopPlan": plan.get("loop", False),
        "firstFrameEmpty": empty,
    }
    (out / "stills.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def motion_proof(compositor, shots, work):
    """Check motion interiors, not just the two poses touching a cut."""
    rows = []
    for shot in shots:
        if not any("sequence" in layer or "end" in layer or "video" in compositor.assets[layer["asset"]]
                   for layer in shot["layers"]):
            continue
        if shot["frames"] < 3:
            continue
        tiles = []
        for i in np.linspace(0, shot["frames"]-1, 6, dtype=int):
            image = compositor.picture(shot, int(i))
            tile = proof_tile(image,208,208 if compositor.h>compositor.w else 117)
            cv2.putText(tile, str(shot["startFrame"]+i), (4, 15), 0, .42, (255, 211, 82), 1, 16)
            tiles.append(tile)
        rows.append(np.hstack(tiles))
    pages = []
    for i in range(0, len(rows), 10):
        path = work / f"motion-{i//10:02}.jpg"
        Image.fromarray(np.vstack(rows[i:i+10])).save(path, quality=94)
        pages.append(str(path))
    return pages


def source_credits(sources):
    credits = []
    for path in dict.fromkeys(sources.values()):
        sidecar = Path(str(path) + ".json")
        info = json.loads(sidecar.read_text(encoding="utf-8-sig")) if sidecar.exists() else {}
        entry = {"source": path.name, **{k: info.get(k) for k in ("title", "artist", "license", "page")}}
        if info.get("licenseUrl"):
            entry["licenseUrl"] = info["licenseUrl"]
        if entry["artist"]:
            entry["artist"] = html.unescape(re.sub(r"<[^>]+>", "", entry["artist"])).strip()
        license_match = re.fullmatch(r"CC (BY(?:-SA)?) ([\d.]+)", entry["license"] or "")
        if license_match and not entry.get("licenseUrl"):
            kind, version = license_match.groups()
            entry["licenseUrl"] = f"https://creativecommons.org/licenses/{kind.lower()}/{version}/"
        credits.append(entry)
    return credits


def render(args):
    if args.preview:
        return _render(args)
    if args.out.suffix.lower() != ".mp4":
        raise ValueError("Use an .mp4 output for matchcut")
    # Keep the last approved movie intact on a bad frame, encoder failure,
    # short stream or unreadable sidecar. Stage on the destination volume.
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(prefix=".matchcut-",dir=args.out.parent) as folder:
        staged = Path(folder)/args.out.name
        result = _render(Namespace(**{**vars(args),"out":staged}))
        from verify import verify
        result["delivery"] = verify(staged, fps=result["fps"], frames=result["frames"],
                                    size=result["size"], require_audio=True)
        credits = args.out.with_suffix(".credits.json")
        staged.with_suffix(".credits.json").replace(credits)
        staged.replace(args.out)
        return {**result,"film":str(args.out),"credits":str(credits)}


def _render(args):
    plan = read_plan(args.plan)
    from direction import bound_report
    editorial = bound_report(args.plan,plan)
    if editorial and not editorial['ok']:
        raise ValueError('Direction check failed. '+ ' | '.join(editorial['errors']))
    root = args.plan.parent / plan.get("root", ".")
    sources = validate(plan, root)
    from soundtrack import audio_sources, mix, plan_click
    click = plan_click(plan, getattr(args,"click",None))
    sound = audio_sources(plan,root,click)
    mattes = {key: (root/plan["assets"][key]["matte"]).resolve() for key in sources
              if "matte" in plan["assets"][key]}
    credits = source_credits(dict(enumerate([*sources.values(), *mattes.values(), *sound])))
    fps = plan["fps"]
    width,total_height,header,height = output_geometry(plan,args.preview)
    compositor = Compositor(plan["assets"], sources, width, height, plan.get("sequences"), root, fps)
    canvas = None if "canvas" in plan else card(width,plan,getattr(args,"font",None))
    args.work.mkdir(parents=True, exist_ok=True)
    shots = list(timed_shots(plan))
    count = sum(shot["frames"] for shot in shots)
    dimensions = f"{width}x{total_height}"
    meta = dict(fps=fps, frames=count, duration=count/fps, shots=shots, size=dimensions)
    pairs = []
    encoder = None
    if not args.preview:
        audio = args.out.parent / "mix.wav"
        mix(meta, click, audio, plan.get("score"), plan.get("audio"),root)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        encoder = subprocess.Popen([
            "ffmpeg", "-v", "error", "-xerror", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", dimensions, "-r", str(fps), "-i", "-", "-i", str(audio),
            "-c:v", "libx264", "-crf", "15", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(args.out)
        ], stdin=subprocess.PIPE)
    try:
        for shot in shots:
            last = shot["frames"] - 1
            ends = []
            for i in (range(last+1) if encoder else sorted({0, last})):
                picture = compositor.picture(shot, i)
                if i in (0, last):
                    ends.append(proof_tile(picture,256,256 if height>width else 144))
                if encoder:
                    if canvas is not None:
                        canvas[header:header+height] = picture
                    encoder.stdin.write((picture if canvas is None else canvas).tobytes())
            pairs.append((ends[0], ends[-1]))
    finally:
        compositor.close_clips()
        if encoder:
            try:
                encoder.stdin.close()
            finally:
                code = encoder.wait()
            if code:
                raise RuntimeError("ffmpeg failed to encode the edit")
    pages = proofs(pairs, args.work)
    if args.preview:
        pages.extend(motion_proof(compositor, shots, args.work))
    stills = write_stills(args.plan, args.work / "stills", preview=False)
    pages.extend([stills["directory"], stills["loop"]])
    (args.work / "matchcut.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    credit_file = args.work / "credits.json" if args.preview else args.out.with_suffix(".credits.json")
    credit_file.write_text(json.dumps(credits, indent=2), encoding="utf-8")
    full_w, _, _, full_h = output_geometry(plan, False)
    warnings = plan_warnings(plan, sources, credits, full_w, full_h)
    return dict(film=None if args.preview else str(args.out), frames=count, fps=fps, duration=count/fps,
                shots=len(shots), size=dimensions, proofs=pages, credits=str(credit_file),
                warnings=warnings)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("plan", "out", "work"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--font",type=Path)
    parser.add_argument("--click",type=Path)
    parser.add_argument("--preview", action="store_true")
    print(json.dumps(render(parser.parse_args())))
