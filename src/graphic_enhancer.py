"""Filtros 2x locales no generativos para ilustraciones/sprites de diseño propio.

No cambia la máscara alfa ni los bancos/paleta SPR. El ajuste físico se hace
con el mismo escalador ACT. Para otros recursos solo ofrece comparación en
pantalla, sin exportar una imagen regenerada.
"""
from pathlib import Path
import json
import numpy as np
from PIL import Image

from hikariro_toolkit import read_spr, indexed_image, parse_act, act_layer_geometry
from size_scaler import scale_pair_to_real_height, MAX_NEW_TEXTURE_DIMENSION
from animation_validator import analyze_pair
from processing_report import summarize_results
from visual_references import _catalogue_identity

METHODS = {"nearest":"Píxel original (2x)",
           "scale2x":"Bordes adaptativos (recomendado)",
           "soft":"Suavizado conservador"}
DEFAULT_METHOD = "scale2x"
AUTO_METHOD = "auto"
AUTO_BANK_METHODS = {"indexed":"scale2x","rgba":"soft"}
AUTO_LABEL = "Automático: bordes adaptativos indexados / suavizado RGBA"


def enhancement_label(method):
    if method==AUTO_METHOD:return AUTO_LABEL
    if method not in METHODS:raise ValueError("Filtro gráfico desconocido.")
    return METHODS[method]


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



def prepare_illustration(image):
    """Mejora automática antes del rig, solo para una referencia ya validada.

    Amplía únicamente una figura pequeña. Se compara con nearest; si no hay
    diferencias el resultado es equivalente a una ampliación normal.
    Las referencias de resolución suficiente no precisan otro escalado.
    """
    image=image.convert("RGBA")
    before=list(image.size)
    report={"method":"native_resolution","label":"Resolución nativa; sin ampliación innecesaria",
            "source_dimensions":before,"changed_pixels_vs_nearest":0,"alpha_preserved":True}
    if max(image.size)<=64:
        w,h=image.size
        raw=image.tobytes()
        nw,nh,pix=filter_frame("rgba",w,h,raw,b"",DEFAULT_METHOD)
        near=filter_frame("rgba",w,h,raw,b"","nearest")[2]
        changed=int(np.any(np.frombuffer(pix,np.uint8).reshape(-1,4)!=
                           np.frombuffer(near,np.uint8).reshape(-1,4),axis=1).sum())
        image=Image.frombytes("RGBA",(nw,nh),pix)
        report.update(method=DEFAULT_METHOD,label="Bordes adaptativos 2x antes del rig",
                      changed_pixels_vs_nearest=changed)
    report["prepared_dimensions"]=list(image.size)
    return image,report

def original_graphics_allowed(name,root):
    """La exportación es para diseños originales, no para personajes registrados."""
    if _catalogue_identity(name,root):return False
    return not any(p.stem.casefold()==name.casefold()
                   for folder in ("PLANTILLAS_MOB","PLANTILLAS_NPC") for p in (Path(root)/folder).glob("*.spr"))


def compare_filters(spr,act):
    """Comparación efímera de una celda visible en reposo; no escribe imágenes."""
    _,indexed,rgba,palette=read_spr(spr)
    data,info=parse_act(act)
    import struct
    selected=None
    for frame in info["frames"]:
        for off in frame["layers"]:
            layer=act_layer_geometry(data,info,off,(len(indexed),len(rgba)))
            n,typ=layer["index"],layer["type"]
            bank=indexed if typ==0 else rgba if typ==1 else []
            if not 0<=n<len(bank) or not data[off+19]:continue
            w,h,raw=bank[n]
            if max(w,h)*2>MAX_NEW_TEXTURE_DIMENSION:continue
            if (any(raw) if typ==0 else any(raw[3::4])):
                selected=(typ,w,h,raw,frame["action"],frame["frame"]);break
        if selected:break
    if not selected:raise ValueError("No hay celda visible compatible para comparar.")
    typ,w,h,raw,action,frame=selected
    images={}
    metrics={}
    baseline=filter_frame("indexed" if typ==0 else "rgba",w,h,raw,palette,"nearest")[2]
    base=np.frombuffer(baseline,np.uint8).reshape(h*2,w*2,-1)
    for method in METHODS:
        nw,nh,pix=filter_frame("indexed" if typ==0 else "rgba",w,h,raw,palette,method)
        images[method]=indexed_image(nw,nh,pix,palette) if typ==0 else Image.frombytes("RGBA",(nw,nh),pix)
        current=np.frombuffer(pix,np.uint8).reshape(h*2,w*2,-1)
        metrics[method]={"changed_pixels_vs_nearest":int(np.any(base!=current,axis=2).sum()),
                         "total_pixels":nw*nh}
    return {"graphic_preview":True,"mob":Path(spr).stem,"images":images,"metrics":metrics,
            "action":action,"frame":frame,"source_dimensions":[w,h]}


def enhance_original_pair(spr,act,root,size_info,calibration,*,method=AUTO_METHOD,
                          original_confirmed=False,overwrite=False,progress=None):
    """Exportar únicamente material original confirmado; no tocar ENTRADA."""
    spr,act,root=Path(spr),Path(act),Path(root)
    if not original_confirmed or not original_graphics_allowed(spr.stem,root):
        raise ValueError("La exportación de mejora gráfica está reservada a diseños originales propios.")
    label=enhancement_label(method)
    methods={kind:(AUTO_BANK_METHODS[kind] if method==AUTO_METHOD else method)
             for kind in AUTO_BANK_METHODS}
    stats={"cells":0,"changed_pixels_vs_nearest":0,"raster_pixels":0,"method_counts":{}}
    def transform(kind,w,h,raw,palette):
        chosen=methods[kind]
        nw,nh,enhanced=filter_frame(kind,w,h,raw,palette,chosen)
        stats["method_counts"][chosen]=stats["method_counts"].get(chosen,0)+1
        near=filter_frame(kind,w,h,raw,palette,"nearest")[2]
        channels=1 if kind=="indexed" else 4
        stats["cells"]+=1;stats["raster_pixels"]+=nw*nh
        stats["changed_pixels_vs_nearest"]+=int(np.any(np.frombuffer(near,np.uint8).reshape(-1,channels)!=
                                                         np.frombuffer(enhanced,np.uint8).reshape(-1,channels),axis=1).sum())
        return nw,nh,enhanced
    before_bytes=spr.stat().st_size
    result=scale_pair_to_real_height(spr,act,root,size_info["height_cm"],size_info=size_info,
        calibration=calibration,overwrite=overwrite,progress=progress,raster_transform=transform)
    result["graphics"]={"method":method,"label":label,"methods_by_bank":methods,"palette_preserved":True,
                         "opacity_mask_preserved":True,"frames_preserved":True,
                         "input_spr_bytes":before_bytes,"output_spr_bytes":Path(result["output_spr"]).stat().st_size,**stats}
    result["animation_validation"]=analyze_pair(result["output_spr"],result["output_act"])
    result["output_integrity"]={"valid":not result["animation_validation"]["invalid_sprite_references"],"issues":[]}
    result["animation_complete"]=False
    result["act_actions"]=result["scaling"]["act_actions_after"]
    result["act_frames"]=result["scaling"]["act_frames_after"]
    path=root/"PROYECTOS"/spr.stem/"MEJORA_GRAFICA.json"
    result["generation_report_path"]=str(path)
    path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    return result


def enhance_original_batch(mobs,root,size_settings,*,method=AUTO_METHOD,
                           original_confirmed=False,overwrite=False,progress=None):
    label=enhancement_label(method)
    results,errors,pending=[],[],[]
    for spr,act in mobs:
        spr=Path(spr)
        if act is None:
            errors.append({"mob":spr.stem,"error":"Falta ACT."});continue
        if not original_confirmed or not original_graphics_allowed(spr.stem,root):
            pending.append({"mob":spr.stem,"status":"requires_original_design","operation":"graphic_enhancement",
                "error":"Mejora exportable reservada a diseños originales propios.",
                "previous_output_preserved":any((Path(root)/"RESULTADOS"/f"{spr.stem}.{ext}").exists() for ext in ("spr","act"))})
            continue
        try:
            if progress:progress(f"{spr.stem}: aplicando {label}.")
            item=enhance_original_pair(spr,act,root,size_settings["sizes"][spr.stem],
                size_settings["calibration"],method=method,original_confirmed=original_confirmed,overwrite=overwrite,progress=progress)
            results.append({"mob":spr.stem,**item})
        except Exception as exc:
            errors.append({"mob":spr.stem,"error":str(exc)})
    return summarize_results(results,errors,len(mobs),pending_references=pending)
