"""Drive a real page and record the session. The browser is the actor."""

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from browser import need_playwright, parse_size


def load_session(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Session must be an object with url or html, frames, and steps")
    if bool(data.get("url")) == bool(data.get("html")):
        raise ValueError("Session needs url or html")
    frames = int(data.get("frames") or 0)
    fps = int(data.get("fps") or 30)
    if fps < 1 or fps > 120:
        raise ValueError("fps must be 1 to 120")
    if frames < 1 or frames > 36000:
        raise ValueError("frames must be 1 to 36000")
    steps = data.get("steps") or []
    if not isinstance(steps, list):
        raise ValueError("steps must be a list")
    for step in steps:
        if not isinstance(step, dict) or "frame" not in step:
            raise ValueError("Each step needs a frame number")
        frame = int(step["frame"])
        if frame < 0 or frame >= frames:
            raise ValueError("Step frame is outside the film")
    size = parse_size(data.get("size") or "1280x720")
    return data, fps, frames, size, steps


def apply_step(page, step):
    if "goto" in step:
        page.goto(str(step["goto"]), wait_until="networkidle", timeout=30000)
    if "click" in step:
        page.click(str(step["click"]), timeout=10000)
    if "clickText" in step:
        page.get_by_text(str(step["clickText"]), exact=True).first.click(timeout=10000)
    if "hover" in step:
        page.hover(str(step["hover"]), timeout=10000)
    if "fill" in step:
        fill = step["fill"]
        page.fill(str(fill["selector"]), str(fill["text"]), timeout=10000)
    if "press" in step:
        page.keyboard.press(str(step["press"]))
    if "scroll" in step:
        scroll = step["scroll"]
        if isinstance(scroll, dict):
            page.locator(str(scroll["selector"])).evaluate(
                "(el, y) => { el.scrollTop = y; }", int(scroll.get("y") or 0)
            )
        else:
            page.evaluate("(y) => window.scrollTo(0, y)", int(scroll))
    if "wait" in step:
        page.wait_for_timeout(int(step["wait"]))


def use(session, out):
    data, fps, frames, size, steps = load_session(session)
    dest = Path(out).resolve()
    if dest.suffix.lower() != ".mp4":
        raise ValueError("use --out must be an .mp4")
    if data.get("html"):
        html = Path(data["html"])
        if not html.is_absolute():
            html = Path(session).resolve().parent / html
        target = html.resolve().as_uri()
        data["html"] = str(html.resolve())
    else:
        target = data["url"]
    by_frame = {}
    for step in steps:
        by_frame.setdefault(int(step["frame"]), []).append(step)
    sync_playwright = need_playwright()
    work = Path(tempfile.mkdtemp(prefix="picasso-use-"))
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": size[0], "height": size[1]}, device_scale_factor=1)
            page.goto(target, wait_until="networkidle", timeout=30000)
            page.evaluate("document.fonts.ready")
            for frame in range(frames):
                for step in by_frame.get(frame, []):
                    apply_step(page, step)
                page.screenshot(path=str(work / f"frame-{frame:04d}.png"), animations="disabled", timeout=20000)
            browser.close()
        dest.parent.mkdir(parents=True, exist_ok=True)
        encode = [
            "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-y",
            "-framerate", str(fps), "-i", str(work / "frame-%04d.png"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(dest),
        ]
        result = subprocess.run(encode, capture_output=True, text=True)
        if result.returncode:
            raise ValueError(result.stderr.strip() or "ffmpeg use encode failed")
        sheet = dest.with_suffix(".sheet.jpg")
        subprocess.run(
            ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(dest),
             "-vf", "fps=4,scale=320:-1,tile=4x3", str(sheet)],
            capture_output=True, text=True,
        )
        still = dest.with_suffix(".png")
        shutil.copyfile(work / f"frame-{frames - 1:04d}.png", still)
        return {
            "ok": True,
            "session": str(Path(session).resolve()),
            "source": data.get("url") or data["html"],
            "out": str(dest),
            "sheet": str(sheet) if sheet.exists() else None,
            "last": str(still),
            "fps": fps,
            "frames": frames,
            "size": list(size),
            "steps": len(steps),
            "tts": False,
        }
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--session", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(use(args.session, args.out), indent=2))
