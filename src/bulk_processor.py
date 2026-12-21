# -*- coding: utf-8 -*-
"""Procesamiento masivo sin IA: reutiliza animaciones reales de SPR/ACT y referencias web."""
from __future__ import annotations

import json
import re
import traceback
import struct
import math
import uuid
import hashlib
from dataclasses import asdict
import tempfile
from collections import defaultdict, OrderedDict
from pathlib import Path
from PIL import Image
import numpy as np
import cv2

from creator import search_web_references, search_spriters_resource, fetch_static_pokemon_references, pokemon_asset_identity, _plain_text, _clean_mob_name
from hikariro_toolkit import read_spr, parse_act, indexed_image, act_layer_geometry
from mob_builder import create_from_pngs
from animation_validator import analyze_pair
from mob_profiles import ARCHETYPES, load_profiles, select_mob_template
from template_builder import build_template_pair, export_animation_sources
from processing_report import summarize_results
from visual_references import search_visual_references, import_visual_reference, MissingVisualReference, _catalogue_identity, own_reference_by_name, name_variants
from procedural_creatures import make_design, infer_archetype, ProceduralFrames
from visual_profile import VisualProfile, TONES, analyze_visual_pair, analyze_isolated_image
from illustration_rig import IllustrationFrames, IllustrationUnavailable, MAX_REFERENCE_SIDE, texture_mode
from size_scaler import scale_pair_to_real_height, calibrated_visual_height
from illustration_preparation import prepare_illustration


def _safe_folder(value):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", value).strip("_") or "mob"


def _extract_act_sequences(spr_path, act_path, destination, progress=None, action_filter=None):
    """Extrae todas las acciones ACT sin asignarles nombres ni limitar su cantidad.

    Cada índice ACT se guarda como action_NNN. Todos los PNG usan un lienzo común,
    de modo que el punto de apoyo del personaje no cambia entre fotogramas.
    """
    version, indexed, rgba, palette = read_spr(spr_path)
    act_data, info = parse_act(act_path)
    images = [indexed_image(w, h, pixels, palette) for w, h, pixels in indexed]
    images.extend(Image.frombytes("RGBA", (w, h), raw) for w, h, raw in rgba)

    # Componer primero los frames para calcular un lienzo global estable.
    composed = []
    bounds = []
    for frame in info["frames"]:
        if action_filter is not None and frame["action"] not in action_filter:
            continue
        layers = []
        for offset in frame["layers"]:
            layer=act_layer_geometry(act_data,info,offset,(len(indexed),len(rgba)))
            sprite_index,sprite_type=layer["index"],layer["type"]
            if sprite_index<0 or sprite_type not in (0,1):
                continue
            bank=indexed if sprite_type==0 else rgba
            if sprite_index>=len(bank):
                continue
            absolute=sprite_index if sprite_type==0 else len(indexed)+sprite_index
            x,y=layer["x"],layer["y"]
            scale_x,scale_y=layer["scale_x"],layer["scale_y"]
            if not all(math.isfinite(v) and v!=0 for v in (scale_x,scale_y)):
                continue
            layer_image = images[absolute].convert("RGBA")
            original_width, original_height = layer_image.size
            if bool(layer["flags"]&1) ^ (scale_x<0):
                layer_image=layer_image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            if scale_y<0:
                layer_image=layer_image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            tint = tuple(act_data[offset + 16:offset + 20])
            if len(tint) == 4 and tint != (255, 255, 255, 255):
                pixels = bytearray(layer_image.tobytes())
                for pixel in range(0, len(pixels), 4):
                    for channel in range(4):
                        pixels[pixel + channel] = (pixels[pixel + channel] * tint[channel]) // 255
                layer_image = Image.frombytes("RGBA", layer_image.size, bytes(pixels))
            scaled_width=max(1,round(original_width*abs(scale_x)))
            scaled_height=max(1,round(original_height*abs(scale_y)))
            if (scaled_width,scaled_height)!=layer_image.size:
                layer_image=layer_image.resize((scaled_width,scaled_height),Image.Resampling.BICUBIC)
            rotation=layer["rotation"]%360
            if rotation:
                layer_image=layer_image.rotate(-rotation,resample=Image.Resampling.BICUBIC,expand=True)
            # ACT guarda el centro de la capa. Convertir a esquina superior
            # izquierda después de escalar/rotar; imprescindible al reutilizar
            # celdas recortadas de dimensiones distintas en la vista previa.
            x -= layer_image.width // 2
            y -= layer_image.height // 2
            layers.append((layer_image, x, y))
        if not layers:
            composed.append((frame, []))
            continue
        min_x = min(x for image, x, y in layers)
        min_y = min(y for image, x, y in layers)
        max_x = max(x + image.width for image, x, y in layers)
        max_y = max(y + image.height for image, x, y in layers)
        bounds.append((min_x, min_y, max_x, max_y))
        composed.append((frame, layers))

    if not bounds:
        raise RuntimeError("El ACT de origen no contiene ningún fotograma con capas SPR visibles.")
    origin_x = min(item[0] for item in bounds)
    origin_y = min(item[1] for item in bounds)
    end_x = max(item[2] for item in bounds)
    end_y = max(item[3] for item in bounds)
    width, height = end_x - origin_x, end_y - origin_y
    if width < 1 or height < 1 or width > 2048 or height > 2048:
        raise RuntimeError(f"El lienzo común de animación no es válido: {width}x{height}.")

    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    counts = {str(index): 0 for index in range(info["actions"])}
    # Crear incluso los slots vacíos, incluidos los últimos: no perder el total
    # de acciones cuando el ACT termina con acciones sin fotogramas visibles.
    for action_index in range(info["actions"]):
        (destination / f"action_{action_index:03d}").mkdir(parents=True, exist_ok=True)
    frame_map = []
    for frame, layers in composed:
        if not layers:
            continue
        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        for layer, x, y in layers:
            canvas.alpha_composite(layer, (x - origin_x, y - origin_y))
        action = frame["action"]
        folder = destination / f"action_{action:03d}"
        folder.mkdir(parents=True, exist_ok=True)
        number = counts[str(action)]
        filename = folder / f"frame_{number:04d}_f{frame['frame']:03d}.png"
        canvas.save(filename)
        counts[str(action)] += 1
        frame_map.append({"action": action, "frame": frame["frame"], "file": str(filename)})
    empty_actions = [index for index in range(info["actions"]) if counts[str(index)] == 0]
    if progress:
        progress(f"ACT de origen: {info['actions']} acciones; {len(frame_map)} fotogramas extraídos.")
        progress(f"Lienzo común {width}x{height}; se conserva el punto de apoyo entre fotogramas.")
        if empty_actions:
            progress("Acciones sin fotogramas visibles: " + ", ".join(map(str, empty_actions)))
    return {
        "spr_version": f"0x{version:04X}",
        "act_version": f"0x{info['version']:04X}",
        "source_actions": info["actions"],
        "action_intervals": [struct.unpack_from("<f", act_data, info["intervals_off"] + index * 4)[0] for index in range(info["actions"])],
        "extracted_frames": len(frame_map),
        "frames_by_action": counts,
        "empty_actions": empty_actions,
        "canvas": [width, height],
        "canvas_origin": [origin_x, origin_y],
        "frame_map": frame_map,
    }


def _procedural_pose(image, scale_x=1.0, scale_y=1.0, angle=0.0, dx=0, dy=0, tint=None, alpha=255):
    """Transformación 2D determinista; no reconstruye anatomía ni cambia la vista del personaje."""
    image = image.convert("RGBA")
    width, height = image.size
    resized = image.resize((max(1, round(width * scale_x)), max(1, round(height * scale_y))), Image.Resampling.BICUBIC)
    if angle:
        resized = resized.rotate(angle, resample=Image.Resampling.BICUBIC, expand=False)
    if tint:
        overlay = Image.new("RGBA", resized.size, (*tint, 0))
        overlay.putalpha(resized.getchannel("A").point(lambda value: int(value * 0.28)))
        resized = Image.alpha_composite(resized, overlay)
    if alpha != 255:
        resized.putalpha(resized.getchannel("A").point(lambda value: int(value * alpha / 255)))
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    layer.paste(resized, ((width - resized.width) // 2 + dx, (height - resized.height) // 2 + dy), resized)
    canvas.alpha_composite(layer)
    return canvas


def _create_procedural_missing_actions(destination, progress=None):
    """Compatibilidad: no inventa acciones mediante deformaciones 2D."""
    # Se conserva el nombre para no romper integraciones/tests antiguos.
    # Las acciones ausentes se dejan al fallback del constructor ACT y quedan
    # marcadas como incompletas en el informe de validación.
    return []

def _remove_flat_background(image):
    """Elimina un fondo uniforme conectado a los bordes, sin segmentación inteligente."""
    image = image.convert("RGBA")
    pixels = image.load()
    width, height = image.size
    samples = [pixels[0, 0], pixels[width - 1, 0], pixels[0, height - 1], pixels[width - 1, height - 1]]
    background = tuple(sorted(s[i] for s in samples)[len(samples) // 2] for i in range(3))
    tolerance = 34
    from collections import deque
    queue = deque()
    seen = bytearray(width * height)
    for x in range(width):
        queue.append((x, 0)); queue.append((x, height - 1))
    for y in range(height):
        queue.append((0, y)); queue.append((width - 1, y))
    while queue:
        x, y = queue.popleft()
        pos = y * width + x
        if seen[pos]:
            continue
        seen[pos] = 1
        r, g, b, a = pixels[x, y]
        if max(abs(r-background[0]), abs(g-background[1]), abs(b-background[2])) > tolerance:
            continue
        pixels[x, y] = (r, g, b, 0)
        if x: queue.append((x-1, y))
        if x+1 < width: queue.append((x+1, y))
        if y: queue.append((x, y-1))
        if y+1 < height: queue.append((x, y+1))
    return image


def _prepare_new_mob_frames(reference_result, destination, progress=None):
    """Prepara secuencias animadas reales por tipo de acción y dirección.

    No limita los GIF a cuatro imágenes: conserva todos sus frames (hasta 1000).
    Las referencias se clasifican por el término de búsqueda que las encontró.
    """
    destination = Path(destination)
    action_aliases = {
        "walk": (" walk ", " walking ", " run ", " running ", " movement "),
        "attack": (" attack ", " attacking ", " atk "),
        "damage": (" damage ", " hurt ", " hit ", " flinch "),
        "death": (" death ", " dead ", " faint ", " defeated "),
    }
    groups = {name: {} for name in ("idle", "walk", "attack", "damage", "death")}
    records = reference_result.get("references", [])

    def classify(record):
        term = " " + re.sub(r"[^a-z0-9]+", " ", str(record.get("search_term", "")).casefold()).strip() + " "
        for action, aliases in action_aliases.items():
            if any(alias in term for alias in aliases):
                return action
        return "idle"

    def direction_for(record):
        label = (str(record.get("title", "")) + " " + str(record.get("file", ""))).casefold()
        return 4 if "back" in label or "rear" in label else 0

    candidates = []
    for record in records:
        path = Path(reference_result["reference_folder"]) / record["file"]
        if not path.is_file():
            continue
        action = classify(record)
        direction = direction_for(record)
        try:
            with Image.open(path) as source:
                animated = bool(getattr(source, "is_animated", False))
                raw_count = int(getattr(source, "n_frames", 1))
                if raw_count > 1000:
                    indexes = sorted({round(i * (raw_count - 1) / 999) for i in range(1000)})
                else:
                    indexes = range(raw_count)
                frames = []
                for frame_index in indexes:
                    source.seek(frame_index)
                    frame = source.convert("RGBA")
                    if not frames or frame.tobytes() != frames[-1].tobytes():
                        frames.append(frame)
                if not frames:
                    continue
                # Para caminar/atacar/daño/muerte se exige una animación real
                # con al menos dos imágenes distintas; una ilustración estática
                # encontrada por una búsqueda de acción no cuenta como movimiento.
                if action != "idle" and (not animated or len(frames) < 2):
                    continue
                has_alpha = frames[0].getchannel("A").getextrema()[0] < 255
                score = (int(animated), int(has_alpha), len(frames), frames[0].width * frames[0].height)
                candidates.append((action, direction, score, str(record.get("title", path.name)), frames, raw_count, record))
        except Exception:
            continue

    if not candidates:
        raise RuntimeError("Se encontraron referencias, pero ninguna se pudo abrir como imagen utilizable.")

    # Una fuente principal por acción/dirección: se priorizan animaciones con más
    # frames reales y transparencia, sin mezclar personajes ni estilos distintos.
    chosen = {}
    for item in candidates:
        action, direction, score = item[0], item[1], item[2]
        key = (action, direction)
        if key not in chosen or score > chosen[key][2]:
            chosen[key] = item

    saved = {}
    selected_idle = None
    for (action, direction), item in chosen.items():
        _, _, score, title, source_frames, raw_count, record = item
        folder = destination / action / str(direction)
        folder.mkdir(parents=True, exist_ok=True)
        output_paths = []
        for frame_index, source_frame in enumerate(source_frames):
            image = source_frame.convert("RGBA")
            if image.getchannel("A").getextrema()[0] == 255:
                image = _remove_flat_background(image)
            bbox = image.getchannel("A").getbbox()
            if not bbox:
                continue
            image = image.crop(bbox)
            image.thumbnail((112, 112), Image.Resampling.LANCZOS)
            canvas = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
            canvas.alpha_composite(image, ((128-image.width)//2, 124-image.height))
            output_frame = folder / f"{action}_{direction}_{frame_index:04d}.png"
            canvas.save(output_frame)
            output_paths.append(str(output_frame))
        if output_paths:
            saved.setdefault(action, {})[str(direction)] = len(output_paths)
            if action == "idle" and (selected_idle is None or score > selected_idle[0]):
                selected_idle = (score, title, raw_count, record)

    if not saved.get("idle"):
        raise RuntimeError("No se encontró ninguna referencia de reposo visible para el personaje.")

    total_frames = sum(sum(directions.values()) for directions in saved.values())
    idle_frames = sum(saved.get("idle", {}).values())
    native_directions = sorted(int(direction) for direction in saved.get("idle", {}))
    if progress:
        for action in ("idle", "walk", "attack", "damage", "death"):
            directions = saved.get(action, {})
            if directions:
                progress(f"{action.upper()}: {sum(directions.values())} frame(s) reales en dirección(es) {', '.join(directions)}.")
            else:
                progress(f"{action.upper()}: sin referencia animada fiable; no se inventa.")
        progress(f"Total preparado: {total_frames} frames reales; se conservan todos los frames de cada GIF (máximo 1000 por archivo).")

    return {
        "selected_reference": selected_idle[1] if selected_idle else "",
        "source_animation_frames": idle_frames,
        "source_animation_frames_available": selected_idle[2] if selected_idle else idle_frames,
        "idle_direction_frames": idle_frames,
        "native_direction_slots": native_directions,
        "action_frame_counts": saved,
        "procedural_actions": [],
        "generated_sprite_frame_estimate": total_frames,
        "source_image": str(Path(reference_result["reference_folder"]) / selected_idle[3]["file"]) if selected_idle else "",
        "direction_policy": "only directions with real source references are populated",
        "action_policy": "only action-specific real animated references are populated",
    }


def _map_semantic_frames_to_template(source, action_count, progress=None, action_frame_counts=None):
    """Mapea fuentes reales a los slots ACT existentes y respeta sus frames por acción."""
    source = Path(source)
    action_order = ("idle", "walk", "attack", "damage", "death")
    action_frame_counts = list(action_frame_counts or [])
    if action_frame_counts and len(action_frame_counts) != action_count:
        raise ValueError("El número de recuentos de frames no coincide con las acciones ACT.")
    assigned = {}
    selected_counts = {}
    duplicated_frames = {}
    available_groups = []
    for action_index in range(action_count):
        (source / f"action_{action_index:03d}").mkdir(parents=True, exist_ok=True)
    for group_index, action in enumerate(action_order):
        group_has_source = False
        for direction in range(8):
            action_index = group_index * 8 + direction
            if action_index >= action_count:
                continue
            source_folder = source / action / str(direction)
            if not source_folder.is_dir():
                continue
            target_folder = source / f"action_{action_index:03d}"
            files = sorted(source_folder.glob("*.png"))
            expected = action_frame_counts[action_index] if action_frame_counts else 0
            # Un slot sin frames en el ACT original debe seguir vacío.
            if action_frame_counts and expected <= 0:
                continue
            # La plantilla marca el máximo de frames del slot. Si la referencia
            # trae más, se muestrean uniformemente para evitar decenas de poses
            # casi idénticas y mantener la duración/ritmo esperado del ACT.
            if expected > 0 and len(files) > expected:
                indexes = sorted({round(i * (len(files) - 1) / max(1, expected - 1)) for i in range(expected)})
                keep = {files[index] for index in indexes}
                for path in files:
                    if path not in keep:
                        path.unlink()
                files = [path for path in files if path in keep]
            source_frame_count = len(files)
            for path in files:
                path.replace(target_folder / path.name)
            files = sorted(target_folder.glob("*.png"))
            if expected > 0 and files and len(files) < expected:
                # Mantener el número de fotogramas definido por el ACT oficial.
                # Se reparten duplicados de poses reales; no se presentan como movimiento nuevo.
                import shutil
                originals = list(files)
                missing = expected - len(originals)
                for index in range(missing):
                    source_path = originals[round(index * (len(originals) - 1) / max(1, missing - 1))]
                    duplicate = target_folder / f"repeat_{index:04d}_{source_path.name}"
                    shutil.copy2(source_path, duplicate)
                files = sorted(target_folder.glob("*.png"))
                duplicated_frames[str(action_index)] = missing
            if files:
                group_has_source = True
                assigned[str(action_index)] = len(files)
                selected_counts[str(action_index)] = {"source_frames": source_frame_count, "output_frames": len(files), "template_frames": expected or None}
        if group_has_source:
            available_groups.append(action)
    import shutil
    for action in action_order:
        shutil.rmtree(source / action, ignore_errors=True)
    if progress:
        progress(
            f"ACT: {len(assigned)} slot(s) con referencias animadas; "
            f"{sum(assigned.values())} frames de salida; {sum(duplicated_frames.values())} duplicados para completar los conteos ACT."
        )
    return {
        "assigned_slots": assigned,
        "selected_frame_counts": selected_counts,
        "duplicated_frames_by_slot": duplicated_frames,
        "duplicated_frame_count": sum(duplicated_frames.values()),
        "frames_assigned": sum(assigned.values()),
        "missing_slots": [index for index in range(action_count) if str(index) not in assigned],
        "available_semantic_groups": available_groups,
        "missing_semantic_groups": [name for name in action_order if name not in available_groups],
        "unclassified_template_actions": list(range(min(40, action_count), action_count)),
        "slot_layout": "idle_walk_attack_damage_death_x_8_directions",
        "mapping_policy": "only_the_first_40_slots_have_a_validated_semantic_mapping;_extra_actions_are_left_unassigned_until_a_template_profile_exists",
    }




def _transfer_template_motion_to_character(template_spr, template_act, reference_frames, destination, progress=None):
    """Transfiere el ritmo y la geometría global de cada frame ACT al personaje nuevo.

    No copia píxeles del mob plantilla: usa sus frames compuestos para medir
    cambios de escala y centro, y aplica esos cambios a la silueta del personaje.
    Es una transferencia geométrica 2D (no una reconstrucción anatómica).
    """
    reference_frames = Path(reference_frames)
    destination = Path(destination)
    motion_root = destination / "MOVIMIENTO_PLANTILLA"
    if motion_root.exists():
        import shutil
        shutil.rmtree(motion_root)
    template_report = _extract_act_sequences(template_spr, template_act, motion_root, progress)
    _, template_info = parse_act(template_act)
    neutral_by_direction = {}
    for direction in range(8):
        files = sorted((reference_frames / "idle" / str(direction)).glob("*.png"))
        if files:
            neutral_by_direction[direction] = files
    if not neutral_by_direction:
        raise RuntimeError("No hay una pose base del personaje nuevo para transferir el movimiento de la plantilla.")

    def alpha_bbox(path):
        with Image.open(path) as im:
            rgba = im.convert("RGBA")
            return rgba, rgba.getchannel("A").getbbox()

    base_template_files = sorted((motion_root / "action_000").glob("*.png"))
    if not base_template_files:
        raise RuntimeError("La plantilla no contiene un frame visible en su primera acción; no se puede calcular la pose neutra.")
    _, base_bbox = alpha_bbox(base_template_files[0])
    if not base_bbox:
        raise RuntimeError("La pose neutra de la plantilla está completamente transparente.")
    base_tw = max(1, base_bbox[2] - base_bbox[0])
    base_th = max(1, base_bbox[3] - base_bbox[1])
    base_tc_x = (base_bbox[0] + base_bbox[2]) / 2
    base_tc_y = (base_bbox[1] + base_bbox[3]) / 2

    assigned = {}
    transfer_stats = {}
    # Crear también los directorios vacíos para conservar acciones finales sin
    # frames visibles: el constructor obtiene el total desde el mayor índice.
    for action_index in range(template_info["actions"]):
        (destination / f"action_{action_index:03d}").mkdir(parents=True, exist_ok=True)
    for action_index in range(template_info["actions"]):
        template_files = sorted((motion_root / f"action_{action_index:03d}").glob("*.png"))
        if not template_files:
            continue
        direction = action_index % 8
        available = neutral_by_direction.get(direction)
        if not available:
            nearest = min(neutral_by_direction, key=lambda value: min((value-direction) % 8, (direction-value) % 8))
            available = neutral_by_direction[nearest]
        target_folder = destination / f"action_{action_index:03d}"
        target_folder.mkdir(parents=True, exist_ok=True)
        for old in target_folder.glob("*.png"):
            old.unlink()
        output_count = 0
        for frame_index, template_path in enumerate(template_files):
            _, bbox = alpha_bbox(template_path)
            if not bbox:
                continue
            tw = max(1, bbox[2] - bbox[0])
            th = max(1, bbox[3] - bbox[1])
            tc_x = (bbox[0] + bbox[2]) / 2
            tc_y = (bbox[1] + bbox[3]) / 2
            scale_x = max(0.45, min(1.8, tw / base_tw))
            scale_y = max(0.45, min(1.8, th / base_th))
            shift_x = (tc_x - base_tc_x) / base_tw
            shift_y = (tc_y - base_tc_y) / base_th

            with Image.open(available[frame_index % len(available)]) as source_image:
                character = source_image.convert("RGBA")
            char_bbox = character.getchannel("A").getbbox()
            if not char_bbox:
                continue
            sprite = character.crop(char_bbox)
            sprite = sprite.resize((
                max(1, round(sprite.width * scale_x)),
                max(1, round(sprite.height * scale_y)),
            ), Image.Resampling.BICUBIC)
            canvas = Image.new("RGBA", character.size, (0, 0, 0, 0))
            base_cx = (char_bbox[0] + char_bbox[2]) / 2
            base_cy = (char_bbox[1] + char_bbox[3]) / 2
            center_x = base_cx + shift_x * max(1, char_bbox[2] - char_bbox[0])
            center_y = base_cy + shift_y * max(1, char_bbox[3] - char_bbox[1])
            canvas.paste(sprite, (round(center_x - sprite.width / 2), round(center_y - sprite.height / 2)), sprite)
            canvas.save(target_folder / f"frame_{frame_index:04d}.png")
            output_count += 1
        if output_count:
            assigned[str(action_index)] = output_count
            transfer_stats[str(action_index)] = {
                "template_frames": len(template_files),
                "transferred_frames": output_count,
                "source_character_frames": len(available),
                "direction_source": direction,
            }

    if progress:
        progress(
            f"Movimiento transferido desde la plantilla: {len(assigned)}/{template_info['actions']} acciones, "
            f"{sum(assigned.values())} frames adaptados al personaje nuevo."
        )
        progress("Se transfieren los cambios globales de pose del ACT; no se copian imágenes del mob plantilla.")

    return {
        "assigned_slots": assigned,
        "selected_frame_counts": transfer_stats,
        "duplicated_frames_by_slot": {},
        "duplicated_frame_count": 0,
        "frames_assigned": sum(assigned.values()),
        "missing_slots": [index for index in range(template_info["actions"]) if str(index) not in assigned],
        "available_semantic_groups": [],
        "missing_semantic_groups": [],
        "unclassified_template_actions": [],
        "slot_layout": "exact_template_action_indices_without_assuming_semantic_names",
        "mapping_policy": "visible_template_action_frames_transferred_by_normalized_global_pose_geometry",
        "motion_transfer": {
            "method": "template_frame_bbox_scale_and_center_delta",
            "template_actions": template_info["actions"],
            "template_frames": template_report["extracted_frames"],
            "transferred_actions": len(assigned),
            "anatomical_reconstruction": False,
        },
    }

def _retarget_template_motion(template_spr, template_act, reference_frames, destination, progress=None):
    """Retarget local pixel motion from a compatible humanoid template onto the new mob.

    The template contributes motion vectors only; its RGB pixels are never copied.
    ACT action indices and per-action intervals are preserved verbatim.
    """
    try:
        import cv2
        import numpy as np
    except ImportError as exc:
        raise RuntimeError(
            "La transferencia de movimiento requiere OpenCV. Instala las dependencias actualizadas "
            "del programa (opencv-python-headless)."
        ) from exc

    reference_frames = Path(reference_frames)
    destination = Path(destination)
    motion_root = destination / "_PLANTILLA_MOTION"
    if motion_root.exists():
        import shutil
        shutil.rmtree(motion_root)
    template_report = _extract_act_sequences(template_spr, template_act, motion_root)
    _, act_info = parse_act(template_act)
    idle_dirs = {}
    for direction in range(8):
        files = sorted((reference_frames / "idle" / str(direction)).glob("*.png"))
        if files:
            idle_dirs[direction] = files
    if not idle_dirs:
        raise RuntimeError("No hay una pose base del personaje nuevo para transferir el movimiento.")

    output_size = 160
    padding = 16

    def fit_canvas(path_or_image):
        if isinstance(path_or_image, (str, Path)):
            with Image.open(path_or_image) as opened:
                image = opened.convert("RGBA")
        else:
            image = path_or_image.convert("RGBA")
        image.thumbnail((128, 128), Image.Resampling.NEAREST)
        canvas = Image.new("RGBA", (output_size, output_size), (0, 0, 0, 0))
        canvas.alpha_composite(image, ((output_size-image.width)//2, output_size-padding-image.height))
        return canvas

    def gray_alpha(image):
        rgba = np.asarray(image, dtype=np.uint8)
        # Alpha gives a stable silhouette signal for pixel-art sprites with flat colors.
        return rgba[:, :, 3]

    template_bases = {}
    for direction in range(8):
        files = sorted((motion_root / f"action_{direction:03d}").glob("*.png"))
        if files:
            template_bases[direction] = fit_canvas(files[0])
    if not template_bases:
        raise RuntimeError("La plantilla no contiene poses base visibles en sus primeras ocho acciones.")

    assigned = {}
    stats = {}
    template_frames = defaultdict(list)
    for entry in template_report["frame_map"]:
        template_frames[entry["action"]].append(entry)
    cache = OrderedDict()
    yy, xx = np.mgrid[0:output_size, 0:output_size].astype(np.float32)
    used_direction_fallbacks = set()
    for action_index in range(act_info["actions"]):
        template_files = template_frames[action_index]
        if not template_files:
            (destination / f"action_{action_index:03d}").mkdir(parents=True, exist_ok=True)
            continue
        direction = action_index % 8
        base_template = template_bases.get(direction)
        if base_template is None:
            base_template = template_bases[min(template_bases, key=lambda value: min((value-direction) % 8, (direction-value) % 8))]
        target_direction = direction if direction in idle_dirs else min(idle_dirs, key=lambda value: min((value-direction) % 8, (direction-value) % 8))
        if target_direction != direction:
            used_direction_fallbacks.add(direction)
        target_files = idle_dirs[target_direction]
        target_base = fit_canvas(target_files[0])
        base_gray = gray_alpha(base_template)
        target_rgba = np.asarray(target_base, dtype=np.uint8)
        folder = destination / f"action_{action_index:03d}"
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.png"):
            old.unlink()
        for entry in template_files:
            template_path = Path(entry["file"])
            raw = template_path.read_bytes()
            key = (direction, hashlib.sha256(raw).digest())
            cached = cache.get(key)
            if cached is None:
                current_template = fit_canvas(template_path)
                current_gray = gray_alpha(current_template)
                # Flujo óptico clásico, calculado localmente; sin modelos IA.
                flow = cv2.calcOpticalFlowFarneback(
                    current_gray, base_gray, None,
                    pyr_scale=0.5, levels=3, winsize=15,
                    iterations=3, poly_n=5, poly_sigma=1.1, flags=0
                )
                flow = np.clip(flow, -18.0, 18.0)
                map_x = np.clip(xx + flow[:, :, 0], 0, output_size - 1)
                map_y = np.clip(yy + flow[:, :, 1], 0, output_size - 1)
                warped = cv2.remap(
                    target_rgba, map_x, map_y, interpolation=cv2.INTER_NEAREST,
                    borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0)
                )
                result = Image.fromarray(warped, "RGBA")
                if result.getchannel("A").getbbox() is None:
                    result = target_base.copy()
                cache[key] = result
                if len(cache) > 256:
                    cache.popitem(last=False)
            else:
                result = cached
                cache.move_to_end(key)
            result.save(folder / f"frame_{entry['frame']:04d}.png")
        assigned[str(action_index)] = len(template_files)
        stats[str(action_index)] = {
            "template_frames": len(template_files),
            "retargeted_frames": len(template_files),
            "direction_reference": direction,
        }

    if progress:
        progress(
            f"Retargeting local: {len(assigned)}/{act_info['actions']} acciones; "
            f"{sum(assigned.values())} poses transferidas mediante flujo óptico."
        )
        progress("Se conservan los píxeles del personaje nuevo; la plantilla aporta únicamente el movimiento.")
        progress("Lienzo ampliado a 160x160 para reducir recortes durante los desplazamientos.")

    return {
        "assigned_slots": assigned,
        "selected_frame_counts": stats,
        "duplicated_frames_by_slot": {},
        "duplicated_frame_count": 0,
        "frames_assigned": sum(assigned.values()),
        "direction_fallbacks": sorted(used_direction_fallbacks),
        "missing_slots": [index for index in range(act_info["actions"]) if str(index) not in assigned],
        "available_semantic_groups": [],
        "missing_semantic_groups": [],
        "unclassified_template_actions": [],
        "slot_layout": "exact_template_action_indices",
        "mapping_policy": "dense_optical_flow_retargeting_from_template_to_new_character",
        "action_intervals": template_report["action_intervals"],
        "template_actions": act_info["actions"],
        "template_frames": template_report["extracted_frames"],
        "motion_transfer": {
            "method": "opencv_farneback_dense_optical_flow",
            "template_actions": act_info["actions"],
            "template_frames": template_report["extracted_frames"],
            "transferred_actions": len(assigned),
            "anatomical_reconstruction": "motion-field retargeting; requires compatible silhouette/archetype",
        },
    }


def _unique_output_name(root, base):
    """Evita que una ejecución anterior bloquee una nueva generación."""
    output = Path(root) / "RESULTADOS"
    candidate = base
    index = 2
    while (output / f"{candidate}.spr").exists() or (output / f"{candidate}.act").exists() or (Path(root) / "PROYECTOS" / f"CREAR_{candidate}").exists():
        candidate = f"{base}_{index:02d}"
        index += 1
    return candidate



def _reference_relevance(name, record):
    """Puntuación conservadora por coincidencia del nombre en el título del recurso."""
    identity = pokemon_asset_identity(name)
    clean_names = [_plain_text(_clean_mob_name(name) or str(name)).casefold()]
    if identity:
        clean_names.append(_plain_text(identity[1]).casefold())
    title = _plain_text(record.get("title", "")).casefold()
    title_tokens = set(re.findall(r"[a-z0-9]+", title))
    best = 0
    for clean in clean_names:
        tokens = [t for t in re.findall(r"[a-z0-9]+", clean) if len(t) >= 3]
        overlap = sum(1 for token in tokens if token in title_tokens)
        if overlap:
            score = overlap * 10 + (15 if clean and clean in title else 0)
            best = max(best, score)
    if not best:
        return 0
    score = best
    if "sprite" in title or "monster" in title or "ragnarok" in title:
        score += 3
    return score



def _observed_action_group(record):
    """Solo aplicar una animación observada a un gesto explícito, no adivinado."""
    words=re.findall(r"[a-z]+",(str(record.get("title",""))+" "+str(record.get("source_filename",""))).casefold())
    mapping={"idle":0,"stand":0,"reposo":0,"walk":1,"caminar":1,"attack":2,"ataque":2,
             "damage":3,"hit":3,"dano":3,"death":4,"die":4,"muerte":4}
    groups={mapping[word] for word in words if word in mapping}
    return next(iter(groups)) if len(groups)==1 else None

def _prepare_visual_pose(refs, destination, progress=None):
    """Una referencia gráfica principal por personaje, sin mezclar estilos."""
    candidates=[]
    for record in refs.get("references",[]):
        try:
            folder=Path(refs["reference_folder"]).resolve()
            path=(folder/record["file"]).resolve()
            if path.parent!=folder:continue
            with Image.open(path) as source:
                # Una animación original puede empezar vacía, con una pose
                # incompleta o de transición. Examinar hasta 24 instantes
                # distribuidos por toda la fuente y elegir la figura más
                # completa. Nunca inferir que el bucle sea caminar/atacar.
                count=int(getattr(source,"n_frames",1))
                indices=sorted({round(i*(count-1)/max(1,min(count,24)-1)) for i in range(min(count,24))})
                best=None
                observed_group=_observed_action_group(record)
                observed=[]
                for i in indices:
                    source.seek(i)
                    pose=source.convert("RGBA")
                    has_alpha=pose.getchannel("A").getextrema()[0]<255
                    if max(pose.size)>512:
                        pose.thumbnail((512,512),Image.Resampling.LANCZOS)
                    if not has_alpha:
                        corners=[pose.getpixel(xy)[:3] for xy in [(0,0),(pose.width-1,0),(0,pose.height-1),(pose.width-1,pose.height-1)]]
                        if any(max(c[j] for c in corners)-min(c[j] for c in corners)>34 for j in range(3)):
                            continue
                        pose=_remove_flat_background(pose)
                    bbox=pose.getchannel("A").getbbox()
                    if not bbox or pose.getchannel("A").getextrema()[0]==255:
                        continue
                    image=pose.crop(bbox)
                    if min(image.size)<4:
                        continue
                    mask=(np.asarray(image.getchannel("A"))>=96).astype(np.uint8)
                    area=int(mask.sum())
                    if area<12:
                        continue
                    _,_,stats,_=cv2.connectedComponentsWithStats(mask,connectivity=8)
                    sizes=stats[1:,cv2.CC_STAT_AREA]
                    dominant=float(sizes.max()/area) if len(sizes) else 0
                    if dominant<.55:
                        continue
                    # Primero identidad, fondo real y figura aislada; después
                    # detalle visible sin premiar un lienzo transparente enorme.
                    # El punto de apoyo se calcula posteriormente en el rig.
                    score=(record.get("match_score",0),int(has_alpha),
                           min(image.width,image.height,128),min(area,128*128),round(dominant,3),-i)
                    if best is None or score>best[0]:
                        best=(score,image,record,i,count,len(indices))
                    if observed_group is not None and count>1:
                        # Copias limitadas y solo del recurso original elegido.
                        observed.append((i,image.copy()))
                if best is not None:
                    candidate=(*best,observed_group,observed)
                    if not candidates or candidate[0]>candidates[0][0]:
                        candidates=[candidate]
        except (OSError,ValueError,TypeError):
            continue
    if not candidates:
        raise RuntimeError("No hay una figura aislada utilizable. Importa una imagen del personaje con fondo transparente o plano y permiso de adaptación.")
    _,image,record,frame_index,source_count,sampled_count,observed_group,observed=max(candidates,key=lambda item:item[0])
    original_dimensions=list(image.size)
    mode=texture_mode(image)
    image,graphic_preparation=prepare_illustration(image)
    # El motor anterior admitía texturas de hasta 128 px. Conservar ese
    # detalle sin forzar ampliación ni aumentar el presupuesto de celdas.
    sampling=Image.Resampling.NEAREST if mode=="pixel_art" else Image.Resampling.LANCZOS
    image.thumbnail((MAX_REFERENCE_SIDE,MAX_REFERENCE_SIDE),sampling)
    graphic_preparation["texture_mode"]=mode
    graphic_preparation["texture_side_limit"]=MAX_REFERENCE_SIDE
    graphic_preparation["final_reference_dimensions"]=list(image.size)
    graphic_preparation.update(selected_source_frame=frame_index,source_frames=source_count,
                               sampled_source_frames=sampled_count,
                               texture_sampling="adaptive_single_pass_premultiplied_rgba")
    graphic_preparation["label"]+=" · figura completa y textura de una sola pasada"
    folder=Path(destination)/"idle"/str(record.get("direction",0))
    folder.mkdir(parents=True,exist_ok=True)
    image.save(folder/"base.png")
    native_animation=None
    if len(observed)>1:
        # Mismo factor de raster para todos los fotogramas observados. No
        # convertir una secuencia etiquetada en un bucle para cada acción.
        ratio=min(image.width/original_dimensions[0],image.height/original_dimensions[1])
        native_folder=Path(destination)/"OBSERVADAS"/str(observed_group)/str(record.get("direction",0))
        native_folder.mkdir(parents=True,exist_ok=True)
        poses=[]
        chosen=sorted({round(i*(len(observed)-1)/max(1,min(12,len(observed))-1)) for i in range(min(12,len(observed)))})
        for i in chosen:
            source_index,pose=observed[i]
            w,h=max(1,round(pose.width*ratio)),max(1,round(pose.height*ratio))
            if max(w,h)>MAX_REFERENCE_SIDE:continue
            if pose.size!=(w,h):
                pose,_=prepare_illustration(pose)
                if pose.size!=(w,h):pose=pose.resize((w,h),sampling)
            path=native_folder/f"frame_{source_index:04d}.png"
            pose.save(path);poses.append(str(path))
        if len(poses)>1:
            native_animation={"group":observed_group,"direction":int(record.get("direction",0))%8,
                              "frames":poses,"source_label":"acción explícita en metadatos/archivo"}
    if progress:
        progress(f"Referencia gráfica elegida: {record['title']} ({original_dimensions[0]}x{original_dimensions[1]} px; {record.get('license','')}).")
    return {"selected_reference":record,"source_image_dimensions":original_dimensions,
            "prepared_dimensions":list(image.size),"graphic_preparation":graphic_preparation,"native_animation":native_animation,"native_direction_slots":[record.get("direction",0)],
            "direction_policy":"Una vista real; las direcciones sin material propio se registran como aproximadas."}


def _process_from_references(name, root, output_suffix, project_folder, progress=None, overwrite=False,
                             output_name=None, template_pair=None, force_refresh=False,
                             reference_result=None, output_dir=None, classification=None):
    """Motor común para referencias web autorizadas e imágenes importadas."""
    clean_name=str(name).strip()
    if not clean_name:
        raise ValueError("Escribe el nombre del mob antes de procesarlo.")
    if not template_pair:
        raise ValueError("Selecciona una plantilla SPR/ACT de movimiento.")
    if _catalogue_identity(clean_name,root):
        # No convertir ilustraciones de un personaje de juego conocido en
        # sprites nuevos. Los diseños propios pueden usar identificadores propios.
        raise MissingVisualReference(clean_name,{"search_status":"requires_original_design","reference_count":0})
    refs=reference_result if reference_result is not None else search_visual_references(
        clean_name,root,progress=progress,force_refresh=force_refresh,catalogue_lookup=False)
    if not refs.get("reference_count"):
        raise MissingVisualReference(clean_name,refs)
    project=Path(root)/"PROYECTOS"/_safe_folder(clean_name)/project_folder/"EJECUCIONES"/uuid.uuid4().hex[:12]
    source=project/"ANIMACIONES"
    source.mkdir(parents=True,exist_ok=False)
    selected_pair=tuple(map(Path,template_pair))
    kind=infer_archetype(selected_pair,classification,load_profiles(root))
    candidates=list(refs.get("references",[]))
    while candidates:
        try:
            prepared=_prepare_visual_pose({**refs,"references":candidates},source,progress)
        except (OSError,ValueError,TypeError,RuntimeError) as exc:
            raise IllustrationUnavailable(f"No se pudo preparar una figura articulada: {exc}") from exc
        try:
            native=int(prepared["native_direction_slots"][0])%8
            path=source/"idle"/str(prepared["native_direction_slots"][0])/"base.png"
            with Image.open(path) as image:
                frames=IllustrationFrames(image.convert("RGBA"),kind,native,selected_pair[1],native_animation=prepared.get("native_animation"),texture=prepared["graphic_preparation"]["texture_mode"])
            break
        except (OSError,ValueError,TypeError,RuntimeError) as exc:
            candidates.remove(prepared["selected_reference"])
            if not candidates:
                raise IllustrationUnavailable(f"No se pudo preparar una figura articulada: {exc}") from exc
            if progress:progress(f"Ilustración inadecuada para el rig: {exc}. Probando otra referencia.")
    else:
        raise IllustrationUnavailable("No hay una figura válida para el rig.")
    rig=frames.rig.metadata()
    prepared["native_direction_slots"]=[native]
    prepared["direction_policy"]="Solo una vista observada; las demás son espejos y proyecciones 2D aproximadas."
    preview=project/"VISTAS.png"
    rig_preview=project/"RIG.png"
    frames.save_preview(preview)
    frames.rig.save_rig_preview(rig_preview)
    if progress:
        progress(f"Rig local: {len(rig['parts'])} zonas articuladas · {kind}; anatomía estimada, sin reconstrucción 3D.")
    output_base=_safe_folder(clean_name)+output_suffix
    out=_safe_folder(output_name) if output_name else output_base
    if not overwrite and output_name is None and output_dir is None:
        out=_unique_output_name(root,out)
    result=build_template_pair(None,selected_pair,root,out,overwrite=overwrite,
                               progress=progress,output_dir=output_dir,frame_provider=frames,
                               preparation_dir=project/"ANIMACIONES")
    _,act_info=parse_act(selected_pair[1])
    rig.update({"unique_rasterized_poses":len(frames.cache),"preview":str(rig_preview),
                "native_animation":frames.native_animation_summary()})
    (project/"RIG.json").write_text(json.dumps(rig,ensure_ascii=False,indent=2),encoding="utf-8")
    report_path=project/("PROCESAMIENTO_NUEVO.json" if output_suffix=="_NEW" else "PROCESAMIENTO_REFERENCIA.json")
    report_class={k:v for k,v in (classification or {"source":"manual"}).items() if k!="pair"}
    report_class.update(archetype=kind,template=selected_pair[0].stem)
    result.update({
        "reference_source_type":refs["source_type"],"reference_count":refs["reference_count"],
        "search_providers":refs.get("search_providers",{}),
        "reference_folder":refs["reference_folder"],"reference_manifest":refs["manifest"],
        "reference_preparation":prepared,"graphic_preparation":prepared["graphic_preparation"],"prepared_png_folder":str(source),
        "selected_reference":prepared["selected_reference"],
        "reference_search_queries":refs.get("search_variants",[]),
        "generation_report_path":str(report_path),
        "generation_method":"illustration_articulated_local_rig",
        "source_original_animation_used":False,"source_original_pixels_used":False,
        "template_motion_transfer":{"method":rig["engine"],"template_actions":act_info["actions"],
                                    "template_frames":len(act_info["frames"]),
                                    "anatomical_reconstruction":"rig 2D de zonas y anclajes estimados"},
        "illustration_rig":rig,"preview_path":str(preview),"rig_preview_path":str(rig_preview),
        "direction_fallbacks":rig["approximate_directions"],"classification":report_class,
        "limitations":["La ilustración procede de material propio o reutilizable; no usa el SPR de ENTRADA.",
                       "El rig estima zonas mediante silueta y arquetipo; no detecta anatomía semántica.",
                       "Solo una vista es observada. Las demás son aproximaciones 2D sin detalles ocultos.",
                       "Fuente, autor y licencia declarada deben verificarse antes de distribuir."],
    })
    report_path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    return result


# Conceptos genéricos, no nombres ni rasgos identificativos de personajes.
_GUIDANCE_QUERIES={"quadruped":"lizard","flying":"moth","jumping":"frog",
                   "floating":"jellyfish","melee":"ogre","ranged":"salamander"}


class ProceduralGuidance:
    """Una búsqueda rápida por familia y lote, también si no hay resultados.

    El buscador es auxiliar. Un error o ausencia de imagen jamás invalida
    el procesamiento local. Las referencias con licencia quedan en caché;
    los fallos se recuerdan solo durante la ejecución de este lote.
    """
    def __init__(self):
        self.cache={}

    def profile(self,kind,root,progress=None):
        query=_GUIDANCE_QUERIES[kind]
        if query in self.cache:
            return self.cache[query]
        report={"query":query,"status":"no_reusable_reference","providers":{}}
        selected=None
        try:
            if progress:progress(f"Buscando inspiración gráfica genérica (sin IA): {query}.")
            refs=search_visual_references(query,root,progress=progress,catalogue_lookup=False,quick=True)
            report.update(status=refs.get("search_status","no_reusable_reference"),
                          providers=refs.get("search_providers",{}),manifest=refs.get("manifest"))
            for record in refs.get("references",[]):
                folder=Path(refs["reference_folder"])
                path=folder/record["file"]
                if path.parent.resolve()!=folder.resolve():continue
                try:
                    with Image.open(path) as source:
                        for index in range(min(int(getattr(source,"n_frames",1)),3)):
                            source.seek(index)
                            im=source.convert("RGBA")
                            im.thumbnail((384,384),Image.Resampling.LANCZOS)
                            if im.getchannel("A").getextrema()[0]==255:
                                corners=[im.getpixel(xy)[:3] for xy in
                                         [(0,0),(im.width-1,0),(0,im.height-1),(im.width-1,im.height-1)]]
                                if any(max(c[i] for c in corners)-min(c[i] for c in corners)>34 for i in range(3)):
                                    continue
                                im=_remove_flat_background(im)
                            if im.getchannel("A").getextrema()[0]==255:continue
                            selected=analyze_isolated_image(im)
                            break
                    if selected:
                        report.update(status="used",profile=asdict(selected),reference={
                            k:record.get(k) for k in ("title","source_url","artist","license",
                                                     "license_url","search_provider")})
                        break
                except (OSError,ValueError,TypeError):
                    continue
            if selected is None and refs.get("reference_count"):
                report["status"]="reference_not_suitable"
        except Exception as exc:
            # La disponibilidad del proveedor es independiente de la
            # creación del SPR/ACT. No convertirla en un error de lote.
            report.update(status="unavailable",error=str(exc))
        if progress:
            progress("Inspiración web aplicada como categorías generales." if selected else
                     "Sin referencia web apta; se continúa con la generación local.")
        self.cache[query]=(selected,report)
        return selected,report


def _process_procedural(name,root,output_suffix,project_folder,progress=None,overwrite=False,
                        output_name=None,template_pair=None,output_dir=None,classification=None,variant=0,
                        source_pair=None,guidance=None):
    """Genera una criatura original desde categorías, nunca desde píxeles de referencia."""
    clean_name=str(name).strip()
    if not clean_name:
        raise ValueError("Escribe el nombre o identificador del mob.")
    if not template_pair:
        raise ValueError("Selecciona una plantilla SPR/ACT de movimiento.")
    selected_pair=tuple(map(Path,template_pair))
    kind=infer_archetype(selected_pair,classification,load_profiles(root))
    local_profile=None
    analysis={"status":"not_applicable"}
    if source_pair:
        try:
            local_profile,count=analyze_visual_pair(*source_pair)
            analysis={"status":"used","profile":asdict(local_profile),"views":count}
            if progress:
                progress(f"Perfil visual local: {local_profile.tone}, {local_profile.shape}, masa {local_profile.mass} ({count} vistas).")
        except (OSError,ValueError,TypeError,RuntimeError,struct.error,IndexError) as exc:
            analysis={"status":"unavailable","reason":str(exc)}
            if progress:progress(f"No se pudo analizar el SPR/ACT de ENTRADA; se usará diseño original alternativo ({exc}).")
    web_profile,web_report=guidance.profile(kind,root,progress) if guidance else (None,{"status":"disabled"})
    # Incluso sin ENTRADA válida o sin red, generar anatomía orgánica.
    # El tono del fallback se elige de manera reproducible (no por el nombre
    # de ningún personaje ni por una tabla de aspectos protegidos).
    origin="input" if local_profile else "web" if web_profile else "generic"
    if origin=="generic":
        seed_index=int(hashlib.sha256(f"{clean_name.casefold()}|{kind}|{variant}".encode()).hexdigest()[:8],16)
        fallback_shape="alta" if kind in {"melee","ranged"} else "compacta"
        profile=VisualProfile(TONES[seed_index%len(TONES)],fallback_shape,"densa")
    else:
        profile=local_profile or web_profile
    design=make_design(clean_name,kind,variant,visual_profile=profile,
                       inspiration_tone=web_profile.tone if local_profile and web_profile else None)
    project=Path(root)/"PROYECTOS"/_safe_folder(clean_name)/project_folder/"EJECUCIONES"/uuid.uuid4().hex[:12]
    project.mkdir(parents=True,exist_ok=False)
    frames=ProceduralFrames(design,selected_pair[1])
    metadata=design.metadata()
    metadata.update({"source_visual_analysis":analysis,"web_guidance":web_report,"visual_profile_origin":origin})
    manifest=project/"DISENO_PROCEDURAL.json"
    manifest.write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding="utf-8")
    preview=project/"VISTAS.png"
    frames.save_preview(preview)
    if progress:
        progress(f"Diseño original: {design.family} · {design.palette_name} · variante {variant} · {kind}.")
    out=_safe_folder(output_name) if output_name else _safe_folder(clean_name)+output_suffix
    if not overwrite and output_name is None and output_dir is None:
        out=_unique_output_name(root,out)
    result=build_template_pair(None,selected_pair,root,out,overwrite=overwrite,
                               progress=progress,output_dir=output_dir,frame_provider=frames,
                               preparation_dir=project/"ANIMACIONES")
    report_path=project/"PROCESAMIENTO_PROCEDURAL.json"
    metadata.update({"rasterized_unique_poses":len(frames.cache),"preview":str(preview)})
    manifest.write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding="utf-8")
    report_class={k:v for k,v in (classification or {"source":"manual"}).items() if k!="pair"}
    report_class.update({"archetype":kind,"template":selected_pair[0].stem})
    result.update({
        "reference_source_type":"procedural_original","reference_count":0,"search_providers":web_report.get("providers",{}),
        "source_visual_analysis":analysis,"web_guidance":web_report,"visual_profile_origin":origin,
        "reference_folder":str(project),"reference_manifest":str(manifest),
        "procedural_design":metadata,"generation_report_path":str(report_path),
        "generation_method":"organic_guided_original_creature","source_original_animation_used":False,
        "source_original_pixels_used":False,"direction_fallbacks":[],
        "classification":report_class,"preview_path":str(preview),
        "limitations":["Diseño original por categorías generales, no reconstruye rasgos identificativos ni contornos de ENTRADA.",
                       "La plantilla aporta estructura ACT y presupuesto SPR; el movimiento es articulación propia.",
                       "La compresión de poses puede simplificar algunos gestos; revisar en el cliente."],
    })
    report_path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    return result


class AutomaticIllustrations:
    """Busca por identidad, con caché por lote y sin sustituciones por arquetipo."""
    def __init__(self,online=False):
        self.online=online
        self.cache={}
        self.used={}
        self.rejected=set()

    def references(self,name,root,kind,progress=None,force_refresh=False):
        key=(str(Path(root).resolve()),name.casefold())
        identity=_catalogue_identity(name,root)
        known=bool(identity)
        variants=name_variants(name,root)
        if identity and progress:
            progress(f"Identidad de catálogo: {identity[1]} (#{identity[0]}). Se consultan fichas por nombre y alias.")
        if key not in self.cache:
            try:
                if self.online:
                    # Para nombres de juegos, solo catálogo informativo.
                    refs=search_visual_references(name,root,progress=progress,force_refresh=force_refresh,
                                                   catalogue_lookup=known,quick=True)
                else:
                    refs=None if known else own_reference_by_name(name,root,variants)
                status=(refs or {}).get("search_status","no_reusable_reference")
                report={"status":status,"query":name,"names":variants,
                        "providers":(refs or {}).get("search_providers",{}),
                        "manifest":(refs or {}).get("manifest"),
                        "search_variants":(refs or {}).get("search_variants",[]),
                        "reason":(refs or {}).get("reason")}
                self.cache[key]=(refs,report)
            except (OSError,RuntimeError) as exc:
                self.cache[key]=(None,{"status":"service_unavailable","query":name,"names":variants,"reason":str(exc)})
        refs,report=self.cache[key]
        report=dict(report)
        if known:
            report.update(status="requires_original_design",
                          reason=f"Identificado como {identity[1]} (#{identity[0]}); fichas de catálogo únicamente, sin sustitución.")
            return None,report
        if refs and refs.get("reference_count"):
            records=[]
            for item in refs.get("references",[]):
                digest=item.get("sha256") or item.get("source_url")
                if digest and (digest,kind) in self.rejected:continue
                if digest and digest in self.used and self.used[digest]!=key:continue
                records.append(item)
            if records:
                return {**refs,"references":records,"reference_count":len(records)},report
            report["status"]="unsuitable_illustration" if any(
                ((item.get("sha256") or item.get("source_url")),kind) in self.rejected
                for item in refs.get("references",[])) else "duplicate_reference"
        return None,report

    def mark_rejected(self,refs,kind):
        for item in refs.get("references",[]):
            digest=item.get("sha256") or item.get("source_url")
            if digest:self.rejected.add((digest,kind))

    def mark_used(self,name,root,reference):
        digest=reference.get("sha256") or reference.get("source_url")
        if digest:self.used[digest]=(str(Path(root).resolve()),name.casefold())


def _record_illustration_attempt(result,report,used):
    result["illustration_search"]={**report,"used":used}
    # Mantener también el informe de las llamadas sin escala.
    path=result.get("generation_report_path")
    if path:
        Path(path).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    return result


def _generate_visual(name,root,suffix,project,progress=None,*,generation_mode="procedural",variant=0,
                     overwrite=False,output_name=None,template_pair=None,force_refresh=False,
                     output_dir=None,classification=None,source_pair=None,guidance=None,illustration_session=None):
    if generation_mode=="illustrated":
        session=illustration_session or AutomaticIllustrations()
        kind=infer_archetype(tuple(map(Path,template_pair)),classification,load_profiles(root))
        refs,report=session.references(name,root,kind,progress,force_refresh)
        if refs:
            try:
                result=_process_from_references(name,root,suffix,project,progress,overwrite=overwrite,
                    output_name=output_name,template_pair=template_pair,reference_result=refs,
                    output_dir=output_dir,classification=classification)
            except IllustrationUnavailable as exc:
                session.mark_rejected(refs,kind)
                report.update(status="unsuitable_illustration",reason=str(exc))
            else:
                session.mark_used(name,root,result.get("selected_reference",{}))
                return _record_illustration_attempt(result,{**report,"status":"used"},True)
        if progress:progress(f"{name}: pendiente de referencia ({report.get('status')}); no se genera un sustituto.")
        raise MissingVisualReference(name,{"search_status":report.get("status","no_reusable_reference"),
                    "search_providers":report.get("providers",{}),"manifest":report.get("manifest"),
                    "search_variants":report.get("search_variants") or report.get("names",[]),
                    "reason":report.get("reason")})
    if generation_mode=="procedural":
        return _process_procedural(name,root,suffix,project,progress,overwrite=overwrite,
                output_name=output_name,template_pair=template_pair,output_dir=output_dir,
                classification=classification,variant=variant,source_pair=source_pair,guidance=guidance)
    if generation_mode=="references":
        return _process_from_references(name,root,suffix,project,progress,overwrite=overwrite,
                output_name=output_name,template_pair=template_pair,force_refresh=force_refresh,
                output_dir=output_dir,classification=classification)
    raise ValueError(f"Modo de generación desconocido: {generation_mode}.")


def discover_official_templates(root):
    """Descubre parejas SPR/ACT oficiales de MOB y NPC (con compatibilidad legacy)."""
    root = Path(root).resolve()
    folders = (
        ("MOB", root / "PLANTILLAS_MOB"),
        ("NPC", root / "PLANTILLAS_NPC"),
        ("LEGACY", root / "PLANTILLAS"),
    )
    templates = []
    seen = set()
    for template_type, folder in folders:
        if not folder.is_dir():
            continue
        for act_path in sorted(folder.glob("*.act"), key=lambda path: path.stem.casefold()):
            spr_path = act_path.with_suffix(".spr")
            if not spr_path.is_file():
                continue
            pair_key = (act_path.stem.casefold(), str(folder.resolve()).casefold())
            if pair_key in seen:
                continue
            seen.add(pair_key)
            try:
                # La pareja solo se ofrece si ambos archivos se pueden interpretar.
                _, indexed, rgba, _ = read_spr(spr_path)
                _, info = parse_act(act_path)
                frame_counts = [0] * info["actions"]
                visible_counts = [0] * info["actions"]
                for frame in info["frames"]:
                    frame_counts[frame["action"]] += 1
                    if frame["layers"]:
                        visible_counts[frame["action"]] += 1
                templates.append({
                    "name": act_path.stem, "type": template_type,
                    "spr": spr_path, "act": act_path,
                    "actions": info["actions"], "total_frames": len(info["frames"]),
                    "indexed_sprites": len(indexed), "rgba_sprites": len(rgba),
                    "spr_frames": len(indexed) + len(rgba),
                    "visible_frames": sum(visible_counts), "frame_counts": frame_counts,
                    "nonempty_actions": sum(1 for count in visible_counts if count),
                })
            except Exception as exc:
                templates.append({
                    "name": act_path.stem, "type": template_type,
                    "spr": spr_path, "act": act_path, "error": str(exc),
                })
    return templates


def default_official_template(templates, archetype="melee"):
    """Selecciona el patrón de movimiento predeterminado para cada arquetipo."""
    normalized = {
        str(item.get("name", "")).casefold().replace("-", "_").replace(" ", "_"): item
        for item in templates
        if not item.get("error") and item.get("type", "MOB") in ("MOB", "LEGACY")
    }
    preferred = ARCHETYPES.get(str(archetype).casefold())
    if preferred is None:
        raise ValueError(f"Arquetipo de movimiento no reconocido: {archetype}")
    for name in preferred:
        if name in normalized:
            return normalized[name]
    # No sustituir silenciosamente una plantilla específica por Poporing u otra
    # locomoción incompatible: si falta la plantilla requerida, avisar al usuario.
    return None


def process_mob_from_local_poses(spr_path, act_path, root, progress=None, overwrite=False,
                              output_name=None, force_refresh=False, official_template_pair=None,
                              classification=None, output_dir=None):
    """Genera desde la pareja local y una plantilla de movimiento, sin red ni IA."""
    spr_path, act_path, root = Path(spr_path), Path(act_path), Path(root).resolve()
    if official_template_pair is None:
        classification = select_mob_template(spr_path.stem, discover_official_templates(root), load_profiles(root))
        official_template_pair = classification["pair"]
    selected_pair = tuple(map(Path, official_template_pair))
    name = output_name or _safe_folder(spr_path.stem)
    project = root / "PROYECTOS" / _safe_folder(spr_path.stem) / "PLANTILLA" / "EJECUCIONES" / uuid.uuid4().hex[:12]
    source = project / "ANIMACIONES"
    source.mkdir(parents=True, exist_ok=False)
    local = _extract_act_sequences(spr_path, act_path, project / "POSES_ORIGINALES", action_filter=set(range(8)))
    for direction in range(8):
        entry = next((f for f in local["frame_map"] if f["action"] == direction), None)
        if entry is None:
            continue
        with Image.open(entry["file"]) as image:
            image = image.convert("RGBA")
            bbox = image.getchannel("A").getbbox()
            if bbox is None:
                continue
            image = image.crop(bbox)
            # Escala entera de pixel art, sin inventar detalle ni reducirlo.
            if max(image.size) <= 64:
                image = image.resize((image.width * 2, image.height * 2), Image.Resampling.NEAREST)
            folder = source / "idle" / str(direction)
            folder.mkdir(parents=True, exist_ok=True)
            image.save(folder / "base.png")
    if progress:
        progress(f"{spr_path.stem}: plantilla {selected_pair[0].stem}; poses de ENTRADA, procesamiento local.")
    mapping = _retarget_template_motion(*selected_pair, source, source, progress=progress)
    result = build_template_pair(source, selected_pair, root, name, overwrite=overwrite, progress=progress, output_dir=output_dir)
    result["template_structure"].update({"assigned_slots": mapping["assigned_slots"],
                                          "unassigned_slots": mapping["missing_slots"]})
    result["reference_source_type"] = "local_existing_spr_act"
    result["reference_folder"] = str(project / "POSES_ORIGINALES")
    result["generation_method"] = "local_optical_flow_compact_sprite_banks_and_exact_act_timing"
    result["template_motion_transfer"] = mapping["motion_transfer"]
    result["direction_fallbacks"] = mapping.get("direction_fallbacks", [])
    result["classification"] = {k:v for k,v in (classification or {"source":"manual"}).items() if k != "pair"}
    (project / "PROCESAMIENTO_REFERENCIA.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    return result


def process_mob_from_template(spr_path, act_path, root, progress=None, overwrite=False,
                              output_name=None, force_refresh=False, official_template_pair=None,
                              classification=None, output_dir=None, generation_mode="procedural",variant=0,
                              online_guidance=False,guidance=None,illustration_session=None):
    """Generación local guiada por ilustración o categorías visuales de ENTRADA."""
    spr_path=Path(spr_path)
    if official_template_pair is None:
        classification=select_mob_template(spr_path.stem,discover_official_templates(root),load_profiles(root))
        official_template_pair=classification["pair"]
    return _generate_visual(spr_path.stem,Path(root),"","PLANTILLA",progress,
                    overwrite=overwrite,output_name=output_name or spr_path.stem,
                    template_pair=official_template_pair,force_refresh=force_refresh,
                    output_dir=output_dir,classification=classification,generation_mode=generation_mode,variant=variant,
                    source_pair=(spr_path,Path(act_path)) if act_path is not None else None,
                    guidance=(guidance or ProceduralGuidance()) if online_guidance and generation_mode=="procedural" else None,
                    illustration_session=(illustration_session or AutomaticIllustrations(online_guidance)) if generation_mode=="illustrated" else None)


def _visual_at_real_size(generate, name, root, size_info, calibration, progress=None, overwrite=False):
    """Solo publica el resultado con calibración real; evita ampliar el SPR."""
    root=Path(root)
    height=float(size_info["height_cm"])
    calibrated_visual_height(height,calibration)
    output=root/"RESULTADOS"
    name=_safe_folder(name)
    if not overwrite and any((output/f"{name}.{ext}").exists() for ext in ("spr","act")):
        raise FileExistsError(f"Ya existe {name} en RESULTADOS.")
    projects=root/"PROYECTOS"; projects.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="plantilla_real_",dir=projects) as tmp:
        stage=Path(tmp)
        generated=generate(stage)
        # Los recursos finales permanecen en la etapa temporal hasta superar
        # tamaño, referencias y coherencia de los PNG/plan de animación.
        scaled=scale_pair_to_real_height(generated["output_spr"],generated["output_act"],stage/"CALIBRADO",
                height,size_info=size_info,calibration=calibration,progress=progress,output_name=name,
                overwrite=False,allow_raster_2x=False)
        scaling=scaled["scaling"]
        validation=analyze_pair(scaled["output_spr"],scaled["output_act"])
        valid=(not validation.get("invalid_sprite_references")
               and validation["action_count"]==generated["act_actions"]
               and sum(a["frames"] for a in validation["actions"])==generated["act_frames"])
        if not valid:
            raise RuntimeError("La salida escalada no conserva la estructura de plantilla.")
        if abs(scaling["actual_visible_height_px"]-scaling["target_visible_height_px"])>2:
            raise RuntimeError("La salida no conserva la altura visual dentro de 2 px.")
        if generated.get("animation_plan"):
            # El tamaño real solo modifica el ACT. Reutiliza exactamente las
            # PNG creadas en la preparación y actualiza la geometría final.
            export_animation_sources(scaled["output_spr"],scaled["output_act"],
                                     Path(generated["animation_plan"]).parent,write_cells=False)
        output.mkdir(parents=True,exist_ok=True)
        final_spr,final_act=output/f"{name}.spr",output/f"{name}.act"
        if not overwrite and (final_spr.exists() or final_act.exists()):
            raise FileExistsError(f"Ya existe {name} en RESULTADOS.")
        Path(scaled["output_spr"]).replace(final_spr)
        Path(scaled["output_act"]).replace(final_act)
        scaled.update(output_spr=str(final_spr),output_act=str(final_act))
        scale_report=projects/Path(generated["output_spr"]).stem/"ESCALADO_TAMANO_REAL.json"
        scale_report.parent.mkdir(parents=True,exist_ok=True)
        scale_report.write_text(json.dumps(scaled,ensure_ascii=False,indent=2),encoding="utf-8")
    result={**generated,**scaled,"mob":name,"factor":scaling["factor"],
            "spr_dimensions_before":scaling["spr_dimensions_before"],
            "spr_dimensions_after":scaling["spr_dimensions_after"],"animation_validation":validation,
            "output_integrity":{"valid":True,"issues":[]},
            "animation_complete":False}
    report_path=generated.get("generation_report_path")
    if report_path:
        Path(report_path).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    return result


def process_template_at_real_size(spr,act,root,size_info,calibration,progress=None,
                                  overwrite=False,official_template_pair=None,classification=None,force_refresh=False,
                                  generation_mode="procedural",variant=0,online_guidance=False,guidance=None,illustration_session=None):
    spr,act=Path(spr),Path(act)
    return _visual_at_real_size(
        lambda stage:process_mob_from_template(spr,act,root,progress=progress,overwrite=False,
                            official_template_pair=official_template_pair,classification=classification,
                            force_refresh=force_refresh,output_dir=stage,generation_mode=generation_mode,variant=variant,
                            online_guidance=online_guidance,guidance=guidance,illustration_session=illustration_session),
        spr.stem,root,size_info,calibration,progress,overwrite)


def process_template_batch(mobs, root, progress=None, overwrite=False, *, size_settings, force_refresh=False,generation_mode="procedural",variant=0,online_guidance=False):
    """Una clasificación y una altura por pareja; todas con calibración común."""
    templates = discover_official_templates(root)
    profiles = load_profiles(root)
    results, errors, pending = [], [], []
    guidance=ProceduralGuidance() if online_guidance and generation_mode=="procedural" else None
    illustration_session=AutomaticIllustrations(online_guidance) if generation_mode=="illustrated" else None
    for index, (spr, act) in enumerate(mobs, 1):
        try:
            if act is None:
                raise ValueError("Falta ACT correspondiente en ENTRADA.")
            selected = select_mob_template(spr.stem, templates, profiles)
            size_info = size_settings["sizes"].get(spr.stem)
            if not size_info:
                raise ValueError("No hay altura física; no se genera una salida sin calibrar.")
            def log(msg):
                if progress:
                    progress(f"[{index}/{len(mobs)}] {msg}")
            log(f"{spr.stem}: {selected['archetype']} → {selected['template']} ({selected['confidence']}).")
            result = process_template_at_real_size(
                spr, act, root, size_info, size_settings["calibration"], progress=log,
                overwrite=overwrite, official_template_pair=selected["pair"], classification=selected, force_refresh=force_refresh,
                generation_mode=generation_mode,variant=variant,online_guidance=online_guidance,guidance=guidance,
                illustration_session=illustration_session)
            results.append({"mob":spr.stem,**result})
        except MissingVisualReference as exc:
            pending.append({"mob":spr.stem,"status":exc.status,"providers":exc.providers,"error":str(exc),
                            "manifest":exc.manifest,"queries":exc.queries,"reason":exc.reason,
                            "previous_output_preserved":any((Path(root)/"RESULTADOS"/f"{spr.stem}.{ext}").exists() for ext in ("spr","act"))})
        except IllustrationUnavailable as exc:
            pending.append({"mob":spr.stem,"status":"unsuitable_illustration","error":str(exc),
                            "previous_output_preserved":any((Path(root)/"RESULTADOS"/f"{spr.stem}.{ext}").exists() for ext in ("spr","act"))})
        except Exception as exc:
            errors.append({"mob":spr.stem,"error":str(exc)})
    return summarize_results(results, errors, len(mobs), pending_references=pending)


def process_new_mob(name, root, progress=None, overwrite=False, output_name=None, force_refresh=False,
                    official_template_pair=None, size_info=None, calibration=None, classification=None,
                    generation_mode="procedural",variant=0,online_guidance=False):
    """Creación por identificador con generación procedural predeterminada."""
    if not official_template_pair:
        raise ValueError("Selecciona una plantilla SPR/ACT para definir la animación.")
    root=Path(root).resolve()
    guidance=ProceduralGuidance() if online_guidance and generation_mode=="procedural" else None
    illustration_session=AutomaticIllustrations(online_guidance) if generation_mode=="illustrated" else None
    if size_info is None or calibration is None:
        # API histórica sin escalado; la interfaz siempre aporta tamaño real.
        return _generate_visual(name,root,"_NEW","PREPARACION",progress,
                    overwrite=overwrite,output_name=output_name,template_pair=official_template_pair,
                    force_refresh=force_refresh,classification=classification,
                    generation_mode=generation_mode,variant=variant,guidance=guidance,illustration_session=illustration_session)
    out=_safe_folder(output_name) if output_name else _safe_folder(name)+"_NEW"
    return _visual_at_real_size(lambda stage:_generate_visual(
            name,root,"_NEW","PREPARACION",progress,output_name=out,
            template_pair=official_template_pair,force_refresh=force_refresh,
            output_dir=stage,classification=classification,generation_mode=generation_mode,variant=variant,guidance=guidance,illustration_session=illustration_session),
        out,root,size_info,calibration,progress,overwrite)


def process_image_mob(name,root,source,source_type,authorized,size_info,calibration,
                     official_template_pair,classification=None,output_name=None,overwrite=False,progress=None):
    """Importa material de uso autorizado y genera por el mismo motor visual."""
    if _catalogue_identity(name,root):
        raise MissingVisualReference(name,{"search_status":"requires_original_design","reference_count":0})
    refs=import_visual_reference(name,root,source,source_type,authorized)
    out=_safe_folder(output_name) if output_name else _safe_folder(name)+"_NEW"
    return _visual_at_real_size(lambda stage:_process_from_references(
            name,root,"_NEW","PREPARACION",progress,output_name=out,
            template_pair=official_template_pair,reference_result=refs,
            output_dir=stage,classification=classification),
        out,root,size_info,calibration,progress,overwrite)


def process_all_mobs(mobs, root, progress=None):
    """Procesa mobs existentes con el escalado SPR/ACT automático 2x original.

    No rasteriza y vuelve a cuantizar los sprites ni reconstruye el ACT desde PNG:
    process_pair conserva los frames/paleta SPR y escala las dimensiones y
    coordenadas ACT como hacía el flujo individual anterior.
    """
    from hikariro_toolkit import process_pair

    root = Path(root).resolve()
    results, errors = [], []
    total = len(mobs)
    for index, (spr, act) in enumerate(mobs, 1):
        name = Path(spr).stem
        try:
            spr, act = Path(spr), Path(act)
            if not spr.is_file():
                raise FileNotFoundError(f"No se encuentra el SPR de entrada: {spr}")
            if not act.is_file():
                raise FileNotFoundError(f"No se encuentra el ACT de entrada: {act}")
            if progress:
                progress(f"[{index}/{total}] {name}: aplicando escalado SPR/ACT automático 2x...")
            report = process_pair(spr, act, root, progress=progress)
            output_spr = root / "RESULTADOS" / spr.name
            output_act = root / "RESULTADOS" / act.name
            validation = analyze_pair(output_spr, output_act)
            report.update({
                "mob": name,
                "original_spr": str(spr),
                "original_act": str(act),
                "output_spr": str(output_spr),
                "output_act": str(output_act),
                "animation_validation": validation,
                "output_integrity": {
                    "valid": (
                        report.get("act_actions") == validation.get("action_count")
                        and not validation.get("invalid_sprite_references")
                        and report.get("act_frames") == sum(action.get("frames", 0) for action in validation.get("actions", []))
                    ),
                    "issues": []
                }
            })
            if not report["output_integrity"]["valid"]:
                report["output_integrity"]["issues"].append(
                    "La validación de salida detecta diferencias en acciones, frames o referencias SPR."
                )
            report["animation_complete"] = (
                report["output_integrity"]["valid"]
                and not validation.get("static_actions")
                and not validation.get("empty_actions")
            )
            report["animation_quality"] = "ORIGINAL_SPR_FRAMES_AND_PALETTE_PRESERVED_ACT_COORDINATES_SCALED"
            results.append(report)
            if progress:
                progress(
                    f"[{index}/{total}] {name}: SPR ampliado a {report.get('factor', 2)}x; "
                    f"{report.get('act_actions', 0)} acciones y {report.get('act_frames', 0)} frames verificados."
                )
        except Exception as exc:
            errors.append({"mob": name, "error": str(exc), "traceback": traceback.format_exc()})
            if progress:
                progress(f"[{index}/{total}] ERROR {name}: {exc}")
    return summarize_results(results, errors, total)
