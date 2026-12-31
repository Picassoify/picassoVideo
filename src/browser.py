"""Shared Playwright helpers for capture and HTML film staging."""

from pathlib import Path


def need_playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise ValueError(
            "HTML capture needs Playwright and Chromium. Run: py -3 -m pip install playwright && py -3 -m playwright install chromium"
        ) from exc
    return sync_playwright


def parse_size(value, default=(1920, 1080)):
    if not value:
        return default
    text = str(value).lower().replace(" ", "")
    if "x" not in text:
        raise ValueError("Use --size WIDTHxHEIGHT")
    width, height = text.split("x", 1)
    size = (int(width), int(height))
    if min(size) < 16 or max(size) > 8192 or size[0] % 2 or size[1] % 2:
        raise ValueError("Size must be even pixels from 16 to 8192")
    return size


def font_face():
    candidates = []
    env = __import__("os").environ.get("PICASSO_DESIGN")
    if env:
        candidates.append(Path(env) / "fonts" / "manrope" / "Manrope[wght].ttf")
    candidates.append(Path(__file__).resolve().parents[2] / "picassoDesign" / "fonts" / "manrope" / "Manrope[wght].ttf")
    return next((path for path in candidates if path.is_file()), None)
