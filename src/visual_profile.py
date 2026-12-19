"""Análisis local y deliberadamente grueso: no extrae ni conserva arte.

Se observan varios fotogramas compuestos del primer bloque ACT visible.
El motor creativo recibe únicamente categorías de color, proporción y masa;
no coordenadas anatómicas, contornos, texturas, paletas exactas ni imágenes.
"""
from __future__ import annotations

from dataclasses import dataclass
from collections import defaultdict
from statistics import median
import math
import struct

import numpy as np
from PIL import Image

from hikariro_toolkit import indexed_image, parse_act, read_spr


TONES = ("rojo", "dorado", "verde", "turquesa", "azul", "violeta", "rosa",
         "claro", "neutro", "oscuro")
SHAPES = ("ancha", "compacta", "alta")
MASSES = ("densa", "abierta")
# Límite de trabajo de una muestra; no depende del tamaño de la salida.
MAX_SAMPLE_PIXELS = 4_000_000


@dataclass(frozen=True)
class VisualProfile:
    tone: str
    shape: str
    mass: str

    def __post_init__(self):
        if self.tone not in TONES or self.shape not in SHAPES or self.mass not in MASSES:
            raise ValueError("Categorías visuales no reconocidas.")


def _compose_frame(data, info, frame, banks, palette, cache):
    layers = []
    for off in frame["layers"]:
        x,y,index,flags = struct.unpack_from("<iiiI", data, off)
        tint = tuple(data[off+16:off+20])
        if index < 0 or tint[3] == 0:
            continue
        kind = struct.unpack_from("<i",data,off+32)[0] if info["layer_size"] >= 36 else 0
        if kind not in (0,1) or index >= len(banks[kind]):
            raise ValueError("Referencia SPR no válida durante el análisis.")
        sx,sy = struct.unpack_from("<ff",data,off+20)
        if not math.isfinite(sx) or not math.isfinite(sy):
            raise ValueError("Escala ACT no válida durante el análisis.")
        if not sx or not sy:
            continue
        angle = struct.unpack_from("<i",data,off+28)[0] % 360
        key = (kind,index)
        if key not in cache:
            w,h,raw = banks[kind][index]
            if w*h > MAX_SAMPLE_PIXELS:
                raise ValueError("Celda demasiado grande para el análisis visual.")
            cache[key] = indexed_image(w,h,raw,palette) if kind == 0 else Image.frombytes("RGBA",(w,h),raw)
        im = cache[key]
        if bool(flags & 1) ^ (sx < 0):
            im = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        if sy < 0:
            im = im.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
        w,h = max(1,round(im.width*abs(sx))),max(1,round(im.height*abs(sy)))
        if w*h > MAX_SAMPLE_PIXELS or (angle and (w+h)**2 > 4*MAX_SAMPLE_PIXELS):
            raise ValueError("Capa ACT demasiado grande para el análisis visual.")
        if im.size != (w,h):
            im = im.resize((w,h),Image.Resampling.NEAREST)
        if angle:
            im = im.rotate(-angle,resample=Image.Resampling.NEAREST,expand=True)
        if tint != (255,255,255,255):
            # Multiplicar los cuatro canales, incluida opacidad, como ACT.
            im = Image.fromarray((np.asarray(im,dtype=np.uint16) * np.array(tint,dtype=np.uint16)//255).astype(np.uint8))
        left,top = x-im.width//2,y-im.height//2
        bbox = im.getchannel("A").getbbox()
        if bbox:
            layers.append((im.crop(bbox),left+bbox[0],top+bbox[1]))
    if not layers:
        return None
    left,top = min(x for _,x,y in layers),min(y for _,x,y in layers)
    right,bottom = max(x+im.width for im,x,y in layers),max(y+im.height for im,x,y in layers)
    if (right-left)*(bottom-top) > MAX_SAMPLE_PIXELS:
        raise ValueError("Composición demasiado grande para el análisis visual.")
    composed=Image.new("RGBA",(right-left,bottom-top))
    for im,x,y in layers:
        composed.alpha_composite(im,(x-left,y-top))
    return composed


def _sample(im):
    """Histograma normalizado en categorías amplias; sin colores exactos."""
    rgba = np.asarray(im.convert("RGBA"))
    mask = rgba[:,:,3] >= 96
    ys,xs = np.nonzero(mask)
    if len(xs) < 4:
        return None
    ratio = (xs.max()-xs.min()+1)/(ys.max()-ys.min()+1)
    mass = len(xs)/((xs.max()-xs.min()+1)*(ys.max()-ys.min()+1))
    hsv = np.asarray(im.convert("RGB").convert("HSV"))[mask]
    hue,saturation,value = hsv.T
    # Los contornos negros y reflejos blancos no deciden la familia cromática.
    usable = value >= 48
    if not np.any(usable):
        tones=np.zeros(len(TONES));tones[-1]=1
        return float(ratio),float(mass),tones
    hue,saturation,value=hue[usable],saturation[usable],value[usable]
    chromatic=(saturation>=48)&(value>=60)
    tones=np.zeros(len(TONES),dtype=float)
    if np.count_nonzero(chromatic) >= .22*len(hue):
        h,s,v=hue[chromatic],saturation[chromatic],value[chromatic]
        # Siete intervalos amplios. Rosa es una categoría de tono/saturación,
        # no el acento o el color exacto de una criatura existente.
        rose=((h>=219)|(h<10))&(s<180)&(v>140)
        bins=[((h<12)|(h>=244))&~rose,(h>=12)&(h<43),
              (h>=43)&(h<111),(h>=111)&(h<148),(h>=148)&(h<188),
              (h>=188)&(h<244)&~rose,rose]
        for i,b in enumerate(bins):
            tones[i]=np.count_nonzero(b)
        if tones.sum():tones/=tones.sum()
    else:
        level=float(np.median(value))
        tones[7 if level>=180 else 9 if level<95 else 8]=1
    return float(ratio),float(mass),tones


def _profile(samples):
    ratio=median(v[0] for v in samples)
    density=median(v[1] for v in samples)
    votes=np.sum([v[2] for v in samples],axis=0)
    return VisualProfile(TONES[int(np.argmax(votes))],
                         "ancha" if ratio>=1.20 else "alta" if ratio<=.78 else "compacta",
                         "densa" if density>=.62 else "abierta")


def analyze_isolated_image(image):
    """Categorías de una imagen aislada, sin conservar forma ni colores exactos."""
    sample=_sample(image)
    if sample is None:
        raise ValueError("No hay figura visible en la referencia.")
    return _profile([sample])


def analyze_visual_pair(spr,act):
    """Perfil y nº de vistas, sin almacenar imágenes ni datos por píxel.

    El primer bloque de ocho acciones con contenido se usa como referencia
    visual. Se toma hasta una muestra por dirección; primero reposo, no poses
    extremas de combate. Índices 0 y 1 representan bancos distintos.
    """
    _,indexed,rgba,palette=read_spr(spr)
    data,info=parse_act(act)
    grouped=defaultdict(list)
    for frame in info["frames"]:
        if frame["layers"]:
            grouped[frame["action"]].append(frame)
    cache={}
    for block in sorted({i//8 for i in grouped}):
        samples=[]
        for action in range(block*8,block*8+8):
            frames=grouped[action]
            # Si el primer frame es transparente, probar otros momentos
            # antes de saltar de dirección. Trabajo acotado por cada acción.
            for pos in dict.fromkeys((0,len(frames)//2,len(frames)-1)) if frames else ():
                im=_compose_frame(data,info,frames[pos],(indexed,rgba),palette,cache)
                sample=_sample(im) if im is not None else None
                if sample is not None:
                    samples.append(sample)
                    break
        if samples:
            return _profile(samples),len(samples)
    raise ValueError("El SPR/ACT no contiene vistas suficientemente visibles.")
