"""Olive cut. Camera and transitions follow the supplied 85 BPM recording."""
import argparse
import math
import subprocess
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

from launch_film import Film, ROOT, FILMS, W, H, CX, CY, ease, place, cover, render, progress
from launch_studio import SCRATCH
from launch_score import RATE


BEAT = 60/85
MUSIC = Path.home()/"Downloads"/"put me in a box.mp3"
SKY = SCRATCH/"archive/launch/Cumulus-clouds.jpg"
INK = (20,26,12)
OLIVE = (91,111,46)


def music_mix(path,track,frames,fps,*,start=6,cues=(3.58,9.16,12.5,15.5,18.5,19.8,29.6),
              fade=None):
    # Song beat 16, the first bass entrance, opens the workflow in both edits.
    n = round(frames*RATE/fps)
    raw = subprocess.check_output(["ffmpeg","-v","error","-ss",str(start*BEAT),"-i",str(track),
        "-t",str(n/RATE+.1),"-vn","-ac","2","-ar",str(RATE),"-f","f32le","-"])
    music = np.frombuffer(raw,np.float32).reshape(-1,2)[:n]
    if len(music)!=n:
        raise ValueError("The song does not cover the selected 34 beats")
    beats = np.arange(n)/(RATE*BEAT)
    level = np.interp(beats+start,[6,6.19,7.9,8.3,13.85,15.3,15.96],
                      [0,1.27,1.27,.91,.91,.72,.51])
    if fade is None:
        volume = np.minimum(level,np.interp(beats,[0,.19,8,10,29.5,32.3,33.3,34],
                                            [0,1.27,1.27,.51,.51,.43,.27,0]))
    else:
        volume = level*np.clip(beats/.19,0,1)
    mix = music*volume[:,None]
    # A short breath across each camera move. No keyboard or hoof samples.
    rng = np.random.default_rng(196)
    t = np.arange(round(RATE*.48))/RATE
    for cue in cues:
        offset = round((cue*BEAT-.28)*RATE)
        for channel in range(2):
            wind = np.convolve(rng.normal(size=len(t)),np.hanning(58)/5,"same")
            mix[offset:offset+len(t),channel] += .037*wind*np.exp(-((t-.28)/.083)**2)
    if fade is not None:
        begin,end = fade
        u = np.clip((beats-begin)/(end-begin),0,1)
        mix *= (.5+.5*np.cos(np.pi*u))[:,None]
    peak = np.max(abs(mix))
    with wave.open(str(path),"wb") as stream:
        stream.setparams((2,2,RATE,0,"NONE","NONE"))
        stream.writeframes((mix*min(32767,27800/peak)).astype("<i2").tobytes())


def halftone(photo):
    """A clustered diagonal screen. Ink coverage varies continuously within each tone."""
    size = (W//2,H//2)
    source = np.asarray(cover(photo,size).convert("L"),np.float32)/255
    tone = cv2.GaussianBlur(source,(0,0),1.45)
    relief = tone-cv2.GaussianBlur(tone,(0,0),15)
    value = np.interp(tone+.62*relief,[.10,.27,.46,.68,.86,.99],[0,.64,1.85,2.72,3.76,5])
    # The dot lattice stays regular in the sky and breaks into ink islands
    # at the cloud edges. Shadows print dark, highlights punch through to paper.
    y,x = np.indices(tone.shape,dtype=np.float32)
    wave_x = np.cos((x+y)*math.pi/4)
    wave_y = np.cos((x-y)*math.pi/4)
    threshold = .5+.245*(wave_x+wave_y)
    palette = np.array([[27,37,17],[57,72,31],[103,122,50],[159,171,83],
                        [215,216,151],[250,244,214]],np.float32)
    step = np.minimum(4,value.astype(int))
    mask = np.clip((value-step-threshold)*8+.5,0,1)[:,:,None]
    rgb = palette[step]*(1-mask)+palette[step+1]*mask
    return Image.fromarray(rgb.astype(np.uint8)).resize((W,H),Image.Resampling.NEAREST)


def paper():
    y,x = np.mgrid[-1:1:135j,-1:1:240j]
    wash = (.64*(y+.5)**2+.31*(x-.52)**2)[:,:,None]
    rgb = np.array([250,249,240])-wash*[23,19,32]
    return Image.fromarray(rgb.astype(np.uint8)).resize((W,H),Image.Resampling.BICUBIC)


class Olive(Film):
    frames = round(34*BEAT*60)
    accent = send_color = OLIVE
    frame_wash = (220,225,190)
    unselected = (239,239,221)
    selected = (201,217,149)
    line_color = (188,192,162)
    samples = [round(t*BEAT*60) for t in (
        0,.48,1,1.48,1.91,2.35,2.8,3.15,3.45,3.65,3.88,4.1,
        4.5,5.3,6,7.8,8.6,9.26,9.62,10.1,10.65,11.5,12.52,13.36,
        13.84,14.35,15.47,16.25,17.44,18.45,19,19.86,20,21.5,22.4,23,
        23.77,24.82,25.61,26.65,27.49,27.78,28.15,28.5,28.81,29,29.17,29.44,
        29.66,29.84,30,30.2,30.88,31.38,31.64,31.92,32.25,32.5,33,33.92)]

    def __init__(self,design,track):
        self.track = track
        super().__init__(design)

    def music_path(self,design):
        return self.track

    def prepare_olive(self):
        self.prepare_titles((190,209,119))
        self.art.sources["clouds"] = SKY
        with Image.open(SKY) as src:
            self.sky = halftone(src)
        self.quiet_sky = ImageEnhance.Color(self.sky).enhance(.23)
        self.field = paper()
        self.paper = Image.blend(self.field,self.sky,.088)
        self.deep = Image.new("RGB",(W,H),INK)
        # Move the edge of the eye outwards with the same optical center as
        # the pupil. A feathered vignette leaves no rectangular photo edge.
        y,x = np.ogrid[:H,:W]
        self.radial = np.hypot(x-CX,y-CY).astype(np.float32)/H

    def prepare_story(self):
        self.prepare_olive()
        self.objects = {}
        for key in ("sun","jupiter","moon","earth","time","stone","boxers","lens",
                    "dial","glass","compass","seed","dean"):
            tile = self.disc(key,242)
            self.objects[key] = ImageEnhance.Color(tile).enhance(.63)
        saturn = self.art.photo("Full-Disk-of-Saturn.jpg").resize((360,400),Image.Resampling.LANCZOS)
        alpha = saturn.convert("L").point(lambda v:min(255,max(0,(v-10)*15)))
        saturn.putalpha(alpha)
        self.objects["saturn"] = saturn.rotate(83,resample=Image.Resampling.BICUBIC,expand=True)
        self.rows = [
            ("glass","moon","lens","dial","seed","time","jupiter"),
            ("earth","stone","sun","compass","saturn","glass","boxers"),
            ("seed","jupiter","time","earth","lens","moon","dean"),
            ("dial","saturn","dean","stone","boxers","sun","compass"),
            ("sun","time","earth","seed","dial","jupiter","moon"),
        ]
        self.globe = self.master("earth")
        self.silhouette = self.globe.getchannel("A")
        self.hero_shadow = Image.new("RGBA",(384,384),(34,37,8,0))
        mask = Image.new("L",self.hero_shadow.size)
        ImageDraw.Draw(mask).ellipse((71,71,313,313),fill=78)
        self.hero_shadow.putalpha(mask.filter(ImageFilter.GaussianBlur(23)))

    def strip_index(self,b):
        return (6+self.frame//5)%len(self.poses)

    def opening(self,t):
        # The globe stays on the optical axis. The rest of the collection
        # comes into view in staggered rows, then clears during the dive.
        canvas = self.field.copy()
        pull = ease(t,.24,2.04)
        dive = ease(t,2.72,4)
        zoom = 1+5.25*(1-pull)+15*dive**2
        diameter = 144*zoom
        for row,keys in enumerate(self.rows):
            for col,key in enumerate(keys):
                i,j = col-3,row-2
                if not (i or j):
                    continue
                x = CX+(i*276+17*math.sin(t*1.6+row))*zoom
                y = CY+(j*219+9*math.sin(2*t+col))*zoom
                if abs(x-CX)>CX+diameter or abs(y-CY)>CY+diameter: continue
                a = ease(t,.4+.08*(abs(i)+abs(j)),1.74+.09*abs(j))
                scale = diameter*(.68+.14*math.sin(col*3+row*7))*(.54+.46*a)
                tile = self.objects[key]
                angle = (1-a)*51*(-1)**col+6*math.sin(t*1.6+row*3+col)
                if key=="saturn":
                    place(canvas,tile,x,y,scale/211,angle,a)
                else:
                    place(canvas,self.hero_shadow,x,y+9,scale/242,opacity=.67*a)
                    place(canvas,tile,x,y,scale/tile.width,angle,a)
        place(canvas,self.hero_shadow,CX,CY+diameter*.05,diameter/242,
              opacity=1-ease(diameter,930,1580))
        # The cloud print expands *inside* the planet, then becomes the
        # background of the prompt. No logo, title or horse in the opening.
        transition = ease(t,3.12,3.74)
        if transition<1:
            place(canvas,self.globe,CX,CY,diameter/1280,6*(1-pull)-18*dive)
        if transition:
            plate = self.clouds(t,0)
            if diameter>=math.hypot(W,H):
                return plate
            size = round(diameter)
            matte = self.silhouette.resize((size,size),Image.Resampling.BILINEAR)
            if transition<1:
                matte = matte.point(lambda p:round(p*transition))
            x,y = CX-size//2,CY-size//2
            canvas.paste(plate.crop((x,y,x+size,y+size)),(x,y),matte)
        return canvas

    def clouds(self,t,push):
        q = progress(t,3.1,10)
        plate = self.sky if not push else Image.blend(self.sky,self.quiet_sky,push)
        return cover(plate,(W,H),1.09+.16*(1-ease(t,3.15,4.6))+.31*push,(.22+.56*q,.74-.5*q))

    def prompt_backdrop(self,b,a):
        return self.clouds(self.frame/(BEAT*self.fps),ease(b,13.95,15.22))

    def eye_exit(self,b):
        # Hold the clean moon on the measured pupil. Close the iris from the
        # outer edge inwards before the moon moves a single pixel sideways.
        t = ease(b,38.97,40.32)
        span = .66-.112*ease(b,38.75,40.46)
        if t==1:
            return self.deep.copy(),span*H
        eye = self.background("hazel",span)
        if t:
            x = np.clip((1.49-1.25*t-self.radial)/.42,0,1)
            mask = Image.fromarray((255*x*x*(3-2*x)).astype(np.uint8))
            eye = Image.composite(eye,self.deep,mask)
        return eye,span*H

    def lunar_detail(self,canvas,b,size):
        pass

    def picture(self,frame):
        self.frame = frame
        t = frame/(self.fps*BEAT)
        if t<4: return self.opening(t)
        # Map the earlier edit onto the new groove without time-stretching
        # the recording or changing the duration of individual exposures.
        b = float(np.interp(t,[4,10,12.5,15.5,18.5,20,23,27.75,29,30,31.48,32,34],
                             [8,16,19.5,23.5,27.5,30,34,38.75,40.38,42.2,44.04,45.42,48]))
        if b<16.22: return self.prompt(b)
        if b<30: return self.rail(b)
        if b<34: return self.gallop(b,(W,H))
        if b<38.75: return self.montage(b)
        return self.close(b)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--design",type=Path,default=ROOT.parent/"picassoDesign")
    parser.add_argument("--music",type=Path,default=MUSIC)
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--out",type=Path,default=FILMS/"picasso-launch-v5.mp4")
    args = parser.parse_args()
    render(Olive(args.design,args.music),args.out,args.preview,
           lambda path,design,frames,fps:music_mix(path,args.music,frames,fps))
