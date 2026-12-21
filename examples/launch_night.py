"""Night cut: carry the gallop across the second prompt, exit through the type."""
import argparse
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageOps

from launch_final import Final, ROOT, FILMS, MUSIC, BEAT
from launch_studio import tint
from launch_olive import music_mix
from launch import W, H, CX, CY, render, progress, ease, cover, place


def chart():
    """Fine orbital lines printed behind the second prompt, in two depths."""
    rng = np.random.default_rng(147)
    y,x = np.mgrid[-1:1:270j,-1:1:480j]
    halo = np.exp(-2.6*((x-.25)**2+(.82*y+.1)**2))
    rgb = np.array([4,6,10])+halo[:,:,None]*[14,21,29]
    bg = Image.fromarray(rgb.astype(np.uint8)).resize((W,H),Image.Resampling.BICUBIC)
    pen = ImageDraw.Draw(bg)
    for _ in range(1750):
        x,y = rng.integers([0,0],[W,H])
        light = int(rng.uniform(36,132))
        pen.point((x,y),(light,light,light+14))
    # Draw the arcs at double resolution so that even the faintest orbits
    # have continuous edges when the camera moves.
    plate = Image.new("RGBA",(W*2,H*2))
    pen = ImageDraw.Draw(plate)
    for i,(r,s,a) in enumerate(((508,478,.44),(671,551,2.34),(734,610,5.2),
                                (939,690,3.97),(1152,812,.86),(1371,1032,4.14))):
        angle = np.linspace(0,math.tau,1280)
        def point(t):
            x,y = r*math.cos(t),s*math.sin(t)
            return (2*(1130+.94*x+.34*y),2*(717-.34*x+.94*y))
        pen.line([point(t) for t in angle],(175,191,203,51 if i%2 else 32),width=2)
        x,y = point(a)
        size = 6+2*i
        pen.ellipse((x-size,y-size,x+size,y+size),fill=(208,218,179,160))
    for _ in range(260):
        x,y = rng.integers([0,0],[W*2,H*2])
        size = rng.choice([1,2,3,5],p=[.4,.4,.16,.04])
        pen.ellipse((x-size,y-size,x+size,y+size),fill=(234,238,206,int(rng.integers(76,217))))
        if size==5:
            pen.line((x-13,y,x+13,y),fill=(236,240,222,120),width=2)
            pen.line((x,y-13,x,y+13),fill=(236,240,222,120),width=2)
    return bg,plate.resize((W,H),Image.Resampling.LANCZOS)


class Night(Final):
    prompt_surface = (28,30,32)
    prompt_ink = rail_ink = (246,246,241)
    rail_surface = (14,16,17)
    line_color = (64,70,63)
    frame_wash = (32,36,37)
    selected = (91,111,46)
    unselected = (38,42,44)
    accent = (152,175,85)
    match_keys = ("sun","compass","time","lens","earth","moon")
    second_thumbs_at = 18.06
    second_send_at = 18.98
    # No empty eye frames. Every frame of the iris has a registered insert.
    rims = ("sun","fire","stone","compass","glass","dean","spokes","dial",
            "time","lens","flare","total")
    inserts = ("jupiter","sun","glass","compass","dial","time","earth")
    samples = [round(t*BEAT*60) for t in (
        0,.34,.83,1.44,3.71,4.47,5.29,5.39,5.68,6.35,7.52,8.41,
        9.81,10.45,11.96,12.97,13.83,14.63,15.62,16.05,16.81,17.18,17.48,17.75,
        18,18.19,18.4,18.59,18.8,18.93,19.1,19.29,19.55,20.61,21.54,22.08,
        22.36,22.66,23,23.64,24.28,24.92,25.33,25.67,25.94,26.12,26.4,26.67,
        26.87,27.2,27.41,27.64,27.89,28.36,28.81,29.14,29.7,30.13,30.96,31.54,
        31.9,32.18,32.45,32.67,32.87,33.16,33.43,33.96)]

    def prepare_story(self):
        super().prepare_story()
        for unused in ("wheel","blue","boxers"):
            self.art.sources.pop(unused,None)
        self.blank = self.deep = self.black
        self.sky = ImageOps.colorize(self.sky.convert("L"),(4,7,4),(114,130,67),
                                     mid=(32,43,16),midpoint=142)
        self.quiet_sky = ImageEnhance.Color(self.sky).enhance(.29)
        self.paper = Image.blend(Image.new("RGB",(W,H),(10,12,13)),self.sky,.065)
        self.sweep = np.linspace(0,1,W,dtype=np.float32)
        self.prepare_prompt_art()
        # Light-on-dark proofs use the same alpha and original five-frame holds.
        self.strip_poses = [tint(p,self.rail_ink) for p in self.poses]
        self.chips = [p.resize((84,64),Image.Resampling.LANCZOS) for p in self.strip_poses]
        self.checker = ImageOps.colorize(self.checker.convert("L"),(34,37,39),(47,51,52),
                                         blackpoint=230,whitepoint=247)
        place(self.checker,self.strip_poses[6],540,304,608/320)
        self.prepare_zoom()

    def prepare_prompt_art(self):
        self.star_field,self.orbits = chart()
        self.card = Image.new("RGBA",(2784,708))
        ImageDraw.Draw(self.card).rounded_rectangle((0,0,2783,707),108,
            self.prompt_surface,outline=(90,93,90),width=4)
        self.card = self.card.resize((1392,354),Image.Resampling.LANCZOS)

    def prepare_zoom(self):
        # Re-typeset Manrope at 12x for the fly-through, then use its own
        # downsample for the title reveal so there is no font swap on zoom.
        k = 12
        font = self.art.font(151*k,670,"sans")
        mask = Image.new("L",(1050*k,204*k))
        draw = ImageDraw.Draw(mask)
        x = 10*k
        for ch in "picassoVideo":
            draw.text((round(x),150*k),ch,font=font,fill=255,anchor="ls")
            x += font.getlength(ch)-.045*151*k
        mask = mask.crop(mask.getbbox())
        self.word = mask.resize((self.name.width*k,self.name.height*k),Image.Resampling.LANCZOS)
        self.name = Image.new("RGBA",self.name.size,"white")
        self.name.putalpha(self.word.resize(self.name.size,Image.Resampling.LANCZOS))
        # Center on the nearest solid stroke (the o before the V), not the
        # counter or the gap between letters. Coordinates are in picture space.
        left,top = round(CX-19-self.name.width/2),round(CY-self.name.height/2)
        row = (CY-11-top)*k
        ink = np.asarray(self.word.crop((0,row,self.word.width,row+1)))[0]>200
        bounds = np.flatnonzero(np.diff(ink.astype(np.int8),prepend=0,append=0))
        centers = left+bounds.reshape(-1,2).mean(axis=1)/k
        self.target = (min(centers,key=lambda x:abs(x-CX)),CY-11)
        self.origin = (left,top)
        self.mips = {n:self.word.resize((self.name.width*n,self.name.height*n),
                                         Image.Resampling.LANCZOS) for n in (1,2,4,8)}
        self.mips[k] = self.word

    def fly_through(self,t):
        u = ease(t,31.12,33.95)
        scale = math.exp(math.log(178)*u**1.58)
        x,y = self.target
        left,top = self.origin
        k = min(self.mips,key=lambda n:abs(math.log(n/scale)))
        q = k/scale
        mask = self.mips[k].transform((W,H),Image.Transform.AFFINE,
            (q,0,(x-left)*k-x*q,0,q,(y-top)*k-y*q),Image.Resampling.BICUBIC)
        # Fade only once we are inside the stroke; hold pure white to the end.
        fade = ease(t,33.07,33.61)
        if fade:
            mask = mask.point(lambda p:round(p+(255-p)*fade))
        image = mask.convert("RGB")
        dot_x = x+(CX+self.dot_x-x)*scale
        if dot_x-12*scale<W:
            dot_y = y+(CY+self.dot_y-y)*scale
            place(image,self.dot,dot_x,dot_y,scale)
        return image

    def prompt_entry(self,t,second):
        if second:
            # The panel is stationary behind the running silhouette.
            return ease(t,17.72,18.36),0
        return super().prompt_entry(t,False)

    def sky_plate(self,t,second,push):
        if not second:
            return super().sky_plate(t,False,push)
        u = progress(t,17,22.95)
        space = cover(self.star_field,(W,H),1.07+.21*push,(.36+.42*u,.55))
        place(space,self.orbits,CX+42-88*u,CY,1.08+.31*push,-2.5*u)
        if t>=18.19:
            return space
        # Dissolve the dark paint first, leaving the last flecks of gold
        # suspended in the incoming sky. The rider is still a separate layer.
        # Continue the same pan as the inherited 30..32.2 painting shot.
        pan = 2.2*progress(t,16,18.49)/2.67
        paint = cover(self.stars,(W,H),1.17,(pan,.5))
        f = ease(t,17.04,18.19)
        luma = np.asarray(paint.convert("L"),np.float32)/255
        v = np.clip((1.32*f-.58*self.sweep-.42*luma)/.32,0,1)
        mask = Image.fromarray((v*v*(3-2*v)*255).astype(np.uint8))
        return Image.composite(space,paint,mask)

    def crossing(self,t):
        canvas = self.request(t,True)
        # Continuous x velocity through the right edge, no deceleration while
        # the rear hooves are visible. Advance the pose on the original clock.
        age = max(0,t-17.39)
        x = CX+350*age**2
        settle = ease(t,17.18,18.71)
        span = (.58-.11*settle)*H/320
        pose = self.gold[self.strip_index(t)]
        mask = Image.new("L",(W,H))
        place(mask,pose.getchannel("A"),x,CY+94*settle,span)
        shutter = 2*round(700*age/(self.fps*BEAT)*.22)+1
        if shutter>1:
            mask = Image.fromarray(cv2.blur(np.asarray(mask),(shutter,1)))
        canvas.paste((245,222,162),(0,0,W,H),mask)
        return canvas

    def montage(self,b):
        i = math.floor((b-34)*4)
        span = .86+.032*ease(b,34,35.45)-.232*ease(b,36.28,38.75)
        if i<len(self.rims):
            key = self.rims[i]
            if key in ("flare","total"):
                return self.background(key,span)
            canvas = self.black.copy()
        else:
            key = self.inserts[i-len(self.rims)]
            canvas = self.background("hazel",span)
        return self.place_rim(canvas,key,span*H)

    def place_rim(self,canvas,key,diameter):
        place(canvas,self.disk(key,round(diameter)))
        return canvas

    def picture(self,frame):
        self.frame = frame
        t = frame/(self.fps*BEAT)
        if 17<=t<19.4:
            return self.crossing(t)
        if t>=31.12:
            return self.fly_through(t)
        return super().picture(frame)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--design",type=Path,default=ROOT.parent/"picassoDesign")
    parser.add_argument("--music",type=Path,default=MUSIC)
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--out",type=Path,default=FILMS/"picasso-launch-v7.mp4")
    args = parser.parse_args()
    render(Night(args.design,args.music),args.out,args.preview,
           lambda path,design,frames,fps:music_mix(path,args.music,frames,fps,start=10,
               cues=(.48,4.79,8.5,11.5,14.5,15.8,18.92,22.52,29.6,32.59),
               fade=(30.77,33.82)))
