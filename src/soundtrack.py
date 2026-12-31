"""Frame-based audio cues, optional supplied music, and the legacy archive score."""

import json
import os
from functools import lru_cache
import math
import subprocess
import wave
from pathlib import Path

import numpy as np

RATE = 48000


def ramp(t,start,end):
    return .5-.5*np.cos(np.pi*np.clip((t-start)/(end-start),0,1))


def band(samples,lo,hi):
    """Zero-phase EQ for parallel wet/dry blends without a shifted transient."""
    buf = np.pad(samples,((2048,2048),(0,0)))
    hz = np.fft.rfftfreq(len(buf),1/RATE)
    gain = (hz**2/(hz**2+lo**2))/(1+(hz/hi)**4)
    return np.fft.irfft(np.fft.rfft(buf,axis=0)*gain[:,None],n=len(buf),axis=0)[2048:-2048]


def tunnel(dry):
    center = dry.mean(axis=1,keepdims=True)
    mid = band(center+.38*(dry-center),118,1850)
    reflections = mid.copy()
    for ms,volume in ((31,.18),(47,.14),(73,.115),(99,.083),(144,.056),(209,.034),(295,.018)):
        for side in (0,1):
            delay = round((ms+(-1)**(ms//3+side)*3.4)*RATE/1000)
            reflections[delay:,side] += volume*mid[:-delay,1-side]
    return reflections


@lru_cache(maxsize=4)
def _sfx_index(catalog, modified):
    return {row["id"]: row["path"] for row in json.loads(catalog.read_text(encoding="utf-8"))
            if row.get("kind") == "sfx"}


def effect_path(root, value):
    """Resolve explicit catalog IDs, preserving existing project-relative cues."""
    if not value.startswith("design:"):
        return (root / value).resolve()
    asset_id = value.removeprefix("design:")
    default = Path(__file__).resolve().parents[2] / "picassoDesign"
    design = Path(os.environ.get("PICASSO_DESIGN") or default).resolve()
    catalog = design / "catalog" / "assets.json"
    if not catalog.is_file():
        raise ValueError("Shared effects need picassoDesign. Set PICASSO_DESIGN to its root.")
    rel = _sfx_index(catalog, catalog.stat().st_mtime_ns).get(asset_id)
    if rel:
        target = (design / rel).resolve()
        if (target.is_relative_to(design / "videoEssentials" / "videoSfx")
                and target.suffix.lower() in {".wav", ".mp3"} and target.is_file()):
            return target
    raise ValueError(f"Missing Design SFX: {asset_id}. Search library --kind sfx for an effect ID.")


def plan_click(plan, explicit=None):
    if explicit is not None or not any(shot.get("click") for shot in plan["shots"][1:]):
        return explicit
    return effect_path(Path("."), "design:video-asset:videoessentials-videosfx-effects-click-mp3")


def audio_sources(plan, root, click):
    """Validate declared cues even for previews. No implicit taps on new cuts."""
    spec = plan.get("audio", {})
    if not isinstance(spec,dict) or set(spec)-{"music","effects","focus","voice"}:
        raise ValueError("audio accepts music, voice, effects and focus")
    if plan.get("score") not in (None,"archive") or ("music" in spec and plan.get("score")):
        raise ValueError("Use one music bed: audio.music or score: archive")
    count = sum(shot["frames"] for shot in plan["shots"])
    paths = []

    def level(n,key,maximum):
        if type(n) not in (int,float) or not math.isfinite(n) or not 0<=n<=maximum:
            raise ValueError(f"{key} must be in 0..{maximum}")

    def source(clip,allowed,*,effect=False):
        if not isinstance(clip,dict) or not isinstance(clip.get("file"),str) or set(clip)-allowed:
            raise ValueError(f"Expected audio file with fields {sorted(allowed)}")
        path = effect_path(root,clip["file"]) if effect else (root/clip["file"]).resolve()
        if not path.is_file():
            raise ValueError(f"Missing audio file: {path}")
        paths.append(path)
        level(clip.get("gain",1),"gain",4)

    if "music" in spec:
        music = spec["music"]
        source(music,{"file","gain","start","fadeIn","fadeOut","loop","loopFade"})
        level(music.get("start",0),"start",86400)
        for field in ("fadeIn","fadeOut"):
            level(music.get(field,0),field,count/plan["fps"])
        if "loop" in music and type(music["loop"]) is not bool:
            raise ValueError("music.loop must be true or false")
        if music.get("loop"):
            if music.get("fadeIn") or music.get("fadeOut"):
                raise ValueError("A looping bed cannot fade in or out")
            level(music.get("loopFade",0.12),"loopFade",min(1, count/plan["fps"]/2))
    if not isinstance(spec.get("effects",[]),list) or not isinstance(spec.get("focus",[]),list):
        raise ValueError("effects and focus must be lists")
    if not isinstance(spec.get("voice", []), list):
        raise ValueError("voice must be a list of timed excerpts")
    for cue in spec.get("voice", []):
        source(cue, {"file", "frame", "frames", "start", "gain", "duckDb"})
        at, frames = cue.get("frame"), cue.get("frames")
        if (type(at) is not int or type(frames) is not int or at < 0 or frames < 1
                or at + frames > count):
            raise ValueError("Voice needs a frame and positive frames entirely inside the edit")
        level(cue.get("start", 0), "voice start", 86400)
        level(cue.get("duckDb", 6), "voice duckDb", 24)
    for fx in spec.get("effects",[]):
        source(fx,{"file","gain","frame","duckDb"},effect=True)
        if type(fx.get("frame")) is not int or not 0<=fx["frame"]<count:
            raise ValueError("effect frame must be a zero-based frame inside the edit")
        level(fx.get("duckDb",0),"duckDb",24)
    for window in spec.get("focus",[]):
        if ("music" not in spec or not isinstance(window,list) or len(window)!=2
                or any(type(i) is not int for i in window) or not 0<=window[0]<window[1]<=count):
            raise ValueError("focus requires music and [startFrame,releaseFrame] inside the edit")
    for shot in plan["shots"]:
        level(shot.get("click",0),"click",1)
    if any(s.get("click",0) for s in plan["shots"][1:]):
        if not click or not click.is_file():
            raise ValueError(f"Missing click sound: {click}")
        paths.append(click)
    return paths


def decode(path, seconds, start=0):
    raw = subprocess.check_output(["ffmpeg","-nostdin","-v","error","-xerror","-ss",str(start),
        "-i",str(path),"-t",str(seconds),"-vn","-ar",str(RATE),"-ac","2","-f","f32le","-"])
    samples = np.frombuffer(raw,np.float32).reshape(-1,2)
    if not len(samples) or not np.isfinite(samples).all():
        raise ValueError(f"Empty or invalid audio: {path}")
    return samples


def voice_samples(cue, root, fps):
    """Trim the supplied voice by source time, preserving its first sample's placement."""
    start = round(cue["frame"] * RATE / fps)
    end = round((cue["frame"] + cue["frames"]) * RATE / fps)
    count = end - start
    src = decode(root / cue["file"], count / RATE + .05, cue.get("start", 0))
    if len(src) < count:
        raise ValueError(f"Voice excerpt needs {count} samples but only {len(src)} are available")
    voice = src[:count].copy()
    if np.max(np.abs(voice)) < 1e-5:
        raise ValueError("Silent voice excerpt")
    fade = min(round(.005 * RATE), count // 2)
    edge = ramp(np.arange(fade), 0, max(1, fade - 1))[:, None]
    voice[:fade] *= edge
    voice[-fade:] *= edge[::-1]
    return start, voice * cue.get("gain", 1)


def voice_envelope(voice):
    """10 ms RMS, short lookahead and a held, smoothed release between phrases."""
    step = RATE // 100
    padded = np.pad(voice, ((0, -len(voice) % step), (0, 0)))
    rms = np.sqrt(np.mean(padded.reshape(-1, step, 2)**2, axis=(1, 2)))
    reference = max(1e-5, np.percentile(rms, 90), rms.max() * .25)
    activity = np.clip((rms / reference - .055) / .22, 0, 1)
    # Keep the tail after each phrase. The lead-in is deliberately shorter.
    # Include the complete rise and fall even for words touching a trim point.
    before, after, radius = 15, 7, 10
    pad = before + after + 2 * radius + 1
    window = np.lib.stride_tricks.sliding_window_view(np.pad(activity, pad), before + after + 1)
    held = window.max(axis=1)
    kernel = np.hanning(2 * radius + 1)
    smooth = np.convolve(held, kernel / kernel.sum(), mode="valid")
    times = np.arange(len(smooth)) - pad + radius + before
    return times * step + step//2, smooth


def authored_mix(track, spec, root, fps):
    length = len(track)
    if "music" in spec:
        music = spec["music"]
        fade = round(music.get("loopFade", 0.12) * RATE) if music.get("loop") else 0
        need = length + fade
        bed = decode(root/music["file"], need/RATE+.1, music.get("start",0))
        if len(bed) < need:
            raise ValueError("Music does not cover the edit from the supplied start time")
        if music.get("loop"):
            wrapped = bed[:length].copy()
            if fade:
                weights = np.linspace(0, 1, fade, dtype=np.float32)[:, None]
                wrapped[:fade] = bed[:fade] * weights + bed[length:length+fade] * (1 - weights)
            track[:] = wrapped * music.get("gain",1)
        else:
            track[:] = bed[:length]*music.get("gain",1)
        times = np.arange(length)/RATE
        if spec.get("focus"):
            depth = np.zeros(length)
            for start,end in spec["focus"]:
                entrance = ramp(times,start/fps,min(end/fps,start/fps+.45))
                depth = np.maximum(depth,entrance*(1-ramp(times,end/fps,end/fps+.34)))
            track += .83*depth[:,None]*(tunnel(track)-track)
        if music.get("fadeIn"):
            track *= ramp(times,0,music["fadeIn"])[:,None]
        if music.get("fadeOut"):
            track *= ramp(times[::-1],0,music["fadeOut"])[:,None]
    if not spec.get("effects") and not spec.get("voice"):
        return
    dips = np.zeros(length,np.float32)
    effects = np.zeros_like(track)
    for cue in spec.get("voice", []):
        at, voice = voice_samples(cue, root, fps)
        effects[at:at+len(voice)] += voice
        depth = cue.get("duckDb", 6)
        if depth and cue.get("gain", 1):
            positions, env = voice_envelope(voice)
            positions += at
            a, b = max(0, positions[0]), min(length, positions[-1] + 1)
            dip = np.interp(np.arange(a, b), positions, env) * depth
            dips[a:b] = np.maximum(dips[a:b], dip)
    for cue in spec.get("effects", []):
        samples = decode(effect_path(root,cue["file"]),min(30,length/RATE+1))
        peak = np.max(np.abs(samples),axis=1)
        if not peak.max():
            raise ValueError(f"Silent effect: {cue['file']}")
        at = round(cue["frame"]*RATE/fps)
        start = at-int(peak.argmax())
        a,b = max(0,start),min(length,start+len(samples))
        effects[a:b] += samples[a-start:b-start]*(cue.get("gain",.15)/peak.max())
        a,b = max(0,at-round(.12*RATE)),min(length,at+round(.24*RATE))
        t = (np.arange(a,b)-at)/RATE
        env = ramp(t,-.12,-.01)*(1-ramp(t,.02,.24))
        dips[a:b] = np.maximum(dips[a:b],cue.get("duckDb",0)*env)
    track *= 10**(-dips[:,None]/20)
    track += effects


def archive_score(track):
    # Seven four-second phrases. A half-second pulse bridges the changes of scene.
    rng = np.random.default_rng(42)
    tau = 2 * np.pi

    def place(start, samples, pan=0):
        offset = round(start * RATE)
        dest = track[offset:offset+len(samples)]
        dest += samples[:len(dest), None] * np.sqrt([1-pan, 1+pan])

    chords = [(38, 57, 62, 65, 69), (34, 53, 57, 62, 65), (41, 57, 60, 65, 67),
              (36, 55, 60, 62, 64), (31, 53, 58, 62, 69), (34, 53, 57, 60, 65),
              (38, 52, 57, 62, 65)]
    for bar, (bass, *notes) in enumerate(chords):
        t = np.arange(5*RATE) / RATE
        for i, midi in enumerate(notes):
            phase = tau * (440 * 2**((midi-69)/12)) * t
            tone = np.sin(phase + .18*np.sin(phase*2)) + .55*np.sin(phase*1.003)
            env = np.minimum(1, t/.55) * np.minimum(1, 5-t)
            place(bar*4, .038*env*tone, (i-1.5)*.39)
        for beat in range(8):
            start = bar*4 + beat*.5
            t = np.arange(RATE) / RATE
            if beat % 2 == 0 and 0 < start < 26:
                kick = np.sin(tau * (49*t + 2.2*(1-np.exp(-t*35))))
                place(start, .32*kick*np.exp(-10*t))
                phase = tau*440*2**((bass-69)/12)*t
                place(start, .22*np.sin(phase + .25*np.sin(phase))*np.sin(np.pi*t)**.6)
            if beat in (0, 3, 4, 6, 7) and start < 27:
                note = notes[[0, 2, 3, 2, 1, 0, 3, 2][beat]]
                phase = tau*440*2**((note-57)/12)*t
                pluck = (np.sin(phase) + .23*np.sin(phase*2.01)) * np.exp(-5*t) * np.minimum(1, 180*t)
                place(start, .105*pluck, -.28)
                place(start+.375, .035*pluck, .55)
            if bar in (2, 3, 4):
                for off in (0, .19, .27, .43):
                    t = np.arange(RATE//8) / RATE
                    tap = np.sin(tau*(125*t + .9*(1-np.exp(-90*t)))) + .25*rng.normal(size=t.size)
                    place(start+off, .15*tap*np.exp(-38*t), off-.25)
    fade = min(RATE, len(track))
    track[-fade:] *= np.linspace(1, 0, fade)[:, None]


def mix(meta, click, out, score=None, audio=None, root=Path(".")):
    track = np.zeros((round(meta["duration"] * RATE), 2), dtype=np.float32)
    if score == "archive":
        archive_score(track)
    elif score:
        raise ValueError(f"Unknown score {score}")
    if audio:
        authored_mix(track,audio,root,meta["fps"])
    if any(s.get("click",0) for s in meta["shots"][1:]):
        data = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(click),
                                        "-ar", str(RATE), "-ac", "2", "-f", "f32le", "-"])
        sound = np.frombuffer(data, np.float32).reshape(-1, 2)
        onset = np.flatnonzero(np.max(abs(sound), axis=1) > .06 * np.max(abs(sound)))
        if len(onset):
            sound = sound[onset[0]:] / np.max(abs(sound))
            for shot in meta["shots"][1:]:
                offset = round(shot["startFrame"] * RATE / meta["fps"])
                dest = track[offset:offset+len(sound)]
                dest += shot.get("click", 0) * sound[:len(dest)]
    with wave.open(str(out), "wb") as stream:
        stream.setparams((2, 2, RATE, 0, "NONE", "NONE"))
        if audio:
            track *= min(1,.84/max(1e-9,float(np.max(abs(track)))))
            samples = track*32767
        else:
            samples = np.tanh(track * 1.5)*31000
        stream.writeframes(samples.astype("<i2").tobytes())
