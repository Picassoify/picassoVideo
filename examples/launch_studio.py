"""picassoVideo, third cut. Camera in beats, exposures in whole frames."""
import argparse
import json
import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance

from picasso_launch import ROOT, FILMS, ARCHIVE, SCRATCH, DEMO, Footage, pointer
from launch import Art, W, H, CX, CY, cover, place, rounded, shadow, render, ease, progress, arrive
from launch_fx import smear
from launch_score import BEAT, SONG, score

DARK = (21,28,35)
SLATE = (64,87,107)
MIDNIGHT = (8,11,15)
WHITE = (246,246,243)
SHEET = (1080,608)


def tint(sprite,color):
    result = Image.new("RGBA",sprite.size,color)
    result.putalpha(sprite.getchannel("A"))
    return result


def field():
    """A quiet, cool paper field. Keep the light source behind the subject."""
    y,x = np.mgrid[0:1:135j,-1:1:240j]
    light = np.exp(-2.7*((x+.21)**2+1.25*(y-.32)**2))
    paper = (np.array([231,235,238])+light[:,:,None]*[20,16,12]
             -(y**3)[:,:,None]*[33,23,14])
    return Image.fromarray(paper.astype(np.uint8)).resize((W,H),Image.Resampling.BICUBIC)


def reveal(canvas,tile,x,y,t):
    if t<=0:
        return
    if t<1:
        tile = tile.filter(ImageFilter.GaussianBlur(8*(1-t)))
    place(canvas,tile,x,y+32*(1-t),opacity=t)


def photo_print(photo,w,h,radius=14,gutter=6):
    card = Image.new("RGB",(w,h),"white")
    card.paste(cover(photo,(w-2*gutter,h-2*gutter)),(gutter,gutter))
    return rounded(card,radius)


class Studio:
    prompt_command = "/picasso-video"
    accent = SLATE
    send_color = DARK
    frame_wash = (216,223,228)
    selected = "#c9d9e5"
    unselected = "#e7eaec"
    line_color = "#b9c3ca"
    rail_ink = DARK
    rail_surface = "white"
    fps = 60
    frames = round(48*BEAT*fps)
    samples = [round(b*BEAT*60) for b in (
        0,.85,1.7,2.7,3.4,3.9,4.5,5.7,6.9,7.45,7.76,8.25,
        8.7,10,11.7,13.4,14.55,15.17,15.62,16,16.6,17.5,18.7,19.5,
        20.2,20.9,21.3,22,23.1,23.55,24.4,25.5,26.5,27.4,28.4,29.6,
        30.1,31.45,32.8,33.97,34.05,34.91,35.8,36.72,37.55,38.4,39.3,40,
        40.7,41,41.45,41.85,42.4,43,44,44.75,45.2,45.9,46.5,47.95)]

    def __init__(self,design):
        self.art = Art(design,ARCHIVE)
        self.type = self.art.type
        self.art.sources["music"] = self.music_path(design)
        plan_file = DEMO/"renders"/"demo-plan.json"
        if not plan_file.is_file():
            plan_file = FILMS/"demo-plan.json"
        self.assets = json.loads(plan_file.read_text("utf8"))["assets"]
        for k in ("sun","fire","stone","compass","glass","dean","dial","time","boxers",
                  "wheel","flare","total","hazel","blue","earth","moon","print0"):
            file = self.assets[k]["file"]
            self.art.sources[k] = ARCHIVE/file
        self.paper = field()
        self.arrow = pointer()
        self.poses = self.exposures()
        self.gold = [tint(p,(245,222,162)) for p in self.poses]
        self.strip_poses = self.poses
        self.chips = [p.resize((84,64),Image.Resampling.LANCZOS) for p in self.poses]
        self.harbor = self.photo("turner")
        self.thumbs = [photo_print(self.photo(k),162,114,12) for k in ("print0","sea","stars")]
        self.plate = self.photo("print0")
        self.raw = self.scan(1)
        self.sea = cover(self.photo("sea"),(2304,1296))
        self.stars = cover(self.photo("stars"),(2304,1296))
        self.moon = self.disc("moon",1024)
        y,x = np.indices((608,1080))
        self.checker = Image.fromarray(np.array([(247,247,245),(231,232,232)],np.uint8)[(x//34+y//34)%2])
        place(self.checker,self.poses[6],540,304,608/320)
        self.prepare_story()

    def music_path(self,design):
        return design/"videoEssentials/videoSfx/music"/SONG

    def exposures(self):
        return [Image.open(DEMO/"frames/gallop"/f"pose-{n:03}.png").convert("RGBA")
                for n in range(1,12)]

    def prepare_story(self):
        self.match = Footage("demo-matchcut")
        self.grid = {}
        for i,k in enumerate(("moon","monet","glass","print0","jupiter","sea","compass",
                              "stars","time","seed",None,"earth","turner","lens",
                              "boxers","stone","print0","turner","stars","wheel","dial")):
            if k is None:
                continue
            if k in ("stars","monet","print0","sea","turner"):
                sprite = photo_print(self.photo(k),256,192)
            else:
                sprite = self.disc(k,228)
            self.grid[i] = sprite
        # Typeset the entire sentence once. Only separate its final punctuation
        # so the moon can land exactly on the glyph from the same font.
        line = self.type("Bring your own stills.",124,620,WHITE)
        width = self.type("Bring your own stills",124,620,WHITE).width
        self.ending = line.crop((0,0,width,line.height))
        self.period = line.crop((width,0,line.width,line.height))
        x0,y0,x1,y1 = self.period.getbbox()
        self.dot = ((width+x0+x1)/2,(y0+y1-line.height)/2,x1-x0)

    def photo(self,k):
        return self.art.photo(self.assets[k]["file"])

    def disc(self,k,size):
        source = self.photo(k)
        x,y,d = np.array(self.assets[k]["mark"])*source.width/1000
        r = .496*d
        return rounded(source.resize((size,size),Image.Resampling.LANCZOS,
                      (x-r,y-r,x+r,y+r)),size//2)

    def open(self,b):
        canvas = self.paper.copy()
        # The first camera pull reveals a contact sheet around a moving silhouette.
        # Only the three lower prints stay on stage when the type enters.
        pull = ease(b,.05,2.1)
        fold = ease(b,2.85,4.35)
        z = ease(b,6.95,8)
        scale = 1+4.9*(1-pull)
        for i,tile in self.grid.items():
            if i in (16,17,18):
                continue
            col,row = i%7-3,i//7-1
            retire = ease(b,2.77+.057*abs(col),3.83+.057*abs(col))
            if retire>=1:
                continue
            x = CX+col*(271*scale+610*retire)
            y = CY+row*(312*scale+645*retire)
            place(canvas,tile,x,y,.71*scale,((i*17)%23-11)*(1-.6*pull),1-retire)
        phase = int(b*7.5)%11
        place(canvas,self.poses[phase],CX,CY-580*fold,1.88-1.31*pull,opacity=1-fold)
        name = self.type("picassoVideo",153,720,DARK)
        line = self.type("Turn stills into motion.",80,550,SLATE)
        reveal(canvas,name,CX,391,arrive(b,3.7,4.7)*(1-ease(b,6.88,7.32)))
        reveal(canvas,line,CX,554,arrive(b,4.43,5.52)*(1-ease(b,6.8,7.19)))
        # Paint the two side prints first, even as the center one takes the screen.
        for i in (16,18,17):
            side = i-17
            x = CX+side*((271*scale)*(1-fold)+137*fold)
            y = CY+312*scale*(1-fold)+(226+16*abs(side))*fold
            angle = -side*(6+6*fold)
            if i==17 and z:
                w,h = round(182+(W-182)*z),round(136+(H-136)*z)
                tile = photo_print(self.harbor,w,h,round(10*(1-z)),round(4*(1-z)))
                place(canvas,tile,CX,CY+(y-CY)*(1-z))
            else:
                tile = self.grid[i]
                place(canvas,shadow(256,192,14,20,55),x,y+11,.71*scale,angle,fold*(1-z))
                place(canvas,tile,x,y,.71*scale,angle,1-z)
        return canvas

    def prompt_backdrop(self,b,a):
        canvas = cover(self.harbor,(W,H),1+.095*progress(b,8,16))
        canvas = canvas.filter(ImageFilter.GaussianBlur(a*3))
        return ImageEnhance.Color(canvas).enhance(1-.31*a)

    def prompt(self,b):
        # Assemble everything in card space, then transform once. The cursor is
        # the only foreground element and leaves before the send mask opens.
        a = arrive(b,8,9.08)
        z = ease(b,14,15.21)
        press = ease(b,15,15.25)-ease(b,15.25,15.46)
        canvas = self.prompt_backdrop(b,a)
        card = Image.new("RGBA",(1392,354))
        pen = ImageDraw.Draw(card)
        pen.rounded_rectangle((0,0,1391,353),54,"white")
        text = "Make the horse run through these paintings."
        count = round(len(text)*progress(b,8.65,12.2))
        font = self.art.font(56,550,"sans")
        fade = ease(z,0,.44)
        if fade<1:
            ink = tuple(round(v+(255-v)*fade) for v in DARK)
            pen.text((57,82),text[:count],font=font,fill=ink,anchor="lm")
        if b<12.55 or 13.04<b<13.53:
            x = 62+font.getlength(text[:count])
            pen.line((x,53,x,113),self.accent,4)
        for i,tile in enumerate(self.thumbs):
            t = arrive(b,8.25+i*.18,9.04+i*.18)*(1-fade)
            x,y = 135+i*175,242+39*(1-t)
            place(card,shadow(162,114,12,9,55),x,y+4,.87+.13*t,opacity=t)
            place(card,tile,x,y,.87+.13*t,opacity=t)
        if self.prompt_command:
            place(card,self.type(self.prompt_command,33,500,SLATE,"mono",-.02),1081,253,opacity=1-ease(z,0,.37))
        bx,by = 1282,251
        scale = .9+.1*a+2.65*z
        x = CX-(bx-696)*scale*z
        y = CY-(by-177)*scale*z+185*(1-a)
        place(canvas,shadow(1392,354,54,45,105),x,y+32,scale,opacity=a)
        place(canvas,card,x,y,scale,opacity=a)
        # Draw the button at delivery resolution, not a magnified 116px bitmap.
        radius = round((58-7*press)*scale)
        button = Image.new("RGBA",(512,512))
        ink = ImageDraw.Draw(button)
        ink.ellipse((0,0,511,511),fill=self.send_color)
        ink.line((256,351,256,160),"white",30)
        ink.line((164,248,256,156,348,248),"white",30,joint="curve")
        place(canvas,button.resize((2*radius,2*radius),Image.Resampling.LANCZOS),
              x+(bx-696)*scale,y+(by-177)*scale,opacity=a)
        travel = ease(b,13.11,15.09)
        place(canvas,self.arrow,1725-722*travel,1195-601*travel-118*math.sin(math.pi*travel),
              1.12+.45*z-.17*press,opacity=travel*(1-ease(b,15.24,15.46)))
        if b>=15.4:
            r = round(1180*ease(b,15.4,15.93))
            ImageDraw.Draw(canvas).ellipse((CX-r,CY-r,CX+r,CY+r),fill=self.send_color)
        if b>15.68:
            r = round(1180*ease(b,15.68,16.22))
            mask = Image.new("L",(W,H))
            ImageDraw.Draw(mask).ellipse((CX-r,CY-r,CX+r,CY+r),fill=255)
            canvas.paste(self.rail(b),(0,0),mask)
        return canvas

    def scan(self,t):
        # A single proxy-to-shot transform for the original plate and its matte.
        x,y,span = self.assets["run6"]["mark"]
        q = self.plate.width/1000
        zoom = 1.15*(608/span/1.15)**t
        u,v = 500+(x-500)*t,273+(y-273)*t
        return self.plate.transform(SHEET,Image.Transform.AFFINE,
            (q/zoom,0,(u-540/zoom)*q,0,q/zoom,(v-304/zoom)*q),Image.Resampling.BICUBIC)

    def wipe(self,b):
        t = ease(b,20.15,22.16)
        if t==0: return self.raw
        if t==1: return self.checker
        image = self.raw.copy()
        x = round(1170*t)-45
        if x>0:
            image.paste(self.checker.crop((0,0,min(1080,x),608)),(0,0))
        pen = ImageDraw.Draw(image)
        pen.line((x,0,x,608),fill="white",width=5)
        pen.ellipse((x-39,265,x+39,343),fill=self.send_color,outline="white",width=4)
        for side in (-1,1):
            pen.line((x+8*side,293,x+19*side,304,x+8*side,315),fill="white",width=4)
        return image

    def strip_index(self,b):
        return int((b-22)*8.25)%11

    def framestrip(self,b):
        image = Image.new("RGB",SHEET,self.frame_wash)
        i = self.strip_index(b)
        for j,opacity in [(3,.08),(2,.16),(1,.26),(0,1)]:
            place(image,self.strip_poses[(i-j)%11],639-124*j,248,1.65,opacity=opacity)
        pen = ImageDraw.Draw(image)
        pen.rounded_rectangle((18,483,1062,593),26,fill=self.rail_surface)
        for n,tile in enumerate(self.chips):
            x = 80+n*92
            pen.rounded_rectangle((x-43,497,x+43,579),13,fill=self.unselected if n!=i else self.selected,
                                  outline=self.accent if n==i else None,width=4)
            place(image,tile,x,538)
        return image

    def gallop(self,b,size):
        w,h = size
        i = math.floor((b-26)*8.25+1e-6)%11
        turn = 34-4/3
        if b>=turn:
            image = Image.new("RGB",size,"black")
            d = .92-.09*ease(b,turn,34)
            place(image,self.moon,w/2,h/2,d*h/self.moon.width)
            horse = self.poses[i]
            span = .58-.21*ease(b,turn,34)
        else:
            sea = b<30
            t = progress(b,26,30) if sea else progress(b,30,turn)
            image = cover(self.sea if sea else self.stars,size,1.17,(t,.5))
            horse = self.poses[i] if sea else self.gold[i]
            span = .58+.16*(1-ease(t,0,1)) if sea else .58
        place(image,horse,w/2,h/2,h*span/320)
        return image

    def rail(self,b):
        z = ease(b,28.95,30)
        pos = sum(ease(b,n-.65,n+.65) for n in (19.5,23.5,27.5))
        speed = sum(math.sin(math.pi*progress(b,n-.65,n+.65))**2 for n in (19.5,23.5,27.5))
        canvas = self.paper.copy()
        pen = ImageDraw.Draw(canvas)
        centers = [CX+round((i-pos)*1420) for i in range(4)]
        y = round(250-315*z)
        tip = centers[0]+1420*sum(ease(b,n-1.04,n+.48) for n in (19.5,23.5,27.5))
        pen.line((centers[0],y,centers[3],y),fill=self.line_color,width=5)
        pen.line((centers[0],y,tip,y),fill=self.accent,width=5)
        for i,title in enumerate(("Source frames","Cutout","Frame by frame","The final cut")):
            x = centers[i]-(round(420*z) if i!=3 else 0)
            if not -755 < x < W+755: continue
            age = b-(17.8,21.8,25.8,28.8)[i]
            pen.ellipse((x-29,y-29,x+29,y+29),fill=self.rail_surface,outline=self.accent,width=4)
            u = ease(age,-.26,.19)
            if u:
                r = round(29*u)
                pen.ellipse((x-r,y-r,x+r,y+r),self.accent)
                if u>.6:
                    pen.line((x-12,y,x-3,y+9,x+13,y-9),"white",5,joint="curve")
            focus = 1-ease(abs(x-CX),360,910)
            place(canvas,self.type(title,86,650,self.rail_ink),x,y-105,opacity=focus*(1-ease(z,0,.32)))
            size = (round(1168+(W-1168)*z),round(657+(H-657)*z)) if i==3 else (1168,657)
            if i==3:
                image = self.gallop(b,size)
            else:
                if i==0: image = self.scan(ease(b,16.56,18.64))
                elif i==1: image = self.wipe(b)
                else: image = self.framestrip(b)
                image = image.resize(size,Image.Resampling.LANCZOS)
            cy = 640-100*z
            place(canvas,shadow(1168,657,36,37,67),x,cy+16,opacity=1-z)
            place(canvas,rounded(image,round(36*(1-z))),x,cy)
        return smear(canvas,30*speed)

    def montage(self,b):
        # Preserve the approved centers and spans. The last exposure carries
        # the same .64 iris into the lunar gallop rather than flipping the card.
        cut = int((b-34)*4)
        zoom = 1
        if cut==0:
            index = 87+round(progress(b,34,34.23)*12)
        elif cut<14:
            index = (101,106,112,117,122,126,132,137,147,73,69,65,46)[cut-1]
            if cut>=10:
                zoom = 1+(.91/.76-1)*(1-ease(b,36.5,37.5))
        elif cut<19:
            index = (575,580,585,590,595)[cut-14]
            zoom = 1+(.76/.64-1)*(1-ease(b,37.5,38.45))
        else:
            index = 600+min(21,2*int((b-38.75)*8.25))
        return cover(self.match.get(index),(W,H),zoom)

    def close(self,b):
        canvas = Image.new("RGB",(W,H),MIDNIGHT)
        # A circular matte isolates the last rim. It becomes the full stop of
        # one typeset line, centered as a unit, on the same baseline.
        start = 40.07
        collapse = ease(b,40.63,42.18)
        leave = ease(b,44.08,44.84)
        if leave<1:
            ending = self.ending
            left = (W-ending.width-self.period.width)/2
            y = CY-72*leave
            text_in = ease(b,41.88,42.54)
            alpha = text_in*(1-leave)
            place(canvas,ending,left+ending.width/2,y,opacity=alpha)
            dx,dy,period = self.dot
            x = CX+dx*collapse
            py = y+dy*collapse
            d = .52*H*(1-collapse)+period*collapse
            if collapse<1:
                size = round(d)
                moon = self.moon.resize((size,size),Image.Resampling.LANCZOS)
                place(canvas,moon,x,py)
                if b<40.66:
                    canvas = Image.blend(self.montage(start),canvas,ease(b,start,40.66))
            else:
                place(canvas,self.period,left+ending.width+self.period.width/2,y,opacity=1-leave)
        name = self.type("picassoVideo",144,690,WHITE)
        tag = self.type("A video skill for Cursor, Codex and Claude Code",48,510,(181,193,204),tracking=-.025)
        rise = ease(b,45.01,45.88)
        reveal(canvas,name,CX,CY-56*rise,arrive(b,44.65,45.54))
        reveal(canvas,tag,CX,633,arrive(b,45.13,46.13))
        return canvas

    def picture(self,frame):
        b = frame/(self.fps*BEAT)
        if b<8: return self.open(b)
        if b<16.22: return self.prompt(b)
        if b<30: return self.rail(b)
        if b<34: return self.gallop(b,(W,H))
        if b<40.07: return self.montage(b)
        return self.close(b)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--design",type=Path,default=ROOT.parent/"picassoDesign")
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--out",type=Path,default=FILMS/"picasso-launch-v3.mp4")
    args = parser.parse_args()
    render(Studio(args.design),args.out,args.preview,score)
