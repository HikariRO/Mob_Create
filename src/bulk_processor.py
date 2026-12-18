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


def process_all_mobs(mobs, root, progress=None):
    """Busca referencias y reconstruye pares SPR/ACT sin usar el par original como plantilla.

    La animación real se recupera componiendo las capas de cada frame ACT. Cuando el
    original no contiene una acción/dirección, create_from_pngs deja el fallback
    explícito en el informe en vez de fabricar movimiento falso.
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
                    "Los movimientos/acciones que no existían en el ACT original no pueden deducirse de una imagen estática; se señalan como fallback."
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
