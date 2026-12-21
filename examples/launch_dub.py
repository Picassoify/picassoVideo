"""Music-led cut. Arrange cue points on the same beat grid as the pictures."""
import subprocess
import wave

import numpy as np

from launch_score import BEAT, SONG, RATE

FIRST = 4


def dub(path,design,frames,fps):
    root = design/"videoEssentials/videoSfx"
    n = round(frames*RATE/fps)

    def audio(source,options=(),filters="anull"):
        result = subprocess.check_output(["ffmpeg","-v","error",*options,"-i",str(source),
            "-vn","-af",filters,"-ar",str(RATE),"-ac","2","-f","f32le","-"])
        return np.frombuffer(result,np.float32).reshape(-1,2)

    # The first full downbeat after the send action is bar 17. Keep the
    # instrumental continuous, leaving headroom around the transients.
    music = audio(root/"music"/SONG,("-ss",str((48+FIRST)*BEAT),"-t",str(n/RATE+.1)),
                  "highpass=f=33,bass=g=-2:f=112,treble=g=-4:f=5400")[:n]
    beats = np.arange(n)/(RATE*BEAT)+FIRST
    gain = np.interp(beats,[4,4.3,14.8,15.9,16,29,33,39,41,45.9,48],
                     [0,1.52,1.5,.46,.80,.81,.88,.78,.61,.68,0])
    bus = music*gain[:,None]
    rng = np.random.default_rng(414)

    def lay(b,clip,level,attack=0,pan=0):
        start = round(((b-FIRST)*BEAT-attack)*RATE)
        end = min(start+len(clip),n)
        dest = bus[max(0,start):end]
        if len(dest):
            dest += clip[max(0,-start):max(0,-start)+len(dest)]*level*np.sqrt([1-pan,1+pan])

    def noise(t,width):
        # The width of the moving average sets the texture of the air or felt.
        return np.convolve(rng.normal(size=len(t)),np.ones(width)/np.sqrt(width),mode="same")

    def air(b,seconds,level,pan):
        t = np.arange(round(seconds*RATE))/RATE
        peak = seconds*.68
        envelope = np.exp(-((t-peak)/np.where(t<peak,seconds*.29,seconds*.16))**2)
        envelope *= np.sin(np.pi*t/seconds)
        sides = []
        for _ in range(2):
            wind = noise(t,95)*.72+noise(t,21)*.19+noise(t,8)*.09
            sides.append(wind*envelope)
        lay(b,np.stack(sides,axis=1),level,peak,pan)

    def knock(b,level,hz,pan=0):
        t = np.arange(round(RATE*.24))/RATE
        phase = 2*np.pi*(hz*t+1.8*(1-np.exp(-125*t)))
        body = np.sin(phase)*np.exp(-29*t)
        felt = noise(t,11)*np.exp(-81*t)*.45
        click = noise(t,4)*np.exp(-175*t)*.26
        hit = (body+felt+click)*np.minimum(1,t*1800)
        lay(b,hit[:,None],level,pan=pan)

    # Short clustered contacts follow the visible stride rather than a metronome.
    for start,end,volume in [(4,7.45,.104),(29.8,33.75,.065)]:
        for frame in range(0,frames,5):
            b = FIRST+frame/(fps*BEAT)
            phase = (6+frame//5)%11
            if start<b<end and phase in (3,5,6,8):
                knock(b,volume*(.66 if phase in (5,8) else 1),138+phase*9,(phase-5)*.08)
    air(7.86,.58,.077,.16)
    air(14.79,.42,.088,.25)
    air(15.94,.52,.10,-.15)
    for b in (19.5,23.5,27.5):
        air(b,.43,.085,-.32)
        knock(b+.46,.107,89)
    air(29.88,.58,.112,.04)
    air(41.24,.88,.059,.38)
    air(44.77,.45,.043,-.22)

    # One soft key group per word. No repeating shutter on the match cuts.
    keys = [audio(root/f"uiSfx/industrial/type_0{i}.wav",filters="lowpass=f=2950")
            for i in (1,2,3)]
    for i,b in enumerate((8.66,8.91,9.28,9.57,9.74,10.1,10.46,10.77,11.16,11.62,12.09)):
        key = keys[i%3]
        peak = np.argmax(abs(key).max(axis=1))
        lay(b,key/np.max(abs(key)),.086 if i%3 else .115,peak/RATE)
    for b,level,freq in ((4.55,.135,90),(15.25,.255,136),(16,.21,69),
                         (30,.18,71),(34,.234,72),(36.5,.15,81),(38.75,.14,78),
                         (42.17,.102,235),(45,.096,97)):
        knock(b,level,freq)
    bus[:900] *= np.linspace(0,1,900)[:,None]
    bus[-4800:] *= np.linspace(1,0,4800)[:,None]
    with wave.open(str(path),"wb") as stream:
        stream.setparams((2,2,RATE,0,"NONE","NONE"))
        stream.writeframes((np.tanh(bus*1.82)*28700).astype("<i2").tobytes())
