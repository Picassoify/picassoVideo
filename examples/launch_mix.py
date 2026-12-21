"""A continuous score with two perspective changes, synced to the actual press frames."""
import math
import subprocess
import wave

import numpy as np

from launch_final import BEAT, FIRST_CLICK, SECOND_CLICK
from soundtrack import RATE, band, ramp, tunnel

CLICK = "videoEssentials/videoSfx/effects/click.mp3"


def decode(source,*args):
    raw = subprocess.check_output(["ffmpeg","-v","error",*args,"-i",str(source),
        "-vn","-ac","2","-ar",str(RATE),"-f","f32le","-"])
    return np.frombuffer(raw,np.float32).reshape(-1,2)


def final_mix(path,design,track,frames,fps):
    n = round(frames*RATE/fps)
    src = decode(track,"-ss",str(10*BEAT),"-t",str(n/RATE+.2))[:n]
    if len(src)!=n:
        raise ValueError("The supplied music does not cover the selected 34 beats")
    seconds = np.arange(n)/RATE
    b = seconds/BEAT
    clicks = [math.ceil(t*BEAT*fps)/fps for t in (FIRST_CLICK,SECOND_CLICK)]
    music = src*np.interp(b,[0,3.85,5.3,5.96],[.95,.95,.74,.53])[:,None]
    # Ride into each prompt, restoring the original width and upper harmonics
    # from the exact frame where the submit glyph disappears.
    depth = np.zeros(n)
    for entry,at in zip((.08,17.25),clicks):
        depth += ramp(b,entry,entry+1.07)*(1-ramp(seconds,at,at+.34))
    music += .83*depth[:,None]*(tunnel(music)-music)
    fx = np.zeros_like(music)
    reduction = np.zeros(n)
    rng = np.random.default_rng(7173)

    def lay(at,clip,peak,offset,duck,pan=0):
        start = round(at*RATE)-offset
        left,right = max(0,start),min(n,start+len(clip))
        part = clip[left-start:right-start]
        fx[left:right] += part*(peak/np.max(np.abs(clip)))*np.sqrt([1-pan,1+pan])
        # Ease in before the transient; overlapping cues share one gain dip.
        i,j = max(0,round((at-.12)*RATE)),min(n,round((at+.24)*RATE))
        t = seconds[i:j]-at
        env = ramp(t,-.12,-.01)*(1-ramp(t,.02,.24))
        reduction[i:j] = np.maximum(reduction[i:j],duck*env)

    # One short downstroke, trimmed ahead of the recorded release.
    switch = decode(design/CLICK)[:round(.113*RATE)]
    switch = band(switch,210,6700)
    t = np.arange(len(switch))/RATE
    switch *= (ramp(t,.027,.042)*(1-ramp(t,.073,.108)))[:,None]
    peak = np.argmax(np.max(np.abs(switch),axis=1))
    for at,pan in zip(clicks,(0,.19)):
        lay(at,switch,.195,peak,1.65,pan)

    def sweep(beat,duration,peak,pan,duck,top):
        length = round(duration*RATE)
        t = np.arange(length)/length
        noise = rng.normal(size=(length,2))
        noise = .58*noise+.42*noise.mean(axis=1,keepdims=True)
        body = band(noise,85,480)
        edge = band(noise,490,top)
        air = body+.27*edge*ramp(t,.08,.68)[:,None]
        env = ramp(t,0,.65)*(1-ramp(t,.65,1))
        motion = pan*(2*t-1)
        stereo = np.sqrt(np.stack((1-motion,1+motion),axis=1))
        lay(beat*BEAT,air*env[:,None]*stereo,peak,round(.65*length),duck)

    # The three rail moves sweep left. The rider and lunar exit travel right.
    for cue in (
        (.45,.41,.068,0,.5,1900),(4.76,.56,.081,-.38,.72,2200),
        (5.87,.43,.115,0,.65,1550),(7.21,.5,.065,0,.42,1350),
        (8.5,.39,.091,-.65,.68,2350),(11.5,.39,.084,-.65,.68,2250),
        (14.5,.41,.093,-.65,.68,2400),(15.81,.48,.104,0,.62,1700),
        (18.69,.65,.092,.84,.64,2300),(22.56,.59,.12,-.34,.62,1600),
        (25.54,.49,.073,0,.43,1250),(27.78,.34,.071,0,.4,1450),
        (29.53,.64,.087,.58,.66,2500),(32.64,1.05,.13,0,.95,1900)):
        sweep(*cue)
    mix = music*10**(-reduction[:,None]/20)+fx
    mix *= (ramp(b,0,.19)*(1-ramp(b,30.77,33.82)))[:,None]
    gain = min(1.02,.837/np.max(np.abs(mix)))
    with wave.open(str(path),"wb") as out:
        out.setparams((2,2,RATE,0,"NONE","NONE"))
        out.writeframes(np.rint(mix*gain*32767).astype("<i2").tobytes())
