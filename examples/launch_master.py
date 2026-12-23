"""Final 85 BPM cut. Print the painting into the next prompt and fly into the sun."""
import argparse
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from launch_night import Night, ROOT, FILMS, BEAT, MUSIC
from launch_studio import tint
from launch import W, H, CX, CY, cover, ease, place, progress, render
from launch_mix import CLICK, final_mix


def starry_print(image,font):
    """One fixed character screen registered to the full painting, not to the camera."""
    cols,rows = 192,72
    w,h = 12,18
    ramp = " .:;-=+*ox%#@"
    atlas = []
    for glyph in ramp:
        cell = Image.new("L",(w,h))
        ImageDraw.Draw(cell).text((w/2,h/2),glyph,font=font,anchor="mm",fill=255)
        atlas.append(np.asarray(cell))
    rgb = np.asarray(image.resize((cols,rows),Image.Resampling.LANCZOS),np.float32)
    tone = rgb@np.array([.26,.6,.14])
    detail = tone-cv2.GaussianBlur(tone,(0,0),1.5)
    power = np.clip((tone+.87*detail-17)/189,0,1)
    chars = np.rint(power*(len(ramp)-1)).astype(int)
    alpha = np.array(atlas)[chars].transpose(0,2,1,3).reshape(rows*h,cols*w)/255
    # Blue brushwork prints in cool silver. Only the original lamps, stars
    # and crescent receive a second, warm ink.
    warm = np.clip((rgb[:,:,0]-rgb[:,:,2]+8)/96,0,1)[:,:,None]
    pigment = np.array([113,161,211])*(1-warm)+np.array([249,181,62])*warm
    ink = pigment*(.39+.61*power[:,:,None])
    wash = np.array([3,5,11])+.16*pigment*power[:,:,None]**1.5
    def full(values):
        return cv2.resize(values,(cols*w,rows*h),interpolation=cv2.INTER_LINEAR)
    out = full(wash)+full(ink)*alpha[:,:,None]*.82
    return Image.fromarray(np.clip(out,0,255).astype(np.uint8))


class Master(Night):
    prompt_surface = (35,37,40)
    second_thumbs_at = 18.12
    second_send_at = 18.79
    # Hold the real solar surface for a half beat, then cut on the subdivisions.
    # Never flash a second near-identical sun or an empty pupil.
    rims = ("sun","sun","stone","compass","glass","spokes","dial","time",
            "lens","lens","flare","total")
    samples = [round(t*BEAT*60) for t in (
        0,.43,1.42,3.78,4.51,5.31,5.37,5.9,6.75,7.94,8.47,9.81,10.4,11.37,
        12.78,13.7,14.52,15.69,16.18,17.05,17.45,17.75,18.01,18.23,18.44,18.61,
        18.82,19.07,19.43,20.91,21.87,22.02,22.13,22.23,22.39,22.6,22.84,23.3,
        23.65,23.87,24.1,24.35,24.6,24.84,25.18,25.64,25.91,26.09,26.34,26.61,
        26.89,27.14,27.41,27.63,27.8,28.25,28.94,29.5,29.88,30.3,31.22,31.81,
        32.23,32.6,32.91,33.13,33.39,33.94)]

    def prepare_titles(self,period_color=None):
        super().prepare_titles((255,255,255))

    def prepare_prompt_art(self):
        self.art.sources["click"] = self.art.design/CLICK
        for unused in ("fire","dean"):
            self.art.sources.pop(unused,None)
        self.card = tint(self.card,self.prompt_surface)
        self.ascii_sky = starry_print(self.stars,self.art.font(18,600,"mono"))
        # Same circular source and orientation on both sides of the press.
        self.solar_send = self.disk("sun",512).copy()
        ink = ImageDraw.Draw(self.solar_send)
        ink.line((256,351,256,160),"white",30)
        ink.line((164,248,256,156,348,248),"white",30,joint="curve")
        self.solar_send = self.solar_send.resize((116,116),Image.Resampling.LANCZOS)
        # Measured limb of the 1999 eclipse, on the 1000 px proxy.
        self.assets["flare"]["mark"] = [497.5,498,456.3]

    def send_sprite(self,second):
        return self.solar_send if second else self.send

    def sky_plate(self,t,second,push):
        if not second:
            return super().sky_plate(t,False,push)
        # The frame and print have the same source coordinates during the pan.
        # Start at the painting's exact velocity, ease out as the rider exits.
        travel = progress(t,17,19.32)
        pan = (1+2.32*travel*(1-.5*travel))*2.2/(2.49*2.67)
        pan += .14*ease(t,18.5,22.9)
        framing = (1.17+.23*push,(pan,.5))
        sky = cover(self.ascii_sky,(W,H),*framing)
        if t>=18.2:
            return sky
        paint = cover(self.stars,(W,H),*framing)
        luma = np.asarray(paint.convert("L"),np.float32)/255
        v = np.clip((1.32*ease(t,17.02,18.2)-.58*self.sweep-.42*luma)/.32,0,1)
        return Image.composite(sky,paint,Image.fromarray((v*v*(3-2*v)*255).astype(np.uint8)))

    @staticmethod
    def horse_x(t):
        # Ease into a constant screen velocity without changing the baseline
        # or scaling the stride. The tail clears the screen before typing.
        age = max(0,t-17.55)
        return CX+1250*(age*age/1.36 if age<.68 else age-.34)

    def crossing(self,t):
        plate = self.sky_plate(t,True,0)
        x = self.horse_x(t)
        # Bring the panel and its children in together, behind the trailing
        # edge. No glyph, thumbnail or control can intersect the silhouette.
        if t>17.72:
            ui = self.request(t,True,plate.copy())
            a = np.clip((x-375-W*self.sweep)/125,0,1)
            mask = Image.fromarray((255*a*a*(3-2*a)).astype(np.uint8)[None,:])
            plate = Image.composite(ui,plate,mask.resize((W,H),Image.Resampling.NEAREST))
        if x-405<W:
            pose = self.gold[self.strip_index(t)]
            mask = Image.new("L",(W,H))
            place(mask,pose.getchannel("A"),x,CY,.58*H/320)
            shutter = 2*round(5*progress(t,17.55,18.23))+1
            if shutter>1:
                mask = Image.fromarray(cv2.blur(np.asarray(mask),(shutter,1)))
            plate.paste((245,222,162),(0,0,W,H),mask)
        return plate

    def match_reveal(self,plate,t,bx,by,push):
        # Let the sun decouple from the panel as the surrounding print drops
        # to black. Interpolate the moving center continuously, not in pixels.
        canvas = Image.blend(plate,self.black,ease(t,22.02,22.67))
        return self.place_rim(canvas,"sun",106+(.86*H-106)*push,bx,by)

    def place_rim(self,canvas,key,diameter,x=CX,y=CY):
        # Use a centered even-sized source for every disk. The last affine
        # samples the fractional radius without a one-pixel center wobble.
        size = 2*round(diameter/2)
        place(canvas,self.disk(key,size),x,y,diameter/size)
        return canvas


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--design",type=Path,default=ROOT.parent/"picassoDesign")
    parser.add_argument("--music",type=Path,default=MUSIC)
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--out",type=Path,default=FILMS/"picasso-launch-v8-replay.mp4")
    args = parser.parse_args()
    masters = [FILMS/"picasso-launch-v8.mp4", args.design/"videoDemo"/"renders"/"picasso-launch-v8.mp4"]
    if any(master.exists() and args.out.resolve()==master.resolve() for master in masters):
        parser.error("V8 is approved. Export to a new --out path.")
    render(Master(args.design,args.music),args.out,args.preview,
           lambda path,design,frames,fps:final_mix(path,design,args.music,frames,fps))
