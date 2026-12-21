import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cutout import export_cycle
from matchcut import Compositor, check_locks, exposure_times, read_image, render, validate


class MotionTests(unittest.TestCase):
    def setUp(self):
        (ROOT / "scratch").mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=ROOT / "scratch")
        self.addCleanup(temp.cleanup)
        self.addCleanup(read_image.cache_clear)
        self.root = Path(temp.name)
        self.seq = {"poses": ["a", "b"], "hold": [2, 3], "canvas": [80, 60], "to": [.5, .5, .5]}
        self.layer = {"sequence": "walk", "to": [.5, .5, .5], "offset": 1}
        self.plan = {"assets": {}, "sequences": {"walk": self.seq}, "fps": 25,
                     "shots": [{"frames": 10, "layers": [self.layer]}]}
        for name, x, color in [("a", 22, "red"), ("b", 64, "blue")]:
            image = Image.new("RGBA", (90, 60), (255, 255, 255, 0))
            ImageDraw.Draw(image).rectangle((x-10, 20, x+10, 40), color)
            image.save(self.root / f"{name}.png")
            self.plan["assets"][name] = {"file": f"{name}.png", "mark": [x, 30, 30]}

    def compositor(self):
        return Compositor(self.plan["assets"], validate(self.plan, self.root), 80, 60,
                          self.plan["sequences"], self.root)

    def test_registration_offset_holds_and_loop(self):
        comp = self.compositor()
        self.assertEqual("".join(comp.exposure(self.layer, i) for i in range(10)), "abbbaa bbba".replace(" ", ""))
        for i in range(5):
            pixels = comp.picture(self.plan["shots"][0], i)
            expected = [255, 0, 0] if i in (0, 4) else [0, 0, 255]
            self.assertEqual(pixels[30, 40].tolist(), expected)
            self.assertEqual(pixels[0, 0].tolist(), [0, 0, 0])

    def test_timeline_clock_is_seekable_with_uneven_holds_and_signed_offsets(self):
        self.layer.update(clock="timeline", offset=-1)
        comp = self.compositor()
        shot = {**self.plan["shots"][0], "startFrame": 8}
        for i in (4, 0, 2, 1, 3):
            # Timeline frame 8 minus one starts exactly on the second drawing.
            expected = [0, 0, 255] if i < 3 else [255, 0, 0]
            self.assertEqual(comp.picture(shot, i)[30, 40].tolist(), expected)
        self.layer.pop("clock")
        self.assertEqual(comp.picture(shot, 1)[30, 40].tolist(), [255, 0, 0])

    def test_preview_continues_exposures_across_a_background_cut(self):
        self.plan.update(title="", subtitle="", credit="")
        self.layer.update(clock="timeline", offset=0, level="rail", constantSpan="rail")
        self.plan["shots"] = [
            {"frames": 2, "layers": [{"asset": "b", "to": [.1, .5, .2]}, self.layer]},
            {"frames": 4, "layers": [{"asset": "a", "to": [.9, .5, .2]}, dict(self.layer)]},
        ]
        plan = self.root / "plan.json"
        plan.write_text(json.dumps(self.plan), encoding="utf-8")
        args = SimpleNamespace(plan=plan, preview=True, font=None, work=self.root / "proofs")
        result = render(args)
        self.assertEqual(result["frames"], 6)
        with Image.open(result["proofs"][0]) as pairs:
            # Outgoing red, incoming blue. A shot-local restart repeats red.
            self.assertGreater(pairs.getpixel((128, 72))[0], 240)
            self.assertGreater(pairs.getpixel((640, 72))[2], 240)

    def test_exported_transparency_and_cycle_timing(self):
        result = export_cycle(self.plan, self.root, "walk", self.root / "poses")
        with Image.open(result["animated"]) as loop:
            self.assertEqual(loop.n_frames, 2)
            for i, duration in enumerate((80, 120)):
                loop.seek(i)
                self.assertEqual(loop.getpixel((0, 0))[-1], 0)
                self.assertEqual(loop.info["duration"], duration)
        self.assertEqual(result["cycleFrames"], 5)

    def test_matte_holes_and_proxy_crop(self):
        Image.new("L", (90, 60), 127).save(self.root / "alpha.png")
        self.plan["assets"]["a"].update(
            width=45, mark=[11,15,15], crop=[5,9,17,21], matte="alpha.png",
            holes=[[[10,14],[12,14],[12,16],[10,16]]])
        image, mark = self.compositor().isolate("a")
        self.assertEqual(mark, (12, 12, 30))
        self.assertEqual(image[12,12,3], 0)
        self.assertEqual(image[5,5,3], 127)
        self.assertEqual(image[0,0,3], 0)

    def test_invalid_pose_timing_and_clipping(self):
        with self.assertRaisesRegex(ValueError, "hold"):
            exposure_times({"poses":["a","b"], "hold":[1,0]})
        self.seq["to"] = [.02,.5,.5]
        with self.assertRaisesRegex(ValueError, "canvas edge"):
            export_cycle(self.plan, self.root, "walk", self.root / "bad")

    def test_preflight_catches_a_fully_clipped_detached_piece(self):
        with Image.open(self.root / "a.png") as source:
            image = source.copy()
        ImageDraw.Draw(image).rectangle((80, 25, 84, 30), "white")
        image.save(self.root / "a.png")
        out = self.root / "missing-piece"
        with self.assertRaisesRegex(ValueError, "a: .*canvas edge"):
            export_cycle(self.plan, self.root, "walk", out)
        self.assertFalse(out.exists())

    def test_rotated_outline_fits_even_when_box_corners_do_not(self):
        image = Image.new("RGBA", (90, 60))
        ImageDraw.Draw(image).polygon([(45, 8), (67, 30), (45, 52), (23, 30)], "red")
        image.save(self.root / "a.png")
        self.plan["assets"]["a"]["mark"] = [45, 30, 30]
        self.seq.update(poses=["a"], hold=1, canvas=[40, 40], to=[.5, .5, .75, 45])
        result = export_cycle(self.plan, self.root, "walk", self.root / "rotated")
        self.assertEqual(result["poses"], 1)

    def test_opaque_input_is_not_a_cutout_even_with_transparent_padding(self):
        Image.new("RGB", (30, 30), "red").save(self.root / "a.png")
        self.plan["assets"]["a"]["mark"] = [15, 15, 30]
        self.seq.update(poses=["a"], hold=1)
        with self.assertRaisesRegex(ValueError, "opaque rectangle"):
            export_cycle(self.plan, self.root, "walk", self.root / "bad")
        self.seq.update(mode="plate", to=[.5, .5, 2])
        result = export_cycle(self.plan, self.root, "walk", self.root / "plate")
        self.assertEqual(result["poses"], 1)

    def test_bad_timing_canvas_and_controls_are_rejected(self):
        for field, value in (("clock", "auto"), ("offset", True), ("ease", "false"),
                             ("level", 1), ("constantSpan", ""), ("lock", " ")):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, field):
                self.plan["shots"][0]["layers"] = [{**self.layer, field: value}]
                self.compositor()
        self.plan["shots"][0]["layers"] = [{"asset": "a", "to": [.5, .5, .5], "clock": "timeline"}]
        with self.assertRaisesRegex(ValueError, "sequence"):
            self.compositor()
        with self.assertRaisesRegex(ValueError, "Unknown sequence"):
            export_cycle(self.plan, self.root, "missing", self.root / "bad")
        for canvas in ([], [50], [True, 32], [32, 16384]):
            self.seq["canvas"] = canvas
            with self.assertRaisesRegex(ValueError, "canvas"):
                export_cycle(self.plan, self.root, "walk", self.root / "bad")

    def test_local_motion_constraints_are_independent(self):
        self.layer.update(level=True, end=[1.1, .5, .7, 30])
        self.compositor()  # Level exit with zoom and rotation.
        self.layer["end"][1] += .001
        with self.assertRaisesRegex(ValueError, "level"):
            self.compositor()
        self.layer.update(level=False, constantSpan=True)
        with self.assertRaisesRegex(ValueError, "constantSpan"):
            self.compositor()
        self.layer["end"][2] = .5
        self.compositor()  # Vertical travel at a constant scale.

    def test_named_travel_constraints_follow_the_layer_not_the_stack_index(self):
        self.layer.update(level="rail", constantSpan="rail", end=[.6, .5, .5])
        incoming = {"asset": "b", "level": "rail", "constantSpan": "rail", "to": [.62, .5, .5]}
        background = {"asset": "a", "to": [.1, .25, 2]}
        shots = self.plan["shots"]
        shots.append({"frames": 3, "layers": [background, incoming]})
        self.compositor()
        for axis, field in ((1, "level"), (2, "constantSpan")):
            incoming["to"][axis] = .501
            with self.assertRaisesRegex(ValueError, f"1 > 2: {field} 'rail'"):
                self.compositor()
            incoming["to"][axis] = .5
        background.update(level="rail", to=[.1, .5, 2])
        with self.assertRaisesRegex(ValueError, "duplicate level"):
            self.compositor()
        background.pop("level")
        shots.insert(1, {"frames": 1, "layers": [background]})
        incoming["to"][1] = .7
        self.compositor()  # A gap ends the explicitly linked handoff.

    def test_single_frame_lock_uses_the_visible_pose_and_inclusive_limits(self):
        self.plan["shots"][0]["frames"] = 1
        self.layer.update(lock="rim", to=[.5, .5, .51], end=[.1, .9, 2])
        incoming = {"asset": "a", "lock": "rim", "to": [.5, .51, .5]}
        self.plan["shots"].append({"frames": 1, "layers": [incoming]})
        self.compositor()
        incoming["to"][1] += .00001
        with self.assertRaisesRegex(ValueError, "rim"):
            self.compositor()

    def test_lock_checks_the_exit_not_the_start(self):
        self.layer.update(lock="back", end=[.6,.5,.8])
        shots = self.plan["shots"]
        shots.append({"frames": 3, "layers":[{"asset":"a", "lock":"back", "to":[.6,.5,.8]}]})
        check_locks(shots)
        for bad in ([.62,.5,.8], [.6,.5,.84]):
            shots[1]["layers"][0]["to"] = bad
            with self.assertRaisesRegex(ValueError, "back"):
                check_locks(shots)


APPROVED = ROOT / "scratch/renders/demo-matchcut.mp4"


@unittest.skipUnless(APPROVED.exists() and (ROOT / "scratch/curated-archive").is_dir(),
                     "requires local approved film and archive")
class ApprovedFilmTests(unittest.TestCase):
    def test_against_approved_encoded_pairs(self):
        plan = json.loads(subprocess.check_output([
            "node", "--input-type=module", "-e",
            "import {demoPlan} from './src/demo.mjs'; console.log(JSON.stringify(demoPlan()))"
        ], cwd=ROOT))
        root = APPROVED.parent / plan["root"]
        comp = Compositor(plan["assets"], validate(plan, root), 1080, 608, root=root)
        cap = cv2.VideoCapture(str(APPROVED))
        self.addCleanup(cap.release)
        self.assertEqual((cap.get(7), cap.get(5)), (700, 25))
        starts = np.cumsum([0]+[shot["frames"] for shot in plan["shots"]])
        self.assertEqual(starts[-1], 700)
        for frame in [0, 68, 69, 174, 175, 218, 219, 266, 364, 365, 449, 450, 589, 667, 668, 699]:
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame)
            ok, encoded = cap.read()
            self.assertTrue(ok)
            index = np.searchsorted(starts, frame, side="right") - 1
            current = comp.picture(plan["shots"][index], frame - starts[index])
            # Compare luma at half resolution to tolerate H.264 chroma subsampling.
            ref = cv2.cvtColor(encoded[259:867], cv2.COLOR_BGR2GRAY)
            test = cv2.cvtColor(current, cv2.COLOR_RGB2GRAY)
            error = cv2.absdiff(cv2.pyrDown(ref), cv2.pyrDown(test)).mean()
            self.assertLess(error, 4, f"picture changed at frame {frame}: {error:.2f}")
