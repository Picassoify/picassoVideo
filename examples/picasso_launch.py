"""A 22.93 second launch spot for the picasso-video skill."""

import argparse
import json
import math
import sys
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from launch import (Art, W, H, CX, CY, PAPER, INK, RED, arrive, cover, ease, place,
                    pop, progress, render, rounded, shadow)

SCRATCH = ROOT / "scratch"

def _demo_root():
    design = ROOT.parent / "picassoDesign" / "videoDemo"
    return design if design.is_dir() else SCRATCH

DEMO = _demo_root()
ARCHIVE = DEMO / "curated-archive"
FILMS = SCRATCH / "renders"
STRIP = "The-Horse-in-Motion-high-res.jpg"
STARS = "Van-Gogh---Starry-Night---Google-Art-Project.jpg"
DAWN = "Claude-Monet-Impression-soleil-levant.jpg"
HARBOR = "The-Fighting-Temeraire-JMW-Turner-National-Gallery.jpg"
PEARL = "1665-Girl-with-a-Pearl-Earring.jpg"
FLOWERS = "Sunflower.jpg"
IRIS = "Eye-iris.jpg"
WHEEL = "The-zoopraxiscope-Horse-galloping-LOC-13624980914.jpg"


class Footage:
    """Read just the active picture band of the actual exported films."""
    def __init__(self, name):
        design_film = DEMO / "renders" / f"{name}.mp4"
        self.path = design_film if design_film.is_file() else FILMS / f"{name}.mp4"
        self.cap = cv2.VideoCapture(str(self.path))
        if not self.cap.isOpened():
            raise ValueError(f"Render {self.path.name} first")
        self.index = -1

    def get(self, index):
        if index != self.index:
            if index != self.index+1:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, index)
            ok, frame = self.cap.read()
            if not ok:
                raise ValueError(f"Missing frame {index} in {self.path}")
            self.index = index
            self.image = Image.fromarray(cv2.cvtColor(frame[259:867],cv2.COLOR_BGR2RGB))
        return self.image


def mark():
    logo = Image.new("RGBA", (480,400))
    pen = ImageDraw.Draw(logo)
    for x, color in [(0,"#ffb08a"),(78,"#ff834e"),(156,RED)]:
        pen.rounded_rectangle((x+6,38,x+317,362),radius=76,fill=color)
    pen.polygon([(270,115),(270,285),(405,200)],fill="white")
    return logo.resize((180,150),Image.Resampling.LANCZOS)


def pointer():
    sprite = Image.new("RGBA",(260,310))
    pen = ImageDraw.Draw(sprite)
    pts = [(27,26),(39,242),(94,190),(146,285),(193,260),(142,168),(227,160),(27,26)]
    pen.polygon(pts,fill=INK)
    pen.line(pts,fill="white",width=12,joint="curve")
    return sprite.resize((78,93),Image.Resampling.LANCZOS)


def glow(frame):
    y,x = np.mgrid[-.55:.55:68j,-1:1:120j]
    base = np.full((68,120,3),255.,np.float32)
    for i,(dx,dy,col) in enumerate([(-.42,.12,[0,45,73]),(.32,-.04,[0,62,67]),
                                    (.44,.28,[80,32,4]),(-.25,.39,[4,8,83])]):
        px = dx+.34*math.sin(frame*.037+i*2)
        py = dy+.21*math.cos(i-frame*.041)
        v = np.exp(-((x-px)**2+(y-py)**2)*12)
        base -= v[:,:,None]*col
    return Image.fromarray(np.clip(base,0,255).astype(np.uint8)).resize((W,H),Image.Resampling.BICUBIC)


class Spot:
    frames = 688
    samples = [3,16,29,43,58,69,82,98,111,121,132,142,155,171,184,192,199,207,
               215,226,245,265,285,305,322,344,361,372,382,403,424,450,472,495,
               510,526,544,562,586,606,615,631,652,676]

    def __init__(self, design):
        self.art = Art(design, ARCHIVE)
        self.type = self.art.type
        self.logo, self.arrow = mark(), pointer()
        self.motion = Footage("in-motion")
        self.match = Footage("demo-matchcut")
        self.poses = [Image.open(DEMO / "frames/gallop" / f"pose-{i:03}.png").convert("RGBA")
                      for i in range(1,12)]
        # Credit the actual portions used below, rather than both entire reels.
        plan_file = DEMO / "renders" / "demo-plan.json"
        if not plan_file.is_file():
            plan_file = FILMS / "demo-plan.json"
        plan = json.loads(plan_file.read_text("utf8"))
        for key in ["hazel","total","flare","sun","fire","stone","compass","glass",
                    "dean","dial","time","boxers","wheel","blue","earth","moon"]:
            file = plan["assets"][key]["file"]
            self.art.sources[file] = ARCHIVE / file
        file = "Edgar-Degas---Promenade-beside-the-Sea-c.-1860-.jpg"
        self.art.sources[file] = ARCHIVE / file
        self.paper = self.halftone()
        rng = np.random.default_rng(54)
        self.confetti = rng.random((148,6))

    @lru_cache(maxsize=2)
    def wordmark(self, badge):
        name = self.type("picassoVideo", 128,770, tracking=-.065)
        w = name.width+251
        result = Image.new("RGBA",(w,234))
        if badge:
            ImageDraw.Draw(result).rounded_rectangle((0,0,w-1,233),65,"white")
        place(result,self.logo,109,117,.75)
        place(result,name,203+name.width/2,120)
        return result if badge else result.crop(result.getbbox())

    @lru_cache(maxsize=22)
    def print(self, filename, width=360, height=408):
        photo = cover(self.art.photo(filename),(width-24,height-24))
        card = Image.new("RGB",(width,height),"white")
        card.paste(photo,(12,12))
        return rounded(card,14)

    def halftone(self):
        # Print the actual contact sheet as a warm, coarse halftone behind the rail.
        plate = self.art.photo(STRIP).convert("L")
        plate = plate.crop((33,44,plate.width-44,round(plate.height*.79)))
        img = Image.new("RGB",(3000,1280),(252,246,232))
        dots = ImageDraw.Draw(img)
        values = np.array(plate.resize((250,107),Image.Resampling.LANCZOS))
        for j,row in enumerate(values):
            for i,v in enumerate(row):
                radius = 1+4.7*(1-v/255)**2
                x,y = i*12+6,j*12+6
                dots.ellipse((x-radius,y-radius,x+radius,y+radius),fill=(218,199,168))
        return img

    def intro(self, f):
        canvas = glow(f)
        if f > 57:
            canvas = Image.blend(canvas,Image.new("RGB",(W,H),PAPER),ease(f,57,70))
            self.burst(canvas,f-57,640,28)
        title = self.type("Introducing",108,540)
        badge = self.wordmark(True)
        slide = ease(f,20,37)
        start = CX-379*slide
        if f < 16:
            letters = "Introducing"
            font = self.art.font(108,540,"sans")
            widths = [font.getlength(c)-4.86 for c in letters]
            x = CX-sum(widths)/2
            for j,c in enumerate(letters):
                t = arrive(f, j*.6-2, j*.6+10)
                tile = self.type(c,108,540)
                box = font.getbbox(c,anchor="ls")
                y = CY+25+(box[1]+box[3])/2
                place(canvas,tile,x+widths[j]/2,y+55*(1-t),.8+.2*t,9*(t-1),t)
                x += widths[j]
        else:
            place(canvas,title,start,CY-110*ease(f,61,72),1,0,1-ease(f,61,70))
        if f >= 21:
            t = pop(f,21,44)
            x,y = CX+291+245*(1-t),CY+(1-t)*225
            size = .72*(1-.55*(1-t))*(1-ease(f,61,71))
            place(canvas,shadow(*badge.size,65),x,y+19,size,12*(1-t))
            place(canvas,badge,x,y,size,12*(1-t))
        return canvas

    def burst(self, canvas, age, amount, duration):
        pen = ImageDraw.Draw(canvas)
        colors = [RED,"#387ee7","#fac84c","#202122","#92c09c","#fd9c76"]
        for i,(a,b,c,d,e,g) in enumerate(self.confetti):
            t = progress(age-4*b,0,duration)
            if not 0 < t < 1:
                continue
            r = amount*(.5+c)*(1-(1-t)**3)
            x = CX+math.cos(a*math.tau)*r*1.42
            y = CY+math.sin(a*math.tau)*r+amount*(.8*t*t-.35*t)
            length = (7+d*19)*min(1,(1-t)*4)
            angle = g*6+t*(8+14*e)
            dx,dy = length*math.sin(angle),length*math.cos(angle)
            pen.line((x,y,x+dx,y+dy),colors[i%6],width=max(1,int(length*.45)))

    def promise(self,f):
        canvas = Image.new("RGB",(W,H),PAPER)
        if f<85:
            self.burst(canvas,f-57,640,28)
        words = [self.type("Turn",112,600),self.type("stills into",112,600),
                 self.type("motion.",137,500,RED,"italic")]
        widths = [words[0].width,241,words[1].width,words[2].width]
        x = CX-(sum(widths)+3*36)/2
        for j,tile in enumerate([words[0],None,words[1],words[2]]):
            t = arrive(f,69+j*4,83+j*4)
            mid = x+widths[j]/2
            if tile:
                place(canvas,tile,mid,CY+(1-t)*70,1,0,t)
            else:
                card_x = mid
            x += widths[j]+36
        z = ease(f,109,126)
        for i,filename in enumerate((PEARL,STARS,HARBOR)):
            t = pop(f,70+i*4,90+i*4)
            x = card_x+(i-1)*23+(CX-card_x-23)*z
            angle = [-13,1,10][i]*(1-z)
            if i < 2 or not z:
                photo = self.print(filename,182,149)
                place(canvas,shadow(182,149,12,12,74),x,CY+10,t,angle)
                place(canvas,photo,x,CY,t,angle)
            else:
                width, height = round(182+(W-182)*z),round(149+(H-149)*z)
                inset = round(12*(1-z))
                surface = Image.new("RGB",(width,height),"white")
                surface.paste(cover(self.art.photo(filename),(width-inset*2,height-inset*2)),(inset,inset))
                place(canvas,rounded(surface,round(14*(1-z))),x,CY,1,angle)
        return canvas

    def prompt(self, f):
        scene = cover(self.art.photo(HARBOR),(W,H),1+.13*progress(f,126,210))
        appear = pop(f,126,146)
        card = Image.new("RGBA",(1360,368))
        pen = ImageDraw.Draw(card)
        pen.rounded_rectangle((0,0,1359,367),55, "white")
        phrase = "Make the horse run through these paintings."
        count = round(progress(f,131,170)*len(phrase))
        pen.text((58,66),phrase[:count],font=self.art.font(56,550,"sans"),anchor="lm",fill=INK)
        if count < len(phrase) or f<180:
            x = 64+self.art.font(56,550,"sans").getlength(phrase[:count])
            pen.line((x,39,x,99),fill=RED,width=4)
        for i,file in enumerate([STRIP,HARBOR,STARS]):
            t = pop(f,128+4*i,143+4*i)
            tile = self.print(file,166,123)
            place(card,shadow(166,123,14,7,48),130+i*177,242,t)
            place(card,tile,130+i*177,239,t)
        place(card,self.type("/picasso-video",31,500,(98,95,91),"mono",-.025),
              1050,284,opacity=1-ease(f,173,182))
        press = ease(f,185,189)-ease(f,189,194)
        radius = 54-7*press
        bx,by = 1255,270
        pen.ellipse((bx-radius,by-radius,bx+radius,by+radius),fill=RED)
        pen.line((bx,by+22,bx,by-22),"white",7)
        pen.line((bx-19,by-3,bx,by-23,bx+19,by-3),"white",7,joint="curve")
        zoom = ease(f,173,187)
        scale = (.87+.13*appear)*(1+2.55*zoom)
        x = CX-(bx-680)*scale*zoom
        y = CY-(by-184)*scale*zoom+220*(1-appear)
        place(scene,shadow(1360,368,55,45,102),x,y+30,scale,opacity=appear)
        place(scene,card,x,y,scale,opacity=appear)
        pointer = ease(f,159,186)
        if pointer:
            px = 1740-780*pointer+85*math.sin(math.pi*pointer)
            py = 1190-650*pointer-100*math.sin(math.pi*pointer)
            place(scene,self.arrow,px+39,py+56,1.18+.55*zoom-.25*press)
        if f>=190:
            radius = round(1200*ease(f,190,205))
            ImageDraw.Draw(scene).ellipse((CX-radius,CY-radius,CX+radius,CY+radius),RED)
            if f>=196:
                radius = round(1200*ease(f,196,211))
                mask = Image.new("L",(W,H))
                ImageDraw.Draw(mask).ellipse((CX-radius,CY-radius,CX+radius,CY+radius),255)
                scene.paste(self.rail(210),(0,0),mask)
        return scene

    def stage(self,i,f):
        if i==0:
            return self.motion.get(min(19,max(0,round((f-210)*.54))))
        if i==1:
            board = Image.new("RGB",(1080,608),(248,247,243))
            pen = ImageDraw.Draw(board)
            for y in range(0,608,40):
                for x in range(y%80,1080,80):
                    pen.rectangle((x,y,x+39,y+39),fill=(235,233,228))
            place(board,self.poses[6],540,304,1.99)
            return board
        if i==2:
            board = Image.new("RGB",(1080,608),(255,225,167))
            index = ((f-280)//2)%11
            for delay,opacity in [(3,.09),(2,.17),(1,.29),(0,1)]:
                place(board,self.poses[(index-delay)%11],639-124*delay,300,1.65,opacity=opacity)
            return board
        return self.stride(f)

    def stride(self,f):
        # Carry the same exposure through the card zoom, then land each new
        # background on the first pose of the next complete stride.
        if f < 365:
            image = self.motion.get(44+((f-365)*5//6)%22)
            return cover(image,image.size,1+(.91/.58-1)*ease(f,344,364))
        if f < 392:
            return self.motion.get(22+round((f-365)*21/26))
        if f < 406:
            return self.motion.get(44+round((f-392)*21/13))
        return self.motion.get(66+round((f-406)*19/13))

    def rail(self,f):
        pos = sum(ease(f,n,n+22) for n in (238,280,322))
        z = ease(f,358,378)
        dx = round(180+pos*213)
        canvas = self.paper.crop((dx,100,dx+W,100+H))
        centers = [CX+(i-pos)*1330 for i in range(4)]
        line_y = 261-310*z
        pen = ImageDraw.Draw(canvas)
        pen.line((centers[0],line_y,centers[3],line_y),fill=(217,192,170),width=6)
        tip = CX+max(-pos*1330,min((3-pos)*1330, (f-219-pos*42)*16))
        pen.line((centers[0],line_y,tip,line_y),fill=RED,width=7)
        for i,label in enumerate(("Source frames","Cutout","Frame by frame","The final cut")):
            x = centers[i]
            if x < -635 or x>W+635:
                continue
            active = x <= tip+2
            pen.ellipse((x-23,line_y-23,x+23,line_y+23),fill=RED if active else "#cab9a3")
            if active:
                pen.line((x-10,line_y,x-2,line_y+8,x+11,line_y-8),"white",5,joint="curve")
            place(canvas,self.type(label,79,710),x,line_y-102)
            width = round(1096+(W-1096)*z)
            height = round(width*9/16)
            y = 645-105*z
            radius = round(34*(1-z))
            picture = self.stage(i,f).resize((width,height),Image.Resampling.LANCZOS)
            if not z:
                place(canvas,shadow(width,height,34,39,69),x,y+21)
            place(canvas,rounded(picture,radius),x,y)
        return canvas

    def payoff(self,f):
        zoom = 1
        if f < 420:
            image = self.stride(f)
        elif f < 424:
            # In the approved film the sun opens from .83 to .91 picture height.
            image = self.match.get(87+4*(f-420))
        elif f < 476:
            index = [101,106,112,117,122,126,132,137,147,73,69,65,46][(f-424)//4]
            image = self.match.get(index)
            if f >= 460:
                # The eclipse and pupils measure .76. Match the outgoing wheel
                # and ease back to the native size before the iris insert.
                zoom = 1+(.91/.76-1)*(1-ease(f,460,475))
        else:
            image = self.match.get(575+min(27,f-476))
            zoom = 1+(.76/.64-1)*(1-ease(f,476,489))
        picture = cover(image,(W,H),zoom)
        if f >= 493:
            z = ease(f,493,505)
            canvas = Image.new("RGB",(W,H),PAPER)
            place(canvas,rounded(picture,round(180*z)),CX,CY,1-z,7*z)
            return canvas
        return picture

    def invitation(self,f):
        canvas = Image.new("RGB",(W,H),PAPER)
        self.burst(canvas,f-501,790,95)
        leave = ease(f,591,615)
        for i,name in enumerate([FLOWERS,DAWN,PEARL,WHEEL,STARS,HARBOR,IRIS]):
            t = pop(f,507+3*i,534+3*i)
            k = i-3
            x = CX+k*192*t
            lift = math.exp(-((f-542-i*6)/7)**2)
            y = 381+16*k*k+(1-t)*500+980*leave-54*lift
            angle = -k*8*t+lift*4
            place(canvas,shadow(360,408,14,27,91),x,y+20,t,angle)
            place(canvas,self.print(name),x,y,t,angle)
        a = self.type("Bring your own",99,610)
        b = self.type("stills.",122,500,RED,"italic")
        t = arrive(f,528,547)*(1-ease(f,589,604))
        place(canvas,a,CX-(b.width+25)/2,832+60*(1-t),1,0,t)
        place(canvas,b,CX+(a.width+25)/2,832+60*(1-t),1,0,t)
        return canvas

    def end(self,f):
        canvas = Image.new("RGB",(W,H),PAPER)
        t = pop(f,609,634)
        z = arrive(f,628,646)
        place(canvas,self.wordmark(False),CX,CY-48*z,.88+.12*t,opacity=t)
        sub = self.type("A video skill for Cursor, Codex and Claude Code",42,540,(80,78,75),tracking=-.025)
        place(canvas,sub,CX,622+40*(1-z),1,0,z)
        return canvas

    def picture(self,f):
        if f < 70: return self.intro(f)
        if f < 126: return self.promise(f)
        if f < 210: return self.prompt(f)
        if f < 378: return self.rail(f)
        if f < 504: return self.payoff(f)
        if f < 612: return self.invitation(f)
        return self.end(f)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--design",type=Path,default=ROOT.parent/"picassoDesign")
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--out",type=Path,default=FILMS/"picasso-launch.mp4")
    args = parser.parse_args()
    from launch_audio import mix
    render(Spot(args.design),args.out,args.preview,mix)
