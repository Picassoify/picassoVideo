"""Capture, cut, and HTML stage stay local. No TTS."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from capture import capture
from cut import cut
from fit import fit
from stage import stage
from use import use


def make_film(path, seconds=2, fps=12):
    subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc2=size=320x180:rate={fps}",
        "-t", str(seconds), "-c:v", "libx264", "-pix_fmt", "yuv420p", str(path),
    ], check=True)


class StageTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_cut_writes_a_new_file(self):
        source = self.root / "source.mp4"
        out = self.root / "cut.mp4"
        make_film(source)
        report = cut(source, 0.4, 1.2, out)
        self.assertTrue(out.is_file())
        self.assertGreater(report["duration"], 0.6)
        self.assertLess(report["duration"], 1.1)
        self.assertEqual(source.stat().st_size > 0, True)

    def test_capture_local_html(self):
        html = self.root / "page.html"
        html.write_text("<!doctype html><title>Capture</title><h1>Real page</h1>", encoding="utf-8")
        report = capture(html=html, out=self.root / "capture", size="640x360", mobile=True)
        self.assertTrue(Path(report["desktop"]).is_file())
        self.assertTrue(Path(report["mobile"]).is_file())
        self.assertTrue(Path(report["sheet"]).is_file())

    def test_stage_renders_captions_and_chart(self):
        html = ROOT / "examples" / "stage" / "film.html"
        captions = ROOT / "examples" / "stage" / "captions.json"
        out = self.root / "stage.mp4"
        report = stage(html, out, captions=captions)
        self.assertTrue(out.is_file())
        self.assertEqual(report["frames"], 60)
        self.assertEqual(report["captions"], 2)
        self.assertFalse(report["tts"])
        probe = json.loads(subprocess.check_output([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=nb_frames,width,height", "-of", "json", str(out),
        ], text=True))
        stream = probe["streams"][0]
        self.assertEqual(int(stream["width"]), 1280)
        self.assertEqual(int(stream["height"]), 720)

    def test_use_clicks_a_real_page(self):
        session = ROOT / "examples" / "use" / "session.json"
        out = self.root / "use.mp4"
        report = use(session, out)
        self.assertTrue(out.is_file())
        self.assertEqual(report["frames"], 24)
        self.assertEqual(report["steps"], 1)
        self.assertFalse(report["tts"])
        last = Path(report["last"])
        self.assertTrue(last.is_file())

    def test_fit_crops_and_scales(self):
        source = self.root / "source.mp4"
        out = self.root / "fit.mp4"
        make_film(source)
        report = fit(source, out, crop="0,0,160,90", size="320x180")
        self.assertTrue(out.is_file())
        self.assertEqual(report["size"], [320, 180])

    def test_stage_renders_data_and_3d(self):
        html = ROOT / "examples" / "stage" / "data.html"
        out = self.root / "data.mp4"
        report = stage(html, out)
        self.assertTrue(out.is_file())
        self.assertEqual(report["frames"], 45)
        self.assertEqual(report["size"], [1280, 720])


if __name__ == "__main__":
    unittest.main()
