"""Compare the planned voice with the original sound of a visible speaker."""

import subprocess

import numpy as np

from soundtrack import RATE, decode


HZ = 12000
BLOCK = RATE // HZ
SEARCH = round(.4 * HZ)


def mono(samples):
    # Suppress high-frequency codec differences on sibilants before decimating.
    kernel = np.hanning(17).astype(np.float32)
    return np.convolve(samples.mean(axis=1), kernel / kernel.sum(), "same")[::BLOCK]


def locate(needle, haystack):
    """Normalized correlation at each lag. Accept an inverted source channel."""
    n = len(needle)
    if len(haystack) < n:
        return 0, 0.
    x = needle - needle.mean()
    sums = np.r_[0., np.cumsum(haystack, dtype=np.float64)]
    squares = np.r_[0., np.cumsum(haystack ** 2, dtype=np.float64)]
    energy = squares[n:] - squares[:-n] - (sums[n:] - sums[:-n]) ** 2 / n
    denom = np.sqrt(np.maximum(energy, 1e-10) * max(float(x @ x), 1e-10))
    scores = np.abs(np.correlate(haystack, x, mode="valid")) / denom
    j = int(scores.argmax())
    return j, float(scores[j])


def compare(voice, source, origin, fps):
    """Check across the shot so a pause trimmed in the middle cannot pass on the first line."""
    step = HZ // 2
    windows = [(i, voice[i:i+step]) for i in range(0, len(voice), step)
               if len(voice) - i >= HZ // 10]
    threshold = max(1e-5, max((float(x.std()) for _, x in windows), default=0.) * .10)
    offsets = []
    for i, x in windows:
        if x.std() < threshold:
            continue  # Silence provides no timing evidence.
        expected = origin + i
        left = max(0, expected - SEARCH)
        j, score = locate(x, source[left:expected+len(x)+SEARCH])
        if score < .52:
            raise ValueError(f"no matching speech at shot +{i/HZ:.2f}s. Check the take and in-point")
        lag = (left + j - expected) / HZ
        if abs(lag) > max(1/fps, .04):
            raise ValueError(f"voice is {abs(lag)*1000:.0f} ms {'early' if lag > 0 else 'late'} "
                             f"at shot +{i/HZ:.2f}s. Check for a cut or shortened pause")
        offsets.append(lag)
    if not offsets:
        raise ValueError("no measurable dialogue. Check voice overlap and gain")
    return {"windows": len(offsets), "maxAbsOffsetMs": round(1000 * max(map(abs, offsets)), 2)}


def check_speakers(plan, root, dialogue):
    fps = plan["fps"]
    frame = 0
    results = []
    for shot in plan["shots"]:
        end = frame + shot["frames"]
        for key in dict.fromkeys(layer.get("asset") for layer in shot["layers"]):
            asset = plan["assets"].get(key, {})
            video = asset.get("video", {})
            if not video.get("syncVoice"):
                continue
            row = {"frame": frame, "asset": key}
            results.append(row)
            try:
                a, b = round(frame*RATE/fps), round(end*RATE/fps)
                mix = np.zeros((b-a, 2), np.float32)
                for at, data in dialogue:
                    lo, hi = max(at, a), min(at+len(data), b)
                    if hi > lo:
                        mix[lo-a:hi-a] += data[lo-at:hi-at]
                start = video.get("start", 0)
                pad = min(start, SEARCH / HZ)
                original = decode(root / asset["file"], pad + (b-a)/RATE + SEARCH/HZ, start-pad)
                row.update(compare(mono(mix), mono(original), round(pad*HZ), fps))
            except (ValueError, subprocess.CalledProcessError) as exc:
                reason = "cannot decode speaker audio" if isinstance(exc, subprocess.CalledProcessError) else str(exc)
                row["error"] = f"Speech sync for {key} at frame {frame}: {reason}"
        frame = end
    return results
