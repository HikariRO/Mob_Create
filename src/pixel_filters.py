"""Operaciones raster locales, deterministas y sin generación de contenido."""
import numpy as np
from PIL import Image

from size_scaler import MAX_NEW_TEXTURE_DIMENSION

METHODS = {"nearest":"Píxel original (2x)",
           "scale2x":"Bordes adaptativos (recomendado)",
           "soft":"Suavizado conservador"}
DEFAULT_METHOD = "scale2x"


def _double(a):
    return np.repeat(np.repeat(a,2,axis=0),2,axis=1)


def _scale2x(values):
    """Regla local E/B/D/F/H; no interpola ni inventa colores."""
    pad=np.pad(values,1,mode="edge")
    b,d,e,f,h=pad[:-2,1:-1],pad[1:-1,:-2],values,pad[1:-1,2:],pad[2:,1:-1]
    enabled=(b!=h)&(d!=f)
    out=_double(e)
    for y,x,neighbor,condition in ((0,0,d,d==b),(0,1,f,b==f),(1,0,d,d==h),(1,1,f,h==f)):
        out[y::2,x::2]=np.where(enabled&condition,neighbor,e)
    return out


def _soft_rgb(rgba):
    """Interpolar RGB premultiplicado y limitar la mezcla con el original."""
    w,h=rgba.size
    smooth=np.asarray(rgba.convert("RGBa").resize((w*2,h*2),Image.Resampling.BILINEAR).convert("RGBA"))
    near=_double(np.asarray(rgba))
    rgb=(2*near[:,:,:3].astype(np.uint16)+smooth[:,:,:3].astype(np.uint16)+1)//3
    return rgb.astype(np.uint8)


def _indexed_soft(values,palette,near):
    pal=np.frombuffer(palette,dtype=np.uint8).reshape((256,4))
    rgba=pal[values].copy()
    rgba[:,:,3]=np.where(values==0,0,255)
    target=_soft_rgb(Image.fromarray(rgba,"RGBA"))
    # Usar solamente índices opacos ya existentes en esta celda. Índice 0
    # sigue reservado para la transparencia, incluso con colores idénticos.
    used=np.unique(values[values!=0])
    if not len(used):return near.copy()
    colors=pal[used,:3].astype(np.int32)
    result=near.copy()
    flat=result.ravel()
    positions=np.flatnonzero(near.ravel()!=0)
    target=target.reshape((-1,3))
    for start in range(0,len(positions),1024):
        pos=positions[start:start+1024]
        delta=target[pos,None,:].astype(np.int32)-colors[None,:,:]
        distance=np.sum(delta*delta,axis=2)
        best=np.argmin(distance,axis=1)
        # En empates conservar el índice de origen, evita parpadeos de paleta.
        base=pal[flat[pos],:3].astype(np.int32)-target[pos].astype(np.int32)
        keep=np.sum(base*base,axis=1)<=distance[np.arange(len(pos)),best]
        flat[pos]=np.where(keep,flat[pos],used[best])
    return result


def filter_frame(kind,w,h,raw,palette,method=DEFAULT_METHOD):
    """Devuelve la misma celda a 2x; alfa exacta, ningún fotograma nuevo."""
    if method not in METHODS:raise ValueError("Filtro gráfico desconocido.")
    if w<1 or h<1 or max(w,h)*2>MAX_NEW_TEXTURE_DIMENSION:
        raise ValueError("La celda supera el límite 2x de textura.")
    if kind=="indexed":
        original=np.frombuffer(raw,np.uint8).reshape(h,w)
        near=_double(original)
        if method=="nearest":result=near
        elif method=="scale2x":
            result=_scale2x(original)
            # Mantener exactamente la silueta y los huecos transparentes.
            result=np.where((result==0)==(near==0),result,near)
        else:result=_indexed_soft(original,palette,near)
        # También conservar alfa no binario si la paleta lo contiene.
        alpha=np.frombuffer(palette,np.uint8).reshape(256,4)[:,3].copy()
        alpha[alpha==0]=255
        alpha[0]=0
        result=np.where(alpha[result]==alpha[near],result,near)
        if not np.array_equal(alpha[result],alpha[near]):raise RuntimeError("Cambió la máscara SPR indexada.")
    elif kind=="rgba":
        original=np.frombuffer(raw,np.uint8).reshape(h,w,4)
        near=_double(original)
        if method=="nearest":result=near
        elif method=="scale2x":
            # Comparación exacta de píxeles RGBA empaquetados.
            values=np.ascontiguousarray(original).view("<u4").reshape(h,w)
            result=np.ascontiguousarray(_scale2x(values)).view(np.uint8).reshape(h*2,w*2,4)
            result=np.where((result[:,:,3]==near[:,:,3])[:,:,None],result,near)
        else:
            result=near.copy()
            result[:,:,:3]=_soft_rgb(Image.fromarray(original,"RGBA"))
            result=np.where((near[:,:,3]!=0)[:,:,None],result,near)
        if not np.array_equal(result[:,:,3],near[:,:,3]):raise RuntimeError("Cambió el alfa SPR RGBA.")
    else:raise ValueError("Banco SPR desconocido.")
    return w*2,h*2,result.tobytes()
