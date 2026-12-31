"""Render a paused HTML film. The browser is the compositor. No Studio. No TTS."""

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from browser import font_face, need_playwright, parse_size


CAPTION_CSS = """
#picasso-captions {
  position: fixed;
  left: 8%;
  right: 8%;
  bottom: 7%;
  z-index: 40;
  margin: 0;
  padding: 10px 14px;
  background: #1c1a16;
  color: #f7f6f1;
  font: 500 28px/1.25 Manrope, sans-serif;
  text-align: center;
}
#picasso-captions[hidden] { display: none; }
"""


def load_captions(path):
    if not path:
        return []
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Captions must be a list of start, end, and text")
    cues = []
    for cue in data:
        start, end, text = float(cue["start"]), float(cue["end"]), str(cue["text"]).strip()
        if end <= start or not text:
            raise ValueError("Each caption needs text and an end after its start")
        if "—" in text or "–" in text:
            raise ValueError("Caption text cannot use an em dash or en dash")
        cues.append({"start": start, "end": end, "text": text})
    return cues


def read_meta(page, fps, frames, size):
    meta = page.evaluate(
        """() => ({
          fps: Number(document.documentElement.dataset.fps || document.body?.dataset.fps || 0),
          frames: Number(document.documentElement.dataset.frames || document.body?.dataset.frames || 0),
          size: document.documentElement.dataset.size || document.body?.dataset.size || ""
        })"""
    )
    use_fps = int(fps or meta["fps"] or 30)
    use_frames = int(frames or meta["frames"] or 0)
    use_size = parse_size(size or meta["size"] or "1920x1080")
    if use_fps < 1 or use_fps > 120:
        raise ValueError("fps must be 1 to 120")
    if use_frames < 1 or use_frames > 36000:
        raise ValueError("Set data-frames on the HTML or pass --frames")
    return use_fps, use_frames, use_size


def stage(html, out, captions=None, audio=None, fps=None, frames=None, size=None):
    source = Path(html).resolve(strict=True)
    dest = Path(out).resolve()
    if dest.suffix.lower() != ".mp4":
        raise ValueError("stage --out must be an .mp4")
    cues = load_captions(captions)
    font = font_face()
    sync_playwright = need_playwright()
    work = Path(tempfile.mkdtemp(prefix="picasso-stage-"))
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(device_scale_factor=1)
            page.goto(source.as_uri(), wait_until="load", timeout=30000)
            page.evaluate("document.fonts.ready")
            use_fps, use_frames, use_size = read_meta(page, fps, frames, size)
            page.set_viewport_size({"width": use_size[0], "height": use_size[1]})
            page.add_style_tag(content=CAPTION_CSS)
            if font:
                page.add_style_tag(content=f"@font-face {{ font-family: Manrope; src: url('{font.as_uri()}'); }}")
            page.evaluate(
                """(payload) => {
                  window.PICASSO = payload;
                  if (!document.getElementById('picasso-captions')) {
                    const el = document.createElement('p');
                    el.id = 'picasso-captions';
                    el.hidden = true;
                    document.body.appendChild(el);
                  }
                  for (const video of document.querySelectorAll('video')) {
                    video.pause();
                    video.muted = true;
                  }
                }""",
                {"fps": use_fps, "frames": use_frames, "captions": cues, "width": use_size[0], "height": use_size[1]},
            )
            for frame in range(use_frames):
                time = frame / use_fps
                page.evaluate(
                    """async ([time, frame]) => {
                      if (typeof window.picassoSeek === 'function') await window.picassoSeek(time, frame);
                      const videos = [...document.querySelectorAll('video')];
                      for (const video of videos) {
                        video.pause();
                        video.muted = true;
                        if (video.readyState < 1) {
                          await new Promise((resolve) => {
                            video.addEventListener('loadedmetadata', resolve, { once: true });
                            video.load();
                          });
                        }
                        const start = Number(video.dataset.start || 0);
                        const local = Math.max(0, time - start);
                        const target = Number.isFinite(video.duration) ? Math.min(local, Math.max(0, video.duration - 0.001)) : local;
                        if (Math.abs(video.currentTime - target) > 0.0005) {
                          await new Promise((resolve) => {
                            const done = () => resolve();
                            video.addEventListener('seeked', done, { once: true });
                            video.currentTime = target;
                            setTimeout(done, 1200);
                          });
                        }
                      }
                      await Promise.all([...document.images].map((img) => img.decode().catch(() => {})));
                      const captions = window.PICASSO?.captions || [];
                      const el = document.getElementById('picasso-captions');
                      const hit = captions.find((cue) => time >= cue.start && time < cue.end);
                      el.textContent = hit ? hit.text : '';
                      el.hidden = !hit;
                    }""",
                    [time, frame],
                )
                page.screenshot(path=str(work / f"frame-{frame:04d}.png"), animations="disabled", timeout=20000)
            browser.close()
        dest.parent.mkdir(parents=True, exist_ok=True)
        silent = work / "picture.mp4"
        encode = [
            "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-y",
            "-framerate", str(use_fps), "-i", str(work / "frame-%04d.png"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(silent),
        ]
        result = subprocess.run(encode, capture_output=True, text=True)
        if result.returncode:
            raise ValueError(result.stderr.strip() or "ffmpeg stage encode failed")
        if audio:
            mux = [
                "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-y",
                "-i", str(silent), "-i", str(Path(audio).resolve(strict=True)),
                "-c:v", "copy", "-c:a", "aac", "-shortest", str(dest),
            ]
            result = subprocess.run(mux, capture_output=True, text=True)
            if result.returncode:
                raise ValueError(result.stderr.strip() or "ffmpeg audio mux failed")
        else:
            shutil.copyfile(silent, dest)
        sheet = dest.with_suffix(".sheet.jpg")
        duration = use_frames / use_fps
        sheet_fps = max(0.5, 12 / duration)
        subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(dest),
             "-vf", f"fps={sheet_fps:.4f},scale=320:-1,tile=4x3", str(sheet)],
            capture_output=True, text=True,
        )
        return {
            "ok": True,
            "html": str(source),
            "out": str(dest),
            "sheet": str(sheet) if sheet.exists() else None,
            "fps": use_fps,
            "frames": use_frames,
            "size": list(use_size),
            "captions": len(cues),
            "audio": str(Path(audio).resolve()) if audio else None,
            "tts": False,
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--captions", type=Path)
    parser.add_argument("--audio", type=Path)
    parser.add_argument("--fps", type=int)
    parser.add_argument("--frames", type=int)
    parser.add_argument("--size")
    args = parser.parse_args()
    print(json.dumps(stage(args.html, args.out, args.captions, args.audio, args.fps, args.frames, args.size), indent=2))
