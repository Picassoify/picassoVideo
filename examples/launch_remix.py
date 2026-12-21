"""Second launch edit. Reel time stays local to the original prompt and proof."""
import argparse
import math
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from picasso_launch import (Spot, ROOT, FILMS, STRIP, HARBOR, FLOWERS, DAWN, PEARL,
                            WHEEL, STARS, IRIS, glow)
from launch import (W,H,CX,CY,INK,PAPER,RED,arrive,cover,ease,place,pop,
                    progress,render,rounded,shadow)
from launch_fx import Blast, Vectors, elastic_title, smear
from launch_audio import remix


class Reaction:
    def __init__(self,art,name):
        path = art.design/"videoEssentials/memes"/(name+".mp4")
        art.sources[name] = path
        self.clip = cv2.VideoCapture(str(path))
        self.last = -1
        self.name = name

    def get(self,n):
        if self.last != n:
            if self.last+1 != n:
                self.clip.set(cv2.CAP_PROP_POS_FRAMES,n)
            ok, frame = self.clip.read()
            if not ok:
                raise ValueError(f"Missing {self.name} frame {n}")
            self.image = Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))
            self.last = n
        return self.image


class Remix(Spot):
    frames = 744
    samples = [6,18,34,52,61,67,76,82,93,102,112,124,136,142,148,158,
               178,199,214,223,238,250,264,278,289,295,303,312,330,343,357,378,
               393,406,420,434,447,448,460,488,504,519,527,536,546,559,571,578,
               584,596,615,627,639,649,664,676,685,699,713,743]

    def __init__(self,design):
        super().__init__(design)
        self.blast = Blast(design)
        self.svg = Vectors(design)
        self.wait = Reaction(self.art,"question-mark-what")
        self.dance = Reaction(self.art,"cat-meme")
        # run6 is registered to [624,263,169] on the 1000px proxy. Reuse that
        # transform for the raw scan so the reveal never swaps horses.
        plate = self.art.photo(STRIP)
        ratio = plate.width/1000
        zoom = 608/169
        self.raw = plate.transform((1080,608),Image.Transform.AFFINE,
            (ratio/zoom,0,(624-540/zoom)*ratio,0,ratio/zoom,(263-304/zoom)*ratio),
            Image.Resampling.BICUBIC)
        y,x = np.indices((608,1080))
        colors = np.array([(248,247,243),(235,233,228)],dtype=np.uint8)
        self.matte = Image.fromarray(colors[(x//40+y//40)%2])
        place(self.matte,self.poses[6],540,304,608/320)
        self.tiles = [pose.resize((83,63),Image.Resampling.LANCZOS) for pose in self.poses]

    def opening(self,f):
        if f < 55:
            canvas = glow(f)
            t = ease(f,17,36)
            elastic_title(self.art,canvas,"Introducing",CX-375*t,CY,112,f+3,weight=540)
            if f>17:
                badge = self.wordmark(True)
                b = pop(f,17,39)
                x,y = CX+291+340*(1-b),CY+245*(1-b)
                place(canvas,shadow(*badge.size,65),x,y+21,.72*b,13*(1-b))
                place(canvas,badge,x,y,.72*b,13*(1-b))
            return smear(canvas,14*math.sin(math.pi*t))
        canvas = Image.blend(glow(f),Image.new("RGB",(W,H),PAPER),ease(f,55,85))
        if f < 66:
            z = ease(f,55,66)
            place(canvas,self.type("Introducing",112,540),CX-375-170*z,CY,1-z,opacity=1-z)
            place(canvas,self.wordmark(True),CX+291+100*z,CY,.72*(1-z),-9*z,1-z)
        if f>=61:
            # Centered selector: let the last word settle before the reaction.
            travel = ease(f,59,78)
            out = ease(f,94,100)
            pos = 1+3*travel
            width = 206+156*(1-ease(f,71,80))
            opacity = arrive(f,61,73)*(1-out)
            for i,word in enumerate(("portraits","photos","paintings","cutouts","stills","sketches","memes","prints")):
                offset = i-pos
                focus = max(0,1-abs(offset))
                alpha = (focus**2+.22*max(0,1-abs(offset)/3))*opacity
                if alpha<.01:
                    continue
                tile = self.type(word,155,510,RED,"italic")
                place(canvas,tile,CX-1460*out,CY+offset*166+6,.80+.20*focus,opacity=min(1,alpha))
            for side,text in [(-1,"Make"),(1,"move.")]:
                tile = self.type(text,139,590)
                place(canvas,tile,CX+side*(width+tile.width/2)-1460*out,CY,opacity=opacity)
            canvas = smear(canvas,66*math.sin(math.pi*out))
        self.blast.paint(canvas,f-55)
        return canvas

    def question(self,f):
        canvas = Image.new("RGB",(W,H),PAPER)
        enter = pop(f,99,115)
        flip = ease(f,134,144)
        zoom = ease(f,141,154)
        for side,word in [(-1,"Wait,"),(1,"how?")]:
            ink = INK if side < 0 else RED
            tile = self.type(word,147 if side<0 else 172,580,ink,"sans" if side<0 else "italic")
            x = CX+side*(tile.width/2+36+291*enter+360*flip)
            place(canvas,tile,x+1260*(1-ease(f,95,101)),CY,1,opacity=arrive(f,96,104)*(1-flip))
        if flip<.5:
            source = self.wait.get(21+round((f-97)*.84))
        else:
            source = self.art.photo(HARBOR)
        w,h = round(568+(W-568)*zoom),round(420+(H-420)*zoom)
        surface = rounded(cover(source,(w,h)),round(27*(1-zoom)))
        # share-widget's face/back flip is a hinge, not a cross-fade.
        folded = max(1,round(abs(math.cos(flip*math.pi))*h))
        if folded != h:
            surface = surface.resize((w,folded),Image.Resampling.LANCZOS)
        if not zoom:
            place(canvas,shadow(w,folded,27,35,66),CX,CY+23,enter,8*(1-enter))
        place(canvas,surface,CX,CY,enter,8*(1-enter))
        return smear(canvas,56*(1-ease(f,96,101)))

    def cutout(self,f):
        canvas = self.raw.copy()
        t = ease(f,253,278)
        x = round(1170*t)-45
        if x>0:
            canvas.paste(self.matte.crop((0,0,min(1080,x),608)),(0,0))
        if 0 < t < 1:
            pen = ImageDraw.Draw(canvas)
            pen.line((x,0,x,608),fill="white",width=7)
            pen.ellipse((x-39,265,x+39,343),fill=RED,outline="white",width=4)
            for side in [-1,1]:
                pen.line((x+8*side,293,x+19*side,304,x+8*side,315),fill="white",width=4)
        return canvas

    def exposures(self,f):
        canvas = Image.new("RGB",(1080,608),(255,225,167))
        index = ((f-280)//2)%11
        for delay,opacity in [(3,.09),(2,.17),(1,.29),(0,1)]:
            place(canvas,self.poses[(index-delay)%11],639-124*delay,249,1.62,opacity=opacity)
        pen = ImageDraw.Draw(canvas)
        y = 538+140*(1-pop(f,289,303))
        pen.rounded_rectangle((18,y-55,1062,y+55),28,fill=(253,251,246))
        for i,tile in enumerate(self.tiles):
            x = 80+i*92
            active = i==index
            pen.rounded_rectangle((x-43,y-41,x+43,y+41),13,
                                  fill="#ffd8be" if active else "#eee8db",
                                  outline=RED if active else None,width=4)
            place(canvas,tile,x,y)
        return canvas

    def rail(self,f):
        # Elastic carousel: cards spread on acceleration, then catch up to the line.
        pos = 0
        speed = 0
        for start in (238,280,322):
            t = progress(f,start,start+22)
            pos += ease(t,0,1)+.026*math.sin(math.pi*t)**2*(2*t-1)
            speed += math.sin(math.pi*t)**4
        z = ease(f,358,378)
        dx = round(180+pos*213)
        canvas = self.paper.crop((dx,100,dx+W,100+H))
        centers = [CX+(i-pos)*(1330+speed*112) for i in range(4)]
        y = 258-337*z
        pen = ImageDraw.Draw(canvas)
        pen.line((centers[0],y,centers[-1],y),fill="#d9c0aa",width=7)
        tip = max(centers[0],min(centers[-1],CX+(f-219-pos*42)*16))
        pen.line((centers[0],y,tip,y),fill=RED,width=8)
        for i,label in enumerate(("Source frames","Cutout","Frame by frame","The final cut")):
            x = centers[i]
            if x < -720 or x>W+720:
                continue
            age = f-219-42*i
            self.svg.node(canvas,x,y,i,age-6)
            place(canvas,self.type(label,82,710),x,y-114)
            if i==0:
                image = self.motion.get(min(19,max(0,round((f-210)*.61))))
            elif i==1:
                image = self.cutout(f)
            elif i==2:
                image = self.exposures(f)
            else:
                image = self.stride(f)
            width = round(1096+(W-1096)*z)
            height = round(width*9/16)
            cy = 657-117*z
            if not z:
                place(canvas,shadow(width,height,34,39,80),x,cy+21)
            image = image.resize((width,height),Image.Resampling.LANCZOS)
            place(canvas,rounded(image,round(34*(1-z))),x,cy)
        return smear(canvas,speed*44)

    def encore(self,f):
        # Pull the last eye into a print. Flip on the downbeat to a reaction,
        # framed by the two real gallops rather than an unrelated stock scene.
        canvas = Image.new("RGB",(W,H),PAPER)
        z = ease(f,493,507)
        flip = ease(f,503,511)
        hit = pop(f,507,526)
        leave = ease(f,533,546)
        if f>504:
            self.burst(canvas,f-504,811,73)
            for i,side in enumerate((-1,1)):
                phase = (f-505)%22
                image = self.motion.get(22+22*i+phase)
                card = rounded(cover(image,(528,474)),24)
                x = CX+side*540*hit
                y = 538+82*hit+650*leave
                place(canvas,shadow(528,474,24,31,97),x,y+30,hit*(1-leave),-11*side)
                place(canvas,card,x,y,hit*(1-leave),-11*side)
        image = (self.match.get(575+f-476) if flip<.5 else
                 self.dance.get(9+round((f-507)*1.36)))
        w,h = round(W-(W-654)*z),round(H-(H-654)*z)
        card = rounded(cover(image,(w,h)),round(29*z))
        flat = max(1,round(w*abs(math.cos(math.pi*flip))))
        if flat<w:
            card = card.resize((flat,h),Image.Resampling.LANCZOS)
        y = CY-63*hit+720*leave
        if flip>=.5:
            place(canvas,shadow(flat,h,29,38,90),CX,y+30,1-leave)
        place(canvas,card,CX,y,1-leave,-7*leave)
        return canvas

    def action(self,f):
        canvas = Image.new("RGB",(W,H),PAPER)
        self.burst(canvas,f-504,811,73)
        leave = ease(f,615,640)
        for i,name in enumerate([FLOWERS,DAWN,PEARL,WHEEL,STARS,HARBOR,IRIS]):
            t = pop(f,545+2*i,562+2*i)
            k = i-3
            lift = math.exp(-((f-565-i*5)/6)**2)
            x = CX+k*182*t
            y = 301+14*k*k+(1-t)*490+1040*leave-39*lift
            angle = -k*8*t+lift*3
            place(canvas,shadow(360,408,14,27,91),x,y+19,.95*t,angle)
            place(canvas,self.print(name),x,y,.95*t,angle)
        title = self.type("Bring your own",91,610)
        word = self.type("stills.",111,500,RED,"italic")
        t = arrive(f,555,573)*(1-ease(f,614,628))
        place(canvas,title,CX-(word.width+27)/2,695+60*(1-t),opacity=t)
        place(canvas,word,CX+(title.width+27)/2,695+60*(1-t),opacity=t)
        appear = pop(f,568,588)
        press = ease(f,606,612)-ease(f,612,619)
        flip = ease(f,622,640)
        if flip<.5:
            label = Image.new("RGBA",(804,154))
            ImageDraw.Draw(label).rounded_rectangle((0,0,803,153),42,fill="white",outline="#e6dfda",width=3)
            place(label,self.type("/picasso-video",63,500,INK,"mono",-.025),332,77)
            place(label,self.svg.key(press),715,77)
        else:
            label = self.wordmark(False)
        y = 889+85*(1-appear)-349*flip
        h = max(1,round(abs(math.cos(math.pi*flip))*label.height))
        if not flip:
            place(canvas,shadow(804,154,42,25,44),CX,y+15,appear)
        place(canvas,label.resize((label.width,h),Image.Resampling.LANCZOS),CX,y,appear)
        a = ease(f,585,606)
        place(canvas,self.arrow,1590-279*a,1160-222*a,1.13-.16*press,opacity=a*(1-ease(f,615,625)))
        return canvas

    def picture(self,frame):
        if frame < 98: return self.opening(frame)
        if frame < 154: return self.question(frame)
        f = frame-28
        if f < 210: return self.prompt(f)
        if f < 378: return self.rail(f)
        if f < 493: return self.payoff(f)
        if f < 546: return self.encore(f)
        if f < 640: return self.action(f)
        return self.end(f-12)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--design",type=Path,default=ROOT.parent/"picassoDesign")
    parser.add_argument("--preview",action="store_true")
    parser.add_argument("--out",type=Path,default=FILMS/"picasso-launch-v2.mp4")
    args = parser.parse_args()
    render(Remix(args.design),args.out,args.preview,remix)
