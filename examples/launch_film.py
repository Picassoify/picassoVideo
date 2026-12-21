"""Horse to moon. The first picture is the first action, not a title card."""
import argparse
import math
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance

from launch_studio import (Studio, ROOT, FILMS, W, H, CX, CY, MIDNIGHT, WHITE,
                           BEAT, cover, ease, place, progress, render, reveal)
from launch_dub import FIRST, dub
from launch_studio import tint
from launch_stride import clean_stride


def print_screen(image,font):
    """Design/asciiCuration's luma ramp over a reduced ink and paper palette."""
    w,h = 12,18
    cols,rows = W//w,H//h
    ramp = "@%#*+=-:."
    atlas = []
    for char in ramp:
        cell = Image.new("L",(w,h))
        ImageDraw.Draw(cell).text((w/2,h/2),char,font=font,fill=255,anchor="mm")
        atlas.append(np.asarray(cell))
    data = np.asarray(image.convert("L").resize((cols,rows),Image.Resampling.LANCZOS))
    levels = np.interp(data,[27,111,203],[0,.46,1])
    index = np.rint(levels*(len(ramp)-1)).astype(int)
    dots = np.array(atlas)[index].transpose(0,2,1,3).reshape(H,W)
    ink = Image.fromarray(dots)
    palette = np.array([[26,36,47],[51,61,72],[88,87,84],[128,112,94],
                        [176,141,101],[209,175,130],[233,212,179],[239,231,213],[246,243,236]],np.uint8)
    wash = Image.fromarray(palette[index]).resize((W,H),Image.Resampling.BICUBIC)
    base = Image.blend(ImageEnhance.Color(image).enhance(.62),wash,.74)
    base.paste((24,29,35),(0,0,W,H),ink.point(lambda p:round(.72*p)))
    return base


class Film(Studio):
    prompt_command = None
    frames = round((48-FIRST)*BEAT*60)
    samples = [round((b-FIRST)*BEAT*60) for b in (
        4,4.51,4.58,5.4,5.9,6.5,7.12,7.72,8.3,9,10.3,11.5,
        13.3,14.5,15.21,15.91,16.5,17.8,18.9,19.5,20.6,21.2,22.2,23.6,
        24.5,25.6,26.6,27.5,28.6,29.4,29.99,30.04,31.56,32.8,33.93,34.05,
        34.7,35.35,36.37,36.58,37.3,37.83,38.67,39.24,39.94,40.22,40.65,41,
        41.35,41.68,41.9,42.2,42.6,43.6,44.48,44.74,45,45.45,46.56,47.95)]

    def exposures(self):
        return clean_stride(super().exposures())

    def prepare_story(self):
        self.ascii = print_screen(cover(self.harbor,(W,H)),self.art.font(18,500,"mono"))
        self.gray = ImageEnhance.Color(self.ascii).enhance(.08)
        # A much quieter screen behind the horizontal tracking shot.
        screen = print_screen(cover(self.plate,(W,H)),self.art.font(17,500,"mono"))
        self.field = self.paper
        self.paper = Image.blend(self.field,ImageEnhance.Color(screen).enhance(.22),.087)
        self.prepare_titles()

    def prepare_titles(self,period_color=WHITE):
        self.name = self.type("picassoVideo",151,670,WHITE)
        self.next_title = self.type("Coming Soon",122,600,WHITE)
        self.radius = 12
        # Use the terminal o's ink bounds to put the circle on the real baseline.
        terminal = self.name.getchannel("A").crop((self.name.width-65,0,self.name.width,self.name.height))
        self.dot_y = terminal.getbbox()[3]-self.name.height/2-self.radius
        self.dot_x = self.name.width/2+7
        self.dot = Image.new("RGBA",(192,192))
        ImageDraw.Draw(self.dot).ellipse((0,0,191,191),fill=period_color)
        self.dot = self.dot.resize((24,24),Image.Resampling.LANCZOS)
        self.light = tint(self.master("moon"),period_color)

    def strip_index(self,b):
        # Exact holds at 60 fps. Never restart the cycle on a cut.
        return (6+round((b-FIRST)*BEAT*self.fps)//5)%len(self.poses)

    def prompt_backdrop(self,b,a):
        z = ease(b,13.95,15.22)
        return cover(Image.blend(self.ascii,self.gray,z),(W,H),
                     1+.075*progress(b,7,16)+.34*z,(.64,.54))

    def opening(self,b):
        index = self.strip_index(b)
        if b<4.55:
            image = self.field.copy()
        elif b<5.8:
            image = cover(self.sea,(W,H),1.24,(.42+.58*progress(b,4.55,5.8),.5))
        elif b<7.08:
            image = cover(self.stars,(W,H),1.16,(progress(b,5.8,7.08),.5))
        else:
            image = self.prompt_backdrop(b,0)
        # The print changes under the torso, never the other way round.
        horse = self.gold[index] if 5.8<=b<7.08 else self.poses[index]
        span = .56+.055*ease(b,4,5.8)-.09*ease(b,5.8,7.5)
        # Accelerate out of the frame, with a partial shutter only on the
        # translating matte. The ASCII screen stays sharp underneath it.
        u = progress(b,7.1,8)
        x = CX+1450*u*u
        travel = round(1450*u/(.9*BEAT*self.fps))
        if travel>2:
            alpha = Image.new("L",(W,H))
            place(alpha,horse.getchannel("A"),x,CY,span*H/320)
            alpha = Image.fromarray(cv2.blur(np.asarray(alpha),(travel,1)))
            image.paste((12,12,17),(0,0,W,H),alpha)
        else:
            place(image,horse,x,CY,span*H/320)
        return image

    @lru_cache(maxsize=16)
    def master(self,key):
        # The measured aperture, not the edge of the mount, is the visual rim.
        refinements = {
            "glass": (503,550,727), "dean": (500,438,810),
            "compass": (499,505,948), "stone": (499,482,931),
            "time": (496,462,373), "moon": (498,506,872),
        }
        src = self.photo(key)
        x,y,d = np.array(refinements.get(key,self.assets[key]["mark"]))*src.width/1000
        # A single high-resolution master and antialiased circular matte.
        extent = 1280
        r = .495*d
        tile = src.resize((extent,extent),Image.Resampling.LANCZOS,(x-r,y-r,x+r,y+r))
        matte = Image.new("L",(extent*2,extent*2))
        ImageDraw.Draw(matte).ellipse((0,0,2*extent-1,2*extent-1),fill=255)
        tile.putalpha(matte.resize(tile.size,Image.Resampling.LANCZOS))
        return tile

    @lru_cache(maxsize=12)
    def disk(self,key,size):
        return self.master(key).resize((size,size),Image.Resampling.LANCZOS)

    def background(self,key,span):
        src = self.photo(key)
        x,y,d = np.array(self.assets[key]["mark"])*src.width/1000
        scale = d/(span*H)
        return src.transform((W,H),Image.Transform.AFFINE,
            (scale,0,x-CX*scale,0,scale,y-CY*scale),Image.Resampling.BICUBIC)

    def gallop(self,b,size):
        w,h = size
        i = self.strip_index(b)
        if b<30:
            image = cover(self.sea,size,1.17,(progress(b,26,30),.5))
            span = .74-.16*ease(b,26,30)
        elif b<32.67:
            image = cover(self.stars,size,1.17,(progress(b,30,32.67),.5))
            span = .58
        else:
            image = Image.new("RGB",size,"black")
            d = .92-.06*ease(b,32.67,34)
            place(image,self.disk("moon",round(d*h)),w/2,h/2)
            span = .58-.21*ease(b,32.67,34)
        horse = self.gold[i] if 30<=b<32.67 else self.poses[i]
        place(image,horse,w/2,h/2,span*h/320)
        return image

    def montage(self,b):
        # Reproject the archive originals at 1080p. No square-film extraction,
        # resampling of baked camera moves, or intermediate video compression.
        cut = math.floor((b-34)*4)
        span = .86+.032*ease(b,34,35.45)-.232*ease(b,36.28,38.75)
        if cut<10:
            key = ("sun","fire","stone","compass","glass","dean","dial","time","boxers","wheel")[cut]
            image = Image.new("RGB",(W,H),"black")
            place(image,self.disk(key,round(span*H)))
            return image
        if cut<14:
            return self.background(("flare","total","hazel","blue")[cut-10],span)
        image = self.background("hazel",span)
        key = ("earth","sun","glass","compass","wheel")[cut-14]
        place(image,self.disk(key,round(span*H)))
        return image

    def eye_exit(self,b):
        canvas = Image.new("RGB",(W,H),MIDNIGHT)
        clear = ease(b,39.42,40.48)
        size = .66*H-154*ease(b,38.75,40.88)
        if clear<1:
            canvas = Image.blend(self.background("hazel",size/H),canvas,clear)
        return canvas,size

    def lunar_detail(self,canvas,b,size):
        if b<40.45:
            place(canvas,self.poses[self.strip_index(b)],CX,CY,size*.72/320,
                  opacity=1-ease(b,39.78,40.45))

    def close(self,b):
        canvas,size = self.eye_exit(b)
        collapse = ease(b,40.38,42.2)
        leave = ease(b,44.04,44.73)
        if leave<1:
            x = CX+self.dot_x*collapse
            y = CY+self.dot_y*collapse
            diameter = size*(1-collapse)+2*self.radius*collapse
            if collapse<1:
                # Brighten the very same disk as it resolves to punctuation.
                moon = self.master("moon")
                turn = ease(b,41.26,42.1)
                if turn:
                    moon = Image.blend(moon,self.light,turn)
                length = round(diameter)
                place(canvas,moon.resize((length,length),Image.Resampling.LANCZOS),x,y)
            else:
                place(canvas,self.dot,x,y,opacity=1-leave)
            self.lunar_detail(canvas,b,size)
            # Reveal the type in the moon's wake. The soft mask is bounded
            # by its trailing edge, so no letters sit on top of the disk.
            if b>41:
                origin = CX-19-self.name.width/2
                edge = min(x-diameter/2-4,origin+(self.name.width+135)*ease(b,41,42.29))
                feather = 120-110*collapse
                opacity = np.clip((edge-origin-np.arange(self.name.width))/feather,0,1)
                name = self.name.copy()
                ink = np.asarray(self.name.getchannel("A"))*opacity
                name.putalpha(Image.fromarray(ink.astype(np.uint8)))
                place(canvas,name,CX-19,CY,opacity=1-leave)
        reveal(canvas,self.next_title,CX,CY, ease(b,44.68,45.42))
        return canvas

    def picture(self,frame):
        b = FIRST+frame/(self.fps*BEAT)
        if b<8: return self.opening(b)
        if b<16.22: return self.prompt(b)
        if b<30: return self.rail(b)
        if b<34: return self.gallop(b,(W,H))
        if b<38.75: return self.montage(b)
        return self.close(b)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--design",type=Path,default=ROOT.parent/"picassoDesign")
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--out",type=Path,default=FILMS/"picasso-launch-v4.mp4")
    args = parser.parse_args()
    render(Film(args.design),args.out,args.preview,dub)
