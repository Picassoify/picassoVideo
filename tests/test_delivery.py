"""Regression tests with generated plates. No Design library or network required."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from check import run_check
from matchcut import interpolate, read_plan, render, timed_shots, validate, write_stills
from verify import verify


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "plan.json"
        self.movie = self.root / "cut.mp4"
        self.proofs = self.root / "stills"
        assets = {}
        for name, color in [("red", "#e22122"), ("blue", "#2244ee")]:
            Image.new("RGB", (96, 96), color).save(self.root / f"{name}.png")
            (self.root / f"{name}.png.json").write_text('{"license":"CC0"}')
            assets[name] = {"file": f"{name}.png", "mark": [48, 48, 96]}
        self.plan = {
            "fps": 12, "canvas": [144, 256], "assets": assets,
            "sequences": {"run": {"poses": ["red", "blue"], "hold": [2, 3]}},
            "shots": [{"frames": n, "startFrame": 100, "layers": [
                {"sequence": "run", "clock": "timeline", "to": [.5, .5, .45]}
            ]} for n in (3, 1, 8)],
        }

    def save(self):
        self.path.write_text(json.dumps(self.plan), encoding="utf-8")

    def export(self):
        self.save()
        return render(Namespace(plan=self.path, out=self.movie, work=self.root / "work", preview=False))

    def check(self):
        with redirect_stdout(io.StringIO()):
            return run_check(self.path, self.root / "check", strict=True, film=self.movie)

    def test_stills_and_seek_use_the_actual_exposure(self):
        self.save()
        result = write_stills(self.path, self.proofs, at=[3, 4, 5])
        for path, dominant in [
            (result["shots"][1]["file"], 2), (result["shots"][2]["file"], 2),
            ("at-f003.jpg", 2), ("at-f004.jpg", 2), ("at-f005.jpg", 0),
        ]:
            with Image.open(self.proofs / path) as image:
                self.assertEqual(np.argmax(image.getpixel((72, 128))), dominant)
        self.plan["shots"][1]["layers"][0]["clock"] = "shot"
        self.save()
        write_stills(self.path, self.proofs, at=[3])
        with Image.open(self.proofs / "at-f003.jpg") as image:
            self.assertEqual(np.argmax(image.getpixel((72, 128))), 0)

    def use_move(self):
        self.plan["moves"] = {"push": {"to": [.4, .5, .2, 20], "end": [.6, .5, .4, -18]}}
        for shot in self.plan["shots"]:
            layer = shot["layers"][0]
            del layer["to"]
            layer["move"] = "push"

    def test_one_motion_across_unequal_shots_and_single_frame(self):
        self.use_move()
        self.save()
        plan = read_plan(self.path)
        validate(plan, self.root)
        track = {**self.plan["moves"]["push"], "ease": False}
        for shot in timed_shots(plan):
            for i in range(shot["frames"]):
                target = interpolate(shot["layers"][0], i / max(1, shot["frames"] - 1))
                expected = interpolate(track, (shot["startFrame"] + i) / 11)
                np.testing.assert_allclose(target, expected, atol=1e-12)

    def test_reject_ambiguous_moves(self):
        self.use_move()
        layer = self.plan["shots"][1]["layers"][0]
        for bad, reason in [
            ({"move": "typo"}, "unknown move"),
            ({"move": "push", "ease": True}, "supplies"),
            ({"asset": "blue", "to": [.5, .5, .3]}, "consecutive"),
        ]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                self.plan["shots"][1]["layers"][0] = bad
                self.save()
                read_plan(self.path)
        self.plan["shots"][1]["layers"] = [layer, layer]
        self.save()
        with self.assertRaisesRegex(ValueError, "consecutive"):
            read_plan(self.path)

    def test_encoded_proofs_and_silent_track(self):
        self.use_move()
        report = self.export()["delivery"]
        self.assertIsNone(report["true_peak_dbtp"])
        self.assertIsNone(report["peak_dbfs"])
        result = self.check()
        self.assertTrue(result["ok"], result)
        self.assertEqual([s["frame"] for s in result["delivery"]["comparisons"]], [0, 1, 2, 3, 4, 7, 11])
        self.assertTrue(Path(result["delivery"]["encodedCuts"][0]).is_file())

    def test_late_mismatch_fails_even_with_identical_first_frame(self):
        self.export()
        self.plan["shots"][1]["layers"][0]["clock"] = "shot"
        self.save()
        result = self.check()
        self.assertFalse(result["ok"])
        self.assertFalse(result["errors"])
        self.assertEqual(len(result["warnings"]), 1)
        self.assertIn("encoded frame 3", result["warnings"][0])

    def test_square_mount_compares_only_active_band(self):
        del self.plan["canvas"]
        self.plan.update(size=240, title="", subtitle="", credit="")
        self.export()
        result = self.check()
        self.assertTrue(result["ok"], result)

    def test_local_drift_on_a_small_subject_is_visible(self):
        for shot in self.plan["shots"]:
            shot["layers"][0]["to"] = [.5, .5, .12]
        self.export()
        self.plan["shots"][1]["layers"][0]["clock"] = "shot"
        self.save()
        result = self.check()
        self.assertFalse(result["ok"])
        changed = next(c for c in result["delivery"]["comparisons"] if c["frame"] == 3)
        self.assertLess(changed["meanError"], 12)
        self.assertGreater(changed["maxTileError"], 48)

    def test_one_shot_replay_uses_its_own_endpoints(self):
        self.plan["shots"] = self.plan["shots"][:1]
        self.save()
        result = write_stills(self.path, self.proofs)
        self.assertEqual(len(result["seams"]), 1)
        self.assertEqual(Path(result["loop"]).read_bytes(), (self.proofs / "seam-00.jpg").read_bytes())
        with Image.open(self.proofs / "overlay-00.jpg") as image:
            red, green, blue = image.getpixel((72, 128))
        self.assertGreater(min(red, blue), green + 45)

    def test_intersample_peak_is_distinct_from_sample_peak(self):
        # A quarter-rate test signal whose maxima fall between successive samples.
        wav = np.tile(np.array([.82, .82, -.82, -.82], dtype="<f4"), 12000)
        path = self.root / "overs.mkv"
        subprocess.run([
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=64x64:r=12:d=1",
            "-f", "f32le", "-ar", "48000", "-ac", "1", "-i", "-",
            "-c:v", "libx264", "-c:a", "pcm_s16le", str(path)
        ], input=wav.tobytes(), check=True)
        result = verify(path, require_audio=True)
        self.assertLess(result["peak_dbfs"], 0)
        self.assertGreater(result["true_peak_dbtp"], 0)
        self.assertIn("intersample", " ".join(result["warnings"]))


if __name__ == "__main__":
    unittest.main()
