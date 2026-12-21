"""Prevent regressions of the approved edit without requiring media in every install."""
from pathlib import Path
import sys
import unittest

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"examples"))
from launch_final import BEAT, FIRST_CLICK, SECOND_CLICK, camera, cursor
from launch_master import Master, MUSIC
from launch_stride import clean_stride


class CameraTests(unittest.TestCase):
    def test_monotone_landing_and_hotspot(self):
        for second,at in ((False,FIRST_CLICK),(True,SECOND_CLICK)):
            t = np.linspace(at-2,at,121)
            points = np.array([cursor(b,second)[:2] for b in t])
            self.assertTrue((np.diff(points,axis=0)<=1e-8).all())
            np.testing.assert_allclose(points[-1],camera(0 if second else 1)[:2])
        x = [Master.horse_x(t) for t in np.linspace(17,19.4,120)]
        self.assertTrue((np.diff(x)>=0).all())
        self.assertGreater(x[-1],1920+405)

    def test_plate_specific_patches_reject_other_sizes(self):
        with self.assertRaises(ValueError):
            clean_stride([Image.new("RGBA",(320,240))]*11)


MOVIE = ROOT/"scratch/renders/picasso-launch-v8.mp4"
DESIGN = ROOT.parent/"picassoDesign"


@unittest.skipUnless(MOVIE.is_file() and (ROOT/"scratch/frames/gallop/frames.json").is_file()
                     and (ROOT/"scratch/renders/demo-plan.json").is_file() and DESIGN.is_dir(),
                     "requires local V8 archive, poses and Design")
class ApprovedTests(unittest.TestCase):
    def test_encoded_handoffs_match_current_renderer(self):
        story = Master(DESIGN,MUSIC)
        cap = cv2.VideoCapture(str(MOVIE))
        self.addCleanup(cap.release)
        self.assertEqual((cap.get(cv2.CAP_PROP_FRAME_COUNT),cap.get(cv2.CAP_PROP_FPS)),(1440,60))
        points = {0,226,227,897,931,932,933,1439}
        points.update(round(t*BEAT*60) for t in (4.76,10.4,16.8,17.9,18.32,18.73,19.33,
                                                22.54,23.1,25.59,26.66,27.88,30.69,32.53))
        for frame in sorted(points):
            with self.subTest(frame=frame):
                cap.set(cv2.CAP_PROP_POS_FRAMES,frame)
                ok,encoded = cap.read()
                self.assertTrue(ok)
                current = np.asarray(story.picture(frame))
                ref = cv2.cvtColor(encoded,cv2.COLOR_BGR2RGB)
                error = cv2.absdiff(cv2.pyrDown(ref),cv2.pyrDown(current))
                self.assertLess(error.mean(),5)
                if frame in (897,931,932,933):
                    self.assertLess(error[267:347,733:813].mean(),8)
                if frame==1439:
                    self.assertTrue((current==255).all())
