"""Motor de pixel art original, determinista y local.

Las denominaciones de ENTRADA son identificadores/semillas, no instrucciones
para recrear un personaje. El arquetipo y la estructura temporal del ACT
se conservan; opcionalmente se reciben categorías visuales locales gruesas.
No se copian píxeles, contornos ni partes de ningún SPR. Modelo articulado de primitivas en tres coordenadas,
proyectado a ocho cámaras ortográficas y rasterizado con Pillow.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from hashlib import sha256
from pathlib import Path
import math
import random

from PIL import Image, ImageDraw

from hikariro_toolkit import parse_act
from visual_profile import VisualProfile, TONES
import organic_builders

ENGINE_VERSION = "articulated_pixel_v1"
GUIDED_ENGINE_VERSION = "organic_category_v2"
CANVAS = (192, 192)
ANCHOR = (96, 140)
TAU = math.tau
FAMILIES = {
    "quadruped": ("corredor acorazado", "perforador de basalto", "vagante de seis patas"),
    "flying": ("planeador membranoso", "polilla mecánica", "centinela de aletas"),
    "jumping": ("resorte mineral", "esporón saltarín", "cápsula bípedo"),
    "floating": ("farol abisal", "drón de anillos", "medusa de cristal"),
    "melee": ("guardián de placas", "forjado de piedra", "centinela insectoide"),
    "ranged": ("canalizador prismático", "vigía de bobinas", "chamán de armadura"),
}
# Paletas propias, independientes de nombres y personajes de otros juegos.
PALETTES = (
    ("verdigrís", (49,122,126), (232,180,83)),
    ("obsidiana", (81,85,118), (99,205,202)),
    ("cobre", (161,89,61), (105,216,186)),
    ("pizarra", (93,124,145), (230,173,104)),
    ("jade", (75,130,94), (220,164,92)),
    ("ciruela", (119,82,132), (233,172,102)),
    ("granate", (151,73,91), (126,212,191)),
    ("océano", (53,96,152), (234,165,83)),
    ("ámbar", (164,121,63), (111,193,216)),
    ("lavanda", (108,99,150), (176,224,145)),
    ("musgo", (117,137,72), (224,122,103)),
    ("hierro", (102,105,116), (245,190,88)),
)


def _mix(a, b, amount):
    return tuple(round(x+(y-x)*amount) for x,y in zip(a,b))


def _shade(color, multiplier):
    return tuple(max(0,min(255,round(value*multiplier))) for value in color)


@dataclass(frozen=True)
class CreatureDesign:
    seed: str
    variant: int
    archetype: str
    style: int
    family: str
    palette_name: str
    main: tuple
    accent: tuple
    width: float
    length: float
    height: float
    head: float
    limb: float
    crest: int
    markings: int
    eyes: int
    visual_profile: VisualProfile | None = None
    inspiration_tone: str | None = None

    def metadata(self):
        return {**asdict(self), "engine":GUIDED_ENGINE_VERSION if self.visual_profile else ENGINE_VERSION,
                "original_design":True, "external_images":False,
                "name_used_as_seed_only":True}


def make_design(identifier, archetype, variant=0, visual_profile=None, inspiration_tone=None):
    """El mismo ID, perfil y variante generan el mismo diseño entre ejecuciones."""
    if archetype not in FAMILIES:
        raise ValueError(f"Arquetipo procedural no compatible: {archetype}")
    if not isinstance(variant,int) or isinstance(variant,bool) or not 0<=variant<=999999:
        raise ValueError("La variante debe estar entre 0 y 999999.")
    if visual_profile is not None and not isinstance(visual_profile,VisualProfile):
        raise ValueError("Se esperaba un perfil visual categórico.")
    if inspiration_tone is not None and inspiration_tone not in TONES:
        raise ValueError("Tono de inspiración no reconocido.")
    engine=GUIDED_ENGINE_VERSION if visual_profile else ENGINE_VERSION
    key=f"{engine}|{str(identifier).strip().casefold()}|{archetype}|{variant}"
    if visual_profile:
        key+=f"|{visual_profile.tone}|{visual_profile.shape}|{visual_profile.mass}"
        if inspiration_tone and inspiration_tone!=visual_profile.tone:key+=f"|inspiración:{inspiration_tone}"
    seed=sha256(key.encode("utf-8")).hexdigest()
    rng=random.Random(int(seed[:16],16))
    style=rng.randrange(3)
    if visual_profile:
        palette,main,accent=rng.choice(organic_builders.PALETTES[visual_profile.tone])
        if inspiration_tone and inspiration_tone!=visual_profile.tone:
            # Un acento de una paleta propia del tono general de la web.
            _,accent,_=rng.choice(organic_builders.PALETTES[inspiration_tone])
    else:
        palette,main,accent=rng.choice(PALETTES)
    # Jitter cromático pequeño, no vinculado al nombre.
    main=tuple(max(0,min(255,c+rng.randint(-10,10))) for c in main)
    accent=tuple(max(0,min(255,c+rng.randint(-8,8))) for c in accent)
    if visual_profile:
        # Tres proporciones gruesas y masa. No se ajusta al contorno de
        # origen ni se usa su relación exacta ancho/alto.
        width,length,height={"ancha":(1.13,1.05,.94),"compacta":(1.0,1.0,1.0),
                             "alta":(.90,.90,1.15)}[visual_profile.shape]
        if visual_profile.mass=="densa":width*=1.04
        else:width*=.96
        return CreatureDesign(seed,variant,archetype,style,organic_builders.FAMILIES[archetype][style],
                              palette,main,accent,round(width*rng.uniform(.94,1.06),3),
                              round(length*rng.uniform(.94,1.06),3),round(height*rng.uniform(.95,1.05),3),
                              round(rng.uniform(.95,1.09),3),round(rng.uniform(.94,1.06),3),
                              rng.randrange(3),rng.randrange(3),2,visual_profile,inspiration_tone)
    return CreatureDesign(seed,variant,archetype,style,FAMILIES[archetype][style],palette,main,accent,
                          round(rng.uniform(.82,1.18),3),round(rng.uniform(.85,1.20),3),
                          round(rng.uniform(.86,1.12),3),round(rng.uniform(.86,1.12),3),
                          round(rng.uniform(.85,1.15),3),rng.randrange(3),rng.randrange(3),rng.choice((2,2,3)))


def infer_archetype(template_pair, classification=None, profiles=None):
    """La plantilla realmente seleccionada decide la locomoción compatible."""
    stem=Path(template_pair[0]).stem.casefold()
    if profiles is not None:
        for kind,names in profiles.get("archetypes",{}).items():
            if kind in FAMILIES and any(str(n).casefold()==stem for n in names):
                return kind
    exact={"raydric":"melee","c_raydric":"melee","randgris":"melee",
           "raydric_archer":"ranged","c_raydric_archer":"ranged","poporing":"jumping",
           "cramp":"quadruped","creamy":"flying","crystal_1":"floating","crystal_2":"floating"}
    if stem in exact:
        return exact[stem]
    kind=(classification or {}).get("archetype")
    return kind if kind in FAMILIES else "melee"


@dataclass(frozen=True)
class Pose:
    step: float = 0.0
    flap: float = 0.0
    strike: float = 0.0
    recoil: float = 0.0
    crouch: float = 0.0
    fall: float = 0.0
    idle: float = 0.0


def _pose(group, phase, kind):
    """Seis cinemáticas propias; extras son gestos neutros, no habilidades de RO."""
    t=max(0.0,min(.999999,phase))
    # Discretizar geometría (no los frames ACT): 2–4 fotogramas candidatos
    # por gesto y dirección. El movimiento de raíz se conserva por frame.
    if group==0:
        q=int(t*2)/2
        pose=Pose(idle=(1 if q==0 else -1),flap=1 if q==0 else -1,crouch=.025 if q else 0)
        lift=2*math.sin(TAU*t) if kind in {"floating","flying"} else 0
        return pose,0,lift
    if group==1:
        q=int(t*4)/4
        step=math.sin(TAU*(q+.125))
        flap=math.cos(TAU*q)
        lift=(6*max(0,math.sin(math.pi*t)) if kind=="jumping" else
              3*math.sin(TAU*t) if kind in {"flying","floating"} else 1.8*abs(math.sin(TAU*t)))
        return Pose(step=step,flap=flap,crouch=.12 if kind=="jumping" else 0),0,lift
    if group==2:
        q=min(3,int(t*4))
        strike=(-.45,.35,1,.1)[q]
        motion=10*math.sin(math.pi*t)**2-3*math.sin(TAU*t)
        return Pose(strike=strike,flap=(q%2)*2-1,crouch=.16 if q==0 else 0),motion,0
    if group==3:
        q=min(2,int(t*3))
        return Pose(recoil=(1,.55,.1)[q],crouch=.2 if q==0 else .05),-5*(1-t),0
    if group==4:
        q=min(3,int(t*4))
        return Pose(fall=(0,.35,.72,1)[q],crouch=q*.05),0,0
    q=min(3,int(t*4))
    return Pose(strike=(.0,.6,.25,0)[q],flap=(-1,1,-1,0)[q],crouch=.09),3*math.sin(math.pi*t),0


class _Scene:
    """Primitivas articuladas. x=ancho, y=avance, z=altura respecto al suelo."""
    def __init__(self, direction, pose, design):
        self.angle=direction*math.pi/4
        self.cos=math.cos(self.angle)
        self.sin=math.sin(self.angle)
        self.pose=pose
        self.design=design
        self.parts=[]
        self.main=design.main
        self.accent=design.accent
        self.dark=_mix(design.main,(29,31,43),.58)
        self.pale=_mix(design.main,design.accent,.38)
        self.shell=_mix(design.main,(216,224,215),.22)
        self.tilt=pose.fall*1.38-pose.recoil*.11-pose.strike*.09
        self.c=math.cos(self.tilt);self.s=math.sin(self.tilt)
        self.compression=1-pose.crouch

    def world(self, point):
        x,y,z=point
        z*=self.compression
        # Caída articulada alrededor de un apoyo bajo: evita un simple fade.
        pivot=7
        return x, y*self.c+(z-pivot)*self.s, pivot+(z-pivot)*self.c-y*self.s

    def project(self, point):
        x,y,z=self.world(point)
        u=x*self.cos+y*self.sin
        depth=-x*self.sin+y*self.cos
        return (round(ANCHOR[0]+u),round(ANCHOR[1]+depth*.40-z*.916),
                depth*.916+z*.40)

    def ellipse(self, center, radii, color, faceted=False, detail=True, bias=0):
        x,y,depth=self.project(center)
        rx,ry,rz=radii
        # Proyección de radios de elipsoide en dos ejes de pantalla.
        wx=max(2,round(math.hypot(rx*self.cos,ry*self.sin)))
        dy=math.hypot(rx*self.sin,ry*self.cos)
        # Al caer, altura y profundidad intercambian parte de su extensión.
        d=math.hypot(dy*self.c,rz*self.s)
        h=math.hypot(rz*self.compression*self.c,dy*self.s)
        hy=max(2,round(math.hypot(d*.40,h*.916)))
        self.parts.append((depth+bias,"ellipse",(x,y,wx,hy,color,faceted,detail)))

    def limb(self, start, end, radius, color, bias=0):
        x,y,d=self.project(start);xx,yy,dd=self.project(end)
        self.parts.append(((d+dd)/2+bias,"limb",((x,y),(xx,yy),max(2,round(radius)),color)))

    def panel(self, points, color, bias=0, vein=False):
        projected=[self.project(p) for p in points]
        depth=sum(p[2] for p in projected)/len(projected)
        self.parts.append((depth+bias,"panel",([(u,v) for u,v,_ in projected],color,vein)))

    def face(self, x, y, z, width, tall=4):
        # No dibujar una cara en la nuca: vistas posteriores son diferentes.
        if self.cos<-.16:return
        visible_sides=(-1,1) if abs(self.sin)<.82 else ((1,) if self.sin<0 else (-1,))
        for side in visible_sides:
            eye=(x+side*width,y+1,z+tall)
            self.ellipse(eye,(2.7,1.9,2.4),(36,45,54),detail=False,bias=2)
            self.ellipse((eye[0],eye[1]+1.4,eye[2]+.3),(1.6,1.0,1.4),self.accent,detail=False,bias=4)
        if self.design.eyes==3 and abs(self.sin)<.55:
            self.ellipse((x,y+1,z+tall+5),(1.8,1,1.7),self.accent,detail=False,bias=4)

    def armor(self, x,y,z,r, bias=1):
        col=self.shell if self.design.markings==0 else self.pale
        self.ellipse((x,y,z),(r,r*.73,r*.55),col,True,bias=bias)
        if self.design.markings==2:
            self.ellipse((x,y+r*.48,z+r*.24),(r*.29,r*.22,r*.21),self.accent,True,False,bias=bias+2)

    def crest(self, y,z,scale=1):
        if self.design.crest==0:
            self.panel([(-5*scale,y,z),(0,y+1,z+9*scale),(6*scale,y,z)],self.accent,vein=True)
        elif self.design.crest==1:
            for side in (-1,1):
                self.panel([(side*3,y,z),(side*10*scale,y-2,z+6*scale),(side*7,y+3,z-2)],self.shell)
        else:
            self.ellipse((0,y,z+2),(5*scale,4*scale,3*scale),self.accent,True)

    def _render_ellipse(self,d,values):
        x,y,w,h,color,faceted,detail=values
        outline=_mix(color,(13,18,29),.72)
        organic=self.design.visual_profile is not None
        shadow=_shade(color,.70 if organic else .62);base=color;light=_mix(color,(244,245,230),.26 if organic else .36)
        if faceted:
            def vertices(a,b,dx=0,dy=0):
                return [(x+dx+round(a*math.cos(math.pi/8+i*math.pi/4)),
                         y+dy+round(b*math.sin(math.pi/8+i*math.pi/4))) for i in range(8)]
            d.polygon(vertices(w,h),fill=outline)
            d.polygon(vertices(max(1,w-1),max(1,h-1)),fill=shadow)
            if w>3 and h>3:
                d.polygon(vertices(w*.78,h*.74,-1,-1),fill=base)
                if detail:
                    d.polygon([(x-w//2,y-h//2),(x,y-h+2),(x+w//2,y-h//3),(x,y-h//5)],fill=light)
        else:
            d.ellipse((x-w,y-h,x+w,y+h),fill=outline)
            d.ellipse((x-w+1,y-h+1,x+w-1,y+h-1),fill=shadow)
            if w>3 and h>3:
                d.ellipse((x-w+2,y-h+1,x+w-3,y+h-3),fill=base)
                if detail and w>=6 and h>=5:
                    d.ellipse((x-w//2,y-h//2-1,x+w//3,y-h//5),fill=light)
                    if not organic and w>=10 and h>=8:
                        d.line([(x-w//2,y-h//2),(x-w//4,y-h//2-1)],fill=_mix(light,(255,255,242),.44),width=1)
            elif w>=2 and h>=2:
                d.point((x,y),fill=base)

    def render(self):
        image=Image.new("RGBA",CANVAS,(0,0,0,0))
        d=ImageDraw.Draw(image)
        for _,kind,values in sorted(self.parts,key=lambda value:value[0]):
            if kind=="ellipse":
                self._render_ellipse(d,values)
            elif kind=="limb":
                (x,y),(xx,yy),r,color=values
                outline=_mix(color,(13,18,29),.74)
                d.line([(x,y),(xx,yy)],fill=outline,width=r*2+1)
                for a,b in [(x,y),(xx,yy)]:d.ellipse((a-r,b-r,a+r,b+r),fill=outline)
                d.line([(x,y),(xx,yy)],fill=color,width=max(1,r*2-2))
                for a,b in [(x,y),(xx,yy)]:
                    d.ellipse((a-r+1,b-r+1,a+r-1,b+r-1),fill=color)
                if r>=4:
                    d.line([(x-1,y-1),(xx-1,yy-1)],fill=_mix(color,(229,237,221),.3),width=1)
            else:
                points,color,vein=values
                outline=_mix(color,(13,18,29),.73)
                d.polygon(points,fill=color,outline=outline,width=1)
                if len(points)>=3:
                    center=(round(sum(p[0] for p in points)/len(points)),round(sum(p[1] for p in points)/len(points)))
                    d.polygon([points[0],points[1],center],fill=_mix(color,(235,239,223),.25))
                    d.line([points[0],points[1]],fill=outline,width=1)
                    if vein:d.line([points[0],center,points[-1]],fill=_shade(color,.65),width=1)
        return image


def _quadruped(s, d, p):
    w=13*d.width;length=(15 if d.style!=1 else 13)*d.length
    z=(25 if d.style==0 else 29 if d.style==1 else 19)*d.height
    leg_pairs=3 if d.style==2 else 2
    for side in (-1,1):
        for i in range(leg_pairs):
            longitudinal=(-length*.68+(length*1.36)*i/(leg_pairs-1))
            delta=p.step*(1 if (i+(side>0))%2 else -1)*6*d.limb
            hip=(side*w*.82,longitudinal,z-3)
            knee=(side*w*(1.05 if d.style==2 else .9),longitudinal+delta*.41,z*.43)
            foot=(side*w*(1.15 if d.style==2 else .86),longitudinal+delta,3+max(0,delta)*.24)
            s.limb(hip,knee,4*d.limb,s.dark)
            s.ellipse(knee,(4,4,4),s.shell,True,False)
            s.limb(knee,foot,3*d.limb,s.main)
            s.ellipse(foot,(4.5,6,3),s.dark,True)
    # Tail/proboscis is selected genetically, not from an existing creature.
    if d.style!=1:
        root=(0,-length*.88,z+1);tip=(p.step*4,-length-9,z+(11 if d.crest else 4))
        s.limb(root,tip,3.8,s.dark)
        s.panel([tip,(-4+p.step*4,tip[1]-4,tip[2]-3),(4+p.step*4,tip[1]-2,tip[2]+4)],s.accent)
    s.ellipse((0,0,z),(w,length,12*d.height),s.main,d.style!=2)
    if d.style==0:
        for y in (-10,0,10):s.armor(0,y,z+8,w*.66)
    elif d.style==1:
        s.ellipse((0,-2,z+10),(w*1.02,13,9),s.shell,True)
        s.crest(-4,z+15,1.3)
    else:
        for sign in (-1,1):
            s.armor(sign*w*.77,0,z+4,7)
    hy=length+5+p.strike*5-p.recoil*4
    hz=z+(5 if d.style==0 else 8)
    s.limb((0,length*.7,z+2),(0,hy,hz),7*d.head,s.dark)
    s.ellipse((0,hy,hz),(9*d.head,10*d.head,9*d.head),s.shell,d.style!=2)
    s.ellipse((0,hy+6,hz-3),(7*d.head,5*d.head,4*d.head),s.dark,True)
    s.face(0,hy+8,hz,5*d.head,2)
    if d.style==1:
        for side in (-1,1):
            s.panel([(side*5,hy+8,hz-4),(side*8,hy+15,hz-1),(side*2,hy+10,hz-8)],s.accent)


def _flying(s,d,p):
    z=(43 if d.style!=1 else 47)*d.height
    w=(10 if d.style!=2 else 13)*d.width
    length=(18 if d.style!=1 else 14)*d.length
    sweep=(25 if d.style==0 else 29 if d.style==1 else 22)*d.limb
    flap=p.flap*(13 if d.style!=2 else 9)
    for side in (-1,1):
        a=(side*w*.55,0,z)
        joint=(side*(w+12),-3,z+4+flap*.6)
        tip=(side*(w+sweep),-13+(p.step*4),z+7+flap)
        trailing=(side*(w+sweep*.40),-24,z+flap*.4-8)
        if d.style==1:
            for n in (-1,1):
                pts=[a,(side*(w+13),n*14,z+flap*.5),
                     (tip[0],n*19,tip[2]-3),(side*(w+12),n*6,z+flap*.3-4)]
                s.panel(pts,s.pale if n>0 else s.main,vein=True)
        else:
            s.panel([a,joint,tip,trailing,(side*w,-length*.85,z-4)],s.main,vein=True)
            s.panel([joint,tip,(side*(w+sweep*.64),-15,z+flap*.65-2)],s.accent)
        s.limb(a,joint,2.4,s.dark)
        s.limb(joint,tip,1.8,s.shell)
    s.ellipse((0,0,z),(w,length,9),s.shell,d.style!=0)
    s.ellipse((0,-length*.65,z-3),(w*.66,9,6),s.dark,True)
    for side in (-1,1):
        s.limb((side*4,-length*.5,z-5),(side*7,-length-10,z-9+p.step*3),2.6,s.dark)
    head_y=length*.8+3+p.strike*4
    s.ellipse((0,head_y,z+3),(8*d.head,8*d.head,7*d.head),s.main,d.style!=0)
    s.face(0,head_y+7,z+2,4.1,2)
    s.crest(head_y,z+8,.75)


def _jumping(s,d,p):
    w=(15 if d.style==0 else 13 if d.style==1 else 11)*d.width
    z=(28 if d.style==0 else 34 if d.style==1 else 29)*d.height
    for side in (-1,1):
        hip=(side*w*.6,0,z-9)
        knee=(side*w*.95,-5+p.step*side*3,11)
        foot=(side*w*.75,5-p.step*side*4,4)
        s.limb(hip,knee,4*d.limb,s.dark)
        s.ellipse(knee,(5,5,4),s.accent,True)
        s.limb(knee,foot,4*d.limb,s.main)
        s.ellipse(foot,(6,7,3),s.dark,True)
    s.ellipse((0,0,z),(w,w*.77,13*d.height),s.main,d.style!=1)
    if d.style==0:
        s.ellipse((0,0,z+8),(w*.8,w*.6,8),s.shell,True)
        s.crest(-3,z+15,1.0)
    elif d.style==1:
        cap_z=z+12
        s.ellipse((0,-1,cap_z),(w+5,w*.9,6),s.shell,True)
        for side in (-1,1):s.armor(side*w*.65,-2,cap_z+4,4)
        s.crest(-2,cap_z+5,.85)
    else:
        s.ellipse((0,-3,z+7),(w*.76,8,13),s.shell,True)
        s.armor(0,-3,z+15,6)
    y=w*.78+p.strike*4
    s.ellipse((0,y,z+1),(8*d.head,5,7),s.dark,True)
    s.face(0,y+4.8,z+1,4,1)


def _floating(s,d,p):
    z=41*d.height;w=(12 if d.style==0 else 15 if d.style==1 else 10)*d.width
    tendrils=3 if d.style==0 else 4 if d.style==1 else 5
    for i in range(tendrils):
        a=TAU*i/tendrils
        x=math.cos(a)*w*.67;y=math.sin(a)*w*.66
        bend=(p.flap*3+p.step*4)*math.cos(a)
        end=(x*1.35+bend,y*1.38,z-23+(i%2)*4)
        mid=(x*1.10+bend*.6,y,z-15)
        s.limb((x,y,z-5),mid,2.6,s.dark)
        s.limb(mid,end,2,s.pale)
        s.panel([end,(end[0]-3,end[1]+3,end[2]-5),(end[0]+3,end[1]-2,end[2]-3)],s.accent)
    s.ellipse((0,0,z),(w,w*.9,15*d.height),s.main,True)
    if d.style==0:
        s.ellipse((0,0,z+11),(w*.8,w*.72,6),s.shell,True)
        s.crest(-2,z+17,.7)
    elif d.style==1:
        for side in (-1,1):
            s.panel([(side*w*.55,-9,z+8),(side*(w+9),-8,z+p.flap*5),
                     (side*(w+7),6,z-4),(side*w*.65,7,z+3)],s.shell,vein=True)
        s.armor(0,0,z+8,7)
    else:
        for side in (-1,1):
            s.panel([(side*5,-3,z+9),(side*(w+5),-5,z+18),(side*8,7,z+3)],s.accent,vein=True)
        s.crest(-2,z+14,1.1)
    y=w*.85+max(0,p.strike)*3
    s.ellipse((0,y,z),(7*d.head,5,8),s.dark,True)
    s.face(0,y+4.5,z,3.8,2)


def _humanoid(s,d,p):
    h=(74 if d.style==1 else 67)*d.height
    pelvis=h*.39;shoulder=h*.72
    width=(12 if d.style==1 else 10)*d.width
    for side in (-1,1):
        stride=p.step*side*8*d.limb
        hip=(side*width*.42,0,pelvis)
        knee=(side*width*.6,stride*.6,pelvis*.55)
        foot=(side*width*.62,stride,4+max(0,stride)*.3)
        s.limb(hip,knee,5*d.limb,s.dark)
        s.ellipse(knee,(5,5,5),s.shell,True)
        s.limb(knee,foot,4*d.limb,s.main)
        s.ellipse((foot[0],foot[1]+3,foot[2]),(5,8,4),s.dark,True)
    s.ellipse((0,0,pelvis),(width*.82,7,8),s.dark,True)
    s.ellipse((0,0,shoulder-8),(width,(9 if d.style==1 else 8)*d.length,16*d.height),s.main,True)
    s.armor(0,7,shoulder-4,width*.65)
    if d.style==1:
        s.ellipse((0,-5,shoulder-4),(width*.9,8,11),s.shell,True)
    elif d.style==2:
        for side in (-1,1):
            s.panel([(side*width*.7,-4,shoulder+2),(side*(width+6),-10,shoulder+12),
                     (side*width,-10,shoulder-10)],s.pale,vein=True)
    s.ellipse((0,1,h-8),((8 if d.style!=2 else 6.5)*d.head,8*d.head,10*d.head),s.shell,True)
    s.face(0,8*d.head,h-8,4.6*d.head,1)
    s.crest(0,h+1,.75)
    for side in (-1,1):
        arm_x=side*(width+2)
        shoulder_point=(arm_x,0,shoulder)
        # Articulaciones independientes. Los canalizadores extienden ambas manos.
        thrust=p.strike*(18 if d.archetype=="ranged" else (17 if side==1 else 6))
        elbow=(arm_x+side*3,thrust*.45-p.step*side*4,shoulder-12)
        hand=(arm_x+side*2,3+thrust-p.step*side*5,shoulder-21+max(0,p.strike)*14)
        s.limb(shoulder_point,elbow,4.8*d.limb,s.dark)
        s.ellipse(shoulder_point,(7*d.width,6,6),s.shell,True)
        s.limb(elbow,hand,4.2*d.limb,s.main)
        s.ellipse(hand,(5,5,5),s.dark,True)
        if d.archetype=="ranged" and side==1:
            # Foco prismático original; se anima con la mano, sin copiar armas.
            x,y,z=hand
            s.limb((x,y-4,z-5),(x,y+7,z+4),2.8,s.dark)
            s.panel([(x-4,y+6,z+4),(x,y+9,z+12),(x+4,y+6,z+4),(x,y+5,z+1)],s.accent,vein=True)
            if p.strike>.65:
                s.ellipse((x,y+12,z+6),(4,4,4),s.accent,True,False)
        if d.archetype=="melee" and side==1:
            # Puño mineral reforzado, no arma de una plantilla.
            x,y,z=hand
            s.ellipse((x,y+2,z),(6,6,5),s.shell,True)
            s.armor(x,y+5,z+1,3.5)


_BUILDERS={"quadruped":_quadruped,"flying":_flying,"jumping":_jumping,
           "floating":_floating,"melee":_humanoid,"ranged":_humanoid}


def render_pose(design, direction, pose=None):
    if not 0<=direction<=7:
        raise ValueError("Dirección fuera del rango 0–7.")
    pose=pose or Pose()
    scene=_Scene(direction,pose,design)
    builders=organic_builders.BUILDERS if design.visual_profile else _BUILDERS
    builders[design.archetype](scene,design,pose)
    image=scene.render()
    bbox=image.getchannel("A").getbbox()
    if not bbox or bbox[0]<=0 or bbox[1]<=0 or bbox[2]>=CANVAS[0] or bbox[3]>=CANVAS[1]:
        raise RuntimeError(f"Pose procedural vacía o recortada: {design.family}, dirección {direction}.")
    # Ajustar la caída al plano del suelo sin invisibilizarla: la caja
    # inferior queda alrededor de la proyección de apoyo del modelo.
    if pose.fall>.3 and design.archetype in {"flying","floating"}:
        # Las criaturas flotantes descienden al perder sustentación.
        desired=min(CANVAS[1]-2,ANCHOR[1]+8)
        move=max(0,desired-bbox[3])
        if move:
            shifted=Image.new("RGBA",CANVAS,(0,0,0,0))
            shifted.paste(image,(0,move))
            image=shifted
    return image


class ProceduralFrames:
    """Proveedor de frames para el mismo empaquetador SPR/ACT de plantillas."""
    def __init__(self, design, template_act):
        self.design=design
        _,info=parse_act(Path(template_act))
        self.counts=Counter(frame["action"] for frame in info["frames"])
        self.actions=info["actions"]
        self.cache={}

    def __call__(self, frame):
        action=frame["action"];direction=action%8;group=action//8
        pos=frame["frame"]
        count=self.counts[action]
        phase=pos/max(1,count-1) if group in (2,3,4) else pos/max(1,count)
        pose,advance,lift=_pose(group,phase,self.design.archetype)
        key=(direction,pose)
        if key not in self.cache:
            self.cache[key]=render_pose(self.design,direction,pose)
        angle=direction*math.pi/4
        # Transferencia del movimiento de raíz al ACT, no a otra celda SPR.
        translate=(round(advance*math.sin(angle)),round(advance*math.cos(angle)*.4-lift))
        return self.cache[key],ANCHOR,translate

    def save_preview(self,path):
        # Hoja de ocho direcciones, únicamente arte nuevo.
        cell=100
        sheet=Image.new("RGBA",(cell*4,cell*2),(0,0,0,0))
        for direction in range(8):
            image=render_pose(self.design,direction,Pose())
            bbox=image.getchannel("A").getbbox()
            cropped=image.crop(bbox)
            cropped.thumbnail((cell-8,cell-8),Image.Resampling.NEAREST)
            col,row=direction%4,direction//4
            sheet.alpha_composite(cropped,(col*cell+(cell-cropped.width)//2,row*cell+(cell-cropped.height)//2))
        sheet.save(path)
