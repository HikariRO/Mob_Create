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

from hikariro_toolkit import read_spr, write_spr, parse_act, scale_act, encode_rle, act_layer_geometry


# Calibración del catálogo original de 151 Pokémon:
# Diglett mide 20 cm; la recta Tarou/Rattata (30 cm = 22 px) y
# C. Raydric/Onix (880 cm = 164,125 px) determina el extremo inferior.
DEFAULT_MIN_HEIGHT_CM = 20.0
DEFAULT_REFERENCE_VISIBLE_HEIGHT_PX = 20.32794117647059
# Onix (880 cm) se asocia a la silueta de C. Raydric (164,125 px).
# Son extremos de una escala visual lineal, no una equivalencia 1:1 de cm.
DEFAULT_MAX_HEIGHT_CM = 880.0
DEFAULT_REFERENCE_MAX_VISIBLE_HEIGHT_PX = 164.125
# Evitar generar celdas que excedan una textura conservadora de 256 px.
# Solo se rasteriza el 2x probado; el resto se expresa en el ACT.
MAX_NEW_TEXTURE_DIMENSION = 256
CALIBRATION_FILE = "ESCALA_TAMANO_REAL.json"


def load_real_size_calibration(root):
    """Una sola referencia física y visual para todo el proyecto, no por lote."""
    path = Path(root) / CALIBRATION_FILE
    values = {
        "reference_min_height_cm": DEFAULT_MIN_HEIGHT_CM,
        "reference_visible_height_px": DEFAULT_REFERENCE_VISIBLE_HEIGHT_PX,
        "reference_max_height_cm": DEFAULT_MAX_HEIGHT_CM,
        "reference_max_visible_height_px": DEFAULT_REFERENCE_MAX_VISIBLE_HEIGHT_PX,
    }
    if path.is_file():
        with path.open(encoding="utf-8-sig") as file:
            config = json.load(file)
        for key in values:
            values[key] = float(config[key])
    return _validate_calibration(values)


def _validate_calibration(values):
    values = {key: float(values[key]) for key in (
        "reference_min_height_cm", "reference_visible_height_px",
        "reference_max_height_cm", "reference_max_visible_height_px",
    )}
    for key, value in values.items():
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"Referencia de tamaño real no válida: {key} = {value}.")
    if values["reference_max_height_cm"] <= values["reference_min_height_cm"]:
        raise ValueError("La altura física máxima debe superar la mínima.")
    if values["reference_max_visible_height_px"] <= values["reference_visible_height_px"]:
        raise ValueError("La altura visual máxima debe superar la mínima.")
    return values


def calibrated_visual_height(height_cm, calibration):
    """Interpola linealmente entre las dos referencias de todo el catálogo."""
    low = calibration["reference_min_height_cm"]
    high = calibration["reference_max_height_cm"]
    low_px = calibration["reference_visible_height_px"]
    high_px = calibration["reference_max_visible_height_px"]
    if not low <= height_cm <= high:
        raise ValueError(
            f"{height_cm:g} cm está fuera de la referencia global "
            f"({low:g}–{high:g} cm). Ajusta {CALIBRATION_FILE} y vuelve a generar "
            "todos los mobs para mantener la escala común; no se recortan tamaños individuales."
        )
    return low_px + (height_cm - low) * (high_px - low_px) / (high - low)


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
            layer=act_layer_geometry(act_data,act_info,offset,(len(indexed),len(rgba)))
            y,sprite_index,flags=layer["y"],layer["index"],layer["flags"]
            if sprite_index < 0 or act_data[offset + 19] == 0:
                continue
            sprite_type=layer["type"]
            if sprite_type not in (0,1):
                raise ValueError(f"Tipo SPR no válido en ACT: {sprite_type}.")
            bank = indexed if sprite_type == 0 else rgba
            if sprite_index >= len(bank):
                raise ValueError(f"Referencia SPR fuera de rango: {sprite_type}:{sprite_index}.")
            scale_x,scale_y=layer["scale_x"],layer["scale_y"]
            rotation=layer["rotation"]%360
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
    allow_raster_2x=True,
    raster_transform=None,
    raster_factor_requested=2,
    raster_palette=None,
    raster_finalize=None,
):
    """Escala el tamaño visible con la calibración común y texturas seguras.

    No rasteriza las acciones del ACT para volver a construir un SPR: los índices
    SPR referenciados, el número de imágenes, las acciones, los frames por acción,
    intervalos, eventos, capas y anclajes permanecen intactos.
    """
    if raster_factor_requested not in (2, 3, 4) or (raster_transform is None and (raster_factor_requested != 2 or raster_palette is not None or raster_finalize is not None)):
        raise ValueError("Factor/paleta de referencia no válido sin transformación raster explícita.")
    if raster_palette is not None and (not isinstance(raster_palette, bytes) or len(raster_palette) != 1024):
        raise ValueError("Paleta de referencia SPR no válida.")
    target_height_cm = float(target_height_cm)
    if not 1 <= target_height_cm <= 3000:
        raise ValueError("La altura del mob debe estar entre 1 y 3000 cm.")

    root = Path(root).resolve()
    spr_path, act_path = Path(spr_path), Path(act_path)
    if not spr_path.is_file() or not act_path.is_file():
        raise FileNotFoundError("Falta el SPR o el ACT de entrada.")

    calibration = (load_real_size_calibration(root) if calibration is None
                   else _validate_calibration(calibration))
    target_visible_height = calibrated_visual_height(target_height_cm, calibration)
    reference_cm = calibration["reference_min_height_cm"]
    reference_px = calibration["reference_visible_height_px"]
    reference_max_cm = calibration["reference_max_height_cm"]
    reference_max_px = calibration["reference_max_visible_height_px"]
    pixels_per_cm = (reference_max_px - reference_px) / (reference_max_cm - reference_cm)

    version, indexed, rgba, palette = read_spr(spr_path)
    output_palette = palette if raster_palette is None else raster_palette
    act_data, act_info = parse_act(act_path)
    source_visible_height = measure_visible_height(indexed, rgba, act_data, act_info)
    factor = target_visible_height / source_visible_height
    if not math.isfinite(factor) or factor <= 0:
        raise ValueError("El factor físico calculado no es válido.")

    # Mantener una textura de tamaño conocido y evitar ampliar en exceso las
    # celdas transparentes. El factor entero (2x por defecto) conserva el pixel art sin redondeos
    # de lienzo; el ACT aplica toda diferencia de escala visual restante.
    # No se reduce una textura existente ni se escribe un SPR mayor que 256
    # px si su tamaño original ya era compatible con ese límite conservador.
    # Los SPR recién generados y compactados pueden excluir el 2x adicional:
    # conservan su resolución de origen y el tamaño físico se ajusta vía ACT.
    raster_factor = 1.0
    scaled_indexed, scaled_rgba = indexed, rgba
    # La mejora explícita exige 2x seguro; no publicar un escalado sin mejora.
    if raster_transform is not None and (not allow_raster_2x or not all(max(w,h)*raster_factor_requested<=MAX_NEW_TEXTURE_DIMENSION for w,h,_ in indexed+rgba)):
        raise ValueError("Texturas demasiado grandes para el factor solicitado sin exceder el límite SPR.")
    if allow_raster_2x and all(max(w, h) * raster_factor_requested <= MAX_NEW_TEXTURE_DIMENSION
                             for w, h, _ in indexed + rgba):
        candidate_indexed = [(raster_transform("indexed",w,h,pixels,palette) if raster_transform else _scale_indexed_frame(w,h,pixels,float(raster_factor_requested)))
                             for w,h,pixels in indexed]
        # SPR 2.1 almacena cada longitud RLE en un uint16. Mantener el
        # original si la ampliación no puede representarse en ese formato.
        if version != 0x0201 or all(len(encode_rle(pixels)) <= 65535
                                    for _, _, pixels in candidate_indexed):
            raster_factor = float(raster_factor_requested)
            scaled_indexed = candidate_indexed
            scaled_rgba = [(raster_transform("rgba",w,h,pixels,palette) if raster_transform else _scale_rgba_frame(w,h,pixels,raster_factor))
                           for w,h,pixels in rgba]
        elif raster_transform is not None:
            raise ValueError("La mejora excede la longitud RLE de SPR 2.1; no se ha escrito una salida.")
    if raster_finalize is not None:
        raster_finalize()
    layer_factor = factor / raster_factor
    if progress:
        progress(f"Escala global: {reference_cm:g}–{reference_max_cm:g} cm = "
                 f"{reference_px:g}–{reference_max_px:g} px visibles; "
                 f"{target_height_cm:g} cm → {target_visible_height:.1f} px.")
        progress(f"Silueta original {source_visible_height:g} px; factor visual {factor:.3f}x "
                 f"(SPR {raster_factor:g}x, ACT {layer_factor:.3f}x).")
        progress(f"SPR original: {len(indexed)} frames indexados + {len(rgba)} RGBA.")
        progress(f"ACT original: {act_info['actions']} acciones y {len(act_info['frames'])} frames de animación.")

    bank_sizes=(len(indexed),len(rgba))
    legacy_fixes=sum(act_layer_geometry(act_data,act_info,off,bank_sizes)["legacy_indexed_type"]
                     for frame in act_info["frames"] for off in frame["layers"])
    if progress and legacy_fixes:
        progress(f"ACT 2.3: {legacy_fixes} referencias indexadas legacy normalizadas al tipo 0.")
    scaled_act = scale_act(act_data, act_info, factor, raster_factor=raster_factor,bank_sizes=bank_sizes)

    output = root / "RESULTADOS"
    output.mkdir(parents=True, exist_ok=True)
    name = Path(output_name).stem if output_name else spr_path.stem
    out_spr, out_act = output / f"{name}.spr", output / f"{name}.act"
    if not overwrite and (out_spr.exists() or out_act.exists()):
        raise FileExistsError(f"Ya existe una salida llamada {name} en RESULTADOS.")
    with tempfile.TemporaryDirectory(prefix="hikariro_real_size_", dir=output) as temporary:
        temp = Path(temporary)
        temp_spr, temp_act = temp / out_spr.name, temp / out_act.name
        write_spr(temp_spr, version, scaled_indexed, scaled_rgba, output_palette)
        temp_act.write_bytes(scaled_act)
        # Validación: mismos conteos, referencias SPR válidas y mismos índices ACT.
        out_version, check_indexed, check_rgba, check_palette = read_spr(temp_spr)
        check_act, check_info = parse_act(temp_act)
        if check_act != scaled_act:
            raise RuntimeError("Los datos ACT escritos no coinciden con la geometría y los tiempos previstos.")
        if out_version != version or len(check_indexed) != len(indexed) or len(check_rgba) != len(rgba):
            raise RuntimeError("La validación SPR ha detectado cambios en el número de imágenes.")
        if check_info["actions"] != act_info["actions"] or len(check_info["frames"]) != len(act_info["frames"]):
            raise RuntimeError("La validación ACT ha detectado cambios en acciones o fotogramas.")
        if any((new[0], new[1]) != (max(1, round(old[0] * raster_factor)), max(1, round(old[1] * raster_factor)))
               for old, new in zip(indexed + rgba, check_indexed + check_rgba)):
            raise RuntimeError("Las dimensiones escaladas del SPR no coinciden con el factor calculado.")
        if raster_transform is not None:
            if check_palette != output_palette:
                raise RuntimeError("La paleta SPR escrita no coincide con la paleta prevista.")
            if check_indexed != scaled_indexed or check_rgba != scaled_rgba:
                raise RuntimeError("Los píxeles SPR escritos no coinciden con los filtros aplicados.")
        for frame in check_info["frames"]:
            for off in frame["layers"]:
                layer=act_layer_geometry(check_act,check_info,off,(len(check_indexed),len(check_rgba)))
                index,typ=layer["index"],layer["type"]
                if index < 0:
                    continue
                bank=check_indexed if typ==0 else check_rgba if typ==1 else ()
                if index>=len(bank):
                    raise ValueError(f"Referencia SPR inválida: acción {frame['action']}, frame {frame['frame']}.")
        actual_visible_height = measure_visible_height(check_indexed, check_rgba, check_act, check_info)
        if raster_transform is not None and abs(actual_visible_height-target_visible_height)>2:
            raise ValueError("El resultado gráfico no conserva la altura visual dentro de 2 px; no se ha publicado.")
        if not overwrite and (out_spr.exists() or out_act.exists()):
            raise FileExistsError(f"La salida {name} ya existe.")
        temp_spr.replace(out_spr)
        temp_act.replace(out_act)

    report = {
        "new_mob": name,
        "output_spr": str(out_spr),
        "output_act": str(out_act),
        "scaling": {
            "method": "linear_visual_calibration_safe_spr_act_scaling",
            "target_height_cm": target_height_cm,
            **calibration,
            "pixels_per_cm": pixels_per_cm,
            "source_visible_height_px": source_visible_height,
            "target_visible_height_px": target_visible_height,
            "actual_visible_height_px": actual_visible_height,
            "factor": round(factor, 6),
            "spr_raster_factor": raster_factor,
            "palette_preserved": check_palette == palette,
            "allow_raster_2x": allow_raster_2x,
            "act_layer_factor": round(layer_factor, 6),
            "size_lookup": size_info or {},
            "formula": "target_px = min_px + (height_cm - min_cm) * (max_px - min_px) / (max_cm - min_cm); factor = target_px / source_visible_height_px",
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
            "act_23_legacy_indexed_references_normalized": legacy_fixes,
            "act_intervals_preserved": True,
            "act_layers_and_anchors_preserved": True,
        },
        "note": ("Texturas suministradas procesadas con factor entero; conteos y animación preservados. Escala visible en ACT." if raster_transform else "Texturas SPR originales o 2x seguro; escala visual restante en ACT. No se reconstruyen ni duplican los fotogramas."),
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
