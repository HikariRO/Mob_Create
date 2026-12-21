"""Procesamiento no generativo de parejas SPR/ACT proporcionadas.

La salida se obtiene de los píxeles de entrada o de celdas HD propias/autorizadas
registradas localmente, y de la geometría ACT de entrada. No importa catálogos de personajes, buscadores, plantillas ni
motores de ilustraciones. El nombre identifica la referencia local y la salida.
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
from hd_references import prepare_hd_reference, _image, HD_DIRECTORY
from local_superres import prepare_local_ai

AUTO_METHOD = "auto"
AUTO_BANK_METHODS = {"indexed":"scale2x","rgba":"soft"}
AUTO_LABEL = "Mejora automática local (HD / IA / filtros)"
HD_LABEL = "Referencia HD propia/autorizada · mismas celdas y ACT"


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
    """Priorizar las celdas HD locales registradas; conservar el ACT de entrada."""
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
    hd=prepare_hd_reference(spr,root) if method==AUTO_METHOD else None
    ai,ai_report=None,{"status":"not_requested"}
    if method==AUTO_METHOD and not hd:
        ai,ai_report=prepare_local_ai(spr,root)
    if hd:
        label=HD_LABEL
        methods={kind:"hd_reference" for kind in AUTO_BANK_METHODS}
        if progress:progress(f"{spr.stem}: referencia HD local compatible ({hd['factor']}x, {hd['cells']} celdas).")
    elif ai:
        label=f"IA local: {ai_report['model']} · {ai_report['backend']}"
        methods=ai["methods"]
        if progress:progress(f"{spr.stem}: {label} ({ai['factor']}x).")
    elif method==AUTO_METHOD:
        label="Filtros locales (Scale2x / suavizado)"
        if progress:progress(f"{spr.stem}: solo filtros locales; {ai_report.get('reason','IA no disponible')}.")
    prepared=hd or ai
    stats={"cells":0,"changed_pixels_vs_nearest":0,"raster_pixels":0,"method_counts":{},"opacity_mask_preserved":True}
    def transform(kind,w,h,raw,palette):
        chosen=methods[kind]
        if prepared:
            nw,nh,enhanced=prepared["transform"](kind,w,h,raw,palette)
            # Comparar colores efectivos, no números de índices de dos paletas diferentes.
            before=np.asarray(_image(kind,w,h,raw,palette).resize((nw,nh),Image.Resampling.NEAREST))
            after=np.asarray(_image(kind,nw,nh,enhanced,prepared["palette"]))
            stats["opacity_mask_preserved"] &= bool(np.array_equal(before[:,:,3],after[:,:,3]))
            different=np.any(before!=after,axis=2)&((before[:,:,3]>0)|(after[:,:,3]>0))
        else:
            nw,nh,enhanced=filter_frame(kind,w,h,raw,palette,chosen)
            near=filter_frame(kind,w,h,raw,palette,"nearest")[2]
            channels=1 if kind=="indexed" else 4
            different=np.any(np.frombuffer(near,np.uint8).reshape(-1,channels)!=
                             np.frombuffer(enhanced,np.uint8).reshape(-1,channels),axis=1)
        stats["method_counts"][chosen]=stats["method_counts"].get(chosen,0)+1
        stats["cells"]+=1;stats["raster_pixels"]+=nw*nh
        stats["changed_pixels_vs_nearest"]+=int(different.sum())
        return nw,nh,enhanced
    before_bytes=spr.stat().st_size
    reference_options=({"raster_factor_requested":prepared["factor"],"raster_palette":prepared["palette"],
                        "raster_finalize":prepared["finalize"]} if prepared else {})
    result=scale_pair_to_real_height(spr,act,root,size_info["height_cm"],size_info=size_info,
        calibration=calibration,overwrite=overwrite,progress=progress,raster_transform=transform,**reference_options)
    result["graphics"]={"engine":"matched_hd_reference" if hd else ("local_superresolution" if ai else "direct_input_raster_filters"),"source_only":not bool(hd),
                         "reference_status":"used" if hd else ("not_found" if method==AUTO_METHOD else "not_requested"),
                         "reference_path":hd["path"] if hd else None,
                         "reference_authorization_confirmed":bool(hd),
                         "reference_alignment":hd["scores"] if hd else [],
                         "local_ai":ai_report,
                         "new_cells_created":0,"new_poses_created":0,
                         "method":method,"label":label,"methods_by_bank":methods,
                         "palette_preserved":result["scaling"]["palette_preserved"],"frames_preserved":True,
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
