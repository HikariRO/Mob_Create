# -*- coding: utf-8 -*-
"""Escalado de tamaño físico sin reconstruir ni multiplicar frames SPR/ACT."""
from __future__ import annotations

import json
import math
import struct
import tempfile
from statistics import median
from pathlib import Path
from PIL import Image

from hikariro_toolkit import read_spr, write_spr, parse_act, scale_act


# Calibración del catálogo original de 151 Pokémon:
# Diglett mide 20 cm; el Pidgeotto anterior ocupa 26,5 px de mediana visible
# tras el escalado histórico 2 * 110 / 170 de sus celdas y ACT originales.
DEFAULT_MIN_HEIGHT_CM = 20.0
DEFAULT_REFERENCE_VISIBLE_HEIGHT_PX = 26.5
CALIBRATION_FILE = "ESCALA_TAMANO_REAL.json"


def load_real_size_calibration(root):
    """Una sola referencia física y visual para todo el proyecto, no por lote."""
    path = Path(root) / CALIBRATION_FILE
    values = {
        "reference_min_height_cm": DEFAULT_MIN_HEIGHT_CM,
        "reference_visible_height_px": DEFAULT_REFERENCE_VISIBLE_HEIGHT_PX,
    }
    if path.is_file():
        with path.open(encoding="utf-8-sig") as file:
            config = json.load(file)
        for key in values:
            values[key] = float(config[key])
    return _validate_calibration(values)


def _validate_calibration(values):
    values = {key: float(values[key]) for key in ("reference_min_height_cm", "reference_visible_height_px")}
    for key, value in values.items():
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"Referencia de tamaño real no válida: {key} = {value}.")
    return values


def measure_visible_height(indexed, rgba, act_data, act_info):
    """Mediana de la altura opaca compuesta de las direcciones de reposo.

    Se mide la silueta, no el lienzo ni la distancia al suelo. Los índices
    0–7 son el bloque de referencia de los mobs de este proyecto. Si no
    contienen figuras visibles, se usa el primer bloque con contenido.
    Se tienen en cuenta la posición, el espejo, el tipo SPR, la escala y
    la rotación de cada capa ACT, sin modificar ni crear celdas de salida.
    """
    masks = {}
    boxes = {}
    heights_by_action = {}
    # Si hay varias capas, la extensión vertical es la unión de sus áreas
    # visibles, conservando el centro de cada celda en la posición ACT.
    for frame in act_info["frames"]:
        action = frame["action"]
        block = action // 8
        if heights_by_action and block > min(heights_by_action) // 8:
            break
        bounds = []
        for offset in frame["layers"]:
            _, y, sprite_index, flags = struct.unpack_from("<iiiI", act_data, offset)
            if sprite_index < 0 or act_data[offset + 19] == 0:
                continue
            sprite_type = (struct.unpack_from("<i", act_data, offset + 32)[0]
                           if act_info["layer_size"] >= 36 else 0)
            if sprite_type not in (0, 1):
                raise ValueError(f"Tipo SPR no válido en ACT: {sprite_type}.")
            bank = indexed if sprite_type == 0 else rgba
            if sprite_index >= len(bank):
                raise ValueError(f"Referencia SPR fuera de rango: {sprite_type}:{sprite_index}.")
            scale_x, scale_y = struct.unpack_from("<ff", act_data, offset + 20)
            rotation = struct.unpack_from("<i", act_data, offset + 28)[0] % 360
            if not math.isfinite(scale_x) or not math.isfinite(scale_y):
                raise ValueError("Escala ACT no válida al medir la silueta.")
            if scale_x == 0 or scale_y == 0:
                continue
            # Reutilizar la medición para capas repetidas entre fotogramas.
            mirror_x = bool(flags & 1) ^ (scale_x < 0)
            mirror_y = scale_y < 0
            key = (sprite_type, sprite_index, abs(scale_x), abs(scale_y),
                   mirror_x, mirror_y, rotation)
            if key not in boxes:
                mask_key = (sprite_type, sprite_index)
                if mask_key not in masks:
                    w, h, raw = bank[sprite_index]
                    # El índice 0 es transparente en los SPR indexados.
                    masks[mask_key] = Image.frombytes("L", (w, h),
                                                     raw if sprite_type == 0 else raw[3::4])
                mask = masks[mask_key]
                if mirror_x:
                    mask = mask.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                if mirror_y:
                    mask = mask.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
                w = max(1, round(mask.width * abs(scale_x)))
                h = max(1, round(mask.height * abs(scale_y)))
                if w * h > 20_000_000:
                    raise ValueError("La escala de capa ACT excede el límite de medición.")
                if (w, h) != mask.size:
                    mask = mask.resize((w, h), Image.Resampling.NEAREST)
                if rotation:
                    mask = mask.rotate(-rotation, resample=Image.Resampling.NEAREST, expand=True)
                bbox = mask.getbbox()
                boxes[key] = (None if bbox is None else
                              (bbox[1] - mask.height / 2, bbox[3] - mask.height / 2))
            vertical = boxes[key]
            if vertical is not None:
                bounds.append((y + vertical[0], y + vertical[1]))
        if bounds:
            height = max(bottom for _, bottom in bounds) - min(top for top, _ in bounds)
            heights_by_action.setdefault(action, []).append(height)
    if not heights_by_action:
        raise ValueError("No hay una figura visible en el ACT para calcular su altura.")
    # Cada dirección pesa lo mismo aunque tenga más fotogramas que otra.
    return float(median(median(heights) for heights in heights_by_action.values()))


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
    size_info=None,
    progress=None,
    output_name=None,
    overwrite=False,
    calibration=None,
):
    """Escala cada celda SPR una sola vez y conserva íntegra la estructura ACT.

    No rasteriza las acciones del ACT para volver a construir un SPR: los índices
    SPR referenciados, el número de imágenes, las acciones, los frames por acción,
    intervalos, eventos, capas y anclajes permanecen intactos.
    """
    target_height_cm = float(target_height_cm)
    if not 1 <= target_height_cm <= 3000:
        raise ValueError("La altura del mob debe estar entre 1 y 3000 cm.")

    root = Path(root).resolve()
    spr_path, act_path = Path(spr_path), Path(act_path)
    if not spr_path.is_file() or not act_path.is_file():
        raise FileNotFoundError("Falta el SPR o el ACT de entrada.")

    calibration = (load_real_size_calibration(root) if calibration is None
                   else _validate_calibration(calibration))
    reference_cm = calibration["reference_min_height_cm"]
    reference_px = calibration["reference_visible_height_px"]
    if target_height_cm < reference_cm:
        raise ValueError(
            f"{target_height_cm:g} cm está por debajo de la referencia global "
            f"({reference_cm:g} cm). Ajusta {CALIBRATION_FILE} y vuelve a generar "
            "todos los mobs para mantener sus proporciones; no se aplican mínimos individuales."
        )
    pixels_per_cm = reference_px / reference_cm
    target_visible_height = target_height_cm * pixels_per_cm

    version, indexed, rgba, palette = read_spr(spr_path)
    act_data, act_info = parse_act(act_path)
    source_visible_height = measure_visible_height(indexed, rgba, act_data, act_info)
    factor = target_visible_height / source_visible_height
    # No limitar el factor arbitrariamente: se conservan las proporciones.
    # El límite real es el tamaño de las celdas SPR y el formato de archivo.
    if not math.isfinite(factor) or factor <= 0:
        raise ValueError("El factor físico calculado no es válido.")
    for w, h, _ in indexed + rgba:
        if max(round(w * factor), round(h * factor)) > 2048:
            raise ValueError(
                f"La escala proporcional ({factor:.3f}x) superaría 2048 px "
                f"en una celda SPR ({round(w * factor)}x{round(h * factor)}). "
                "No se reduce un mob individualmente: revisa la calibración global "
                "o el tamaño del lienzo original."
            )
    if progress:
        progress(f"Escala global: {reference_cm:g} cm = {reference_px:g} px visibles; "
                 f"{target_height_cm:g} cm → {target_visible_height:.1f} px; "
                 f"silueta original {source_visible_height:g} px; factor {factor:.3f}x.")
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
        check_act, check_info = parse_act(temp_act)
        if out_version != version or len(check_indexed) != len(indexed) or len(check_rgba) != len(rgba):
            raise RuntimeError("La validación SPR ha detectado cambios en el número de imágenes.")
        if check_info["actions"] != act_info["actions"] or len(check_info["frames"]) != len(act_info["frames"]):
            raise RuntimeError("La validación ACT ha detectado cambios en acciones o fotogramas.")
        if any((new[0], new[1]) != (max(1, round(old[0] * factor)), max(1, round(old[1] * factor)))
               for old, new in zip(indexed + rgba, check_indexed + check_rgba)):
            raise RuntimeError("Las dimensiones escaladas del SPR no coinciden con el factor calculado.")
        actual_visible_height = measure_visible_height(check_indexed, check_rgba, check_act, check_info)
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
            **calibration,
            "pixels_per_cm": pixels_per_cm,
            "source_visible_height_px": source_visible_height,
            "target_visible_height_px": target_visible_height,
            "actual_visible_height_px": actual_visible_height,
            "factor": round(factor, 6),
            "size_lookup": size_info or {},
            "formula": "factor = (target_height_cm * reference_visible_height_px / reference_min_height_cm) / source_visible_height_px",
            "spr_dimensions_before": sorted({(w, h) for w, h, _ in indexed + rgba}),
            "spr_dimensions_after": sorted({(w, h) for w, h, _ in check_indexed + check_rgba}),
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
        progress(f"Altura visible obtenida: {actual_visible_height:g} px (objetivo {target_visible_height:.1f} px).")
        progress(f"Completado: {len(check_indexed) + len(check_rgba)} imágenes SPR; {len(check_info['frames'])} frames ACT conservados.")
    return report
