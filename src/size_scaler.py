# -*- coding: utf-8 -*-
"""Escalado proporcional calibrado con una pareja SPR/ACT humana nativa."""
from __future__ import annotations

import json
import shutil
import tempfile
from pathlib import Path
from PIL import Image

from bulk_processor import _extract_act_sequences
from mob_builder import create_from_pngs


def _body_height(folder: Path) -> int:
    """Mediana de alturas opacas entre todos los frames para reducir efectos puntuales."""
    import statistics
    heights = []
    for path in sorted(folder.glob("action_*/*.png")):
        with Image.open(path) as opened:
            bbox = opened.getchannel("A").getbbox()
            if bbox:
                heights.append(bbox[3] - bbox[1])
    if not heights:
        raise ValueError("El ACT no contiene ninguna pose visible que permita medir la altura.")
    return max(1, round(statistics.median(heights)))


def _scale_frames(source: Path, factor: float, progress=None):
    if not 0.1 <= factor <= 8:
        raise ValueError(f"El factor calculado ({factor:.3f}x) queda fuera del rango seguro 0,1–8x.")
    changed = 0
    for path in source.glob("action_*/*.png"):
        with Image.open(path) as opened:
            image = opened.convert("RGBA")
        width, height = image.size
        new_size = (max(1, round(width * factor)), max(1, round(height * factor)))
        if max(new_size) > 2048:
            raise ValueError(f"El escalado superaría 2048 px en {path.name}; se cancela sin publicar resultados.")
        resized = image.resize(new_size, Image.Resampling.NEAREST)
        # Conserva el punto de apoyo inferior y el centro horizontal del lienzo.
        canvas = Image.new("RGBA", new_size, (0, 0, 0, 0))
        canvas.alpha_composite(resized, (0, 0))
        canvas.save(path)
        changed += 1
    if progress:
        progress(f"Escalados {changed} fotogramas reales con factor {factor:.4f}x.")
    return changed


def scale_pair_to_real_height(spr_path, act_path, root, target_height_cm,
                              reference_spr, reference_act, reference_height_cm=170,
                              progress=None, output_name=None, overwrite=False):
    """Escala un mob respecto a un humano SPR/ACT nativo medido por el mismo extractor.

    La altura objetivo es una medida corporal introducida/consultada externamente.
    La referencia humana es un archivo nativo del cliente, nunca una captura de pantalla.
    """
    target_height_cm = float(target_height_cm)
    reference_height_cm = float(reference_height_cm)
    if not 1 <= target_height_cm <= 3000:
        raise ValueError("La altura del mob debe estar entre 1 y 3000 cm.")
    if not 50 <= reference_height_cm <= 250:
        raise ValueError("La altura de referencia humana debe estar entre 50 y 250 cm.")

    root = Path(root).resolve()
    spr_path, act_path = Path(spr_path), Path(act_path)
    reference_spr, reference_act = Path(reference_spr), Path(reference_act)
    if not all(path.is_file() for path in (spr_path, act_path, reference_spr, reference_act)):
        raise FileNotFoundError("Falta uno de los archivos SPR/ACT del mob o de la referencia humana.")

    with tempfile.TemporaryDirectory(prefix="hikariro_real_scale_") as temporary:
        temp = Path(temporary)
        reference_frames = temp / "reference"
        mob_frames = temp / "mob"
        reference_report = _extract_act_sequences(reference_spr, reference_act, reference_frames, progress)
        mob_report = _extract_act_sequences(spr_path, act_path, mob_frames, progress)
        reference_px = _body_height(reference_frames)
        mob_px = _body_height(mob_frames)
        target_px = reference_px * (target_height_cm / reference_height_cm)
        factor = target_px / mob_px
        _scale_frames(mob_frames, factor, progress)

        name = output_name or f"{spr_path.stem}_REAL"
        built = create_from_pngs(
            mob_frames, root, name, progress=progress,
            action_intervals=mob_report["action_intervals"],
        )
        report = {
            **built,
            "scaling": {
                "method": "native_human_spr_act_relative_height",
                "target_height_cm": target_height_cm,
                "reference_height_cm": reference_height_cm,
                "reference_body_height_native_px": reference_px,
                "mob_body_height_native_px": mob_px,
                "target_body_height_native_px": round(target_px, 2),
                "factor": round(factor, 6),
                "reference_spr": str(reference_spr),
                "reference_act": str(reference_act),
                "reference_actions": reference_report["source_actions"],
                "source_actions": mob_report["source_actions"],
                "source_canvas": mob_report["canvas"],
                "warning": "La mediana reduce efectos puntuales, pero no separa automáticamente armas ni accesorios; verificar el contorno corporal y el resultado en cliente RO a zoom neutro.",
            },
        }
        project = root / "PROYECTOS" / f"CREAR_{name}"
        project.mkdir(parents=True, exist_ok=True)
        (project / "ESCALADO_TAMANO_REAL.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return report
