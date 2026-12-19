# -*- coding: utf-8 -*-
"""Escalado proporcional de SPR/ACT usando la escala base ya generada."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path
from PIL import Image

from bulk_processor import _extract_act_sequences
from mob_builder import create_from_pngs


DEFAULT_BASE_HEIGHT_CM = 170.0
DEFAULT_GENERATED_SCALE = 2.0


def _scale_frames(source: Path, factor: float, progress=None):
    """Escala todos los frames conservando el lienzo común y el anclaje relativo."""
    if not 0.1 <= factor <= 8:
        raise ValueError(
            f"El factor calculado ({factor:.3f}x) queda fuera del rango seguro 0,1–8x. "
            "Revisa la altura encontrada antes de generar."
        )
    changed = 0
    for path in sorted(source.glob("action_*/*.png")):
        with Image.open(path) as opened:
            image = opened.convert("RGBA")
        width, height = image.size
        new_size = (max(1, round(width * factor)), max(1, round(height * factor)))
        if max(new_size) > 2048:
            raise ValueError(
                f"El escalado superaría 2048 px en {path.name}; "
                "se cancela sin publicar resultados."
            )
        resized = image.resize(new_size, Image.Resampling.NEAREST)
        resized.save(path)
        changed += 1
    if progress:
        progress(f"Escalados {changed} fotogramas con factor {factor:.4f}x.")
    return changed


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
    """Aplica altura real al sprite de entrada sin requerir un SPR humano externo.

    La escala base de Mob_Create aplica el escalado 2x; dentro de esa escala, 170 cm es la referencia neutral.
    El factor aplicado sobre la entrada es 2x × target_height_cm / base_height_cm. Los 94 px de capturas
    nunca se usan como dimensiones SPR ni como factor de conversión.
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
    with tempfile.TemporaryDirectory(prefix="hikariro_real_scale_") as temporary:
        frames = Path(temporary) / "mob"
        extracted = _extract_act_sequences(spr_path, act_path, frames, progress)
        scaled_count = _scale_frames(frames, factor, progress)
        name = output_name or f"{spr_path.stem}_REAL"
        built = create_from_pngs(
            frames,
            root,
            name,
            progress=progress,
            action_intervals=extracted["action_intervals"],
            overwrite=overwrite,
        )
        report = {
            **built,
            "scaling": {
                "method": "existing_generated_scale_relative_height",
                "target_height_cm": target_height_cm,
                "base_height_cm": base_height_cm,
                "factor": round(factor, 6),
                "generated_base_scale": DEFAULT_GENERATED_SCALE,
                "scaled_frames": scaled_count,
                "source_actions": extracted["source_actions"],
                "source_frames": extracted["extracted_frames"],
                "source_canvas": extracted["canvas"],
                "size_lookup": size_info or {},
                "formula": "factor = 2.0 * target_height_cm / 170.0",
                "warning": (
                    "El tamaño físico se aplica proporcionalmente a la escala base "
                    "generada por Mob_Create; validar en cliente RO y ajustar la "
                    "altura base si el estándar visual del servidor cambia."
                ),
            },
        }
        project = root / "PROYECTOS" / f"CREAR_{name}"
        project.mkdir(parents=True, exist_ok=True)
        (project / "ESCALADO_TAMANO_REAL.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return report
