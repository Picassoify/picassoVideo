"""Frame-locked particle, vector and kinetic type studies for the second launch cut."""
import math
from functools import lru_cache
from xml.etree import ElementTree

import cv2
import numpy as np
from PIL import Image, ImageDraw

from launch import CX, CY, INK, RED, arrive, ease, place, pop, progress


def smear(image, pixels):
    size = 2*round(pixels/2)+1
    if size <= 1:
        return image
    return Image.fromarray(cv2.blur(np.asarray(image), (size,1)))


def elastic_title(art, canvas, text, x, y, size, frame, color=INK, weight=620):
    """text-intro-animation: stagger the bounce separately from the vertical stretch."""
    font = art.font(size,weight,"sans")
    widths = [font.getlength(c)-.052*size for c in text]
    left = x-sum(widths)/2
    bounds = font.getbbox(text,anchor="ls")
    baseline = y-(bounds[1]+bounds[3])/2
    for j,(letter,width) in enumerate(zip(text,widths)):
        age = frame-j*.64
        t = arrive(age,0,10)
        if t and letter != " ":
            glyph = art.type(letter,size,weight,color)
            x0,y0,x1,y1 = font.getbbox(letter,anchor="ls")
            h = round(glyph.height*(2-t))
            tile = glyph.resize((glyph.width,h),Image.Resampling.BICUBIC)
            top = baseline+y0+size*.67*(1-pop(age,0,16))
            place(canvas,tile,left+(x0+x1)/2,top+h/2,opacity=t)
        left += width


class Blast:
    """Large staggered shock fronts, then finer smoke on a different clock."""
    def __init__(self,design):
        root = design/"videoEssentials/videoFx/pixelParticles"
        self.rings = [Image.open(root/f"explode/Explosion_(texture_{i})_JE1.png").convert("RGBA").getchannel("A")
                      for i in range(16)]
        self.ash = [Image.open(root/f"smoke/Smoke_(texture_{i})_JE1_BE1.png").convert("RGBA").getchannel("A")
                    for i in range(1,8)]
        rng = np.random.default_rng(319)
        self.smoke = rng.random((41,7))
        self.flecks = rng.random((310,7))

    def paint(self,canvas,age):
        if not 0 <= age < 43:
            return
        def stamp(mask,x,y,size,shade,alpha,angle=0):
            if angle:
                mask = mask.rotate(angle)
            ink = mask.resize((size,size),Image.Resampling.NEAREST)
            if alpha < 1:
                ink = ink.point(lambda p: round(p*alpha))
            left,top = round(x-size/2),round(y-size/2)
            canvas.paste((shade,shade,shade),(left,top,left+size,top+size),ink)
        for i,(a,b,c,d,e,g,h) in enumerate(self.smoke):
            u = (age-5*a)/(11+8*b)
            if not 0 <= u < 1:
                continue
            angle = c*math.tau
            r = (60+d*610)*(.46+.54*arrive(u,0,1))
            x,y = CX+r*math.cos(angle), CY+r*math.sin(angle)*.74
            size = round(248+g*690)
            shade = round(89+153*e)
            stamp(self.rings[int(u*16)],x,y,size,shade,1-.78*u*u,90*(i%4))
        for a,b,c,d,e,g,h in self.flecks:
            u = (age-6*a)/(17+15*b)
            if not 0 <= u < 1:
                continue
            r = (80+1070*d)*(1-(1-u)**3)
            x = CX+1.25*r*math.cos(c*math.tau)
            y = CY+.83*r*math.sin(c*math.tau)+150*u*u
            stamp(self.ash[6-int(7*u)],x,y,8*int(1+19*g**5),
                  int(240*e),1-ease(u,.29,1),90*int(h*4))


class Vectors:
    """Use only the small set of geometric primitives in the selected Design SVGs."""
    def __init__(self,design):
        self.root = design/"icons/phosphor-thin"

    @lru_cache(maxsize=8)
    def lines(self,name):
        root = ElementTree.parse(self.root/f"{name}-thin.svg").getroot()
        lines = []
        for element in root:
            tag = element.tag.split("}")[-1]
            if tag in ("polyline","polygon"):
                points = np.fromstring(element.get("points"),sep=" ").reshape(-1,2)
                if tag == "polygon":
                    points = np.vstack([points,points[0]])
            elif tag == "line":
                points = np.array([float(element.get(k)) for k in ("x1","y1","x2","y2")]).reshape(-1,2)
            elif tag == "circle":
                a = np.linspace(0,math.tau,65)
                points = np.stack([np.cos(a),np.sin(a)],axis=1)*float(element.get("r"))
                points += [float(element.get(k)) for k in ("cx","cy")]
            elif tag == "rect":
                if not element.get("stroke"):
                    continue
                x,y,w,h = [float(element.get(k)) for k in ("x","y","width","height")]
                points = np.array([(x,y),(x+w,y),(x+w,y+h),(x,y+h),(x,y)])
            else:
                raise ValueError(f"Unsupported {tag} in {name}")
            lines.append(points)
        return lines

    @lru_cache(maxsize=64)
    def icon(self,name,width,color,phase=10):
        svg = Image.new("RGBA",(256,256))
        pen = ImageDraw.Draw(svg)
        for points in self.lines(name):
            # Sample by distance for constant stroke speed, as in the SVG path study.
            lengths = np.r_[0,np.cumsum(np.linalg.norm(np.diff(points,axis=0),axis=1))]
            stop = lengths[-1]*phase/10
            tip = [np.interp(stop,lengths,coord) for coord in points.T]
            pts = [tuple(p) for p in points[lengths<stop]]+[tuple(tip)]
            if len(pts)>1:
                pen.line(pts,fill=color,width=17,joint="curve")
                for x,y in (pts[0],pts[-1]):
                    pen.ellipse((x-8,y-8,x+8,y+8),fill=color)
        return svg.resize((width,width),Image.Resampling.LANCZOS)

    def node(self,canvas,x,y,index,age):
        # SVG animated icons: each node plays once when the camera arrives.
        name = ("stack","scissors","film-strip","check")[index]
        t = ease(age,-5,3)
        size = int(39+8*t+6*math.sin(math.pi*t))
        pen = ImageDraw.Draw(canvas)
        pen.ellipse((x-size,y-size,x+size,y+size), RED if t>.5 else "white")
        if t<.5:
            place(canvas,self.icon(name,54,INK),x,y,1-2*t)
        else:
            place(canvas,self.icon("check",60,"white",round(10*arrive(age,-1,6))),x,y)

    def key(self,press):
        # a-keyboard-key-in-pure-css: a dished face, rim and compressible lower lip.
        cap = Image.new("RGBA",(126,108))
        pen = ImageDraw.Draw(cap)
        top = 4+round(12*press)
        pen.rounded_rectangle((2,4,123,105),24,fill="#b42b12")
        pen.rounded_rectangle((2,top,123,top+87),22,fill=RED,outline="#ff9065",width=2)
        place(cap,self.icon("arrow-elbow-down-left",68,"white"),64,top+41)
        return cap
