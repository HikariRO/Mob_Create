"""Procesamiento no generativo de parejas SPR/ACT proporcionadas.

La salida se obtiene exclusivamente de los píxeles existentes y de la geometría
ACT de entrada. No importa catálogos de personajes, buscadores, plantillas ni
motores de ilustraciones. El nombre solo identifica el archivo de salida.
"""
from pathlib import Path
import json
import numpy as np
from PIL import Image

from hikariro_toolkit import read_spr, indexed_image, parse_act, act_layer_geometry
from size_scaler import scale_pair_to_real_height, MAX_NEW_TEXTURE_DIMENSION
from animation_validator import analyze_pair
from processing_report import summarize_results
from pixel_filters import METHODS, DEFAULT_METHOD, filter_frame

AUTO_METHOD = "auto"
AUTO_BANK_METHODS = {"indexed":"scale2x","rgba":"soft"}
AUTO_LABEL = "Automático: bordes adaptativos indexados / suavizado RGBA"


def enhancement_label(method):
    if method==AUTO_METHOD:return AUTO_LABEL
    if method not in METHODS:raise ValueError("Filtro gráfico desconocido.")
    return METHODS[method]


def compare_filters(spr,act):
    """Comparación efímera de una celda visible en reposo; no escribe imágenes."""
    _,indexed,rgba,palette=read_spr(spr)
    data,info=parse_act(act)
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


def enhance_input_pair(spr,act,root,size_info,calibration,*,method=AUTO_METHOD,
                       processing_confirmed=False,overwrite=False,progress=None):
    """Filtrar solo los archivos suministrados con permiso de tratamiento."""
    if processing_confirmed is not True:
        raise ValueError("Confirma el permiso para procesar los archivos de entrada.")
    spr,act,root=Path(spr),Path(act),Path(root)
    sources={spr.resolve(),act.resolve()}
    destinations={(root/"RESULTADOS"/f"{spr.stem}.{ext}").resolve() for ext in ("spr","act")}
    if sources&destinations:
        raise ValueError("La salida no puede coincidir con un archivo de entrada.")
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
    result["graphics"]={"engine":"direct_input_raster_filters","source_only":True,
                         "new_cells_created":0,"new_poses_created":0,
                         "method":method,"label":label,"methods_by_bank":methods,"palette_preserved":True,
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


def enhance_input_batch(mobs,root,size_settings,*,method=AUTO_METHOD,
                        processing_confirmed=False,overwrite=False,progress=None):
    """Misma operación directa para el lote; no consulta referencias gráficas."""
    label=enhancement_label(method)
    results,errors=[],[]
    for spr,act in mobs:
        spr=Path(spr)
        if act is None:
            errors.append({"mob":spr.stem,"error":"Falta ACT."});continue
        if processing_confirmed is not True:
            errors.append({"mob":spr.stem,"error":"No se confirmó el permiso para procesar los archivos."});continue
        try:
            if progress:progress(f"{spr.stem}: aplicando {label}.")
            item=enhance_input_pair(spr,act,root,size_settings["sizes"][spr.stem],
                size_settings["calibration"],method=method,processing_confirmed=True,overwrite=overwrite,progress=progress)
            results.append({"mob":spr.stem,**item})
        except Exception as exc:
            errors.append({"mob":spr.stem,"error":str(exc)})
    return summarize_results(results,errors,len(mobs))
