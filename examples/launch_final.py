"""Two prompts, two results. Time is in beats of the original 85 BPM recording."""
import argparse
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from launch_olive import Olive, MUSIC, BEAT, music_mix
from launch_studio import DARK, ROOT, FILMS, W, H, CX, CY, photo_print
from launch import cover, ease, progress, place, shadow, render


FIRST_CLICK = 5.34
SECOND_CLICK = 22
HORSE = "Make the horse run through these paintings."
MATCH = "Match cut these images by shape."
BUTTON = (586,74)  # Relative to the center of the 1392 x 354 prompt.


def camera(push):
    # Interpolate the *screen* position of the button, not the card's origin.
    # Multiplying a moving anchor by the zoom gives a reversal mid-push.
    return CX+BUTTON[0]*(1-push), CY+BUTTON[1]*(1-push), 1+2.65*push


def cursor(t,second):
    """Tip approaches the button in screen space and then stays pinned to it."""
    start,end = (20.98,21.91) if second else (3.62,5.09)
    travel = ease(t,start,end)
    push = 0 if second else ease(t,4.04,FIRST_CLICK)
    x,y,_ = camera(push)
    return x+268*(1-travel),y+570*(1-travel)**1.48,1.1+.42*push


class Final(Olive):
    prompt_ink = DARK
    prompt_surface = (255,255,255)
    match_keys = ("sun","compass","time","hazel","earth","moon")
    second_thumbs_at = 18.96
    second_send_at = None
    samples = [round(t*BEAT*60) for t in (
        0,.22,.41,.56,.84,1.35,2.5,3.55,4,4.44,4.75,5,5.25,5.35,5.56,5.95,
        6.3,7.45,8.56,9.86,10.32,11.58,12.7,13.85,14.68,15.6,16.1,17.23,
        18.32,18.77,19,19.39,19.91,20.63,21.14,21.8,21.97,22.03,22.24,22.54,
        22.8,23.06,23.66,24.32,24.93,25.66,26.14,26.71,27.3,27.78,28.28,28.89,
        29.28,29.65,29.87,30.22,31.35,31.9,32.33,33.92)]

    def prepare_story(self):
        self.prepare_olive()
        self.black = Image.new("RGB",(W,H),"black")
        self.blank = Image.new("RGB",(W,H),(246,245,231))
        self.prompt_font = self.art.font(56,550,"sans")
        self.card = Image.new("RGBA",(2784,708))
        ImageDraw.Draw(self.card).rounded_rectangle((0,0,2783,707),108,"white")
        self.card = self.card.resize((1392,354),Image.Resampling.LANCZOS)
        self.send = Image.new("RGBA",(512,512))
        pen = ImageDraw.Draw(self.send)
        pen.ellipse((0,0,511,511),fill=self.send_color)
        self.solid = self.send.copy()
        pen.line((256,351,256,160),"white",30)
        pen.line((164,248,256,156,348,248),"white",30,joint="curve")
        self.matches = []
        for key in self.match_keys:
            if key=="hazel":
                photo = self.background(key,.42)
            else:
                photo = Image.new("RGB",(300,204),"black")
                place(photo,self.disk(key,184),150,102)
            self.matches.append(photo_print(photo,162,114,12))

    def aperture(self,base,layer,radius):
        if radius<=0:
            return base.copy()
        if radius>=math.hypot(CX,CY)+1:
            return layer.copy()
        alpha = np.clip(radius+.5-H*self.radial,0,1)
        return Image.composite(layer,base,Image.fromarray((255*alpha).astype(np.uint8)))

    def sky_plate(self,t,second,push):
        start = 18.49 if second else 0
        u = ease(t,start,start+.97)
        drift = progress(t,start,start+5.6)
        sky = self.sky if not push else Image.blend(self.sky,self.quiet_sky,push)
        # Zoom out about center during the aperture, then follow the submit
        # push rightward. The ink screen moves continuously through the click.
        z = 1.12+.14*(1-u)+.26*push
        plate = cover(sky,(W,H),z,(.44+.12*drift+.19*push,.55-.06*drift))
        if t>=start+.69:
            return plate
        under = self.gallop(32.2+.46*progress(t,start,start+.69),(W,H)) if second else self.blank
        return self.aperture(under,plate,1110*ease(t,start,start+.69))

    def prompt_card(self,t,second):
        card = self.card.copy()
        text,tiles = (MATCH,self.matches) if second else (HORSE,self.thumbs)
        start,end = (19.18,20.78) if second else (.87,3.16)
        count = round(len(text)*progress(t,start,end))
        pen = ImageDraw.Draw(card)
        # Clear the copy before the left edge of the card leaves the frame.
        fade = ease(t,22,22.16) if second else ease(t,4,4.29)
        ink = tuple(round(v+(bg-v)*fade) for v,bg in zip(self.prompt_ink,self.prompt_surface))
        pen.text((57,82),text[:count],font=self.prompt_font,fill=ink,anchor="lm")
        if start-.16<t<end+.18:
            x = 62+self.prompt_font.getlength(text[:count])
            pen.line((x,53,x,113),self.accent,4)
        for i,tile in enumerate(tiles):
            at = (self.second_thumbs_at if second else start-.22)+i*(.075 if second else .14)
            a = ease(t,at,at+.45)
            x,y = 135+i*175,242+29*(1-a)
            place(card,shadow(162,114,12,9,55),x,y+4,.92+.08*a,opacity=a*(1-fade))
            place(card,tile,x,y,.92+.08*a,opacity=a*(1-fade))
        return card

    def prompt_entry(self,t,second):
        start = 18.86 if second else .36
        intro = ease(t,start,start+.57)
        return intro,158*(1-intro)

    def send_sprite(self,second):
        return self.send

    def match_reveal(self,plate,t,bx,by,push):
        dark = ease(t,SECOND_CLICK+.04,22.76)
        plate = Image.blend(plate,self.black,dark)
        diameter = 106+(.86*H-106)*push
        size = round(diameter)
        sun = self.disk("sun",size)
        if t<22.56:
            green = self.solid.resize((size,size),Image.Resampling.LANCZOS)
            sun = Image.blend(green,sun,ease(t,SECOND_CLICK+.04,22.56))
        place(plate,sun,bx,by)
        return plate

    def request(self,t,second=False,plate=None):
        click = SECOND_CLICK if second else FIRST_CLICK
        intro,offset = self.prompt_entry(t,second)
        push = ease(t,click,22.91) if second else ease(t,4.04,click)
        if plate is None:
            plate = self.sky_plate(t,second,push)
        if not intro:
            return plate
        bx,by,scale = camera(push)
        by += offset
        x,y = bx-BUTTON[0]*scale,by-BUTTON[1]*scale
        visible = intro*(1-ease(t,click+.04,click+.32)) if second else intro
        if visible:
            place(plate,shadow(1392,354,54,45,105),x,y+32,scale,opacity=visible)
            place(plate,self.prompt_card(t,second),x,y,scale,opacity=visible)
        radius = (58-5*ease(t,click-.12,click))*scale
        if t<click:
            show = intro
            if second and self.second_send_at is not None:
                show *= ease(t,self.second_send_at,self.second_send_at+.26)
            sprite = self.send_sprite(second)
            place(plate,sprite,bx,by,2*radius/sprite.width,opacity=show)
            tx,ty,s = cursor(t,second)
            # The arrow's hotspot is (8,8) in the 78 x 93 sprite.
            place(plate,self.arrow,tx+31*s,ty+38.5*s,s)
            return plate

        # Neither cursor nor arrow is in the outgoing plate on the click frame.
        if second:
            # The button itself becomes the first matched rim. No second rail.
            return self.match_reveal(plate,t,bx,by,push)
        radius += (1110-radius)*ease(t,click,5.96)
        plate = self.aperture(plate,Image.new("RGB",(W,H),self.send_color),radius)
        if t>5.77:
            plate = self.aperture(plate,self.rail(self.rail_time(t)),1110*ease(t,5.77,6.24))
        return plate

    @staticmethod
    def rail_time(t):
        return float(np.interp(t,[6,8.5,11.5,14.5,16],[16,19.5,23.5,27.5,30]))

    def picture(self,frame):
        self.frame = frame
        t = frame/(self.fps*BEAT)
        if t<6.24:
            return self.request(t)
        if t<16:
            return self.rail(self.rail_time(t))
        if t<18.49:
            return self.gallop(30+2.2*progress(t,16,18.49),(W,H))
        if t<23:
            return self.request(t,True)
        if t<27.75:
            return self.montage(34+t-23)
        b = np.interp(t,[27.75,29,30,31.48,32,34],[38.75,40.38,42.2,44.04,45.42,48])
        return self.close(b)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--design",type=Path,default=ROOT.parent/"picassoDesign")
    parser.add_argument("--music",type=Path,default=MUSIC)
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--out",type=Path,default=FILMS/"picasso-launch-v6.mp4")
    args = parser.parse_args()
    render(Final(args.design,args.music),args.out,args.preview,
           lambda path,design,frames,fps:music_mix(path,args.music,frames,fps,start=10,
               cues=(.48,4.79,8.5,11.5,14.5,15.8,18.9,22.52,29.6)))
