# -*- coding: utf-8 -*-
"""Procesamiento masivo sin IA: reutiliza animaciones reales de SPR/ACT y referencias web."""
from __future__ import annotations

import json
import re
import traceback
from pathlib import Path
from PIL import Image

from creator import search_web_references
from hikariro_toolkit import read_spr, parse_act, indexed_image
from mob_builder import create_from_pngs
from animation_validator import analyze_pair


GROUPS = ("idle", "walk", "attack", "damage", "death")


def _safe_folder(value):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", value).strip("_") or "mob"


def _extract_act_sequences(spr_path, act_path, destination, progress=None):
    """Compone los frames visibles de cada acción/dirección usando capas ACT reales."""
    version, indexed, rgba, palette = read_spr(spr_path)
    act_data, info = parse_act(act_path)
    images = []
    for w, h, pixels in indexed:
        images.append(indexed_image(w, h, pixels, palette))
    for w, h, raw in rgba:
        images.append(Image.frombytes("RGBA", (w, h), raw))

    destination = Path(destination)
    counts = {g: 0 for g in GROUPS}
    frame_map = []
    for frame in info["frames"]:
        action = frame["action"]
        group_index, direction = divmod(action, 8)
        if group_index >= len(GROUPS):
            continue
        layers = []
        for offset in frame["layers"]:
            sprite_index = int.from_bytes(act_data[offset + 8:offset + 12], "little", signed=True)
            sprite_type = int.from_bytes(act_data[offset + 12:offset + 16], "little")
            if sprite_index < 0:
                continue
            absolute = sprite_index if sprite_type == 0 else len(indexed) + sprite_index
            if absolute >= len(images):
                continue
            x = int.from_bytes(act_data[offset:offset + 4], "little", signed=True)
            y = int.from_bytes(act_data[offset + 4:offset + 8], "little", signed=True)
            layers.append((images[absolute], x, y))
        if not layers:
            continue
        min_x = min(x for im, x, y in layers)
        min_y = min(y for im, x, y in layers)
        max_x = max(x + im.width for im, x, y in layers)
        max_y = max(y + im.height for im, x, y in layers)
        width, height = max_x - min_x, max_y - min_y
        if width < 1 or height < 1 or width > 2048 or height > 2048:
            continue
        canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        for layer, x, y in layers:
            canvas.alpha_composite(layer, (x - min_x, y - min_y))
        group = GROUPS[group_index]
        folder = destination / group / str(direction)
        folder.mkdir(parents=True, exist_ok=True)
        filename = folder / f"frame_{counts[group]:04d}_a{action:02d}_f{frame['frame']:03d}.png"
        canvas.save(filename)
        counts[group] += 1
        frame_map.append({"action": action, "direction": direction, "frame": frame["frame"], "file": str(filename)})
    return {"spr_version": f"0x{version:04X}", "act_version": f"0x{info['version']:04X}",
            "source_actions": info["actions"], "extracted_frames": len(frame_map),
            "frames_by_group": counts, "frame_map": frame_map}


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
    """Crea ciclos 2D básicos para acciones ausentes desde la pose idle de cada dirección."""
    destination = Path(destination)
    idle_root = destination / "idle"
    generated = []
    if not idle_root.is_dir():
        return generated
    for direction in range(8):
        idle_dir = idle_root / str(direction)
        idle_files = sorted(idle_dir.glob("*.png"))
        if not idle_files:
            continue
        try:
            with Image.open(idle_files[0]) as opened:
                base = opened.convert("RGBA")
        except Exception:
            continue
        width, height = base.size
        if len(idle_files) == 1:
            breathe_dir = idle_root / str(direction)
            for index, (sx, sy, dy) in enumerate(((1.00, 0.96, 1), (1.00, 1.00, 0), (1.00, 1.04, -1), (1.00, 1.00, 0))):
                _procedural_pose(base, scale_x=sx, scale_y=sy, dy=dy).save(
                    breathe_dir / f"procedural_breathe_{index:03d}.png")
            generated.append({"action": "idle", "direction": direction, "frames": 4,
                              "method": "2D breathing transform of single idle frame"})
        definitions = {
            "walk": [
                (1.00, 0.96, -5, -1, 1, None, 255),
                (0.98, 1.04, 4, 1, -2, None, 255),
                (1.00, 0.96, 5, -1, 2, None, 255),
                (0.98, 1.04, -4, 1, -1, None, 255),
            ],
            "attack": [
                (1.00, 1.00, -4, 0, 0, None, 255),
                (1.12, 0.96, -10, max(1, width // 14), 0, None, 255),
                (1.18, 0.92, -14, max(2, width // 8), 0, None, 255),
                (1.00, 1.00, 4, 0, 0, None, 255),
            ],
            "damage": [
                (1.00, 1.00, 7, -2, 0, (255, 40, 40), 255),
                (0.96, 1.02, 12, 2, 0, (255, 30, 30), 255),
                (1.00, 1.00, 5, -1, 0, (255, 40, 40), 255),
            ],
            "death": [
                (1.00, 0.96, 18, 0, max(1, height // 12), None, 255),
                (0.94, 0.90, 42, 0, max(2, height // 7), None, 220),
                (0.88, 0.78, 72, 0, max(3, height // 4), None, 170),
                (0.82, 0.62, 88, 0, max(4, height // 3), None, 110),
            ],
        }
        for action, poses in definitions.items():
            action_dir = destination / action / str(direction)
            if action_dir.exists() and any(action_dir.glob("*.png")):
                continue
            action_dir.mkdir(parents=True, exist_ok=True)
            for index, (sx, sy, angle, dx, dy, tint, opacity) in enumerate(poses):
                frame = _procedural_pose(base, sx, sy, angle, dx, dy, tint, opacity)
                frame.save(action_dir / f"procedural_{index:03d}.png")
            generated.append({"action": action, "direction": direction, "frames": len(poses),
                              "method": "2D transform of first idle frame"})
            if progress:
                progress(f"Animación procedural {action}/{direction}: {len(poses)} frames")
    return generated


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
    """Prepara PNGs desde una referencia descargada y crea las ocho poses base."""
    destination = Path(destination)
    candidates = []
    for record in reference_result.get("references", []):
        path = Path(reference_result["reference_folder"]) / record["file"]
        if not path.is_file():
            continue
        try:
            with Image.open(path) as source:
                is_animated = bool(getattr(source, "is_animated", False))
                frames = []
                if is_animated:
                    for index in range(min(getattr(source, "n_frames", 1), 32)):
                        source.seek(index)
                        frames.append(source.convert("RGBA"))
                else:
                    frames.append(source.convert("RGBA"))
                if frames:
                    # Preferir una imagen con transparencia real y dimensiones razonables.
                    transparent = sum(1 for im in frames[:1] if im.getchannel("A").getextrema()[0] < 255)
                    candidates.append((transparent, min(frames[0].width * frames[0].height, 4000000), path.name, frames))
        except Exception:
            continue
    if not candidates:
        raise RuntimeError("Se encontraron referencias, pero ninguna se pudo abrir como imagen utilizable.")
    candidates.sort(key=lambda item: (-item[0], abs(item[1] - 65536)))
    _, _, chosen_name, frames = candidates[0]
    # Normalizar todos los frames de un GIF a un lienzo común; en una imagen fija
    # solo habrá un frame y el ciclo de reposo se completará después con respiración 2D.
    normalized = []
    for source_frame in frames:
        idle_base = source_frame.convert("RGBA")
        if idle_base.getchannel("A").getextrema()[0] == 255:
            idle_base = _remove_flat_background(idle_base)
        bbox = idle_base.getchannel("A").getbbox()
        if not bbox:
            continue
        idle_base = idle_base.crop(bbox)
        idle_base.thumbnail((112, 112), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        canvas.alpha_composite(idle_base, ((128-idle_base.width)//2, (128-idle_base.height)//2 + 8))
        normalized.append(canvas)
    if not normalized:
        raise RuntimeError("La referencia elegida no contiene un sujeto visible después de preparar la transparencia.")
    # Una sola vista de origen no permite deducir ocho vistas auténticas.
    # Se crean slots espejados/ligeramente inclinados y quedan documentados como aproximaciones.
    idle_frames = []
    for direction in range(8):
        folder = destination / "idle" / str(direction)
        folder.mkdir(parents=True, exist_ok=True)
        for frame_index, canvas in enumerate(normalized):
            pose = canvas.copy()
            if direction in (3, 4, 5):
                pose = pose.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            if direction in (1, 2, 6, 7):
                pose = pose.rotate(3 if direction in (1, 2) else -3, resample=Image.Resampling.BICUBIC)
            output_frame = folder / f"reference_idle_{frame_index:03d}.png"
            pose.save(output_frame)
            idle_frames.append(str(output_frame))
    procedural = _create_procedural_missing_actions(destination, progress)
    return {"selected_reference": chosen_name, "source_animation_frames": len(frames),
            "idle_direction_frames": len(idle_frames), "procedural_actions": procedural,
            "source_image": str(Path(reference_result["reference_folder"]) / chosen_name)}


def _unique_output_name(root, base):
    """Evita que una ejecución anterior bloquee una nueva generación."""
    output = Path(root) / "RESULTADOS"
    candidate = base
    index = 2
    while (output / f"{candidate}.spr").exists() or (output / f"{candidate}.act").exists() or (Path(root) / "PROYECTOS" / f"CREAR_{candidate}").exists():
        candidate = f"{base}_{index:02d}"
        index += 1
    return candidate


def _process_from_references(name, root, output_suffix, project_folder, progress=None):
    """Construye el mob a partir de referencias web, sin reutilizar las poses del SPR/ACT de entrada."""
    clean_name = str(name).strip()
    if not clean_name:
        raise ValueError("Escribe el nombre del mob antes de procesarlo.")
    if progress:
        progress(f"Buscando referencias visuales online de {clean_name}...")
    refs = search_web_references(clean_name, root, limit=24, progress=progress)
    if not refs.get("reference_count"):
        attempts = ", ".join(refs.get("search_variants", []))
        errors = refs.get("search_errors", [])
        detail = f" Consultas realizadas: {attempts}." if attempts else ""
        if errors:
            detail += f" Errores de búsqueda: {'; '.join(errors[:3])}."
        raise RuntimeError(
            f"No se encontraron imágenes utilizables para «{clean_name}». "
            "No se ha generado un sprite genérico ni se han reutilizado las poses del mob original."
            + detail
        )

    project = Path(root) / "PROYECTOS" / _safe_folder(clean_name) / project_folder
    source = project / "ANIMACIONES"
    if source.exists():
        import shutil
        shutil.rmtree(source)
    source.mkdir(parents=True, exist_ok=True)
    prepared = _prepare_new_mob_frames(refs, source, progress)
    if progress:
        progress(f"Referencias preparadas para {clean_name}. Generando SPR y ACT...")
    output_name = _unique_output_name(root, _safe_folder(clean_name) + output_suffix)
    built = create_from_pngs(source, root, output_name, progress=progress)
    report = {
        **built,
        "reference_count": refs["reference_count"],
        "reference_folder": refs["reference_folder"],
        "reference_manifest": refs["manifest"],
        "prepared_png_folder": str(source),
        "reference_preparation": prepared,
        "generation_method": "reference_based_no_template_no_original_animation",
        "source_original_animation_used": False,
        "limitations": [
            "No se utiliza IA generativa ni un servicio de generación externo.",
            "La búsqueda de imágenes es una consulta web; la preparación PNG y la construcción SPR/ACT son locales.",
            "Las imágenes estáticas no contienen poses reales. Las ocho direcciones y acciones ausentes se aproximan mediante transformaciones 2D.",
            "El SPR/ACT original no se utiliza como plantilla ni como fuente de movimiento."
        ]
    }
    report_path = project / ("PROCESAMIENTO_NUEVO.json" if output_suffix == "_NEW" else "PROCESAMIENTO_REFERENCIA.json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def process_new_mob(name, root, progress=None):
    """Creación desde cero basada únicamente en referencias web."""
    return _process_from_references(name, Path(root).resolve(), "_NEW", "PREPARACION", progress)

def process_all_mobs(mobs, root, progress=None):
    """Busca referencias, extrae frames PNG y genera un par SPR/ACT nuevo por mob.

    Los frames originales se recomponen desde las capas ACT. Los huecos se completan
    con secuencias procedurales 2D y quedan identificados en el informe.
    """
    root = Path(root).resolve()
    results, errors = [], []
    total = len(mobs)
    for index, (spr, act) in enumerate(mobs, 1):
        name = Path(spr).stem
        if progress:
            progress(f"[{index}/{total}] Buscando referencias y extrayendo animación: {name}")
        project = root / "PROYECTOS" / _safe_folder(name) / "RECONSTRUCCION_LOCAL"
        source = project / "ANIMACIONES"
        project.mkdir(parents=True, exist_ok=True)
        try:
            refs = search_web_references(name, root, limit=12, progress=progress)
            extraction = _extract_act_sequences(spr, act, source, progress)
            if extraction["extracted_frames"] == 0:
                raise RuntimeError("El SPR/ACT original no contiene frames con capas SPR válidas; no es posible reconstruir movimiento real.")
            procedural = _create_procedural_missing_actions(source, progress)
            if progress:
                progress(f"[{index}/{total}] Construyendo SPR/ACT nuevos de {name}...")
            output_name = _safe_folder(name) + "_REBUILD"
            built = create_from_pngs(source, root, output_name, progress=progress)
            report = {
                "mob": name,
                "mode": "offline_rebuild_from_real_act_frames",
                "original_spr": str(spr),
                "original_act": str(act),
                "reference_count": refs["reference_count"],
                "reference_manifest": refs["manifest"],
                "procedural_actions": procedural,
                "procedural_action_count": len(procedural),
                "animation_quality": "MIXED_NATIVE_AND_PROCEDURAL" if procedural else "NATIVE_REBUILT",
                "extraction": {k: v for k, v in extraction.items() if k != "frame_map"},
                "source_frame_map": extraction["frame_map"],
                "new_spr": built["output_spr"],
                "new_act": built["output_act"],
                "animation_complete": built["animation_complete"],
                "missing_action_groups": built["missing_action_groups"],
                "direction_fallbacks": built["direction_fallbacks"],
                "animation_validation": built["animation_validation"],
                "limitations": [
                    "No se utiliza IA ni API generativa.",
                    "Las referencias web se guardan como material de consulta y no se convierten en animaciones automáticamente.",
                    "Las acciones ausentes se rellenan con ciclos 2D procedurales (rotación, escala, desplazamiento y tinte) a partir de la primera pose idle de cada dirección disponible.",
                    "Las transformaciones 2D no reconstruyen anatomía ni sustituyen fotogramas dibujados a mano; su procedencia queda marcada en el informe."
                ]
            }
            report_path = project / "PROCESAMIENTO_MASIVO.json"
            report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
            results.append(report)
            if progress:
                progress(f"[{index}/{total}] {name}: {extraction['extracted_frames']} frames recuperados; {refs['reference_count']} referencias.")
        except Exception as exc:
            errors.append({"mob": name, "error": str(exc), "traceback": traceback.format_exc()})
            if progress:
                progress(f"[{index}/{total}] ERROR {name}: {exc}")
    return {"processed": len(results), "total": total, "results": results, "errors": errors,
            "animation_complete": sum(1 for x in results if x["animation_complete"]),
            "incomplete": sum(1 for x in results if not x["animation_complete"])}
