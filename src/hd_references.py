"""Importación local de celdas de mayor resolución propias o autorizadas.

La correspondencia de banco, índice y pose es explícita por orden de origen.
No se buscan ni se generan diseños, ni se adivinan direcciones o fotogramas.
"""
from collections import deque
from pathlib import Path
import hashlib
import math

import numpy as np
from PIL import Image, ImageSequence

from hikariro_toolkit import read_spr, _to_indices
from size_scaler import MAX_NEW_TEXTURE_DIMENSION

HD_DIRECTORY = "REFERENCIAS_HD"
MAX_REFERENCE_PIXELS = 16_000_000
MAX_REFERENCE_SIDE = 1024
MIN_MASK_IOU = 0.65
MAX_COLOR_MAE = 65.0
MAX_ASPECT_RATIO = 1.20


def _image(kind, w, h, raw, palette):
    if kind == "rgba":
        return Image.frombytes("RGBA", (w, h), raw)
    pal = np.frombuffer(palette, np.uint8).reshape(256, 4).copy()
    pal[1:, 3] = np.where(pal[1:, 3] == 0, 255, pal[1:, 3])
    pal[0, 3] = 0
    return Image.fromarray(pal[np.frombuffer(raw, np.uint8).reshape(h, w)], "RGBA")


def _bounded(image):
    w, h = image.size
    if not (0 < w <= MAX_REFERENCE_SIDE and 0 < h <= MAX_REFERENCE_SIDE):
        raise ValueError("Referencia HD: dimensión fuera del límite de 1024 px.")
    return w*h


def _load_png(path):
    with Image.open(path) as im:
        _bounded(im)
        if getattr(im, "n_frames", 1) != 1:
            raise ValueError(f"Referencia HD {path.name}: se espera una celda PNG, no una animación.")
        return im.convert("RGBA")


def _load_sources(root, stem, indexed, rgba):
    """Detecta un único formato local por nombre exacto; no busca online."""
    base = Path(root) / HD_DIRECTORY
    aliases = [base / stem, base / (stem + ".spr"), base / (stem + ".gif"), base / (stem + ".png")]
    found = [p for p in aliases if p.exists()]
    if not found:
        return None
    if len(found) != 1:
        raise ValueError(f"Referencia HD de {stem}: hay varios orígenes; deja solamente uno.")
    path = found[0]
    expected = len(indexed) + len(rgba)
    if expected == 0:
        raise ValueError("SPR sin celdas para importar referencias HD.")
    images = []
    pixels = 0
    def append(im):
        nonlocal pixels
        pixels += _bounded(im)
        if pixels > MAX_REFERENCE_PIXELS:
            raise ValueError("Referencia HD: se supera el límite total de píxeles.")
        images.append(im)
    if path == aliases[0] and path.is_dir():
        names = [f"frame_{i:03d}.png" for i in range(len(indexed))] + [f"rgba_{i:03d}.png" for i in range(len(rgba))]
        # Un juego completo de celdas evita mezclar dibujos antiguos y HD en una animación.
        pngs = {p.name for p in path.iterdir() if p.is_file() and p.suffix.lower() == ".png"}
        if pngs != set(names):
            missing = sorted(set(names) - pngs); extra = sorted(pngs - set(names))
            raise ValueError(f"Referencia HD incompleta o con celdas adicionales: faltan {len(missing)}, sobran {len(extra)}. Se conserva la salida anterior.")
        for name in names:
            append(_load_png(path/name))
    elif path.suffix == ".spr" and path.is_file():
        if path.stat().st_size > MAX_REFERENCE_PIXELS*4 + 1024*1024:
            raise ValueError("Referencia SPR HD demasiado grande.")
        _, hi, hr, hp = read_spr(path)
        if (len(hi),len(hr)) != (len(indexed),len(rgba)):
            raise ValueError("Referencia SPR HD: los conteos de ambos bancos deben coincidir con ENTRADA.")
        for kind, bank in (("indexed",hi),("rgba",hr)):
            for w,h,raw in bank:
                if w > MAX_REFERENCE_SIDE or h > MAX_REFERENCE_SIDE:
                    raise ValueError("Celda SPR HD demasiado grande.")
                append(_image(kind,w,h,raw,hp))
    elif path.suffix in (".gif", ".png") and path.is_file():
        # Un clip sin etiquetas solo puede representar un banco de celdas ya ordenado.
        if indexed and rgba:
            raise ValueError("Referencia GIF/PNG en SPR mixto: utiliza la carpeta de celdas por banco.")
        with Image.open(path) as im:
            _bounded(im)
            if getattr(im,"n_frames",1) != expected:
                raise ValueError(f"Referencia HD: {getattr(im,'n_frames',1)} imágenes para {expected} celdas SPR; no se repiten ni inventan poses.")
            for frame in ImageSequence.Iterator(im):
                append(frame.convert("RGBA"))
    else:
        raise ValueError("Origen de referencia HD no válido.")
    return path, images


def _bbox(im, threshold=128):
    return im.getchannel("A").point(lambda x: 255 if x >= threshold else 0).getbbox()


def _palette(images):
    """Paleta compartida de hasta 255 colores opacos, sin índice transparente."""
    sample = []
    exact = set()
    for im in images:
        arr = np.asarray(im)
        colors = arr[arr[:,:,3]>=128,:3]
        if len(colors):
            if len(exact)<=255:
                exact.update(map(tuple,np.unique(colors,axis=0)))
            sample.append(colors[::max(1,math.ceil(len(colors)/4096))])
    if not sample:
        colors = np.zeros((1,3), np.uint8)
    else:
        all_colors = np.concatenate(sample)
        colors = np.array(sorted(exact),np.uint8) if len(exact)<=255 else np.empty((256,3),np.uint8)
        if len(colors) > 255:
            subset = all_colors[::max(1,math.ceil(len(all_colors)/262144))]
            im=Image.fromarray(subset.reshape(1,-1,3),"RGB")
            q=im.quantize(colors=255,method=Image.Quantize.MEDIANCUT,dither=Image.Dither.NONE)
            colors=np.asarray(q.getpalette()[:765],np.uint8).reshape(-1,3)
    out=np.zeros((256,4),np.uint8)
    out[1:,3]=255
    out[1:1+min(len(colors),255),:3]=colors[:255]
    return out.tobytes()


def _align(original, reference, factor, key, kind):
    """Ajuste uniforme al centro horizontal y apoyo originales; no deforma anatomía."""
    threshold=128 if kind=="indexed" else 1
    srcbox, refbox = _bbox(original,1), _bbox(reference,threshold)
    out=Image.new("RGBA",(original.width*factor,original.height*factor))
    if srcbox is None:
        if refbox is not None:
            raise ValueError(f"{key}: la celda original vacía no puede adquirir una pose.")
        return out, 1.0, 0.0
    if refbox is None:
        raise ValueError(f"{key}: falta contenido visible en la referencia HD.")
    x0,y0,x1,y1=srcbox; rx0,ry0,rx1,ry1=refbox
    sw,sh=x1-x0,y1-y0; rw,rh=rx1-rx0,ry1-ry0
    ratio=(rw/rh)/(sw/sh)
    if max(ratio,1/ratio) > MAX_ASPECT_RATIO:
        raise ValueError(f"{key}: proporciones de la pose HD incompatibles con la entrada.")
    # Si el lienzo ya está alineado, preservar los píxeles y la posición tal cual.
    if reference.size == out.size and all(abs(a*factor-b)<=factor for a,b in zip(srcbox,refbox)):
        out=reference.copy()
    else:
        crop=reference.crop(refbox)
        scale=min(sw*factor/rw,sh*factor/rh)
        desired=(max(1,round(rw*scale)),max(1,round(rh*scale)))
        # Nunca ampliar una fuente para simular una referencia HD.
        if scale > 1.001:
            raise ValueError(f"{key}: la referencia no aporta resolución suficiente.")
        if desired != crop.size:
            # Nearest preserva pixel art binario; muestreo premultiplicado para alfa suave.
            alpha=np.asarray(crop.getchannel("A"))
            binary=bool(np.all((alpha==0)|(alpha==255)))
            crop=(crop.resize(desired,Image.Resampling.NEAREST) if binary else
                  crop.convert("RGBa").resize(desired,Image.Resampling.LANCZOS).convert("RGBA"))
        x=round((x0+x1)*factor/2-desired[0]/2); y=y1*factor-desired[1]
        out.paste(crop,(x,y))
    near=np.asarray(original.resize(out.size,Image.Resampling.NEAREST))
    hd=np.asarray(out)
    lm,hm=near[:,:,3]>0,hd[:,:,3]>=threshold
    inter=lm&hm; union=lm|hm
    iou=float(inter.sum()/max(1,union.sum()))
    mae=float(np.abs(near[inter,:3].astype(np.int16)-hd[inter,:3].astype(np.int16)).mean()) if inter.any() else 255.0
    if iou < MIN_MASK_IOU or mae > MAX_COLOR_MAE:
        raise ValueError(f"{key}: la imagen HD no coincide visualmente con la pose (silueta {iou:.0%}, color {mae:.1f}).")
    return out, iou, mae


def prepare_hd_reference(spr, root):
    """Devuelve un juego completo alineado o None si no hay referencia registrada."""
    _, indexed, rgba, palette=read_spr(spr)
    found=_load_sources(root,Path(spr).stem,indexed,rgba)
    if found is None:
        return None
    path, references=found
    originals=[(kind,i,w,h,raw,_image(kind,w,h,raw,palette)) for kind,bank in (("indexed",indexed),("rgba",rgba)) for i,(w,h,raw) in enumerate(bank)]
    # Un único factor entero en todo el SPR permite conservar la escala uniforme ACT 2.3.
    factors=[]
    for (kind,i,w,h,raw,im),ref in zip(originals,references):
        sb,rb=_bbox(im,1),_bbox(ref,128 if kind=="indexed" else 1)
        if (sb is None)!=(rb is None):
            raise ValueError(f"{kind} {i}: contenido visible diferente en la referencia HD.")
        if sb is not None:
            ratios=((rb[2]-rb[0])/(sb[2]-sb[0]),(rb[3]-rb[1])/(sb[3]-sb[1]))
            cw,ch=ref.width/w,ref.height/h
            if cw==ch and cw in (2,3,4) and all(abs(a*cw-b)<=cw for a,b in zip(sb,rb)):
                factors.append(cw)
            else:
                factors.append(min(ratios))
    limit=min(MAX_NEW_TEXTURE_DIMENSION//max(w,h) for _,_,w,h,_,_ in originals)
    # La resolución de referencia puede diferir en un píxel por antialias/muestreo.
    usable=min(factors,default=0)
    factor=min(4,limit,int(usable+0.15))
    if factor<2:
        raise ValueError("Referencia HD: todas las celdas visibles deben aportar al menos 2x y respetar el límite de textura.")
    aligned=[]; scores=[]
    for (kind,i,w,h,raw,im),ref in zip(originals,references):
        image,iou,mae=_align(im,ref,factor,f"{kind} {i}",kind)
        aligned.append(image);scores.append({"bank":kind,"index":i,"silhouette_iou":round(iou,4),"rgb_mae":round(mae,3)})
    newpal=_palette(aligned[:len(indexed)]) if indexed else palette
    queue=deque()
    for (kind,i,w,h,raw,_),im in zip(originals,aligned):
        data=_to_indices(im,newpal) if kind=="indexed" else im.tobytes()
        queue.append(((kind,w,h,hashlib.sha256(raw).digest()),(w*factor,h*factor,data)))
    def transform(kind,w,h,raw,pal):
        if not queue or pal!=palette:
            raise ValueError("SPR de entrada cambió durante el procesamiento HD.")
        expected,cell=queue.popleft()
        if (kind,w,h,hashlib.sha256(raw).digest())!=expected:
            raise ValueError("Orden de celdas SPR cambió durante el procesamiento HD.")
        return cell
    def finalize():
        if queue:
            raise ValueError("El número de celdas SPR de entrada cambió durante el procesamiento HD.")
    return {"path":str(path),"factor":factor,"palette":newpal,"transform":transform,
            "finalize":finalize,"scores":scores,"cells":len(originals)}

