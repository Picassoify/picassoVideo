"""Frame-addressed, silent picture sources for constant-frame-rate local video."""

from contextlib import closing
import math

import cv2


def start_seconds(asset):
    spec = asset["video"]
    if not isinstance(spec, dict) or set(spec) - {"start", "syncVoice"}:
        raise ValueError("video expects an object with optional start and syncVoice")
    if not isinstance(spec.get("syncVoice", False), bool):
        raise ValueError("video.syncVoice must be true or false")
    start = spec.get("start", 0)
    if type(start) not in (int, float) or not math.isfinite(start) or start < 0:
        raise ValueError("video.start must be nonnegative seconds")
    return start


class Clip:
    """Use one source clock for sequential decoding and arbitrary proof frames."""

    def __init__(self, path, asset):
        self.start = start_seconds(asset)
        self.path = path
        self.cap = cv2.VideoCapture(str(path))
        self.rate = self.cap.get(cv2.CAP_PROP_FPS)
        if not self.cap.isOpened() or not math.isfinite(self.rate) or self.rate <= 0:
            self.close()
            raise ValueError(f"cannot open video {path.name} or read its frame rate")
        self.index = -1
        self.image = None

    def close(self):
        self.cap.release()

    def read(self, elapsed):
        # Always derive the index from time. Repeated rounding of a frame skip
        # would drift on 23.976, 29.97 and other fractional rate sources.
        target = math.floor((self.start + elapsed) * self.rate + 1e-7)
        if self.index == target:
            return self.image
        error = f"{self.path.name}: cannot decode frame {target} at {self.start+elapsed:.4f}s"
        if target < self.index or target - self.index > 8:
            if not self.cap.set(cv2.CAP_PROP_POS_FRAMES, target):
                raise ValueError(error)
        else:
            for _ in range(self.index + 1, target):
                if not self.cap.grab():
                    raise ValueError(error)
        ok, bgr = self.cap.read()
        if not ok:
            raise ValueError(error)
        self.index = target
        self.image = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGBA)
        return self.image


def video_frame(path, asset, elapsed=0):
    with closing(Clip(path, asset)) as clip:
        return clip.read(elapsed)
