"""Local moving sources, dialogue excerpts and speech-driven music levels."""

from argparse import Namespace
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from check import run_check
from marks import render_marks
from matchcut import render, validate, write_stills
from soundtrack import RATE, audio_sources, authored_mix, voice_samples
from voice_sync import compare, check_speakers, HZ


class FootageVoiceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "cut.json"
        # Each frame has a distinct color and a fixed white stripe.
        frames = np.zeros((36, 96, 96, 3), np.uint8)
        frames[:, :, 12:86, 0] = 20 + 6 * np.arange(36)[:, None, None]
        frames[:, :, :12] = 240
        subprocess.run([
            "ffmpeg", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "96x96",
            "-r", "12", "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "12",
            str(self.root / "source.mp4")
        ], input=frames.tobytes(), check=True)
        # Voice in the left channel only. The right channel isolates the music gain.
        voice = np.zeros((3*RATE, 2), np.float32)
        pulse = np.random.default_rng(58).uniform(-.28, .28, RATE//2)
        voice[RATE//2:RATE, 0] = pulse
        voice[2*RATE:5*RATE//2, 0] = pulse
        self.audio("voice.wav", voice)
        self.audio("bed.wav", np.full_like(voice, .1))
        for path in self.root.glob("*.*"):
            Path(str(path)+".json").write_text('{"license":"Original test fixture"}')
        self.cue = {"file":"voice.wav", "start":.5, "frame":6, "frames":48, "duckDb":6}
        self.plan = {
            "canvas":[96, 96], "fps":24,
            "assets":{"take":{"file":"source.mp4", "mark":[48,48,96], "width":96, "video":{"start":.5}}},
            "shots":[{"frames":30, "layers":[{"asset":"take","to":[.5,.5,1]}]} for _ in range(2)],
            "audio":{"voice":[self.cue], "music":{"file":"bed.wav"}},
        }

    def audio(self, name, samples):
        with wave.open(str(self.root / name), "wb") as f:
            f.setparams((2, 2, RATE, 0, "NONE", "NONE"))
            f.writeframes((samples*32767).astype("<i2").tobytes())

    def save(self):
        self.path.write_text(json.dumps(self.plan))

    def test_inpoint_seeks_and_shot_restart(self):
        self.save()
        folder = self.root / "stills"
        write_stills(self.path, folder, at=[29, 0, 2, 1, 30])
        for index, source in [(0,6), (1,6), (2,7), (29,20), (30,6)]:
            with Image.open(folder / f"at-f{index:03d}.jpg") as im:
                self.assertAlmostEqual(im.getpixel((48,48))[0], 20+source*6, delta=6)
        with redirect_stdout(io.StringIO()):
            render_marks(self.path, self.root / "marks")
        with Image.open(self.root / "marks/take.jpg") as im:
            self.assertAlmostEqual(im.getpixel((32,32))[0], 56, delta=7)

    def test_movie_preview_export_check_and_credits(self):
        self.save()
        args = Namespace(plan=self.path, out=self.root / "movie.mp4", work=self.root / "work", preview=True)
        render(args)
        self.assertTrue((args.work / "motion-00.jpg").exists())
        args.preview = False
        render(args)
        with redirect_stdout(io.StringIO()):
            check = run_check(self.path, self.root / "checks", strict=True, film=args.out)
        self.assertTrue(check["ok"], check)
        sources = json.loads(args.out.with_suffix(".credits.json").read_text())
        self.assertEqual({x["source"] for x in sources}, {"source.mp4", "voice.wav", "bed.wav"})

    def test_video_must_cover_shot(self):
        self.plan["assets"]["take"]["video"]["start"] = 2.9
        with self.assertRaisesRegex(ValueError, "cannot decode"):
            validate(self.plan, self.root)

    def test_video_validation(self):
        for spec in [False, {"start":-1}, {"start":True}, {"unknown":1}, {"syncVoice":"yes"}]:
            with self.subTest(spec=spec), self.assertRaisesRegex(ValueError, "video"):
                self.plan["assets"]["take"]["video"] = spec
                validate(self.plan, self.root)

    def test_speaker_checks_each_inpoint_and_can_be_disabled(self):
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(self.root / "source.mp4"),
                        "-i", str(self.root / "voice.wav"), "-c:v", "copy", "-c:a", "aac",
                        str(self.root / "talk.mp4")], check=True)
        self.assertEqual(check_speakers(self.plan, self.root, []), [])
        self.plan["assets"]["take"].update(file="talk.mp4", video={"start":.5,"syncVoice":True})
        self.cue.update(frame=0, frames=60)
        self.save()
        with redirect_stdout(io.StringIO()):
            report = run_check(self.path, self.root / "report")
        # Shot two restarts the picture at .5s, but the speech continues through a pause.
        self.assertFalse(report["ok"])
        first, second = report["speakerChecks"]
        self.assertLess(first["maxAbsOffsetMs"], 1)
        self.assertIn("250 ms late", second["error"])
        self.plan["assets"]["take"]["video"]["syncVoice"] = False
        self.assertEqual(check_speakers(self.plan, self.root, []), [])

    def test_speaker_wrong_take_pause_trim_and_missing_voice(self):
        rng = np.random.default_rng(8)
        src = rng.normal(size=3*HZ).astype(np.float32)
        self.assertEqual(compare(-src*.5, src, 0, 60)["windows"], 6)
        with self.assertRaisesRegex(ValueError, "no matching speech"):
            compare(src[::-1], src, 0, 60)
        with self.assertRaisesRegex(ValueError, "200 ms early"):
            compare(np.r_[src[:HZ], src[HZ+HZ//5:]], src, 0, 60)
        with self.assertRaisesRegex(ValueError, "no measurable dialogue"):
            compare(np.zeros_like(src), src, 0, 60)

    def test_ducking_follows_speech_and_recovers_in_pause(self):
        track = np.zeros((RATE*5//2,2),np.float32)
        authored_mix(track, self.plan["audio"], self.root, 24)
        for time, expected in [(0,.1), (.49,.05), (1.24,.1), (2,.05), (2.49,.1)]:
            self.assertAlmostEqual(track[round(time*RATE),1], expected, delta=.002)
        self.assertTrue(np.allclose(track[:RATE//5,0],track[:RATE//5,1]))
        self.assertLess(np.abs(np.diff(track[:,1])).max(), .0001)

    def test_voice_only_has_sample_accurate_position(self):
        self.plan["audio"].pop("music")
        self.cue.update(frame=5,frames=13)
        audio_sources(self.plan,self.root,None)
        pos, clip = voice_samples(self.cue, self.root, 29)
        self.assertEqual(pos, round(5*RATE/29))
        self.assertEqual(pos+len(clip), round(18*RATE/29))
        self.assertEqual(float(np.abs(clip[[0,-1]]).max()), 0)
        self.assertGreater(np.std(clip), .05)

    def test_invalid_silent_or_short_voice_fails_preflight(self):
        for changes in [dict(frame=-1),dict(frames=56),dict(frames=0),dict(start=2.5),
                        dict(start=1,frames=12),dict(duckDb=25),dict(start=True)]:
            with self.subTest(changes=changes):
                self.plan["audio"] = {"voice":[{**self.cue, **changes}]}
                self.save()
                with redirect_stdout(io.StringIO()):
                    result = run_check(self.path,self.root/"check")
                self.assertFalse(result["ok"])
                self.assertTrue(result["errors"])


if __name__ == "__main__":
    unittest.main()
