# -*- coding: utf-8 -*-
"""Procesamiento masivo sin IA: reutiliza animaciones reales de SPR/ACT y referencias web."""
from __future__ import annotations

import json
import re
import traceback
from pathlib import Path
from PIL import Image

from creator import search_web_references, search_spriters_resource, fetch_static_pokemon_references, pokemon_asset_identity, _plain_text, _clean_mob_name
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
            ],
            "attack": [
                (1.00, 1.00, -4, 0, 0, None, 255),
                (1.12, 0.96, -10, max(1, width // 14), 0, None, 255),
                (1.18, 0.92, -14, max(2, width // 8), 0, None, 255),
            ],
            "damage": [
                (1.00, 1.00, 7, -2, 0, (255, 40, 40), 255),
                (0.96, 1.02, 12, 2, 0, (255, 30, 30), 255),
            ],
            "death": [
                (1.00, 0.96, 18, 0, max(1, height // 12), None, 255),
                (0.94, 0.90, 42, 0, max(2, height // 7), None, 220),
                (0.88, 0.78, 72, 0, max(3, height // 4), None, 170),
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
                raw_frame_count = int(getattr(source, "n_frames", 1))
                frames = []
                if is_animated:
                    # Un mob RO no necesita decenas de frames de reposo procedentes del GIF.
                    selected_count = min(raw_frame_count, 4)
                    selected_indexes = ([0] if selected_count == 1 else sorted({
                        round(index * (raw_frame_count - 1) / (selected_count - 1))
                        for index in range(selected_count)
                    }))
                    for index in selected_indexes:
                        source.seek(index)
                        frame = source.convert("RGBA")
                        if not frames or frame.tobytes() != frames[-1].tobytes():
                            frames.append(frame)
                else:
                    frames.append(source.convert("RGBA"))
                if frames:
                    # Preferir una imagen con transparencia real y dimensiones razonables.
                    transparent = sum(1 for im in frames[:1] if im.getchannel("A").getextrema()[0] < 255)
                    candidates.append((1 if is_animated else 0, transparent, min(frames[0].width * frames[0].height, 4000000), path.name, frames, raw_frame_count))
        except Exception:
            continue
    if not candidates:
        raise RuntimeError("Se encontraron referencias, pero ninguna se pudo abrir como imagen utilizable.")
    candidates.sort(key=lambda item: (-item[0], -item[1], abs(item[2] - 65536)))
    _, _, _, chosen_name, frames, raw_source_frame_count = candidates[0]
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
            "source_animation_frames_available": raw_source_frame_count,
            "idle_direction_frames": len(idle_frames), "procedural_actions": procedural,
            "generated_sprite_frame_estimate": len(idle_frames) + sum(item["frames"] for item in procedural),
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



def _reference_relevance(name, record):
    """Puntuación conservadora por coincidencia del nombre en el título del recurso."""
    identity = pokemon_asset_identity(name)
    clean = identity[1] if identity else _clean_mob_name(name)
    clean = _plain_text(clean).casefold()
    title = _plain_text(record.get("title", "")).casefold()
    tokens = [t for t in re.findall(r"[a-z0-9]+", clean) if len(t) >= 3]
    title_tokens = set(re.findall(r"[a-z0-9]+", title))
    overlap = sum(1 for token in tokens if token in title_tokens)
    if not overlap:
        return 0
    score = overlap * 10
    if clean and clean in title:
        score += 15
    if "sprite" in title or "monster" in title or "ragnarok" in title:
        score += 3
    return score


def _process_from_references(name, root, output_suffix, project_folder, progress=None, overwrite=False, output_name=None):
    """Construye el mob a partir de referencias web, sin reutilizar las poses del SPR/ACT de entrada."""
    clean_name = str(name).strip()
    if not clean_name:
        raise ValueError("Escribe el nombre del mob antes de procesarlo.")
    if progress:
        progress(f"Buscando referencias visuales online de {clean_name}...")
    # El catálogo RO se usa para identificar el mob y ofrecer enlaces a fichas.
    # Sus imágenes no se descargan ni entran en el generador sin permiso expreso.
    catalogue = search_spriters_resource(clean_name, root, progress=progress)
    if catalogue.get("reference_count") and progress:
        progress(f"Coincidencias en The Spriters Resource ({catalogue['reference_count']}):")
        for item in catalogue["references"][:5]:
            progress(f"  {item['name']} · {item['url']}")
    # Resolver específico para identificadores conocidos (p. ej. Poke_004_Salameche).
    # Así se evita que una búsqueda textual devuelva objetos homónimos como vagones.
    refs = fetch_static_pokemon_references(clean_name, root, progress=progress)
    if refs is None:
        refs = search_web_references(clean_name, root, limit=40, progress=progress)
        ranked = sorted(
            ((_reference_relevance(clean_name, record), record) for record in refs.get("references", [])),
            key=lambda item: item[0], reverse=True,
        )
        relevant = [record for score, record in ranked if score > 0]
        refs["references"] = relevant
        refs["reference_count"] = len(relevant)
        refs["relevance_scores"] = [score for score, record in ranked if score > 0]
        if progress:
            progress(f"Referencias relacionadas con el nombre: {len(relevant)} de {len(ranked)}; se descartan coincidencias sin relación textual.")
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
    # En MOB EXISTENTE la salida debe conservar exactamente el nombre del SPR original.
    # El directorio RESULTADOS está separado de ENTRADA, por lo que solo se reemplaza
    # una generación previa del mismo nombre, nunca el archivo original.
    output_base = _safe_folder(clean_name) + output_suffix
    output_name = _safe_folder(output_name) if output_name else output_base
    if not overwrite and output_name == output_base:
        output_name = _unique_output_name(root, output_name)
    built = create_from_pngs(source, root, output_name, progress=progress, overwrite=overwrite)
    report = {
        **built,
        "reference_count": refs["reference_count"],
        "spriters_resource_catalogue": catalogue,
        "spriters_resource_matches": catalogue.get("references", []),
        "reference_folder": refs["reference_folder"],
        "reference_manifest": refs["manifest"],
        "prepared_png_folder": str(source),
        "reference_preparation": prepared,
        "generation_method": "automatic_identity_resolved_reference_pipeline",
        "reference_source_type": refs.get("source_type", "wikimedia_commons_ranked"),
        "resolved_identity": refs.get("canonical_name") or refs.get("clean_name"),
        "pokemon_id": refs.get("pokemon_id"),
        "new_spr": built["output_spr"],
        "extraction": {"extracted_frames": prepared["idle_direction_frames"]},
        "procedural_action_count": len(prepared["procedural_actions"]),
        "source_original_animation_used": False,
        "limitations": [
            "No se utiliza IA generativa ni un servicio de generación externo.",
            "Los Pokémon identificados por número/nombre usan archivos estáticos del repositorio de sprites; no se consulta una API. Los demás mobs usan referencias web puntuadas por coincidencia de nombre.",
            "La búsqueda de imágenes es una consulta web; la preparación PNG y la construcción SPR/ACT son locales.",
            "Las imágenes estáticas no contienen poses reales. Las ocho direcciones y acciones ausentes se aproximan mediante transformaciones 2D.",
            "El SPR/ACT original no se utiliza como plantilla ni como fuente de movimiento."
        ]
    }
    report_path = project / ("PROCESAMIENTO_NUEVO.json" if output_suffix == "_NEW" else "PROCESAMIENTO_REFERENCIA.json")
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def process_new_mob(name, root, progress=None, overwrite=False, output_name=None):
    """Creación desde cero; permite sobrescribir o elegir un nombre alternativo."""
    return _process_from_references(name, Path(root).resolve(), "_NEW", "PREPARACION", progress,
                                    overwrite=overwrite, output_name=output_name)

def process_all_mobs(mobs, root, progress=None):
    """Procesa mobs existentes usando su nombre para buscar referencias nuevas.

    El SPR/ACT de ENTRADA solo identifica el mob; no se extraen ni reutilizan
    sus poses, frames, acciones o direcciones para construir el resultado.
    """
    root = Path(root).resolve()
    results, errors = [], []
    total = len(mobs)
    for index, (spr, act) in enumerate(mobs, 1):
        name = Path(spr).stem
        if progress:
            progress(f"[{index}/{total}] {name}: buscando referencias y creando animación desde cero...")
        try:
            if not Path(spr).is_file():
                raise FileNotFoundError(f"No se encuentra el SPR de entrada: {spr}")
            if not Path(act).is_file():
                raise FileNotFoundError(f"No se encuentra el ACT de entrada: {act}")
            report = _process_from_references(
                name, root, "", "RECONSTRUCCION_LOCAL",
                progress=(lambda message, i=index, n=total: progress(f"[{i}/{n}] {message}")) if progress else None,
                overwrite=True
            )
            report["mob"] = name
            report["original_spr"] = str(spr)
            report["original_act"] = str(act)
            report["animation_quality"] = "REFERENCE_BASED_WITH_PROCEDURAL_POSES"
            results.append(report)
            if progress:
                progress(f"[{index}/{total}] {name}: creado desde {report['reference_count']} referencias; no se reutilizaron animaciones originales.")
        except Exception as exc:
            errors.append({"mob": name, "error": str(exc), "traceback": traceback.format_exc()})
            if progress:
                progress(f"[{index}/{total}] ERROR {name}: {exc}")
    return {
        "processed": len(results),
        "total": total,
        "results": results,
        "errors": errors,
        "animation_complete": sum(1 for item in results if item.get("animation_complete")),
        "incomplete": sum(1 for item in results if not item.get("animation_complete")),
    }
