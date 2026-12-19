"""Empaquetado local de poses nuevas con los cupos SPR/ACT de una referencia.

No copia imágenes de la plantilla ni pretende reproducir sus capas anatómicas.
Las poses compuestas del personaje nuevo se asignan a un banco de tamaño fijo.
"""
from __future__ import annotations

import hashlib
import struct
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from hikariro_toolkit import read_spr, parse_act, write_spr, _build_palette, _to_indices
from mob_builder import safe_name, _build_act
from animation_validator import analyze_pair


def _feature(image):
    small = np.asarray(image.resize((20, 20), Image.Resampling.BOX), dtype=np.float32) / 255
    alpha = small[:, :, 3:4]
    return np.concatenate((small[:, :, :3] * alpha, alpha * 2), axis=2).ravel()


def _choose_bank(images, groups, count):
    """Farthest-point sampling reproducible; al menos una vista por dirección."""
    features = np.stack([_feature(image) for image in images])
    chosen = []
    min_dist = np.full(len(images), np.inf, dtype=np.float32)

    def add(idx):
        if idx in chosen:
            return
        chosen.append(idx)
        dist = np.sum((features - features[idx]) ** 2, axis=1)
        np.minimum(min_dist, dist, out=min_dist)
        min_dist[chosen] = -1

    for direction in sorted({direction for group in groups for direction in group}):
        if len(chosen) >= count:
            break
        candidates = [i for i, group in enumerate(groups) if direction in group]
        if not any(direction in groups[i] for i in chosen):
            add(candidates[0])
    while len(chosen) < min(count, len(images)):
        add(int(np.argmax(min_dist)))
    return chosen, features


def build_template_pair(frames_dir, template_pair, root, output_name, overwrite=False, progress=None):
    """Conserva el número de celdas/bancos, acciones, frames (incluidos vacíos) y tiempos.

    La salida ACT 2.5 usa una capa compuesta por frame; no se atribuyen al nuevo
    personaje las armaduras, armas, sonidos ni efectos de la plantilla.
    """
    template_spr, template_act = map(Path, template_pair)
    _, original_indexed, original_rgba, _ = read_spr(template_spr)
    template_bytes, info = parse_act(template_act)
    sprite_budget = len(original_indexed) + len(original_rgba)
    if not sprite_budget:
        raise ValueError("La plantilla no contiene celdas SPR.")
    images, group_sets, hashes, positions = [], [], {}, {}
    sequences = [[] for _ in range(info["actions"])]
    frame_counts = [0] * info["actions"]
    for frame in info["frames"]:
        action = frame["action"]
        frame_counts[action] += 1
        path = Path(frames_dir) / f"action_{action:03d}" / f"frame_{frame['frame']:04d}.png"
        if not path.is_file():
            # Los frames sin capa visible de plantilla permanecen vacíos.
            # Un frame con referencias reales no debe desaparecer silenciosamente.
            visible = any(struct.unpack_from("<i", template_bytes, off + 8)[0] >= 0
                          for off in frame["layers"])
            if visible:
                raise RuntimeError(f"No se generó el frame {action}:{frame['frame']} de la plantilla.")
            sequences[action].append(None)
            continue
        with Image.open(path) as opened:
            picture = opened.convert("RGBA")
        if picture.getchannel("A").getbbox() is None:
            raise RuntimeError(f"El frame generado {path.name} no contiene figura visible.")
        key = (picture.size, hashlib.sha256(picture.tobytes()).digest())
        index = hashes.get(key)
        if index is None:
            index = len(images)
            hashes[key] = index
            images.append(picture)
            group_sets.append(set())
        group_sets[index].add(action % 8)
        positions[(action,len(sequences[action]))] = index
        sequences[action].append(index)
    if not images:
        raise ValueError("No hay poses visibles para empaquetar.")
    chosen, features = _choose_bank(images, group_sets, sprite_budget)
    # Reducir solamente si hay más poses distintas que celdas de referencia.
    # Buscar la pose más cercana de la misma dirección para no cambiar la vista.
    selected_features = features[chosen]
    # Evitar una matriz de 1000 x 1000 x 1600; solo distancias por pose.
    mapping = {}
    chosen_lookup = {original: i for i, original in enumerate(chosen)}
    for (action, pos), original in positions.items():
        direction = action % 8
        if original in chosen_lookup:
            idx = chosen_lookup[original]
        else:
            cache_key = (original, direction)
            if cache_key not in mapping:
                candidates = [i for i, c in enumerate(chosen) if direction in group_sets[c]]
                candidates = candidates or list(range(len(chosen)))
                delta = selected_features[candidates] - features[original]
                mapping[cache_key] = candidates[int(np.argmin(np.sum(delta * delta, axis=1)))]
            idx = mapping[cache_key]
        sequences[action][pos] = idx
    bank = [images[i] for i in chosen]
    # Los slots SPR que no tienen una pose distinta son deliberadamente no
    # referenciados. No se añade movimiento ficticio al ACT para rellenarlos.
    spare = sprite_budget - len(bank)
    if spare:
        bank.extend(bank[i % len(chosen)].copy() for i in range(spare))
    indexed_count = len(original_indexed)
    palette = _build_palette(bank[:indexed_count])
    indexed = [(im.width, im.height, _to_indices(im, palette)) for im in bank[:indexed_count]]
    rgba = [(im.width, im.height, im.tobytes()) for im in bank[indexed_count:]]
    if any(not any(data) for _,_,data in indexed):
        raise RuntimeError("Una celda indexada quedó transparente tras cuantizar.")
    intervals = [struct.unpack_from("<f", template_bytes, info["intervals_off"] + i * 4)[0]
                 for i in range(info["actions"])]
    sprite_types = [0] * indexed_count + [1] * len(rgba)
    out_act = _build_act(sequences, [im.size for im in bank],
                         actions=info["actions"], intervals=intervals, sprite_types=sprite_types)
    name = safe_name(output_name)
    output = Path(root) / "RESULTADOS"
    output.mkdir(parents=True, exist_ok=True)
    spr_path, act_path = output / f"{name}.spr", output / f"{name}.act"
    if not overwrite and (spr_path.exists() or act_path.exists()):
        raise FileExistsError(f"Ya existe {name} en RESULTADOS.")
    with tempfile.TemporaryDirectory(prefix="template_", dir=output) as temp:
        temp_spr, temp_act = Path(temp)/spr_path.name, Path(temp)/act_path.name
        # 2.0 sin RLE evita el desbordamiento de longitud de celdas en SPR 2.1.
        write_spr(temp_spr, 0x0200, indexed, rgba, palette)
        temp_act.write_bytes(out_act)
        _, check_idx, check_rgba, _ = read_spr(temp_spr)
        act_data, check = parse_act(temp_act)
        output_counts = [0] * check["actions"]
        for frame in check["frames"]:
            output_counts[frame["action"]] += 1
            for offset in frame["layers"]:
                index = struct.unpack_from("<i",act_data,offset+8)[0]
                typ = struct.unpack_from("<i",act_data,offset+32)[0]
                bank_data = check_idx if typ==0 else check_rgba
                if typ not in (0,1) or not 0<=index<len(bank_data):
                    raise RuntimeError("Referencia ACT/SPR inválida.")
                if struct.unpack_from("<ii",act_data,offset+36)!=bank_data[index][:2]:
                    raise RuntimeError("Dimensiones ACT/SPR inválidas.")
        if (len(check_idx),len(check_rgba),output_counts) != (indexed_count,len(original_rgba),frame_counts):
            raise RuntimeError("La salida no conserva los cupos de la plantilla.")
        if act_data[check["intervals_off"]:] != template_bytes[info["intervals_off"]:]:
            raise RuntimeError("Los intervalos ACT no coinciden con la plantilla.")
        validation = analyze_pair(temp_spr,temp_act)
        if validation["invalid_sprite_references"]:
            raise RuntimeError("La validación encontró referencias ACT/SPR inválidas.")
        if not overwrite and (spr_path.exists() or act_path.exists()):
            raise FileExistsError(f"Ya existe {name} en RESULTADOS.")
        temp_spr.replace(spr_path)
        temp_act.replace(act_path)
    referenced = {i for seq in sequences for i in seq if i is not None}
    structure = {"source_spr": str(template_spr), "source_act": str(template_act),
                 "act_actions": info["actions"], "source_frames": len(info["frames"]),
                 "output_act_actions": check["actions"], "output_act_frames": len(check["frames"]),
                 "frame_counts_per_action": frame_counts, "source_indexed_sprites": indexed_count,
                 "source_rgba_sprites": len(original_rgba), "output_indexed_sprites": len(check_idx),
                 "output_rgba_sprites": len(check_rgba), "exact_counts": True,
                 "intervals_preserved": True, "spare_sprite_slots": spare,
                 "unreferenced_sprite_slots": sprite_budget-len(referenced),
                 "unique_candidate_poses": len(images), "retained_unique_poses": len(chosen),
                 "composite_layers": True,
                 "note": "Cupos y tiempo exactos; ACT 2.5 de capas compuestas, sin copiar efectos ni anatomía."}
    report = {"new_mob":name, "created_with_template":True, "created_without_template":False,
              "indexed_sprites":len(indexed),"rgba_sprites":len(rgba),"source_pngs":len(positions),
              "act_actions":check["actions"], "act_frames":len(check["frames"]),
              "output_spr":str(spr_path), "output_act":str(act_path), "template_structure":structure,
              "animation_validation":validation, "animation_complete":False,
              "output_integrity":{"valid":True,"issues":[]},
              "note":"Validación estructural exacta; la calidad de movimiento requiere prueba visual."}
    if progress:
        progress(f"SPR: {len(indexed)} indexadas + {len(rgba)} RGBA; ACT: {check['actions']} acciones y {len(check['frames'])} frames; cupos verificados.")
        if spare:
            progress(f"{spare} celdas de reserva sin pose distinta: no se añaden frames ficticios al ACT.")
    return report
