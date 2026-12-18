# -*- coding: utf-8 -*-
"""Creación de un mob nuevo reutilizando la estructura SPR/ACT de una plantilla."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path
from PIL import Image

from hikariro_toolkit import save_pngs, rebuild, read_spr, parse_act


def safe_name(value: str) -> str:
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", value.strip()).strip("_")
    if not name:
        raise ValueError("Indica un nombre válido para el nuevo mob.")
    return name


def discover_templates(root: Path) -> list[dict]:
    """Busca pares SPR/ACT en PLANTILLAS y ENTRADA sin modificar los originales."""
    root = Path(root)
    found: dict[str, dict] = {}
    (root / "PLANTILLAS").mkdir(parents=True, exist_ok=True)
    for folder in (root / "PLANTILLAS", root / "ENTRADA"):
        if not folder.exists():
            continue
        for spr in folder.rglob("*.spr"):
            act = spr.with_suffix(".act")
            if not act.is_file():
                continue
            key = str(spr.resolve()).casefold()
            found[key] = {"name": spr.stem, "spr": spr, "act": act}
    return sorted(found.values(), key=lambda item: (item["name"].casefold(), str(item["spr"]).casefold()))


def _fit_frame(source: Path, size: tuple[int, int]) -> Image.Image:
    """Ajusta el frame dentro del lienzo de la plantilla, conservando proporción y alfa."""
    with Image.open(source) as opened:
        image = opened.convert("RGBA")
    image.thumbnail(size, Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", size, (0, 0, 0, 0))
    x = (size[0] - image.width) // 2
    y = (size[1] - image.height) // 2
    canvas.alpha_composite(image, (x, y))
    return canvas


def create_from_template(template_spr, template_act, frames_dir, root, output_name,
                          progress=None):
    """Genera SPR/ACT independientes a partir de frames PNG y una plantilla SPR/ACT.

    El directorio de frames debe contener un PNG por cada imagen SPR (primero los
    frames indexados y después los RGBA), en orden alfabético. No se generan frames
    ni animaciones ausentes: el usuario aporta los fotogramas del nuevo personaje.
    """
    template_spr = Path(template_spr).resolve()
    template_act = Path(template_act).resolve()
    frames_dir = Path(frames_dir).resolve()
    root = Path(root).resolve()
    name = safe_name(output_name)

    if not template_spr.is_file() or template_spr.suffix.lower() != ".spr":
        raise FileNotFoundError("No se encuentra el SPR de la plantilla.")
    if not template_act.is_file() or template_act.suffix.lower() != ".act":
        raise FileNotFoundError("No se encuentra el ACT de la plantilla.")
    if not frames_dir.is_dir():
        raise FileNotFoundError("No se encuentra la carpeta de frames PNG.")

    version, indexed, rgba, _ = read_spr(template_spr)
    act_data, act_info = parse_act(template_act)
    pngs = sorted((p for p in frames_dir.iterdir()
                   if p.is_file() and p.suffix.lower() == ".png"),
                  key=lambda p: p.name.casefold())
    expected = len(indexed) + len(rgba)
    if len(pngs) != expected:
        raise ValueError(
            f"La plantilla necesita {expected} PNG ("
            f"{len(indexed)} indexados + {len(rgba)} RGBA), "
            f"pero la carpeta contiene {len(pngs)}."
        )

    output_dir = root / "RESULTADOS"
    output_dir.mkdir(parents=True, exist_ok=True)
    final_spr = output_dir / f"{name}.spr"
    final_act = output_dir / f"{name}.act"
    if final_spr.exists() or final_act.exists():
        raise FileExistsError(
            f"Ya existe una salida llamada {name} en RESULTADOS. "
            "Elige otro nombre para evitar sobrescribir un mob."
        )

    project = root / "PROYECTOS" / f"CREAR_{name}"
    if project.exists():
        raise FileExistsError(
            f"Ya existe el proyecto temporal {project}. Renómbralo o elimínalo "
            "si quieres iniciar una creación nueva."
        )
    project.mkdir(parents=True)
    try:
        if progress:
            progress("Copiando la plantilla al proyecto de trabajo...")
        metadata = save_pngs(template_spr, template_act, project, 1)
        edit_dir = project / "EDITAR_1X"

        for i, (w, h, _) in enumerate(indexed):
            if progress:
                progress(f"Preparando frame indexado {i + 1}/{len(indexed)}...")
            _fit_frame(pngs[i], (w, h)).save(edit_dir / f"frame_{i:03d}.png")

        for i, (w, h, _) in enumerate(rgba):
            source = pngs[len(indexed) + i]
            if progress:
                progress(f"Preparando frame RGBA {i + 1}/{len(rgba)}...")
            _fit_frame(source, (w, h)).save(edit_dir / f"rgba_{i:03d}.png")

        if progress:
            progress("Reconstruyendo SPR y ACT a partir de la plantilla...")
        build_dir = project / "EXPORTACION_TEMPORAL"
        report = rebuild(project, build_dir, 1)
        built_spr = build_dir / template_spr.name
        built_act = build_dir / template_act.name
        if not built_spr.is_file() or not built_act.is_file():
            raise RuntimeError("La reconstrucción no produjo ambos archivos SPR y ACT.")

        # Verificación estructural independiente antes de publicar los archivos.
        out_version, out_indexed, out_rgba, _ = read_spr(built_spr)
        _, out_act_info = parse_act(built_act)
        if out_version != version or len(out_indexed) != len(indexed) or len(out_rgba) != len(rgba):
            raise RuntimeError("La validación del SPR reconstruido no coincide con la plantilla.")
        if out_act_info["actions"] != act_info["actions"] or len(out_act_info["frames"]) != len(act_info["frames"]):
            raise RuntimeError("La estructura de animación ACT no coincide con la plantilla.")

        # Publicación: los archivos se escriben primero con nombres temporales.
        temp_spr = output_dir / f".{name}.spr.tmp"
        temp_act = output_dir / f".{name}.act.tmp"
        try:
            shutil.copy2(built_spr, temp_spr)
            shutil.copy2(built_act, temp_act)
            temp_spr.replace(final_spr)
            temp_act.replace(final_act)
        finally:
            temp_spr.unlink(missing_ok=True)
            temp_act.unlink(missing_ok=True)

        report.update({
            "new_mob": name,
            "template": template_spr.stem,
            "template_spr": str(template_spr),
            "template_act": str(template_act),
            "provided_png_frames": len(pngs),
            "spr_version": f"0x{out_version:04X}",
            "act_actions": out_act_info["actions"],
            "act_frames": len(out_act_info["frames"]),
            "original_template_untouched": True,
            "output_spr": str(final_spr),
            "output_act": str(final_act),
            "important": "La plantilla aporta estructura y tiempos de animación. Los PNG deben ser frames reales del nuevo personaje; no se han inventado animaciones."
        })
        (output_dir / f"{name}_VALIDACION.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return report
    except Exception:
        # El proyecto se conserva para inspeccionar el error; nunca se toca la plantilla.
        raise
