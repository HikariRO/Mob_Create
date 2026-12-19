# -*- coding: utf-8 -*-
"""Escalado de tamaño físico sin reconstruir ni multiplicar frames SPR/ACT."""
from __future__ import annotations

import json
import math
import struct
import tempfile
from pathlib import Path
from PIL import Image

from hikariro_toolkit import read_spr, write_spr, parse_act, scale_act


DEFAULT_BASE_HEIGHT_CM = 170.0
DEFAULT_GENERATED_SCALE = 2.0


def _scale_indexed_frame(width, height, pixels, factor):
    """Escala índices de paleta por nearest-neighbour sin alterar la paleta."""
    image = Image.frombytes("P", (width, height), pixels)
    new_size = (max(1, round(width * factor)), max(1, round(height * factor)))
    if max(new_size) > 2048:
        raise ValueError(f"El escalado superaría 2048 px ({new_size[0]}x{new_size[1]}).")
    resized = image.resize(new_size, Image.Resampling.NEAREST)
    return resized.width, resized.height, resized.tobytes()


def _scale_rgba_frame(width, height, pixels, factor):
    image = Image.frombytes("RGBA", (width, height), pixels)
    new_size = (max(1, round(width * factor)), max(1, round(height * factor)))
    if max(new_size) > 2048:
        raise ValueError(f"El escalado superaría 2048 px ({new_size[0]}x{new_size[1]}).")
    resized = image.resize(new_size, Image.Resampling.NEAREST)
    return resized.width, resized.height, resized.tobytes()


def scale_pair_to_real_height(
    spr_path,
    act_path,
    root,
    target_height_cm,
    base_height_cm=DEFAULT_BASE_HEIGHT_CM,
    size_info=None,
    progress=None,
    output_name=None,
    overwrite=False,
):
    """Escala cada celda SPR una sola vez y conserva íntegra la estructura ACT.

    No rasteriza las acciones del ACT para volver a construir un SPR: los índices
    SPR referenciados, el número de imágenes, las acciones, los frames por acción,
    intervalos, eventos, capas y anclajes permanecen intactos.
    """
    target_height_cm = float(target_height_cm)
    base_height_cm = float(base_height_cm)
    if not 1 <= target_height_cm <= 3000:
        raise ValueError("La altura del mob debe estar entre 1 y 3000 cm.")
    if not 50 <= base_height_cm <= 250:
        raise ValueError("La altura base de la escala debe estar entre 50 y 250 cm.")

    root = Path(root).resolve()
    spr_path, act_path = Path(spr_path), Path(act_path)
    if not spr_path.is_file() or not act_path.is_file():
        raise FileNotFoundError("Falta el SPR o el ACT de entrada.")

    factor = DEFAULT_GENERATED_SCALE * target_height_cm / base_height_cm
    if not 0.1 <= factor <= 32:
        raise ValueError(f"El factor calculado ({factor:.3f}x) queda fuera del rango seguro 0,1–32x.")
    # El límite efectivo se aplica a cada celda SPR (máximo 2048 px).
    # No bloquear por un factor fijo: mobs grandes como Onix pueden necesitar >8x.

    version, indexed, rgba, palette = read_spr(spr_path)
    act_data, act_info = parse_act(act_path)
    if progress:
        progress(f"SPR original: {len(indexed)} frames indexados + {len(rgba)} RGBA; escalando cada uno una sola vez.")
        progress(f"ACT original: {act_info['actions']} acciones y {len(act_info['frames'])} frames de animación.")

    scaled_indexed = [_scale_indexed_frame(w, h, pixels, factor) for w, h, pixels in indexed]
    scaled_rgba = [_scale_rgba_frame(w, h, pixels, factor) for w, h, pixels in rgba]
    scaled_act = scale_act(act_data, act_info, factor)

    output = root / "RESULTADOS"
    output.mkdir(parents=True, exist_ok=True)
    name = Path(output_name).stem if output_name else spr_path.stem
    out_spr, out_act = output / f"{name}.spr", output / f"{name}.act"
    if not overwrite and (out_spr.exists() or out_act.exists()):
        raise FileExistsError(f"Ya existe una salida llamada {name} en RESULTADOS.")
    with tempfile.TemporaryDirectory(prefix="hikariro_real_size_") as temporary:
        temp = Path(temporary)
        temp_spr, temp_act = temp / out_spr.name, temp / out_act.name
        write_spr(temp_spr, version, scaled_indexed, scaled_rgba, palette)
        temp_act.write_bytes(scaled_act)
        # Validación: mismos conteos, referencias SPR válidas y mismos índices ACT.
        out_version, check_indexed, check_rgba, _ = read_spr(temp_spr)
        _, check_info = parse_act(temp_act)
        if out_version != version or len(check_indexed) != len(indexed) or len(check_rgba) != len(rgba):
            raise RuntimeError("La validación SPR ha detectado cambios en el número de imágenes.")
        if check_info["actions"] != act_info["actions"] or len(check_info["frames"]) != len(act_info["frames"]):
            raise RuntimeError("La validación ACT ha detectado cambios en acciones o fotogramas.")
        if any((new[0], new[1]) != (max(1, round(old[0] * factor)), max(1, round(old[1] * factor)))
               for old, new in zip(indexed, check_indexed)):
            raise RuntimeError("Las dimensiones escaladas del SPR no coinciden con el factor calculado.")
        if not overwrite and (out_spr.exists() or out_act.exists()):
            raise FileExistsError(f"La salida {name} ya existe.")
        temp_spr.replace(out_spr)
        temp_act.replace(out_act)

    report = {
        "new_mob": name,
        "output_spr": str(out_spr),
        "output_act": str(out_act),
        "scaling": {
            "method": "direct_spr_frame_scaling_preserve_act",
            "target_height_cm": target_height_cm,
            "base_height_cm": base_height_cm,
            "factor": round(factor, 6),
            "generated_base_scale": DEFAULT_GENERATED_SCALE,
            "size_lookup": size_info or {},
            "formula": "factor = 2.0 * target_height_cm / 170.0",
            "spr_indexed_frames_before": len(indexed),
            "spr_indexed_frames_after": len(check_indexed),
            "spr_rgba_frames_before": len(rgba),
            "spr_rgba_frames_after": len(check_rgba),
            "act_actions_before": act_info["actions"],
            "act_actions_after": check_info["actions"],
            "act_frames_before": len(act_info["frames"]),
            "act_frames_after": len(check_info["frames"]),
            "act_intervals_preserved": True,
            "act_layers_and_anchors_preserved": True,
        },
        "note": "Escalado directo de celdas SPR; no se reconstruyen ni duplican los fotogramas de animación.",
    }
    project = root / "PROYECTOS" / spr_path.stem
    project.mkdir(parents=True, exist_ok=True)
    (project / "ESCALADO_TAMANO_REAL.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if progress:
        progress(f"Completado: {len(check_indexed) + len(check_rgba)} imágenes SPR; {len(check_info['frames'])} frames ACT conservados.")
    return report
