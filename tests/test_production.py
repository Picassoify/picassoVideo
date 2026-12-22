import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from matchcut import check_locks, output_geometry, proof_tile
from soundtrack import RATE, audio_sources, authored_mix


class ProductionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="picasso media ")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        for name,offset in (("a",60),("b",100)):
            im = Image.new("RGBA",(160,120))
            ImageDraw.Draw(im).ellipse((offset-38,22,offset+38,98),"white")
            im.save(self.folder/f"{name}.png")
        t = np.arange(2*RATE)/RATE
        tone = .15*np.sin(2*np.pi*4000*t)
        cue = np.zeros(RATE//8)
        cue[1377] = .92
        for name,samples in (("song",tone),("cue",cue)):
            with wave.open(str(self.folder/f"{name}.wav"),"wb") as f:
                f.setparams((1,2,RATE,0,"NONE","NONE"))
                f.writeframes((samples*32767).astype("<i2").tobytes())
        self.plan = {
            "fps":24, "canvas":[180,320],
            "assets":{key:{"file":key+".png","mark":[x,60,76]} for key,x in (("a",60),("b",100))},
            "audio":{"music":{"file":"song.wav","fadeOut":.12},"focus":[[0,12]],
                     "effects":[{"file":"cue.wav","frame":12,"gain":.6,"duckDb":4}]},
            "shots":[{"frames":12,"background":[16,30,40],
                      "layers":[{"asset":key,"lock":"rim","to":[.5,.5,.4]}]} for key in "ab"]
        }

    def cli(self,*args):
        return subprocess.run(["node",str(ROOT/"src/cli.mjs"),*args],cwd=self.folder,
                              env={**os.environ,"PICASSO_DESIGN":str(self.folder/"absent")},
                              text=True,capture_output=True,timeout=60)

    def render(self):
        (self.folder/"edit.json").write_text(json.dumps(self.plan),encoding="utf8")
        return self.cli("matchcut","--plan","edit.json","--out","film.mp4","--work","proofs")

    def test_portable_vertical_project_audio_and_failed_replacement(self):
        result = self.render()
        self.assertEqual(result.returncode,0,result.stderr)
        info = json.loads(result.stdout)
        self.assertEqual(info["size"],"180x320")
        self.assertEqual(info["delivery"]["frames"],24)
        self.assertGreater(info["delivery"]["peak_dbfs"],-12)
        credits = json.loads((self.folder/"film.credits.json").read_text("utf8"))
        self.assertEqual({item["source"] for item in credits},{"a.png","b.png","song.wav","cue.wav"})
        mp4 = self.folder/"film.mp4"
        cap=cv2.VideoCapture(str(mp4))
        ok,picture=cap.read()
        cap.release()
        self.assertTrue(ok)
        self.assertEqual(picture.shape,(320,180,3))
        np.testing.assert_allclose(picture[5,5],[40,30,16],atol=5)
        self.assertGreater(picture[160,90].min(),240)
        before = mp4.read_bytes()
        self.plan["audio"]["music"]["start"]=1.9
        self.assertNotEqual(self.render().returncode,0)
        self.assertEqual(mp4.read_bytes(),before)
        self.assertFalse(list(self.folder.glob(".matchcut-*")))

    def test_recessed_track_and_exact_transient(self):
        track = np.zeros((RATE,2),np.float32)
        authored_mix(track,self.plan["audio"],self.folder,24)
        self.assertEqual(abs(track[:,0]).argmax(),RATE//2)
        self.assertLess(track[21000:23000].std(),track[40500:42000].std()*.5)
        self.assertLess(np.max(abs(track[-200:])),.002)

    def test_looping_bed_wraps_without_a_hard_seam(self):
        t = np.arange(2 * RATE) / RATE
        tone = 0.2 * np.sin(2 * np.pi * 777.3 * t)
        with wave.open(str(self.folder / "wrap.wav"), "wb") as handle:
            handle.setparams((1, 2, RATE, 0, "NONE", "NONE"))
            handle.writeframes((tone * 32767).astype("<i2").tobytes())
        track = np.zeros((RATE, 2), np.float32)
        authored_mix(track, {"music": {"file": "wrap.wav", "loop": True, "loopFade": 0.12}}, self.folder, 24)
        hard = np.zeros((RATE, 2), np.float32)
        authored_mix(hard, {"music": {"file": "wrap.wav"}}, self.folder, 24)
        loop_jump = float(np.sqrt(np.mean((track[0] - track[-1]) ** 2)))
        hard_jump = float(np.sqrt(np.mean((hard[0] - hard[-1]) ** 2)))
        self.assertGreater(hard_jump, 0.05)
        self.assertLess(loop_jump, hard_jump)
        with self.assertRaisesRegex(ValueError, "cannot fade"):
            audio_sources({**self.plan, "audio": {"music": {"file": "song.wav", "loop": True, "fadeOut": 0.1}}},
                          self.folder, None)

    def test_marks_and_stills_write_inspectable_proofs(self):
        (self.folder / "edit.json").write_text(json.dumps(self.plan), encoding="utf8")
        marks = self.cli("marks", "--plan", "edit.json", "--out", "marks")
        stills = self.cli("stills", "--plan", "edit.json", "--out", "stills")
        self.assertEqual(marks.returncode, 0, marks.stderr)
        self.assertEqual(stills.returncode, 0, stills.stderr)
        self.assertTrue((self.folder / "marks" / "a.jpg").is_file())
        self.assertTrue((self.folder / "stills" / "overlay-01.jpg").is_file())
        self.assertTrue((self.folder / "stills" / "seam-00.jpg").is_file())
        self.assertTrue((self.folder / "stills" / "phone.jpg").is_file())
        report = json.loads(marks.stdout)
        self.assertEqual({row["asset"] for row in report["assets"]}, {"a", "b"})
        checked = self.cli("check", "--plan", "edit.json", "--out", "check")
        self.assertEqual(checked.returncode, 0, checked.stderr)
        gate = json.loads(checked.stdout)
        self.assertTrue(gate["ok"])
        self.assertTrue(any("still screenshots" in warning for warning in gate["warnings"]))
        late = dict(self.plan)
        late["audio"] = {"music": {"file": "song.wav", "start": 9}}
        (self.folder / "late.json").write_text(json.dumps(late), encoding="utf8")
        failed = self.cli("check", "--plan", "late.json", "--out", "late-check")
        self.assertNotEqual(failed.returncode, 0)
        self.assertIn("past the source end", failed.stdout)

    def test_bad_cues_do_not_fall_back_to_silence(self):
        for bad in ({"effects":[{"file":"cue.wav","frame":24}]},{"music":{"file":"missing.wav"}},
                    {"focus":[[0,1]]},{"music":{"file":"song.wav","gain":-1}}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                audio_sources({**self.plan,"audio":bad},self.folder,None)

    def test_lock_uses_actual_aspect_and_proof_preserves_shape(self):
        self.plan["shots"][1]["layers"][0]["to"][0]=.51
        check_locks(self.plan["shots"],9/16)
        with self.assertRaisesRegex(ValueError,"drifts"):
            check_locks(self.plan["shots"],16/9)
        tile=proof_tile(np.full((320,180,3),255,np.uint8),160,160)
        self.assertEqual((tile[80,:,0]==255).sum(),90)
        for fields in ({"canvas":[181,320]},{"canvas":[10,100]},{"canvas":[720,1280],"title":"oops"}):
            with self.assertRaises(ValueError):
                output_geometry(fields)

    def test_bad_cli_input_fails_before_export(self):
        for args in [("unknown",),("launch-demo","--v99"),("launch-demo","--v3","--v5"),
                     ("board","--images"),("archive","fetch","--limit","2"),("sheet",)]:
            with self.subTest(cmd=args):
                self.assertNotEqual(self.cli(*args).returncode,0)

    def test_board_shows_dark_alpha_and_does_not_overwrite_numbered_sources(self):
        im = Image.new("RGBA",(200,200))
        ImageDraw.Draw(im).ellipse((40,40,160,160),"black")
        im.save(self.folder/"000.png")
        result = self.cli("board","--images","000.png","--width","300","--out","board")
        self.assertEqual(result.returncode,0,result.stderr)
        with Image.open(self.folder/"board/000.jpg") as img:
            self.assertEqual(img.size,(300,300))
            self.assertGreater(img.getpixel((5,5))[0],120)
            self.assertLess(img.getpixel((150,150))[0],10)
        self.assertNotEqual(self.cli("board","--images","000.png","--out",".").returncode,0)

    @unittest.skipUnless((ROOT/"scratch/renders/picasso-launch-v8.mp4").is_file(),"local V8 reference absent")
    def test_approved_export_cannot_be_replaced_by_cli(self):
        master = ROOT/"scratch/renders/picasso-launch-v8.mp4"
        result = self.cli("launch-demo","--out",str(master),"--preview")
        self.assertNotEqual(result.returncode,0)
        self.assertIn("approved master",result.stderr)
