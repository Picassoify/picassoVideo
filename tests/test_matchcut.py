import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from matchcut import Compositor, check_locked_rims, interpolate, read_image, transform, validate


class LandmarkTests(unittest.TestCase):
    def setUp(self):
        scratch = ROOT / "scratch"
        scratch.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(temp.cleanup)
        self.addCleanup(read_image.cache_clear)
        self.root = Path(temp.name)
        self.assets = {}
        self.layers = []
        self.plan = {"fps": 25, "assets": self.assets, "shots": [{"frames": 5, "layers": self.layers}]}

    def asset(self, name, mark, target, **kwargs):
        self.assets[name] = {"file": name + ".png", "mark": mark, **kwargs}
        self.layers.append({"asset": name, "to": target})

    def compositor(self):
        return Compositor(self.assets, validate(self.plan, self.root), 320, 180)

    def test_two_different_scans_match_a_triangle_after_rotation(self):
        # The chosen silhouette is off-center and has a larger distractor.
        points = [(-36, 20), (36, 20), (12, -21)]
        for name, x, y, rotated in [("a", 80, 120, False), ("b", 240, 60, True)]:
            im = Image.new("RGB", (320, 200))
            draw = ImageDraw.Draw(im)
            draw.polygon([(x-v, y+u) if rotated else (x+u, y+v) for u, v in points], "white")
            draw.ellipse((110, 0, 210, 100), "blue")
            im.save(self.root / (name + ".png"))
            self.asset(name, [x/2, y/2, 36], [.5, .5, .4, 90 if rotated else 0], width=160)
        renderer = self.compositor()
        a, b = [renderer.picture({"frames": 1, "layers": [layer]}, 0) for layer in self.layers]
        self.assertGreater(np.count_nonzero(a[:, :, 0]), 1400)
        overlap = np.logical_and(a[:, :, 0], b[:, :, 0]).sum()
        union = np.logical_or(a[:, :, 0], b[:, :, 0]).sum()
        self.assertGreater(overlap / union, .94)

    def test_disk_over_background_has_no_paper_corners(self):
        for name, color in [("base", "blue"), ("paper", "red")]:
            Image.new("RGB", (200, 200), color).save(self.root / (name + ".png"))
        self.asset("base", [100, 100, 100], [.5, .5, 1])
        self.asset("paper", [100, 100, 100], [.5, .5, .5], mask="circle")
        frame = self.compositor().picture(self.plan["shots"][0], 0)
        self.assertEqual(frame[90, 160].tolist(), [255, 0, 0])
        self.assertEqual(frame[50, 120].tolist(), [0, 0, 255])

    def test_fractional_mark_stays_pinned_through_a_deep_rotated_push(self):
        mark = [6150.431, 4920.238, 2.25]
        matrix = transform(mark, [.31, .74, 1.2, 37], 1920, 1080)
        center = matrix @ [*mark[:2], 1]
        np.testing.assert_allclose(center, [1920*.31, 1080*.74], rtol=0, atol=1e-8)

    def test_cubic_edge_cannot_add_more_light_than_its_alpha(self):
        image = Image.new("RGBA", (10, 10), (255, 255, 255, 0))
        draw = ImageDraw.Draw(image)
        draw.rectangle((2, 1, 4, 8), "black")
        draw.line((5, 1, 5, 8), "white")
        image.save(self.root / "edge.png")
        target = [160.5/320, .5, .5]
        self.asset("edge", [5, 5, 90], target)
        comp = self.compositor()
        warped = comp.warp("edge", (*target, 0))
        self.assertEqual(warped[90, 161].tolist(), [128, 128, 128, 128])
        self.assertTrue(np.all(warped[:, :, :3] <= warped[:, :, 3:]))
        self.assertEqual(comp.picture(self.plan["shots"][0], 0)[90, 161].tolist(), [128]*3)

    def test_invalid_proxy_or_filter_fails_before_sampling(self):
        Image.new("RGB", (20, 20)).save(self.root / "cell.png")
        self.asset("cell", [5, 5, 10], [.5, .5, .5])
        for field, value in (("width", True), ("width", float("inf")), ("width", "20"),
                             ("median", True), ("median", 3.0)):
            with self.subTest(field=field, value=value), self.assertRaisesRegex(ValueError, field):
                self.assets["cell"][field] = value
                self.compositor()
            del self.assets["cell"][field]

    def test_unmarked_source_fails_before_render(self):
        self.asset("unmarked", None, [.5, .5, .8])
        with self.assertRaisesRegex(ValueError, "unmarked mark"):
            self.compositor()

    def test_locked_rim_cannot_leave_a_vertical_canvas(self):
        with self.assertRaisesRegex(ValueError, "locked rim is cropped"):
            check_locked_rims(
                {"assets": {"disk": {"mask": "circle"}},
                 "shots": [{"frames": 2, "layers": [{"asset": "disk", "lock": "rim", "to": [0.5, 0.5, 0.94]}]}]},
                1080, 1920,
            )
        check_locked_rims(
            {"assets": {"disk": {"mask": "circle"}},
             "shots": [{"frames": 2, "layers": [{"asset": "disk", "lock": "rim", "to": [0.5, 0.46, 0.5]}]}]},
            1080, 1920,
        )

    def test_loop_compares_the_closing_exit_to_the_opening_entry(self):
        Image.new("RGB", (80, 80), "white").save(self.root / "disk.png")
        self.plan.update({
            "loop": True,
            "canvas": [180, 320],
            "assets": {"disk": {"file": "disk.png", "mark": [40, 40, 60], "mask": "circle"}},
            "shots": [
                {"frames": 2, "layers": [{"asset": "disk", "lock": "rim", "to": [0.5, 0.5, 0.4]}]},
                {"frames": 2, "layers": [{"asset": "disk", "lock": "rim", "to": [0.5, 0.5, 0.4]}]},
            ],
        })
        validate(self.plan, self.root)
        self.plan["shots"][1]["layers"][0]["to"] = [0.5, 0.5, 0.3]
        with self.assertRaisesRegex(ValueError, "drifts"):
            validate(self.plan, self.root)

    def test_circle_mask_crop_must_keep_the_rim(self):
        Image.new("RGB", (100, 100), "red").save(self.root / "disk.png")
        self.assets["disk"] = {
            "file": "disk.png", "mark": [50, 50, 40], "mask": "circle", "crop": [40, 40, 60, 60],
        }
        self.layers.append({"asset": "disk", "to": [0.5, 0.5, 0.4]})
        with self.assertRaisesRegex(ValueError, "circular mask"):
            validate(self.plan, self.root)

    def test_picture_is_independent_of_seek_order(self):
        Image.new("RGB", (80, 80), "navy").save(self.root / "disk.png")
        self.asset("disk", [40, 40, 50], [0.5, 0.5, 0.4], mask="circle")
        shot = {"frames": 6, "layers": [{"asset": "disk", "to": [0.4, 0.5, 0.3], "end": [0.6, 0.5, 0.5]}]}
        renderer = self.compositor()
        forward = renderer.picture(shot, 4)
        renderer.picture(shot, 0)
        renderer.picture(shot, 5)
        reverse = renderer.picture(shot, 4)
        np.testing.assert_array_equal(forward, reverse)

    def test_push_preserves_authored_endpoints(self):
        layer = {"to": [.3, .65, .25], "end": [.5, .5, 1, 30]}
        self.assertEqual(interpolate(layer, 0), [.3, .65, .25, 0])
        self.assertEqual(interpolate(layer, .5)[2], .5)
        self.assertEqual(interpolate(layer, 1), layer["end"])
        layer.update(to=[.81, .59, .72], end=[.07, .11, .15])
        self.assertEqual(interpolate(layer, 1), [*layer["end"], 0])


if __name__ == "__main__":
    unittest.main()
