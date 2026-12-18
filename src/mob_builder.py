# -*- coding: utf-8 -*-
"""Creación de SPR/ACT nuevos sin depender de mobs plantilla."""
from __future__ import annotations

import json
import re
import struct
from pathlib import Path
from PIL import Image

from hikariro_toolkit import write_spr, read_spr, parse_act, _build_palette, _to_indices

DEFAULT_ACTIONS = 40
DEFAULT_INTERVAL = 4.0


def safe_name(value: str) -> str:
    name = re.sub(r"[^A-Za-z0-9_-]+", "_", value.strip()).strip("_")
    if not name:
        raise ValueError("Indica un nombre válido para el nuevo mob.")
    return name


def discover_templates(root: Path) -> list[dict]:
    """Compatibilidad: devuelve lista vacía; la creación ya no usa plantillas."""
    return []


def _build_act(frame_count: int, actions: int = DEFAULT_ACTIONS) -> bytes:
    """ACT 2.3 mínimo: cada acción reproduce la secuencia PNG aportada."""
    if frame_count < 1:
        raise ValueError("Se necesita al menos un PNG.")
    data = bytearray(b"AC")
    data += struct.pack("<HH", 0x0203, actions)
    data += bytes(10)
    for _action in range(actions):
        data += struct.pack("<I", frame_count)
        for sprite_index in range(frame_count):
            data += bytes(32)
            data += struct.pack("<I", 1)
            data += struct.pack("<iiiI4Bfii",
                                0, 0, sprite_index, 0,
                                255, 255, 255, 255,
                                1.0, 0, 1)
            data += struct.pack("<i", -1)
    data += struct.pack("<i", 0)
    data += struct.pack("<" + "f" * actions, *([DEFAULT_INTERVAL] * actions))
    return bytes(data)


def create_from_pngs(frames_dir, root, output_name, progress=None):
    """Genera SPR RGBA y ACT 2.3 autónomos, sin requerir plantilla."""
    frames_dir = Path(frames_dir).resolve()
    root = Path(root).resolve()
    name = safe_name(output_name)
    if not frames_dir.is_dir():
        raise FileNotFoundError("No se encuentra la carpeta de PNG.")
    pngs = sorted((p for p in frames_dir.iterdir()
                   if p.is_file() and p.suffix.lower() == ".png"),
                  key=lambda p: p.name.casefold())
    if not pngs:
        raise ValueError("La carpeta seleccionada no contiene archivos PNG.")
    if len(pngs) > 1000:
        raise ValueError("Máximo 1000 PNG por creación.")
    images = []
    for i, path in enumerate(pngs, 1):
        if progress:
            progress(f"Leyendo gráfico {i}/{len(pngs)}: {path.name}")
        with Image.open(path) as opened:
            image = opened.convert("RGBA")
        if image.width < 1 or image.height < 1 or image.width > 2048 or image.height > 2048:
            raise ValueError(f"{path.name}: dimensiones no válidas (máximo 2048x2048).")
        images.append((image.width, image.height, image.tobytes()))

    output = root / "RESULTADOS"
    output.mkdir(parents=True, exist_ok=True)
    spr_path = output / f"{name}.spr"
    act_path = output / f"{name}.act"
    validation_path = output / f"{name}_VALIDACION.json"
    if spr_path.exists() or act_path.exists() or validation_path.exists():
        raise FileExistsError(f"Ya existe una salida llamada {name} en RESULTADOS. Elige otro nombre.")

    project = root / "PROYECTOS" / f"CREAR_{name}"
    if project.exists():
        raise FileExistsError(f"Ya existe el proyecto {project}. Elige otro nombre.")
    project.mkdir(parents=True)
    # Exportar como sprites indexados: evita el formato RGBA-only que dejaba
    # capas ACT sin referencias visibles en clientes RO que esperan índices SPR.
    palette = _build_palette(images)
    indexed_frames = [(im.width, im.height, _to_indices(im, palette)) for im in images]
    temp_spr = project / f"{name}.spr"
    write_spr(temp_spr, 0x0200, indexed_frames, [], palette)
    temp_act = project / f"{name}.act"
    temp_act.write_bytes(_build_act(len(images)))

    version, indexed, rgba, _ = read_spr(temp_spr)
    _, act_info = parse_act(temp_act)
    if version != 0x0200 or len(indexed) != len(images) or rgba:
        raise RuntimeError("La validación del SPR generado ha fallado: cantidad de imágenes indexadas incorrecta.")
    if any(not any(pixels) for _, _, pixels in indexed):
        raise RuntimeError("El SPR contiene uno o más frames completamente vacíos.")
    if act_info["actions"] != DEFAULT_ACTIONS or len(act_info["frames"]) != DEFAULT_ACTIONS * len(images):
        raise RuntimeError("La validación del ACT generado ha fallado.")

    temp_out_spr = output / f".{name}.spr.tmp"
    temp_out_act = output / f".{name}.act.tmp"
    try:
        temp_out_spr.write_bytes(temp_spr.read_bytes())
        temp_out_act.write_bytes(temp_act.read_bytes())
        if spr_path.exists() or act_path.exists():
            raise FileExistsError(f"La salida {name} ya existe.")
        temp_out_spr.replace(spr_path)
        temp_out_act.replace(act_path)
    finally:
        temp_out_spr.unlink(missing_ok=True)
        temp_out_act.unlink(missing_ok=True)

    report = {
        "new_mob": name,
        "created_without_template": True,
        "spr_version": f"0x{version:04X}",
        "indexed_sprites": len(indexed),
        "rgba_sprites": len(rgba),
        "source_pngs": [p.name for p in pngs],
        "act_version": f"0x{act_info['version']:04X}",
        "act_actions": act_info["actions"],
        "act_frames": len(act_info["frames"]),
        "output_spr": str(spr_path),
        "output_act": str(act_path),
        "note": "SPR indexado con paleta compartida y transparencia reservada; ACT genérico: las 40 acciones reproducen la secuencia PNG aportada. Para movimientos específicos, preparar secuencias por acción y dirección."
    }
    validation_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


# API de compatibilidad para proyectos anteriores: se conserva el nombre de la función,
# pero ya no se usa una plantilla. El GUI nuevo llama directamente a create_from_pngs.
def create_from_template(template_spr, template_act, frames_dir, root, output_name, progress=None):
    raise RuntimeError("La creación 6.3 ya no requiere plantilla. Usa create_from_pngs().")
