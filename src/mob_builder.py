# -*- coding: utf-8 -*-
"""Creación de SPR/ACT nuevos sin depender de mobs plantilla."""
from __future__ import annotations

import json
import hashlib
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


def _build_act(
    sequences: list[list[int | None]],
    sprite_dimensions: list[tuple[int, int]],
    actions: int | None = None,
    intervals: list[float] | None = None,
    sprite_types: list[int] | None = None,
    frame_offsets: list[list[tuple[int, int] | None]] | None = None,
) -> bytes:
    """Construye ACT 2.5 con capas completas de 44 bytes.

    En ACT 2.5 cada capa almacena escala X/Y, tipo SPR y dimensiones
    explícitas. Las dimensiones deben coincidir con el frame indexado al que
    apunta la capa; dejarlas a cero provoca que algunos clientes aplasten o
    no dibujen correctamente el sprite.
    """
    actions = len(sequences) if actions is None else actions
    if len(sequences) != actions:
        raise ValueError("Se necesita una secuencia definida para cada acción ACT.")
    if frame_offsets is not None and (len(frame_offsets) != actions or any(
            len(offsets) != len(sequence) for offsets, sequence in zip(frame_offsets, sequences))):
        raise ValueError("Se necesita una posición para cada frame ACT.")
    if not sprite_dimensions:
        raise ValueError("Se necesitan dimensiones de SPR para construir el ACT.")
    if sprite_types is None:
        sprite_types = [0] * len(sprite_dimensions)
    if len(sprite_types) != len(sprite_dimensions) or any(t not in (0,1) for t in sprite_types):
        raise ValueError("Tipos de imagen SPR no válidos.")
    bank_indexes = []
    counters = [0,0]
    for typ in sprite_types:
        bank_indexes.append(counters[typ])
        counters[typ] += 1
    data = bytearray(b"AC")
    data += struct.pack("<HH", 0x0205, actions)
    data += bytes(10)
    for action, sequence in enumerate(sequences):
        data += struct.pack("<I", len(sequence))
        for frame, sprite_index in enumerate(sequence):
            # Frame sin capas conservado para reproducir los tiempos de plantilla.
            if sprite_index is None:
                data += bytes(32) + struct.pack("<IiI", 0, -1, 0)
                continue
            if sprite_index < 0 or sprite_index >= len(sprite_dimensions):
                raise ValueError(f"Índice SPR no válido en secuencia ACT: {sprite_index}.")
            width, height = sprite_dimensions[sprite_index]
            if width <= 0 or height <= 0:
                raise ValueError(f"Dimensiones SPR no válidas para el índice {sprite_index}.")
            # Posición de centro explícita para celdas recortadas; el resto
            # de constructores conserva la posición histórica por defecto.
            xy = frame_offsets[action][frame] if frame_offsets is not None else None
            x, y = xy if xy is not None else (0, -(height // 2))
            data += bytes(32)
            data += struct.pack("<I", 1)
            # X, Y, SPR index, flags, RGBA tint, scale X/Y, rotation,
            # sprite type (0 = indexed), width and height.
            data += struct.pack(
                "<iiiI4Bffiiii",
                x, y, bank_indexes[sprite_index], 0,
                255, 255, 255, 255,
                1.0, 1.0, 0, sprite_types[sprite_index], width, height,
            )
            data += struct.pack("<i", -1)
            data += struct.pack("<I", 0)
    data += struct.pack("<i", 0)
    if intervals is None:
        intervals = [DEFAULT_INTERVAL] * actions
    if len(intervals) != actions:
        raise ValueError("Se necesita un intervalo ACT por cada acción.")
    data += struct.pack("<" + "f" * actions, *intervals)
    return bytes(data)

_ACTION_ALIASES = {
    "idle": ("idle", "stand", "standing", "reposo", "quieto"),
    "walk": ("walk", "walking", "move", "movement", "caminar", "andar"),
    "attack": ("attack", "attacking", "atk", "atacar", "ataque"),
    "damage": ("damage", "hit", "hurt", "flinch", "danio", "daño", "golpe"),
    "death": ("death", "dead", "die", "dying", "muerte", "morir"),
}
_DIRECTIONS = tuple(str(i) for i in range(8))


def _png_files(folder: Path):
    return [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".png"]


def _frame_sort_key(path: Path):
    return tuple((0, int(part)) if part.isdigit() else (1, part.casefold())
                 for part in re.split(r"(\d+)", path.name))


def _load_animation_sources(frames_dir: Path, progress=None):
    """Carga acciones ACT numeradas o, para creación manual, grupos semánticos."""
    images = []
    image_cache = {}
    numeric_dirs = {}
    for folder in frames_dir.iterdir():
        if folder.is_dir():
            match = re.fullmatch(r"action_(\d+)", folder.name, re.IGNORECASE)
            if match:
                numeric_dirs[int(match.group(1))] = folder

    def load_files(files, label, preserve_canvas=False):
        indexes = []
        for path in sorted(files, key=_frame_sort_key):
            if progress:
                progress(f"Leyendo {label}: {path.name}")
            with Image.open(path) as opened:
                image = opened.convert("RGBA")
            if not 1 <= image.width <= 2048 or not 1 <= image.height <= 2048:
                raise ValueError(f"{path.name}: dimensiones no válidas (máximo 2048x2048).")
            visible = image.getchannel("A").point(lambda value: 255 if value >= 128 else 0).getbbox()
            if visible is None:
                if progress:
                    progress(f"Descartando frame transparente/vacío: {path}")
                continue
            # En acciones extraídas de ACT se conserva el lienzo completo:
            # recortar cada pose por separado destruye el anclaje y provoca saltos.
            if not preserve_canvas:
                image = image.crop(visible)
            # Reutilizar un único índice SPR cuando varios fotogramas son idénticos.
            # El ACT conserva todos sus tiempos/frames; solo se evita duplicar píxeles en el SPR.
            cache_key = (image.size, hashlib.sha256(image.tobytes()).digest())
            sprite_index = image_cache.get(cache_key)
            if sprite_index is None:
                sprite_index = len(images)
                image_cache[cache_key] = sprite_index
                images.append(image)
            indexes.append(sprite_index)
        return indexes

    if numeric_dirs:
        max_action = max(numeric_dirs)
        sequences = []
        missing = []
        for action_index in range(max_action + 1):
            folder = numeric_dirs.get(action_index)
            if folder is None:
                sequences.append([])
                missing.append(action_index)
                continue
            sequence = load_files(_png_files(folder), f"action_{action_index:03d}", preserve_canvas=True)
            sequences.append(sequence)
            if not sequence:
                missing.append(action_index)
        if not any(sequences):
            raise ValueError("Las carpetas action_NNN no contienen fotogramas visibles.")
        meta = {
            "action_sources": {str(index): {"available": bool(sequence), "frames": len(sequence)}
                               for index, sequence in enumerate(sequences)},
            "missing_action_groups": [],
            "missing_action_slots": missing,
            "direction_fallbacks": [],
            "action_slot_order": list(range(len(sequences))),
            "directions_per_group": None,
            "source_action_layout": "one_sequence_per_original_ACT_action",
            "preserved_canvas": True,
        }
        return images, sequences, meta

    action_dirs = {}
    for canonical, aliases in _ACTION_ALIASES.items():
        folder = next((frames_dir / name for name in aliases if (frames_dir / name).is_dir()), None)
        if folder:
            action_dirs[canonical] = folder

    idle_folder = action_dirs.get("idle")
    idle_common = load_files(_png_files(idle_folder), "idle") if idle_folder else load_files(list(frames_dir.glob("*.png")), "idle")
    idle_dirs = {}
    if idle_folder:
        for direction in _DIRECTIONS:
            sub = idle_folder / direction
            if sub.is_dir():
                idle_dirs[direction] = load_files(_png_files(sub), f"idle/{direction}")
    if not idle_common:
        idle_common = next((seq for seq in idle_dirs.values() if seq), [])
    if not idle_common:
        raise ValueError("La carpeta no contiene archivos PNG de reposo. Añade PNGs en la raíz o en la carpeta idle/.")

    action_data = {"idle": {"common": idle_common, "directions": idle_dirs}}
    for action, folder in action_dirs.items():
        if action == "idle":
            continue
        common = load_files(_png_files(folder), action)
        directions = {}
        for direction in _DIRECTIONS:
            sub = folder / direction
            if sub.is_dir():
                directions[direction] = load_files(list(sub.glob("*.png")), f"{action}/{direction}")
        if not common:
            common = next((seq for seq in directions.values() if seq), [])
        action_data[action] = {"common": common, "directions": directions}

    sequences = []
    missing_groups = []
    missing_slots = []
    direction_fallbacks = []
    for action in ("idle", "walk", "attack", "damage", "death"):
        source = action_data.get(action)
        action_has_frames = bool(source and (source["common"] or source["directions"]))
        if not action_has_frames:
            if action != "idle":
                missing_groups.append(action)
        for direction in _DIRECTIONS:
            sequence = []
            if source:
                sequence = source["directions"].get(direction) or source["common"]
            # Nunca rellenar caminar/ataque/daño/muerte con una pose de reposo.
            # Un slot sin referencia propia queda vacío y se declara incompleto.
            if not sequence:
                missing_slots.append({"action": action, "direction": int(direction)})
            elif not source["directions"].get(direction) and action_has_frames:
                direction_fallbacks.append({"action": action, "direction": int(direction), "source": "common_action_clip"})
            sequences.append(list(sequence))

    meta = {
        "action_sources": {
            action: {
                "available": action in action_data and bool(action_data[action]["common"] or action_data[action]["directions"]),
                "common_frames": len(action_data.get(action, {}).get("common", [])),
                "directional_slots": sorted(int(d) for d, seq in action_data.get(action, {}).get("directions", {}).items() if seq),
            } for action in _ACTION_ALIASES
        },
        "missing_action_groups": missing_groups,
        "missing_action_slots": missing_slots,
        "direction_fallbacks": direction_fallbacks,
        "action_slot_order": ["idle", "walk", "attack", "damage", "death"],
        "directions_per_group": 8,
        "source_action_layout": "semantic_groups",
        "preserved_canvas": False,
    }
    return images, sequences, meta


def create_from_pngs(frames_dir, root, output_name, progress=None, overwrite=False, action_intervals=None, template_info=None):
    """Genera SPR/ACT desde PNG; admite estructura e intervalos ACT de plantilla."""
    frames_dir = Path(frames_dir).resolve()
    root = Path(root).resolve()
    name = safe_name(output_name)
    if not frames_dir.is_dir():
        raise FileNotFoundError("No se encuentra la carpeta de PNG.")
    images, action_sequences, animation_meta = _load_animation_sources(frames_dir, progress)
    if not images:
        raise ValueError("La carpeta seleccionada no contiene archivos PNG.")
    if len(images) > 1000:
        raise ValueError("Máximo 1000 PNG por creación.")

    output = root / "RESULTADOS"
    output.mkdir(parents=True, exist_ok=True)
    spr_path = output / f"{name}.spr"
    act_path = output / f"{name}.act"
    project = root / "PROYECTOS" / f"CREAR_{name}"
    if not overwrite and (spr_path.exists() or act_path.exists()):
        raise FileExistsError(f"Ya existe una salida llamada {name} en RESULTADOS. Elige otro nombre.")
    if not overwrite and project.exists():
        raise FileExistsError(f"Ya existe el proyecto {project}. Elige otro nombre.")
    if overwrite:
        import shutil
        # Solo se sustituyen los artefactos generados con este nombre en RESULTADOS
        # y la carpeta de trabajo propia de esta generación.
        for path in (spr_path, act_path):
            path.unlink(missing_ok=True)
        if project.exists():
            shutil.rmtree(project)
    project.mkdir(parents=True)
    palette = _build_palette(images)
    indexed_frames = []
    palette_data = bytearray(palette)
    for frame_number, im in enumerate(images):
        pixels = bytearray(_to_indices(im, bytes(palette_data)))
        if not any(pixels):
            # Protección adicional frente a cuantizadores que asignen todos los
            # colores opacos al índice reservado para transparencia (0).
            alpha = im.getchannel("A")
            visible = alpha.point(lambda value: 255 if value >= 128 else 0).getbbox()
            if visible is None:
                raise ValueError(f"El PNG {frame_number + 1} no contiene píxeles visibles; se cancela antes de crear el SPR.")
            used = {value for _, _, data in indexed_frames for value in data if value}
            replacement = next((idx for idx in range(1, 256) if idx not in used), 1)
            x0, y0, x1, y1 = visible
            rgba_pixels = im.convert("RGBA").load()
            for y in range(y0, y1):
                for x in range(x0, x1):
                    if rgba_pixels[x, y][3] >= 128:
                        pixels[y * im.width + x] = replacement
            first_visible = next(((x, y, rgba_pixels[x, y])
                                  for y in range(y0, y1) for x in range(x0, x1)
                                  if rgba_pixels[x, y][3] >= 128), None)
            if first_visible is None:
                raise ValueError(f"El PNG {frame_number + 1} no contiene píxeles opacos suficientes.")
            r, g, b, _ = first_visible[2]
            offset = replacement * 4
            palette_data[offset:offset + 4] = bytes((r, g, b, 255))
            if not any(pixels):
                raise RuntimeError(f"No se pudo recuperar el frame visible {frame_number + 1} ({im.width}x{im.height}).")
            if progress:
                progress(f"Reparado mapeo de color del frame {frame_number + 1} para evitar un frame SPR vacío.")
        indexed_frames.append((im.width, im.height, bytes(pixels)))
    palette = bytes(palette_data)
    temp_spr = project / f"{name}.spr"
    write_spr(temp_spr, 0x0201, indexed_frames, [], palette)
    temp_act = project / f"{name}.act"
    temp_act.write_bytes(_build_act(action_sequences, [(im.width, im.height) for im in images], actions=len(action_sequences), intervals=action_intervals))

    version, indexed, rgba, _ = read_spr(temp_spr)
    act_bytes, act_info = parse_act(temp_act)
    expected_act_frames = sum(len(seq) for seq in action_sequences)
    if version != 0x0201 or len(indexed) != len(images) or rgba:
        raise RuntimeError("La validación del SPR generado ha fallado.")
    if any(not any(pixels) for _, _, pixels in indexed):
        raise RuntimeError("El SPR contiene un frame vacío incluso después de reparar la cuantización. Revisa las referencias PNG; no se publicará una salida inválida.")
    if act_info["version"] != 0x0205 or not act_info["anchors_present"]:
        raise RuntimeError("El ACT generado no coincide con la estructura oficial ACT 2.5.")
    if act_info["actions"] != len(action_sequences) or len(act_info["frames"]) != expected_act_frames:
        raise RuntimeError("La validación del ACT generado ha fallado.")
    for frame in act_info["frames"]:
        for layer_offset in frame["layers"]:
            sprite_index = struct.unpack_from("<i", act_bytes, layer_offset + 8)[0]
            if sprite_index < 0 or sprite_index >= len(indexed):
                raise RuntimeError(f"El ACT referencia un frame SPR inexistente: {sprite_index}.")
            layer_width, layer_height = struct.unpack_from("<ii", act_bytes, layer_offset + 36)
            sprite_width, sprite_height = indexed[sprite_index][0:2]
            if (layer_width, layer_height) != (sprite_width, sprite_height):
                raise RuntimeError(
                    f"Dimensiones ACT/SPR no coinciden para el sprite {sprite_index}: "
                    f"ACT {layer_width}x{layer_height}, SPR {sprite_width}x{sprite_height}."
                )

    temp_out_spr = output / f".{name}.spr.tmp"
    temp_out_act = output / f".{name}.act.tmp"
    try:
        temp_out_spr.write_bytes(temp_spr.read_bytes())
        temp_out_act.write_bytes(temp_act.read_bytes())
        if not overwrite and (spr_path.exists() or act_path.exists()):
            raise FileExistsError(f"La salida {name} ya existe.")
        temp_out_spr.replace(spr_path)
        temp_out_act.replace(act_path)
    finally:
        temp_out_spr.unlink(missing_ok=True)
        temp_out_act.unlink(missing_ok=True)

    from animation_validator import analyze_pair
    animation_validation = analyze_pair(spr_path, act_path)
    animation_complete = (
        not animation_meta["missing_action_groups"]
        and not animation_meta["direction_fallbacks"]
        and not animation_meta.get("missing_action_slots", [])
        and not animation_validation["static_actions"]
        and not animation_validation["empty_actions"]
        and not animation_validation["invalid_sprite_references"]
        and not animation_validation["repeated_action_sequences"]
    )
    report = {
        "new_mob": name,
        "created_without_template": not bool(template_info),
        "created_with_template": bool(template_info),
        "template_structure": template_info,
        "spr_version": f"0x{version:04X}",
        "indexed_sprites": len(indexed),
        "rgba_sprites": len(rgba),
        "source_pngs": len(images),
        "act_version": f"0x{act_info['version']:04X}",
        "act_actions": act_info["actions"],
        "act_frames": len(act_info["frames"]),
        "output_spr": str(spr_path),
        "output_act": str(act_path),
        **animation_meta,
        "animation_validation": animation_validation,
        "animation_complete": animation_complete,
        "note": ("Se conserva una secuencia por índice ACT original y un lienzo estable." if animation_meta.get("preserved_canvas") else "Solo se asignan secuencias con referencias propias de cada acción. Los slots ausentes quedan vacíos; nunca se sustituyen por reposo."),
    }
    (project / "VALIDACION_GENERACION.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


# API de compatibilidad para proyectos anteriores: se conserva el nombre de la función,
# pero ya no se usa una plantilla. El GUI nuevo llama directamente a create_from_pngs.
def create_from_template(template_spr, template_act, frames_dir, root, output_name, progress=None):
    raise RuntimeError("La creación 6.3 ya no requiere plantilla. Usa create_from_pngs().")
