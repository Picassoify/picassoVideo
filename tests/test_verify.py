import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


CHECKER = Path(__file__).resolve().parents[1] / "src" / "verify.py"
TONE = "sine=frequency=440:sample_rate=48000:duration=1"


class VerifyTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def clip(self, audio=None, *, mp4=False, video=True):
        path = self.root / ("tiny clip.mp4" if mp4 else "tiny clip.mkv")
        cmd = ["ffmpeg", "-nostdin", "-v", "error"]
        if video:
            cmd += ["-f", "lavfi", "-i", "testsrc2=size=96x54:rate=24:duration=1"]
        if audio:
            cmd += ["-f", "lavfi", "-i", audio]
        if mp4:
            cmd += ["-c:v", "mpeg4", "-c:a", "aac", "-movflags", "+faststart"]
        else:
            cmd += ["-c:v", "ffv1", "-c:a", "pcm_s16le"]
        subprocess.run([*cmd, str(path)], check=True)
        return path

    def check(self, path, *args, error=None):
        result = subprocess.run([sys.executable, str(CHECKER), str(path), *args],
                                capture_output=True, text=True)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertNotIn("Traceback", result.stderr)
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stderr, "")
            return json.loads(result.stdout)

    def test_full_decode_without_container_frame_count(self):
        report = self.check(self.clip(TONE), "--fps", "24", "--frames", "24",
                            "--size", "96x54", "--require-audio")
        self.assertEqual((report["width"], report["height"]), (96, 54))
        self.assertEqual((report["fps"], report["frames"]), (24, 24))
        self.assertTrue(report["has_audio"])
        # Matroska rounds the final PTS and its duration to millisecond ticks.
        self.assertAlmostEqual(report["video_duration_s"], 1, delta=0.002)
        self.assertEqual(report["audio_duration_s"], 1)
        self.assertAlmostEqual(report["drift_s"], 0, delta=0.002)
        self.assertAlmostEqual(report["peak_dbfs"], -18.1, delta=0.2)
        self.assertLess(report["loudness_lufs"], -18)
        self.assertEqual(report["warnings"], [])

    def test_video_only_and_expectations(self):
        path = self.clip()
        report = self.check(path)
        self.assertFalse(report["has_audio"])
        for key in ("audio_duration_s", "drift_s", "peak_dbfs", "loudness_lufs"):
            self.assertIsNone(report[key])
        self.check(path, "--require-audio", error="audio stream")
        self.check(path, "--fps", "60", error="got 24 fps")
        self.check(path, "--size", "1920x1080", error="got 96x54")
        self.check(path, "--frames", "25", error="decoded 24")

    def test_silent_audio_is_valid(self):
        report = self.check(self.clip("anullsrc=r=48000:d=1"), "--require-audio")
        self.assertTrue(report["has_audio"])
        self.assertIsNone(report["peak_dbfs"])
        self.assertIsNone(report["loudness_lufs"])
        self.assertEqual(report["warnings"], [])

    def test_full_scale_audio_warns_without_modifying_file(self):
        path = self.clip(TONE + ",volume=12")
        original = path.read_bytes()
        report = self.check(path)
        self.assertIn("clipping", report["warnings"][0])
        self.assertEqual(path.read_bytes(), original)

    def test_codec_padding_and_truncated_faststart(self):
        path = self.clip(TONE, mp4=True)
        report = self.check(path, "--frames", "24")
        self.assertLess(abs(report["drift_s"]), 0.05)
        # Keep the MP4 index, but remove the end of the encoded media.
        with path.open("r+b") as file:
            file.truncate(path.stat().st_size * 3 // 4)
        self.check(path, error="verify:")

    def test_excess_drift(self):
        self.check(self.clip("sine=duration=0.5"), error="audio/video drift")

    def test_no_video(self):
        self.check(self.clip(TONE, video=False), error="found 0 video")

    def test_missing_empty_and_invalid(self):
        path = self.root / "invalid.mp4"
        self.check(path, error="missing")
        path.touch()
        self.check(path, error="empty")
        path.write_bytes(b"not an encoded clip")
        self.check(path, error="ffprobe failed")


if __name__ == "__main__":
    unittest.main()
