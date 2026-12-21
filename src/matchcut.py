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
    used = {}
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
    check_locks(plan["shots"],width/height if "canvas" in plan else 16/9)
    return validate_assets(plan.get("assets"), root, used)


def validate_assets(assets, root, used):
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
            with Image.open(path) as original:
                w, h = original.size
                if original.getexif().get(274, 1) in (5, 6, 7, 8):
                    w, h = h, w
            width = asset.get("width", w)
            if type(width) not in (int, float) or not math.isfinite(width) or width <= 0:
                raise ValueError(f"{key}: width must be a positive finite number")
            if not (0 <= x < width and 0 <= y < width * h / w and span > 0):
                raise ValueError(f"{key}: mark outside source or invalid span")
            if asset.get("mask") not in (None, "circle"):
                vector(asset["mask"], (3,), key + " circular matte [x,y,diameter]")
                if asset["mask"][2] <= 0:
                    raise ValueError(f"{key}: invalid matte diameter")
            if "polygon" in asset:
                if len(asset["polygon"]) < 3:
                    raise ValueError(f"{key}: a matte requires three or more points")
                for point in asset["polygon"]:
                    vector(point, (2,), key + " matte vertex")
            if "crop" in asset:
                a, b, c, d = vector(asset["crop"], (4,), key + " crop")
                if not (0 <= a <= x < c <= width and 0 <= b <= y < d <= width * h / w + 1):
                    raise ValueError(f"{key}: crop must contain mark and fit the source")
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


@lru_cache(maxsize=4)
def read_image(path):
    with Image.open(path) as image:
        return np.array(ImageOps.exif_transpose(image).convert("RGBA"))


class Compositor:
    def __init__(self, assets, sources, width, height, sequences=None, root=Path(".")):
        self.assets, self.sources = assets, sources
        self.root = root
        self.sequences = sequences or {}
        self.times = {name: exposure_times(seq) for name, seq in self.sequences.items()}
        self.w, self.h = width, height
        self.prepare = lru_cache(maxsize=14)(self.prepare)

    def exposure(self, layer, frame, start_frame=0):
        if "sequence" not in layer:
            return layer["asset"]
        name = layer["sequence"]
        times = self.times[name]
        if layer.get("clock") == "timeline":
            frame += start_frame
        phase = (frame + layer.get("offset", 0)) % times[-1]
        return self.sequences[name]["poses"][bisect_right(times, phase)]

    def isolate(self, name):
        """Straight alpha for source PNGs, before any animation transforms."""
        asset = self.assets[name]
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
        rgba, mark = self.isolate(name)
        # Premultiply before resampling. A transparent edge must never bring
        # the white paper around a cutout back into the picture.
        rgb = rgba[:, :, :3]
        rgb[:] = cv2.multiply(rgb, cv2.cvtColor(rgba[:, :, 3], cv2.COLOR_GRAY2RGB), scale=1/255)
        return [rgba], mark

    def warp(self, name, target):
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
            warped = self.warp(name, interpolate(layer, t))
            inv = cv2.cvtColor(255 - warped[:, :, 3], cv2.COLOR_GRAY2RGB)
            result = cv2.add(warped[:, :, :3], cv2.multiply(result, inv, scale=1/255))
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
    return pages


def motion_proof(compositor, shots, work):
    """Check motion interiors, not just the two poses touching a cut."""
    rows = []
    for shot in shots:
        if not any("sequence" in layer or "end" in layer for layer in shot["layers"]):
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
    plan = json.loads(args.plan.read_text(encoding="utf-8-sig"))
    root = args.plan.parent / plan.get("root", ".")
    sources = validate(plan, root)
    from soundtrack import audio_sources, mix
    click = getattr(args,"click",None)
    sound = audio_sources(plan,root,click)
    mattes = {key: (root/plan["assets"][key]["matte"]).resolve() for key in sources
              if "matte" in plan["assets"][key]}
    credits = source_credits(dict(enumerate([*sources.values(), *mattes.values(), *sound])))
    fps = plan["fps"]
    width,total_height,header,height = output_geometry(plan,args.preview)
    compositor = Compositor(plan["assets"], sources, width, height, plan.get("sequences"), root)
    canvas = None if "canvas" in plan else card(width,plan,getattr(args,"font",None))
    args.work.mkdir(parents=True, exist_ok=True)
    shots, count = [], 0
    for shot in plan["shots"]:
        shots.append({**shot, "startFrame": count, "start": count / fps})
        count += shot["frames"]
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
    (args.work / "matchcut.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    credit_file = args.work / "credits.json" if args.preview else args.out.with_suffix(".credits.json")
    credit_file.write_text(json.dumps(credits, indent=2), encoding="utf-8")
    return dict(film=None if args.preview else str(args.out), frames=count, fps=fps, duration=count/fps,
                shots=len(shots), size=dimensions, proofs=pages, credits=str(credit_file))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for key in ("plan", "out", "work"):
        parser.add_argument("--" + key, type=Path, required=True)
    parser.add_argument("--font",type=Path)
    parser.add_argument("--click",type=Path)
    parser.add_argument("--preview", action="store_true")
    print(json.dumps(render(parser.parse_args())))
