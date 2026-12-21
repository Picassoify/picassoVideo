"""Original 14-frames-per-beat cue, with local interface sounds on picture hits."""

import subprocess
import wave
from functools import lru_cache

import numpy as np

RATE = 48000
TAU = 2*np.pi


def remix(path, design, frames, fps):
    mix(path, design, frames, fps, extended=True)


def mix(path, design, frames, fps, extended=False):
    track = np.zeros((round(frames*RATE/fps),2),np.float32)
    rng = np.random.default_rng(177)
    library = design / "videoEssentials/videoSfx"
    lead = 28 if extended else 0
    tail = lead*2

    def put(frame, signal, gain, pan=0):
        offset = round(frame*RATE/fps)
        if offset < 0:
            signal = signal[-offset:]
            offset = 0
        dest = track[offset:offset+len(signal)]
        dest += signal[:len(dest),None]*gain*np.sqrt([1-pan,1+pan])

    @lru_cache(maxsize=28)
    def sound(name):
        source = library / (f"uiSfx/sine/{name}.wav" if "." not in name else f"effects/{name}")
        data = subprocess.check_output(["ffmpeg","-v","error","-i",str(source),"-ar",str(RATE),
                                        "-ac","1","-f","f32le","-"])
        samples = np.frombuffer(data,np.float32)
        return samples/max(np.max(abs(samples)),.001)

    def hit(frame,name,gain,pan=0):
        samples = sound(name)
        put(frame-np.argmax(abs(samples))*fps/RATE,samples,gain,pan)

    def whoosh(frame, duration, volume):
        t = np.arange(round(duration*RATE))/RATE
        noise = rng.normal(size=len(t))
        # A band-limited air rush with a short asymmetric tail.
        air = np.convolve(noise, np.hanning(32)/6,mode="same")
        env = np.exp(-((t/duration-.72)/.245)**2)*np.sin(np.pi*t/duration)
        put(frame-.72*duration*fps,air*env,volume)

    def note(frame, midi, duration, level, pan=0, bass=False):
        t = np.arange(round(duration*RATE))/RATE
        phase = TAU*440*2**((midi-69)/12)*t
        if bass:
            wavelet = np.sin(phase+.31*np.sin(phase))+.14*np.sin(2*phase)
            env = np.minimum(t*120,1)*np.minimum(1,(duration-t)*11)*np.exp(-1.6*t)
        else:
            wavelet = np.sin(phase+.72*np.exp(-13*t)*np.sin(2*phase))
            wavelet += .36*np.sin(phase*1.004)+.12*np.sin(phase*3.01)
            env = np.minimum(1,t*200)*np.exp(-5*t/duration)*np.minimum(1,(duration-t)*30)
        put(frame,env*wavelet,level,pan)
        if not bass:
            put(frame+10.5,env*wavelet,level*.23,-pan)

    # A short opening motif; the rhythm section arrives on the zoom into the art.
    for f,n in [(0,64),(7,71),(14,76),(28,78),(35,76),(42,71),(56,69),(63,73),(70,76),
                (84,81),(98,80),(105,76),(112,73)]:
        note(f,n,1.15,.098,.3 if n%2 else -.3)
    for f in [0,28,56,84]:
        note(f,33 if f<56 else 38,.76,.22,bass=True)
    kick_t = np.arange(round(RATE*.47))/RATE
    kick = np.sin(TAU*(50*kick_t+2.7*(1-np.exp(-42*kick_t)))) * np.exp(-9*kick_t)
    chords = [(38,57,61,64,66),(33,56,59,61,64),(30,57,61,64,68),(35,54,57,61,66)]
    for beat in range(36):
        frame = 112+14*beat
        bass,*keys = chords[(beat//4)%4]
        if 168 <= frame < 210 or 490 <= frame < 532:
            continue
        frame += lead if frame < 490 else tail
        put(frame,kick,.39)
        note(frame+1,bass,.41,.26,bass=True)
        if beat%4 in (1,3):
            t = np.arange(9400)/RATE
            clap = np.diff(rng.normal(size=t.size+1))*np.exp(-t*23)
            put(frame,clap,.054,.2)
            put(frame+.35,clap,.043,-.35)
        t = np.arange(4600)/RATE
        put(frame+7,np.diff(rng.normal(size=t.size+1))*np.exp(-42*t),.025,(-1)**beat*.35)
        if beat%4 in (0,2):
            for i,key in enumerate(keys):
                note(frame+i*.24,key,1.3,.059,(i-1.5)*.25)
        if frame >= 210+lead:
            note(frame+7,keys[(beat*3)%4]+12,.6,.069,(-1)**beat*.48)

    if extended:
        # Bit-crushed debris and a short sub drop for the sprite blast.
        t = np.arange(RATE)/RATE
        dust = np.repeat(rng.uniform(-1,1,RATE//8),8)
        body = np.sin(TAU*(43*t+2*(1-np.exp(-55*t))))
        put(56,(body*.38+dust*.24)*np.exp(-5.8*t),.86)
        for i in range(13):
            put(56+i*1.4,np.diff(rng.normal(size=2001))*np.exp(-t[:2000]*88),.034,(-1)**i*.63)
        # Tape brake and a two-note question during the intentional drum gap.
        put(96,np.sin(TAU*(470*t-612*t*t))*np.minimum(1,t*75)*np.exp(-9*t),.12)
        note(116,73,.55,.096)
        note(121,80,.47,.094)
        hit(139,"toggle_on",.16)
        whoosh(294,.77,.13)
        hit(303,"select",.12)
        # The reaction gets two extra beats before the photos fly in.
        for i,n in enumerate([45,49,52,57]):
            put(535+7*i,kick,.29 if i%2==0 else .12)
            note(535+7*i,n,.35,.19,-.3 if i%2 else .3,True)
        hit(599,"swipe_02",.13)
        hit(640,"button",.24)
        hit(641,"click.mp3",.24)
        whoosh(659,.50,.15)

    for f in (17,31,78,115,180,199,249,291,333,367,491,609):
        offset = 0 if f < 100 else lead if f < 500 else tail
        whoosh(f+offset,.62 if f in (115,199,367,491) else .36,.14)
    for i,frame in enumerate([25,71,76,81,126,133,137,141,238,280,322,359]):
        hit(frame+(lead if frame>=126 else 0),f"swipe_0{1+i%5}",.18)
    for frame in range(131,171,2):
        hit(frame+lead,f"type_0{frame%5+1}",.11)
    for frame in (189,219,260,302,344,378,392,406):
        hit(frame+lead,"click.mp3",.32)
    for i,frame in enumerate(range(420,477,4)):
        hit(frame+lead,f"tap_0{1+i%5}",.20,.35*(-1)**i)
    for i in range(7):
        hit(575+2*i if extended else 510+3*i,f"tap_0{1+i%5}",.18,(i-3)/5)
    for i,key in enumerate([61,64,69,71,76]):
        note(504+lead+i*3,key,1.5,.13,(i-2)*.23)
    for i,key in enumerate([33,52,57,61,64,71,76]):
        note(618+tail+i*1.2,key,2.1,.24 if not i else .097,(i-3)*.15,bass=i==0)
    hit(632+tail,"chime.mp3",.16)
    track[:500] *= np.linspace(0,1,500)[:,None]
    track[-RATE//2:] *= np.linspace(1,0,RATE//2)[:,None]
    with wave.open(str(path),"wb") as output:
        output.setparams((2,2,RATE,0,"NONE","NONE"))
        output.writeframes((np.tanh(1.6*track)*28900).astype("<i2").tobytes())
