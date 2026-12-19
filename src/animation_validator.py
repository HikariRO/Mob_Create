# -*- coding: utf-8 -*-
"""Diagnóstico visual y estructural de animaciones SPR/ACT."""
from __future__ import annotations

import hashlib
from pathlib import Path

from hikariro_toolkit import read_spr, parse_act


def analyze_pair(spr_path, act_path):
    """Analiza capas ACT, referencias SPR y variedad visual sin modificar archivos.

    No asigna nombres como idle/walk/attack a índices ACT: su semántica puede
    depender del tipo de sprite y del cliente. Informa por índice de acción.
    """
    spr_path, act_path = Path(spr_path), Path(act_path)
    version, indexed, rgba, _ = read_spr(spr_path)
    act_data, info = parse_act(act_path)
    frame_hashes = []
    for width, height, pixels in indexed:
        frame_hashes.append(hashlib.sha256(
            width.to_bytes(4, "little") + height.to_bytes(4, "little") + pixels
        ).hexdigest())
    for width, height, pixels in rgba:
        frame_hashes.append(hashlib.sha256(
            width.to_bytes(4, "little") + height.to_bytes(4, "little") + pixels
        ).hexdigest())

    actions = []
    invalid_refs = []
    static_actions = []
    empty_actions = []
    sequence_groups = {}
    for action_index in range(info["actions"]):
        frames = [f for f in info["frames"] if f["action"] == action_index]
        sprite_refs = []
        visual_refs = []
        layer_count = 0
        for frame in frames:
            frame_visual = []
            for layer_offset in frame["layers"]:
                layer_count += 1
                sprite_index = int.from_bytes(act_data[layer_offset + 8:layer_offset + 12], "little", signed=True)
                # En ACT 2.4/2.5 el campo +12 son flags; sprite_type va en +32.
                sprite_type_offset = 32 if info["layer_size"] >= 36 else 0
                sprite_type = int.from_bytes(act_data[layer_offset + sprite_type_offset:layer_offset + sprite_type_offset + 4], "little") if sprite_type_offset else 0
                if sprite_index < 0:
                    continue
                absolute_index = sprite_index if sprite_type == 0 else len(indexed) + sprite_index
                if sprite_type not in (0,1) or sprite_index >= len(indexed if sprite_type == 0 else rgba):
                    invalid_refs.append({
                        "action": action_index, "frame": frame["frame"],
                        "sprite_index": sprite_index, "sprite_type": sprite_type
                    })
                    continue
                sprite_refs.append((sprite_type, sprite_index))
                # Una misma celda puede saltar, girar o cambiar de posición
                # en ACT sin cambiar su hash SPR. Comparar frames compuestos,
                # no solo índices de celdas, para no marcar ese movimiento como estático.
                geometry = (act_data[layer_offset:layer_offset+8] +
                            act_data[layer_offset+12:layer_offset+min(32,info["layer_size"])] +
                            act_data[layer_offset+36:layer_offset+info["layer_size"]])
                frame_visual.append((frame_hashes[absolute_index],geometry))
            visual_refs.append(tuple(frame_visual))
        unique_visuals = len(set(visual_refs)) if sprite_refs else 0
        sequence_signature = tuple(visual_refs)
        if sprite_refs:
            sequence_groups.setdefault(sequence_signature, []).append(action_index)
        item = {
            "action": action_index,
            "frames": len(frames),
            "layers": layer_count,
            "sprite_references": len(sprite_refs),
            "unique_visual_frames": unique_visuals,
            "visually_static": bool(sprite_refs) and unique_visuals <= 1,
            "empty": not frames or not sprite_refs,
        }
        if item["visually_static"]:
            static_actions.append(action_index)
        if item["empty"]:
            empty_actions.append(action_index)
        actions.append(item)

    repeated_sequences = [indices for indices in sequence_groups.values() if len(indices) > 1]
    return {
        "spr": spr_path.name,
        "act": act_path.name,
        "spr_version": f"0x{version:04X}",
        "act_version": f"0x{info['version']:04X}",
        "action_count": info["actions"],
        "indexed_sprites": len(indexed),
        "rgba_sprites": len(rgba),
        "invalid_sprite_references": invalid_refs,
        "static_actions": static_actions,
        "empty_actions": empty_actions,
        "repeated_action_sequences": repeated_sequences,
        "actions": actions,
        "animation_status": (
            "INVALID_REFERENCES" if invalid_refs else
            "INCOMPLETE" if empty_actions or static_actions or repeated_sequences else
            "VARIED_FRAMES_PRESENT"
        ),
        "note": (
            "Diagnóstico estructural y de variedad visual. No determina por sí solo "
            "si el movimiento es correcto ni asigna semántica universal a los índices ACT."
        ),
    }
