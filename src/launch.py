"""Frame-addressed 16:9 launch films. The calling story owns direction and copy."""

import json
import math
import subprocess
from contextlib import nullcontext
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

W, H, FPS = 1920, 1080, 30
CX, CY = W//2, H//2
PAPER = (253, 252, 249)
INK = (24, 23, 22)
RED = (246, 78, 42)


def progress(frame, start, end):
    return max(0., min(1., (frame-start)/(end-start)))


def ease(frame, start, end):
    t = progress(frame, start, end)
    return t*t*t*(10+t*(-15+6*t))


def arrive(frame, start, end):
    return 1-(1-progress(frame, start, end))**4


def pop(frame, start, end):
    t = progress(frame, start, end)-1
    return 1+2.35*t**3+1.35*t**2


def cover(image, size, zoom=1, focus=(.5,.5)):
    w, h = size
    scale = max(w/image.width, h/image.height)*zoom
    x = (image.width-w/scale)*focus[0]
    y = (image.height-h/scale)*focus[1]
    return image.resize(size, Image.Resampling.BICUBIC, (max(0,x),max(0,y),
                        min(image.width,x+w/scale),min(image.height,y+h/scale)))


def rounded(image, radius):
    alpha = Image.new("L", image.size)
    ImageDraw.Draw(alpha).rounded_rectangle((0,0,image.width-1,image.height-1), radius, fill=255)
    result = image.convert("RGBA")
    result.putalpha(alpha)
    return result


@lru_cache(maxsize=12)
def shadow(width, height, radius, blur=34, opacity=44):
    margin = blur*3
    result = Image.new("RGBA", (width+margin*2, height+margin*2), (46,31,23,0))
    mask = Image.new("L", result.size)
    ImageDraw.Draw(mask).rounded_rectangle((margin,margin,margin+width,margin+height),radius,opacity)
    result.putalpha(mask.filter(ImageFilter.GaussianBlur(blur)))
    return result


def place(canvas, image, x=CX, y=CY, scale=1, degrees=0, opacity=1):
    """Place a sprite about its visual center. Clip before allocating large zooms."""
    if scale < .002 or opacity <= 0:
        return
    w, h = image.size
    if scale == 1 and not degrees:
        result = image
        left, top = round(x-w/2), round(y-h/2)
    else:
        a = math.radians(degrees)
        c, s = math.cos(a)/scale, math.sin(a)/scale
        rx = scale*(abs(math.cos(a))*w+abs(math.sin(a))*h)/2
        ry = scale*(abs(math.cos(a))*h+abs(math.sin(a))*w)/2
        left, top = max(0, int(x-rx)-1), max(0, int(y-ry)-1)
        right, bottom = min(canvas.width, int(x+rx)+2), min(canvas.height, int(y+ry)+2)
        if right <= left or bottom <= top:
            return
        dx, dy = left-x, top-y
        result = image.transform((right-left,bottom-top), Image.Transform.AFFINE,
                                 (c,-s,w/2+c*dx-s*dy, s,c,h/2+s*dx+c*dy),
                                 Image.Resampling.BICUBIC)
    if opacity < 1:
        result = result.convert("RGBA")
        result.putalpha(result.getchannel("A").point(lambda p: round(p*opacity)))
    if result.mode == "RGBA" and canvas.mode == "RGBA":
        canvas.alpha_composite(result, (left, top))
    else:
        canvas.paste(result, (left, top), result if result.mode == "RGBA" else None)


class Art:
    def __init__(self, design, archive):
        self.design, self.archive = design, archive
        self.sources = {}

    @lru_cache(maxsize=32)
    def font(self, size, weight, family):
        file = {"sans":"manrope/Manrope[wght].ttf",
                "italic":"newsreader/Newsreader-Italic[opsz,wght].ttf",
                "mono":"ibmplexmono/IBMPlexMono-Regular.ttf"}[family]
        font = ImageFont.truetype(str(self.design / "fonts" / file), size)
        if family != "mono":
            font.set_variation_by_axes([weight, 64] if family == "italic" else [weight])
        return font

    @lru_cache(maxsize=150)
    def type(self, text, size, weight=600, color=INK, family="sans", tracking=-.045):
        """Tight optical bounds so moving type can share a center with an image."""
        font = self.font(size, weight, family)
        pad = size//2
        bitmap = Image.new("RGBA", (int(font.getlength(text)+2*size),size*3))
        pen = ImageDraw.Draw(bitmap)
        x = pad
        for letter in text:
            pen.text((round(x),size*1.7),letter,fill=color,font=font,anchor="ls")
            x += font.getlength(letter)+tracking*size
        return bitmap.crop(bitmap.getbbox())

    @lru_cache(maxsize=14)
    def photo(self, filename):
        path = self.archive / filename
        self.sources[filename] = path
        with Image.open(path) as image:
            return ImageOps.exif_transpose(image).convert("RGB")


def render(story, out, preview, audio):
    """Contact sheets and full export evaluate the same frame function."""
    out = Path(out)
    out.parent.mkdir(exist_ok=True, parents=True)
    frames = story.frames
    fps = getattr(story, "fps", FPS)
    samples = set(story.samples)
    if not samples or any(not 0 <= frame < frames for frame in samples):
        raise ValueError("Launch sheet samples must be nonempty and within the film")
    # FFmpeg can successfully finalize a short movie after a frame callback fails.
    # Stage all artifacts on the destination volume and replace the movie last.
    with TemporaryDirectory(prefix=".launch-", dir=out.parent) as work:
        staged = Path(work) / out.name
        _render(story, staged, preview, audio, frames, fps, samples)
        staged.with_suffix(".sheet.jpg").replace(out.with_suffix(".sheet.jpg"))
        if not preview:
            for suffix in (".mix.wav", ".credits.json"):
                staged.with_suffix(suffix).replace(out.with_suffix(suffix))
            staged.replace(out)
    print(json.dumps(dict(film=None if preview else str(out), sheet=str(out.with_suffix(".sheet.jpg")),
                          frames=frames, fps=fps)))


def _render(story, out, preview, audio, frames, fps, samples):
    thumbs = []
    process = nullcontext()
    if not preview:
        track = out.with_suffix(".mix.wav")
        audio(track, story.art.design, frames, fps)
        process = subprocess.Popen([
            "ffmpeg", "-v", "error", "-xerror", "-y", "-f", "rawvideo", "-pixel_format", "rgb24",
            "-video_size", f"{W}x{H}", "-framerate", str(fps), "-i", "-", "-i", str(track),
            "-c:v", "libx264", "-preset", "fast", "-crf", "15", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "224k", "-movflags", "+faststart", str(out)
        ], stdin=subprocess.PIPE)
    with process as encoder:
        for frame in (sorted(samples) if preview else range(frames)):
            image = story.picture(frame)
            if image.size != (W,H) or image.mode != "RGB":
                raise ValueError(f"Frame {frame} must be {W} x {H} RGB")
            if frame in samples:
                tile = image.resize((384,216), Image.Resampling.LANCZOS)
                ImageDraw.Draw(tile).text((4,3), str(frame), fill="white", stroke_width=1, stroke_fill="black")
                thumbs.append(np.asarray(tile))
            if encoder:
                encoder.stdin.write(image.tobytes())
                if frame % 120 == 0:
                    print(f"Frame {frame}/{frames}", flush=True)
    if encoder:
        if encoder.returncode:
            raise RuntimeError("Launch film encoding failed")
        count = subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets",
            "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(out)
        ], text=True).strip()
        if count != str(frames):
            raise RuntimeError(f"Expected {frames} launch frames, encoded {count or 'none'}")
    thumbs.extend([np.zeros_like(thumbs[0])]*(-len(thumbs)%4))
    sheet = out.with_suffix(".sheet.jpg")
    Image.fromarray(np.vstack([np.hstack(thumbs[i:i+4]) for i in range(0,len(thumbs),4)])).save(sheet, quality=95)
    if not preview:
        from matchcut import source_credits
        out.with_suffix(".credits.json").write_text(json.dumps(source_credits(story.art.sources),indent=2),
                                                   encoding="utf-8")
