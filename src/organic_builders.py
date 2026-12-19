"""Modelos orgánicos originales a partir de categorías generales.

No reciben el sprite, el nombre del personaje ni puntos de su anatomía.
Únicamente los parámetros del diseño procedural y la pose de la plantilla.
"""
from __future__ import annotations
import math

FAMILIES = {
    "quadruped": ("briznario de mejillas", "trotador de corteza", "cavador de aletas"),
    "flying": ("ventolín de abanico", "planeador de seda", "polilla de cañaveral"),
    "jumping": ("gota de patas", "borlón saltarín", "mucílago de flecos"),
    "floating": ("nadador de cintas", "farol de arrecife", "flotador de pétalos"),
    "melee": ("nudillo silvestre", "roncador de colina", "vigía de raíces"),
    "ranged": ("silbador de esfera", "esporero errante", "lanzador de bruma"),
}

# Paletas elaboradas para las familias; el tono de la referencia selecciona
# una categoría, pero los colores secundarios y matices son independientes.
PALETTES = {
    "rojo": (("arcilla viva",(164,71,55),(241,196,98)),("granada",(145,51,70),(207,218,162))),
    "dorado": (("ocre de pradera",(178,126,56),(111,182,154)),("miel tostada",(197,146,62),(122,96,164))),
    "verde": (("helecho",(71,143,78),(223,178,99)),("oliva dulce",(103,149,65),(230,152,145))),
    "turquesa": (("estuario",(49,142,134),(238,183,120)),("menta de río",(75,171,153),(160,96,151))),
    "azul": (("azul pluvial",(71,114,172),(222,186,121)),("laguna fría",(64,139,185),(198,218,157))),
    "violeta": (("malva de bosque",(134,92,164),(237,178,111)),("amapola nocturna",(115,78,144),(156,219,196))),
    "rosa": (("coral suave",(188,100,134),(111,171,144)),("frambuesa de nieve",(179,113,159),(239,204,120))),
    "claro": (("marfil cálido",(207,192,158),(125,152,182)),("nube de lino",(184,205,202),(181,119,100))),
    "neutro": (("piedra de río",(126,137,136),(203,169,102)),("arena húmeda",(147,137,129),(111,183,174))),
    "oscuro": (("carbón violeta",(74,71,99),(185,163,105)),("corteza oscura",(85,95,89),(211,154,118))),
}


def _eye_face(s,x,y,z,w):
    # Ojos contrastados, no iris ni marcas del sprite de origen.
    s.face(x,y,z,max(2.4,w),1.5)


def _pads(s,w,length,z,p,d):
    for side in (-1,1):
        for row in (-1,1):
            stride=p.step*side*row*5*d.limb
            hip=(side*w*.65,row*length*.63,z-5)
            knee=(side*w*.88,row*length*.68+stride*.4,max(6,z*.40))
            foot=(side*w*.91,row*length*.70+stride,3+max(0,stride)*.3)
            radius=4.2*d.limb
            s.limb(hip,knee,radius,s.main)
            s.limb(knee,foot,radius*.87,s.main)
            s.ellipse(foot,(radius*1.12,radius*1.38,3),s.pale,detail=False)


def _tail(s,z,length,p,d):
    # Apéndice propio, lateral o corto. Nunca se extrae de la referencia.
    a=(0,-length*.68,z+1)
    b=(p.step*3,-length-5,z+3)
    c=(p.step*5,-length-10,z+(6 if d.style==0 else 0))
    s.limb(a,b,3.8,s.main);s.limb(b,c,2.7,s.main)
    s.ellipse(c,(4.5,4,3.5),s.accent,detail=False)


def _ears(s,y,z,w,d):
    for side in (-1,1):
        root=(side*w*.73,y-2,z+2)
        if d.style==0:
            s.ellipse((side*(w+2),y-3,z+4),(4.4,3,7),s.pale,detail=False)
        elif d.style==1:
            s.ellipse((side*(w+1),y-4,z+1),(6.3,4,4.2),s.accent,detail=False)
        else:
            s.panel([root,(side*(w+7),y-4,z+5),(side*(w+2),y+3,z-3)],s.pale,vein=True)


def quadruped(s,d,p):
    # Patas cortas y cuerpo blando; la categoría alta alarga el soporte,
    # no convierte el diseño en una silueta específica de un juego.
    w=13*d.width
    length=13*d.length
    z=((18 if d.visual_profile.mass=="densa" else 23)+(3 if d.style==1 else 0))*d.height
    _pads(s,w,length,z,p,d)
    _tail(s,z,length,p,d)
    s.ellipse((0,0,z),(w,length,12*d.height),s.main)
    # Pequeñas bandas laterales independientes (sin copiar manchas).
    for side in (-1,1):
        s.ellipse((side*w*.74,-length*.18,z+2),(3.8,7,5),s.pale,detail=False)
    hy=length*.80+3+p.strike*5-p.recoil*3
    hz=z+(3 if d.style!=1 else 5)
    hw=9.6*d.head
    _ears(s,hy,hz+2,hw,d)
    s.ellipse((0,hy,hz),(hw,hw*.90,hw*.91),s.main)
    s.ellipse((0,hy+hw*.72,hz-3),(hw*.64,5,4.2),s.pale)
    _eye_face(s,0,hy+hw*.72,hz,hw*.48)


def jumping(s,d,p):
    w=15*d.width;z=23*d.height
    for side in (-1,1):
        offset=p.step*side*4
        foot=(side*w*.67,3+offset,4+max(0,offset)*.2)
        s.limb((side*w*.55,0,z-8),foot,4.5*d.limb,s.main)
        s.ellipse(foot,(6,6,3),s.pale,detail=False)
    # Variantes redondeadas con fruncidos laterales, sin orejas/iconos copiados.
    s.ellipse((0,0,z),(w,w*.83,16*d.height),s.main)
    if d.style==0:
        for i in (-1,0,1):
            s.ellipse((i*w*.60,1,z-6),(5,8,5),s.pale,detail=False)
    elif d.style==1:
        for side in (-1,1):
            s.ellipse((side*w*.78,-3,z+1),(7,6,10),s.pale)
    else:
        for i in range(5):
            a=math.tau*i/5
            s.ellipse((math.cos(a)*w*.77,math.sin(a)*w*.76,z+5),(4,4,6),s.accent,detail=False)
    y=w*.78+p.strike*3
    s.ellipse((0,y,z-4),(w*.58,4.2,5.6),s.pale,detail=False)
    _eye_face(s,0,y+1,z+2,w*.32)


def flying(s,d,p):
    z=43*d.height;w=10*d.width;length=14*d.length
    sweep=(21 if d.style==0 else 24 if d.style==1 else 23)*d.limb
    flap=p.flap*12
    for side in (-1,1):
        root=(side*w*.5,0,z)
        joint=(side*(w+9),-1,z+3+flap*.6)
        tip=(side*(w+sweep),-6,z+8+flap)
        # Láminas propias, redondeadas por extremos superpuestos.
        s.panel([root,joint,tip,(side*(w+sweep*.74),-19,z+flap*.6-3),
                 (side*(w+5),-length-2,z-4)],s.main,vein=True)
        for i in range(3):
            part=(side*(w+sweep*(.92-i*.23)),-12-i*3,z+flap*(.9-i*.17)-2)
            # Plumas/lamelas con perfil alargado; no articulaciones metálicas.
            s.panel([(part[0]-side*5,part[1]+6,part[2]+2),(part[0]+side*3,part[1]-7,part[2]-2),
                     (part[0]+side*6,part[1]+1,part[2]+1)],s.pale if i==0 else s.main)
        s.limb(root,joint,2,s.main)
    for side in (-1,1):
        s.panel([(side*3,-length*.7,z-2),(side*10,-length-12,z-7+p.step*3),
                 (side*1,-length-8,z-10)],s.accent)
    s.ellipse((0,0,z),(w,length,9),s.main)
    s.ellipse((0,5,z-5),(w*.78,9,5),s.pale,detail=False)
    y=length*.72+p.strike*4
    s.ellipse((0,y,z+5),(8.2*d.head,7.5*d.head,8*d.head),s.main)
    s.ellipse((0,y+7,z+1),(4.3,5,3.6),s.pale,detail=False)
    _eye_face(s,0,y+6,z+5,4.1)


def floating(s,d,p):
    z=40*d.height;w=12*d.width;length=12*d.length
    # Aletas de sustentación y una cola corta, no partes reconocibles.
    for side in (-1,1):
        root=(side*w*.6,0,z)
        tip=(side*(w+8),-4,z-6+p.flap*5)
        s.panel([root,(side*(w+4),-12,z+6),tip,(side*w*.72,9,z-8)],s.pale,vein=True)
        end=(side*w*.8+p.step*3,3,z-16)
        s.limb((side*w*.5,0,z-6),end,2.8,s.main)
        s.ellipse(end,(3.6,3.6,5),s.accent,detail=False)
    s.panel([(0,-length*.7,z),(0,-length-12,z+9+p.flap*2),
             (0,-length-10,z-8+p.flap*2)],s.accent,vein=True)
    s.ellipse((0,0,z),(w,length,13*d.height),s.main)
    if d.style==1:
        s.ellipse((0,-4,z+8),(w*.78,9,7),s.pale)
    elif d.style==2:
        for side in (-1,1):
            s.ellipse((side*w*.79,-3,z+4),(3.8,7,5.4),s.accent,detail=False)
    y=length*.80+p.strike*4
    s.ellipse((0,y,z-4),(w*.65,5,5.2),s.pale)
    _eye_face(s,0,y+2,z+3,w*.37)


def biped(s,d,p):
    h=(59 if d.visual_profile.shape=="alta" else 45)*d.height
    w=(13 if d.style==1 else 11)*d.width
    pelvis=h*.34;shoulder=h*.65
    for side in (-1,1):
        stride=p.step*side*6*d.limb
        hip=(side*w*.42,0,pelvis)
        knee=(side*w*.64,stride*.55,pelvis*.55)
        foot=(side*w*.76,stride,4+max(0,stride)*.2)
        s.limb(hip,knee,4.7*d.limb,s.main)
        s.limb(knee,foot,4.3*d.limb,s.main)
        s.ellipse((foot[0],foot[1]+2,foot[2]),(5.4,7,3.3),s.pale,detail=False)
    s.ellipse((0,0,h*.49),(w,9*d.length,16*d.height),s.main)
    s.ellipse((0,7,h*.46),(w*.70,4.5,10*d.height),s.pale,detail=False)
    head_z=h-1;hw=(9.5 if d.style!=1 else 11)*d.head
    _ears(s,0,head_z,hw,d)
    s.ellipse((0,0,head_z),(hw,hw*.83,hw*.91),s.main)
    _eye_face(s,0,hw*.76,head_z,hw*.47)
    for side in (-1,1):
        arm_x=side*w*.84
        thrust=p.strike*(13 if d.archetype=="ranged" else (14 if side==1 else 5))
        origin=(arm_x,0,shoulder)
        elbow=(arm_x+side*3,thrust*.4-p.step*side*3,shoulder-7)
        hand=(arm_x+side*4,4+thrust-p.step*side*4,shoulder-11+max(0,p.strike)*7)
        s.limb(origin,elbow,4.5*d.limb,s.main)
        s.limb(elbow,hand,4.1*d.limb,s.main)
        s.ellipse(hand,(5,5,4.5),s.pale)
        # Magia genérica generada por la pose, sin armas de la plantilla.
        if d.archetype=="ranged" and side==1 and p.strike>.65:
            x,y,z=hand
            s.ellipse((x,y+5,z+5),(4.2,4.2,4.2),s.accent,detail=False)


BUILDERS={"quadruped":quadruped,"jumping":jumping,"flying":flying,"floating":floating,
          "melee":biped,"ranged":biped}
