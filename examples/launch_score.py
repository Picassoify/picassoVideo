"""A continuous twelve-bar excerpt, with dry mechanical accents on real actions."""
import subprocess
import wave
from functools import lru_cache

import numpy as np

BPM = 115
BEAT = 60/BPM
RATE = 48000
SONG = "Puidii, ENROSA - Afterglow (Instrumental Mix).mp3"


def score(path,design,frames,fps):
    folder = design/"videoEssentials/videoSfx"
    def decode(source,*options):
        audio = subprocess.check_output(["ffmpeg","-v","error",*options,"-i",str(source),
                                        "-vn","-ac","2","-ar",str(RATE),"-f","f32le","-"])
        return np.frombuffer(audio,np.float32).reshape(-1,2)

    n = round(frames*RATE/fps)
    # Start on bar 13: eight seconds of space before the drums enter on bar 17.
    music = decode(folder/"music"/SONG,"-ss",str(48*BEAT),"-t",str(n/RATE+.1))[:n]
    beat = np.arange(n)/(RATE*BEAT)
    envelope = np.interp(beat,[0,.42,13,15.9,39,42,45.7,48],[0,1.38,1.38,.77,.77,.67,.56,0])
    bus = music*envelope[:,None]

    @lru_cache(maxsize=16)
    def sample(name):
        file = folder/("effects/click.mp3" if name=="click" else f"uiSfx/industrial/{name}.wav")
        data = decode(file)
        return data/np.max(np.abs(data))

    def hit(at,name,volume):
        data = sample(name)
        start = round(at*RATE*BEAT)-np.argmax(np.max(abs(data),axis=1))
        dest = bus[start:start+len(data)]
        dest += data[:len(dest)]*volume

    for i in range(19):
        hit(8.65+3.55*i/18,f"type_0{1+i%5}",.052)
    for i,b in enumerate([3.6,7.6,14.6,15.86,19.5,23.5,27.5,29.7,41.3]):
        hit(b,f"swipe_0{1+i%5}",.076)
    for b in (15.25,17.8,21.8,25.8,28.8):
        hit(b,"click",.143)
    for i in range(22):
        hit(34+i/4,f"tap_0{1+i%5}",.085 if i%4==0 else .038)
    bus[-4800:] *= np.linspace(1,0,4800)[:,None]
    with wave.open(str(path),"wb") as stream:
        stream.setparams((2,2,RATE,0,"NONE","NONE"))
        stream.writeframes((np.tanh(bus*1.68)*30500).astype("<i2").tobytes())
