"""Superresolución local de celdas entregadas; no crea poses ni consulta Internet."""
from pathlib import Path
import hashlib
import os
import platform
import time
from functools import lru_cache

import numpy as np
from PIL import Image

from hikariro_toolkit import read_spr, encode_rle
from pixel_filters import filter_frame, _scale2x
from size_scaler import MAX_NEW_TEXTURE_DIMENSION

MODEL_DIR = "MODELOS_IA"
# Los pesos son locales y se comprueba su integridad antes de cargarlos.
HASHES = {
    "ESPCN_x2.pb": "59f77351e1d7c0057bf6fe088b4a8a07e42c468c8c8aebb674a6b4ea1823221d",
    "ESPCN_x4.pb": "e403f06309229cf36009cd8fb0da032ba7643fae9f15cf94fe562e8edf8fef47",
    "pixel_shape_model.npz": "9862dce0031712dc5fffea555657679d8694f959bb4e010280a788c35f944aa2",
}
# Presupuesto conservador: el lote procesa una pareja cada vez.
MAX_PREPARED_BYTES = 64 * 1024 * 1024


def _available_memory():
    try:
        if os.name == "nt":
            import ctypes
            class Memory(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                    (name, ctypes.c_ulonglong) for name in
                    ("total", "available", "page", "page_available", "virtual", "virtual_available", "extended")]
            m = Memory()
            m.length = ctypes.sizeof(m)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                return int(m.available)
        else:
            return int(os.sysconf("SC_AVPHYS_PAGES")) * int(os.sysconf("SC_PAGE_SIZE"))
    except (AttributeError, OSError, ValueError):
        pass
    return None


def hardware_profile():
    cores = os.cpu_count() or 1
    memory = _available_memory()
    return {"platform": platform.system(), "architecture": platform.machine(),
            "logical_cpus": cores, "available_ram_mib": memory // (1024*1024) if memory is not None else None,
            "cpu_threads": max(1, min(4, cores // 2 or 1))}


def _verified(path):
    if hashlib.sha256(path.read_bytes()).hexdigest() != HASHES[path.name]:
        raise ValueError(f"Pesos locales no verificados: {path.name}")
    return path


@lru_cache(maxsize=2)
def _load_pixel(path):
    with np.load(_verified(path), allow_pickle=False) as archive:
        return {key: archive[key] for key in archive.files}


def patch_keys(a):
    """Codificar vecindad 3x3 por igualdad de colores, no por identidad RGB."""
    pad = np.pad(a, 1, mode="edge")
    win = np.lib.stride_tricks.sliding_window_view(pad, (3, 3)).reshape(-1, 9)
    canon = np.zeros_like(win)
    reps = np.zeros_like(win)
    nxt = np.ones(len(win), np.uint8)
    for j in range(9):
        val = win[:, j]
        prev = np.zeros(len(win), np.uint8)
        for k in range(j):
            prev = np.where((val == win[:, k]) & (val != 0), canon[:, k], prev)
        fresh = (val != 0) & (prev == 0)
        canon[:, j] = np.where(fresh, nxt, prev)
        reps[fresh, nxt[fresh] - 1] = val[fresh]
        nxt += fresh
    keys = (canon.astype(np.uint64) << (4*np.arange(9, dtype=np.uint64))).sum(1)
    return keys, canon, win, reps


def _nearest(a, factor):
    return np.repeat(np.repeat(a, factor, axis=0), factor, axis=1)


def learned_indices(a, factor, model, alpha):
    """Modelo estadístico entrenado; solo elige índices presentes en el entorno."""
    keys, _, win, reps = patch_keys(a)
    ks = model[f"keys{factor}"]
    ix = np.minimum(np.searchsorted(ks, keys), len(ks)-1)
    match = (ks[ix] == keys) & (model[f"count{factor}"][ix] >= 12)
    pred = model[f"pred{factor}"][ix]
    conf = model[f"conf{factor}"][ix] >= 140  # 55 %; desconocidos => Scale2x
    near = _nearest(a, factor)
    base = _scale2x(a)
    if factor == 4:
        base = _scale2x(base)
    base = np.where(alpha[base] == alpha[near], base, near)
    h, w = a.shape
    patch = base.reshape(h, factor, w, factor).transpose(0, 2, 1, 3).reshape(-1, factor*factor)
    p = np.take_along_axis(np.concatenate((np.zeros((len(win), 1), np.uint8), reps), axis=1), pred, axis=1)
    ok = match[:, None] & conf & (alpha[p] == alpha[patch])
    patch = np.where(ok, p, patch)
    return patch.reshape(h, w, factor, factor).transpose(0, 2, 1, 3).reshape(h*factor, w*factor)


def _smooth(a):
    """Degradados continuos: no aplicar una red fotográfica a pixel art plano."""
    mask = a[:, :, 3] >= 200
    if mask.sum() < 24 or len(np.unique(a[mask, :3], axis=0)) < 24:
        return False
    rgb = a[:, :, :3].astype(np.int16)
    d = np.concatenate([
        np.abs(np.diff(rgb, axis=0)).mean(2)[mask[1:] & mask[:-1]],
        np.abs(np.diff(rgb, axis=1)).mean(2)[mask[:, 1:] & mask[:, :-1]],
    ])
    return len(d) >= 16 and float(d.mean()) <= 15 and float((d > 20).mean()) <= .35


def _filled_rgb(cv, a):
    rgb = a[:, :, :3].copy()
    mask = a[:, :, 3] > 0
    if mask.any() and not mask.all():
        _, labels = cv.distanceTransformWithLabels((~mask).astype(np.uint8),
                     cv.DIST_L2, 5, labelType=cv.DIST_LABEL_PIXEL)
        lut = np.zeros((int(labels.max())+1, 3), np.uint8)
        lut[labels[mask]] = rgb[mask]
        rgb[~mask] = lut[labels[~mask]]
    return rgb


def _network(path, factor, backend, target):
    import cv2 as cv
    net = cv.dnn_superres.DnnSuperResImpl_create()
    net.readModel(str(path))
    net.setModel("espcn", factor)
    net.setPreferableBackend(backend)
    net.setPreferableTarget(target)
    return net


def _neural_rgb(net, a, factor):
    import cv2 as cv
    pad = 8
    rgb = _filled_rgb(cv, a)
    x = np.pad(rgb, ((pad, pad), (pad, pad), (0, 0)), mode="edge")
    out = net.upsample(x[:, :, ::-1].copy())[:, :, ::-1]
    out = out[pad*factor:-pad*factor, pad*factor:-pad*factor]
    near = _nearest(a, factor)
    if out.shape != near[:, :, :3].shape or out.dtype != np.uint8:
        raise ValueError("Salida ESPCN incompatible")
    result = near.copy()
    result[:, :, :3] = np.where(near[:, :, 3:4] != 0, out, near[:, :, :3])
    # La media al reducir de nuevo debe conservar los colores de entrada.
    visible = a[:, :, 3] > 0
    if visible.any():
        reduced = cv.resize(result[:, :, :3], (a.shape[1], a.shape[0]), interpolation=cv.INTER_AREA)
        error = np.abs(reduced[visible].astype(np.int16) - a[visible, :3])
        if float(error.mean()) > 12 or float(np.quantile(error, .95)) > 40:
            raise ValueError("ESPCN no conserva suficientemente el color de entrada")
    return result


@lru_cache(maxsize=4)
def _select_network(path, factor, threads):
    """Probar CPU y destinos realmente disponibles; nunca elegir por marca de GPU."""
    import cv2 as cv
    _verified(path)
    y, x = np.mgrid[:48, :48]
    rgb = np.stack((x*5, y*5, (x+y)*2), axis=2).astype(np.uint8)
    image = np.dstack((rgb, np.full((48, 48), 255, np.uint8)))
    candidates = [("CPU", cv.dnn.DNN_BACKEND_OPENCV, cv.dnn.DNN_TARGET_CPU)]
    for name, backend_name, target_name in (
        ("CUDA", "DNN_BACKEND_CUDA", "DNN_TARGET_CUDA"),
        ("OpenCL", "DNN_BACKEND_OPENCV", "DNN_TARGET_OPENCL"),
    ):
        backend, target = getattr(cv.dnn, backend_name, None), getattr(cv.dnn, target_name, None)
        if backend is not None and target is not None:
            try:
                if target in cv.dnn.getAvailableTargets(backend):
                    candidates.append((name, backend, target))
            except Exception:
                pass
    old_threads = cv.getNumThreads()
    tests, selected, baseline, best = [], None, None, float("inf")
    try:
        cv.setNumThreads(threads)
        for name, backend, target in candidates:
            try:
                net = _network(path, factor, backend, target)
                first = _neural_rgb(net, image, factor)  # warm-up + control numérico
                if baseline is None:
                    if name != "CPU":
                        raise ValueError("Falta resultado CPU de control")
                    baseline = first
                elif np.max(np.abs(first.astype(np.int16)-baseline.astype(np.int16))) > 3:
                    raise ValueError("Resultado incompatible con CPU")
                times = []
                for _ in range(3):
                    start = time.perf_counter()
                    _neural_rgb(net, image, factor)
                    times.append(time.perf_counter()-start)
                elapsed = float(np.median(times))
                tests.append({"target": name, "milliseconds": round(elapsed*1000, 3), "valid": True})
                # No preferir un acelerador por una diferencia de ruido pequeña.
                if selected is None or elapsed < best*.85:
                    selected, best = (net, name), elapsed
            except Exception as exc:
                tests.append({"target": name, "valid": False, "reason": str(exc)[:240]})
    finally:
        cv.setNumThreads(old_threads)
    if selected is None:
        raise RuntimeError("Ningún destino ESPCN ejecutó la prueba")
    return selected[0], selected[1], tests


def _classic(kind, w, h, raw, palette, factor):
    nw, nh, pix = filter_frame(kind, w, h, raw, palette, "scale2x" if kind == "indexed" else "soft")
    if factor == 2:
        return nw, nh, pix
    return filter_frame(kind, nw, nh, pix, palette, "nearest")


def prepare_local_ai(spr, root):
    """Preparar una pareja antes de exportar. Cualquier fallo => filtros existentes."""
    profile = hardware_profile()
    report = {"status": "fallback", "hardware": profile, "model": None, "cells": 0}
    model_root = Path(root) / MODEL_DIR
    if not model_root.is_dir():
        report["reason"] = "No se encontró la carpeta de modelos locales"
        return None, report
    try:
        version, indexed, rgba, palette = read_spr(spr)
        banks = indexed + rgba
        maxdim = max((max(w, h) for w, h, _ in banks), default=0)
        factor = 4 if maxdim <= 16 else 2
        if not banks or maxdim*factor > MAX_NEW_TEXTURE_DIMENSION:
            raise ValueError("Dimensiones fuera del presupuesto de textura IA")
        budget = sum(w*h*factor*factor for w,h,_ in indexed) + sum(w*h*4*factor*factor for w,h,_ in rgba)
        ram = profile["available_ram_mib"]
        if budget > MAX_PREPARED_BYTES or (ram is not None and budget*4 > ram*1024*1024//4):
            raise ValueError("Memoria insuficiente para preparar la pareja con IA")
        model = _load_pixel(model_root/"pixel_shape_model.npz") if indexed else None
        alpha = np.frombuffer(palette, np.uint8).reshape(256,4)[:,3].copy() if indexed else None
        if indexed:
            alpha[alpha == 0] = 255
            alpha[0] = 0
        # Un único tratamiento por banco: no alternar filtros entre poses.
        rgba_arrays = [np.frombuffer(raw,np.uint8).reshape(h,w,4) for w,h,raw in rgba]
        visible = [a for a in rgba_arrays if a[:,:,3].any()]
        use_neural = bool(visible) and all(_smooth(a) for a in visible)
        neural = None
        if use_neural:
            try:
                neural, target, tests = _select_network(model_root/f"ESPCN_x{factor}.pb", factor, profile["cpu_threads"])
                report.update(neural_target=target, hardware_trials=tests)
            except Exception as exc:
                report["neural_fallback"] = str(exc)[:240]
        # Cache solo durante la pareja: una celda distinta se calcula una sola vez.
        prepared, queue = {}, []
        methods = {"indexed": "scale2x", "rgba": "soft"}
        if indexed:
            methods["indexed"] = "pixel_model"
        if neural is not None:
            import cv2 as cv
            def prepare_neural(net):
                outputs = {}
                old = cv.getNumThreads()
                try:
                    cv.setNumThreads(profile["cpu_threads"])
                    for w,h,raw in rgba:
                        key=("rgba",w,h,raw)
                        if key not in outputs:
                            result=_neural_rgb(net,np.frombuffer(raw,np.uint8).reshape(h,w,4),factor)
                            outputs[key]=(w*factor,h*factor,result.tobytes())
                finally:
                    cv.setNumThreads(old)
                return outputs
            try:
                prepared.update(prepare_neural(neural))
            except Exception as exc:
                report["neural_fallback"] = str(exc)[:240]
                if report["neural_target"] != "CPU":
                    try:
                        cpu = _network(_verified(model_root/f"ESPCN_x{factor}.pb"),factor,
                                       cv.dnn.DNN_BACKEND_OPENCV,cv.dnn.DNN_TARGET_CPU)
                        prepared.update(prepare_neural(cpu))
                        report["neural_target"]="CPU"
                    except Exception as cpu_exc:
                        report["neural_fallback"] = str(cpu_exc)[:240]
                        neural=None
                else:
                    neural=None
            if neural is not None:
                methods["rgba"] = "espcn"
        for kind, bank in (("indexed", indexed), ("rgba", rgba)):
            for w,h,raw in bank:
                key = (kind,w,h,raw)
                if key not in prepared:
                    if kind == "indexed":
                        a = np.frombuffer(raw,np.uint8).reshape(h,w)
                        output = learned_indices(a,factor,model,alpha).tobytes()
                        if version == 0x0201 and len(encode_rle(output)) > 65535:
                            raise ValueError("Resultado IA excede el presupuesto RLE de SPR 2.1")
                        p = (w*factor,h*factor,output)
                    else:
                        p = _classic(kind,w,h,raw,palette,factor)
                    prepared[key] = p
                queue.append((key,prepared[key]))
        # Si no se aplicó ningún modelo, usar exactamente la vía clásica 2x.
        if not indexed and neural is None:
            report["reason"] = report.get("neural_fallback","RGBA sin degradados adecuados para ESPCN")
            return None, report
        ai_cells = len(indexed) + (len(rgba) if neural is not None else 0)
        changed = sum(p[2] != _classic(*key, palette, factor)[2] for key,p in prepared.items()
                       if methods[key[0]] in ("pixel_model","espcn"))
        if changed == 0:
            report["reason"] = "Los modelos no aportaron cambios sobre los filtros"
            return None, report
        cursor = 0
        def transform(kind,w,h,raw,pal):
            nonlocal cursor
            if pal != palette or cursor >= len(queue) or queue[cursor][0] != (kind,w,h,raw):
                raise ValueError("La fuente cambió durante la preparación IA")
            value = queue[cursor][1]
            cursor += 1
            return value
        def finalize():
            if cursor != len(queue):
                raise ValueError("No se consumieron todas las celdas IA")
        report.update(status="used", model=" + ".join(v for k,v in methods.items() if v in ("pixel_model","espcn")),
                      cells=ai_cells, distinct_cells_changed_vs_filters=changed, factor=factor,
                      backend=("CPU + " + report["neural_target"] if indexed and neural is not None and report["neural_target"]!="CPU"
                               else report.get("neural_target","CPU")))
        return {"factor":factor,"palette":palette,"transform":transform,"finalize":finalize,"methods":methods}, report
    except Exception as exc:
        report["reason"] = str(exc)[:240]
        return None, report
