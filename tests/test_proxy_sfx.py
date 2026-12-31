"""Exercise review caching and shared effects with existing delivery checks."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT / "src"))
from check import probe_plan_audio
from proxy import proxy, digest
from receipts import review_receipt
from revision import fingerprint
from soundtrack import audio_sources, authored_mix, effect_path, plan_click, RATE


class LayerVideo(unittest.TestCase):
    def test_review_prices_one_sheet_or_one_frame(self):
        for width,height,unit,cost in [(768,432,"frame",404),(1440,675,"sheet",1188),(1920,1080,"frame",2448)]:
            receipt=review_receipt("review","proof",width,height,"a"*64,["shot1"],unit)
            self.assertEqual(receipt["bill"]["tokens"],cost)
            self.assertEqual(receipt["bill"]["unit"],unit)
            self.assertIsNone(receipt["tokensSpent"])

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)

    def test_proxy_preserves_frames_and_audio_and_refuses_damage(self):
        source = self.home / "master.mp4"
        subprocess.run(["ffmpeg","-nostdin","-v","error","-f","lavfi","-i","testsrc2=size=180x320:rate=24",
                        "-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t","1","-c:v","libx264",
                        "-c:a","aac",str(source)],check=True)
        content = digest(source)
        cache=self.home / "cache"
        first=proxy(source,160,cache)
        out=Path(first["out"])
        self.assertFalse(first["cached"])
        self.assertEqual(first["verification"]["frames"],24)
        self.assertEqual(first["verification"]["height"],160)
        self.assertEqual(first["receipt"]["bill"]["tokens"],18)
        self.assertEqual(first["receipt"]["assetIds"],["sha256:"+content])
        self.assertEqual(json.loads(out.with_suffix(".json").read_text())["receipt"],first["receipt"])
        self.assertEqual(fingerprint(source),fingerprint(out))
        with patch("proxy.verify",side_effect=AssertionError("redundant decode")):
            cached=proxy(source,160,cache)
            self.assertTrue(cached["cached"])
            self.assertEqual(cached["receipt"],first["receipt"])
        out.write_bytes(b"other work")
        with self.assertRaisesRegex(ValueError,"damaged"):
            proxy(source,160,cache)
        self.assertEqual(out.read_bytes(),b"other work")
        self.assertEqual(digest(source),content)

    def test_no_outside_files_or_non_effects(self):
        catalog=self.home / "catalog"
        catalog.mkdir()
        audio=self.home / "other.wav"
        audio.write_bytes(b"local")
        (catalog/"assets.json").write_text(json.dumps([
            {"id":"outside","kind":"sfx","path":audio.name},
            {"id":"voice","kind":"video-asset","path":audio.name}]))
        with patch.dict(os.environ, PICASSO_DESIGN=str(self.home)):
            self.assertEqual(effect_path(self.home,audio.name),audio.resolve())
            for key in ("design:outside","design:voice","design:fake"):
                with self.assertRaises(ValueError):
                    effect_path(self.home,key)

    @unittest.skipUnless((ROOT.parent / "picassoDesign").exists(),"requires sibling Design")
    def test_catalog_id_passes_preflight_and_mix(self):
        cue={"file":"design:video-asset:videoessentials-videosfx-effects-click-mp3","frame":15}
        plan={"audio":{"effects":[cue]},"shots":[{"frames":30}],"fps":30}
        with patch.dict(os.environ,PICASSO_DESIGN=str(ROOT.parent / "picassoDesign")):
            self.assertEqual(audio_sources(plan,self.home,None)[0].name,"click.mp3")
            self.assertEqual(probe_plan_audio(plan,self.home),([],[]))
            self.assertIsNone(plan_click(plan))
            clicked={"shots":[{"frames":12},{"frames":18,"click":.1}]}
            self.assertEqual(plan_click(clicked),audio_sources(plan,self.home,None)[0])
            track=np.zeros((RATE,2))
            authored_mix(track,plan["audio"],self.home,30)
            self.assertEqual(abs(track).max(axis=1).argmax(),RATE//2)
            self.assertFalse(list(self.home.iterdir()))
