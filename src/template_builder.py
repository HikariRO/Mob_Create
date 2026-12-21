"""Empaquetado local de poses nuevas con límites SPR y tiempos ACT de referencia.

La identidad visual procede de las poses generadas del personaje, no del arte de
la plantilla. Recortar y reutilizar las celdas no cambia el centro de cada frame.
"""
from __future__ import annotations

import hashlib
import json
import struct
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from hikariro_toolkit import read_spr, parse_act, write_spr, encode_rle, _build_palette, _to_indices
from mob_builder import safe_name, _build_act
from animation_validator import analyze_pair


def _trim_pose(image, anchor=None):
    """Recorta transparencia y devuelve la nueva posición ACT, sin desplazar píxeles.

    Conserva la paridad de cada dimensión del lienzo (como máximo un píxel
    transparente extra): así el centro de la capa se compensa con enteros aun
    cuando el cliente centre las imágenes en coordenadas de medio píxel.
    """
    bbox = image.getchannel("A").getbbox()
    if bbox is None:
        raise ValueError("El frame generado no contiene figura visible.")
    left, top, right, bottom = bbox
    width, height = image.size
    right += (width - (right - left)) % 2
    bottom += (height - (bottom - top)) % 2
    cropped = image.crop((left, top, right, bottom))
    # RGB oculto bajo alfa cero no representa una pose diferente.
    pixels = np.array(cropped, dtype=np.uint8)
    pixels[pixels[:, :, 3] == 0] = 0
    cropped = Image.fromarray(pixels, "RGBA")
    anchor_x, anchor_y = anchor if anchor is not None else (width//2,2*(height//2))
    x = left + cropped.width // 2 - anchor_x
    y = top + cropped.height // 2 - anchor_y
    return cropped, (x, y)


def _feature(image, dimensions):
    # Alinear centros y preservar el tamaño relativo: no estirar cada silueta
    # hasta 20x20 (confundiría poses pequeñas y grandes de una misma forma).
    canvas = Image.new("RGBA", dimensions, (0, 0, 0, 0))
    canvas.paste(image, ((dimensions[0]-image.width)//2, (dimensions[1]-image.height)//2))
    small = np.asarray(canvas.resize((20, 20), Image.Resampling.BOX), dtype=np.float32) / 255
    alpha = small[:, :, 3:4]
    return np.concatenate((small[:, :, :3] * alpha, alpha * 2), axis=2).ravel()


def _choose_bank(images, groups, count, action_groups=None):
    """Farthest-point sampling reproducible; al menos una vista por dirección."""
    dimensions = (max(im.width for im in images), max(im.height for im in images))
    features = np.stack([_feature(image, dimensions) for image in images])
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
    if action_groups is not None:
        # Presupuesto pequeño: asegurar el reposo por dirección, después
        # priorizar la silueta de caída, ataque y locomoción antes que adornos.
        # Farthest point elige la pose representativa del gesto; no añade cupo.
        priority=[4,2,1,3]+sorted({group for row in action_groups for group in row if group>4})
        for action_group in priority:
            for direction in sorted({d for row in groups for d in row}):
                if len(chosen)>=count:break
                candidates=[i for i,row in enumerate(groups)
                            if direction in row and action_group in action_groups[i]]
                if candidates and not any(i in chosen for i in candidates):
                    add(max(candidates,key=lambda i:min_dist[i]))
            if len(chosen)>=count:break
    while len(chosen) < min(count, len(images)):
        add(int(np.argmax(min_dist)))
    return chosen, features


def _compact_bank(bank):
    """Elimina duplicados exactos del banco ya codificado y devuelve su remapeo."""
    compact, lookup, mapping = [], {}, []
    for entry in bank:
        if entry not in lookup:
            lookup[entry] = len(compact)
            compact.append(entry)
        mapping.append(lookup[entry])
    return compact, mapping


def _merge_identical_rgba(indexed, rgba, palette):
    """Una celda RGBA idéntica a una indexada no requiere un segundo banco."""
    if not indexed or not rgba:
        return rgba, list(range(len(indexed), len(indexed)+len(rgba)))
    colors = np.frombuffer(palette,dtype=np.uint8).reshape((256,4))
    indexed_visuals = {(w,h,colors[np.frombuffer(pixels,dtype=np.uint8)].tobytes()): i
                       for i,(w,h,pixels) in enumerate(indexed)}
    compact, remap = [], []
    for entry in rgba:
        if entry in indexed_visuals:
            remap.append(indexed_visuals[entry])
        else:
            remap.append(len(indexed)+len(compact))
            compact.append(entry)
    return compact, remap


def _spr_encoding(indexed):
    """SPR 2.1 solo si todas las longitudes caben en uint16 y reduce los bytes."""
    if not indexed:
        return 0x0200
    lengths = [len(encode_rle(pixels)) for _, _, pixels in indexed]
    if all(length <= 65535 for length in lengths) and (
            sum(lengths) + 2 * len(indexed) < sum(len(pixels) for _, _, pixels in indexed)):
        return 0x0201
    return 0x0200



def export_animation_sources(spr_path, act_path, directory, *, write_cells=True):
    """Material intermedio compacto: una PNG por celda y un plan ACT exacto.

    No replica PNG para cada frame ACT. El plan conserva los tiempos y la
    referencia de cada capa, incluso los frames vacíos, y los datos exactos
    de ACT para reconstruir el par sin cuantización adicional.
    """
    folder=Path(directory)
    cells_folder=folder/"CELDAS"
    cells_folder.mkdir(parents=True,exist_ok=True)
    version,indexed,rgba,palette=read_spr(spr_path)
    act,info=parse_act(act_path)
    cells=[]
    for typ,bank in enumerate((indexed,rgba)):
        for i,(w,h,pix) in enumerate(bank):
            filename=f"{'indexed' if typ==0 else 'rgba'}_{i:04d}.png"
            path=cells_folder/filename
            if write_cells:
                im=Image.frombytes("P" if typ==0 else "RGBA",(w,h),pix)
                if typ==0:
                    im.putpalette(bytes(c for j,c in enumerate(palette) if j%4!=3))
                    im.info["transparency"]=bytes([0]+[palette[k*4+3] or 255 for k in range(1,256)])
                im.save(path)
            else:
                with Image.open(path) as im:
                    if im.size!=(w,h) or im.tobytes()!=pix:
                        raise RuntimeError("Las celdas PNG no coinciden con el SPR final.")
            cells.append({"bank":typ,"index":i,"png":"CELDAS/"+filename,
                          "width":w,"height":h,"pixels_sha256":hashlib.sha256(pix).hexdigest()})
    actions=[{"index":i,"interval":struct.unpack_from("<f",act,info["intervals_off"]+4*i)[0],"frames":[]}
             for i in range(info["actions"])]
    for frame in info["frames"]:
        layers=[]
        for off in frame["layers"]:
            x,y,index=struct.unpack_from("<iii",act,off)
            flags=struct.unpack_from("<I",act,off+12)[0]
            typ=struct.unpack_from("<i",act,off+32)[0] if info["layer_size"]>=36 else 0
            sx,sy=struct.unpack_from("<ff",act,off+20)
            layers.append({"bank":typ,"index":index,"offset":[x,y],"scale":[sx,sy],"flags":flags})
        actions[frame["action"]]["frames"].append({"index":frame["frame"],"layers":layers})
    plan={"spr_version":version,"act_version":info["version"],"palette_rgba_hex":palette.hex(),
          "cells":cells,"actions":actions,"act_hex":act.hex()}
    path=folder/"ACT_PLAN.json"
    path.write_text(json.dumps(plan,ensure_ascii=False,indent=2),encoding="utf-8")
    return str(path)

def build_template_pair(frames_dir, template_pair, root, output_name, overwrite=False, progress=None, output_dir=None, frame_provider=None, preparation_dir=None):
    """Limita ambos bancos SPR y conserva acciones, frames (incluidos vacíos) y tiempos.

    La salida ACT 2.5 usa una capa compuesta por frame; no se atribuyen al nuevo
    personaje las armaduras, armas, sonidos ni efectos de la plantilla.
    El proveedor procedural opcional devuelve (imagen RGBA, punto de apoyo,
    traslación ACT) y evita escribir un PNG por cada fotograma.
    """
    template_spr, template_act = map(Path, template_pair)
    _, original_indexed, original_rgba, _ = read_spr(template_spr)
    template_bytes, info = parse_act(template_act)
    indexed_budget, rgba_budget = len(original_indexed), len(original_rgba)
    sprite_budget = indexed_budget + rgba_budget
    if not sprite_budget:
        raise ValueError("La plantilla no contiene celdas SPR.")
    images, group_sets, hashes, positions = [], [], {}, {}
    action_groups, base_offsets, shifts = [], [], {}
    sequences = [[] for _ in range(info["actions"])]
    offsets = [[] for _ in range(info["actions"])]
    frame_counts = [0] * info["actions"]
    for frame in info["frames"]:
        action = frame["action"]
        frame_counts[action] += 1
        visible = any(struct.unpack_from("<i", template_bytes, off + 8)[0] >= 0
                      for off in frame["layers"])
        if not visible:
            sequences[action].append(None)
            offsets[action].append(None)
            continue
        translation=(0,0)
        if frame_provider is not None:
            picture,anchor,translation=frame_provider(frame)
            picture,xy=_trim_pose(picture,anchor=anchor)
        else:
            path = Path(frames_dir) / f"action_{action:03d}" / f"frame_{frame['frame']:04d}.png"
            if not path.is_file():
                raise RuntimeError(f"No se generó el frame {action}:{frame['frame']} de la plantilla.")
            with Image.open(path) as opened:
                picture = opened.convert("RGBA")
            picture, xy = _trim_pose(picture)
        key = (picture.size, hashlib.sha256(picture.tobytes()).digest())
        index = hashes.get(key)
        if index is None:
            index = len(images)
            hashes[key] = index
            images.append(picture)
            group_sets.append(set())
            action_groups.append(set())
            base_offsets.append(xy)
        group_sets[index].add(action % 8)
        action_groups[index].add(action//8)
        pos=len(sequences[action])
        positions[(action,pos)] = index
        shifts[(action,pos)]=translation
        sequences[action].append(index)
        # La traslación se almacena en ACT, no como una celda SPR adicional.
        offsets[action].append((xy[0]+translation[0],xy[1]+translation[1]))
    if not images:
        raise ValueError("No hay poses visibles para empaquetar.")
    chosen, features = _choose_bank(images, group_sets, sprite_budget,
                                   action_groups if frame_provider is not None else None)
    # Reducir solamente si hay más poses distintas que celdas de referencia.
    # Buscar la pose más cercana de la misma dirección para no cambiar la vista.
    selected_features = features[chosen]
    mapping = {}
    chosen_lookup = {original: i for i, original in enumerate(chosen)}
    for (action, pos), original in positions.items():
        direction = action % 8
        if original in chosen_lookup:
            idx = chosen_lookup[original]
        else:
            group=action//8
            cache_key = (original, direction, group) if frame_provider is not None else (original,direction)
            if cache_key not in mapping:
                candidates = [i for i, c in enumerate(chosen) if direction in group_sets[c]]
                candidates = candidates or list(range(len(chosen)))
                if frame_provider is not None:
                    # Preferir gesto y dirección. Si no cabe una pose viva,
                    # no mapear caminar/ataque/daño a la silueta de muerte.
                    matching=[i for i in candidates if group in action_groups[chosen[i]]]
                    if not matching and group!=4:
                        matching=[i for i in candidates if any(g!=4 for g in action_groups[chosen[i]])]
                    candidates=matching or candidates
                delta = selected_features[candidates] - features[original]
                mapping[cache_key] = candidates[int(np.argmin(np.sum(delta * delta, axis=1)))]
            idx = mapping[cache_key]
            if frame_provider is not None:
                # Punto de apoyo de la pose representativa y desplazamiento
                # del frame original (no el centro de una silueta diferente).
                xy=base_offsets[chosen[idx]];dx,dy=shifts[(action,pos)]
                offsets[action][pos]=(xy[0]+dx,xy[1]+dy)
        sequences[action][pos] = idx
    bank = [images[i] for i in chosen]
    # El límite es un máximo, nunca se crean celdas de relleno.
    indexed_count = min(indexed_budget, len(bank))
    palette = _build_palette(bank[:indexed_count])
    indexed = [(im.width, im.height, _to_indices(im, palette)) for im in bank[:indexed_count]]
    rgba = [(im.width, im.height, im.tobytes()) for im in bank[indexed_count:]]
    if any(not any(data) for _,_,data in indexed):
        raise RuntimeError("Una celda indexada quedó transparente tras cuantizar.")
    # La cuantización puede volver idénticas dos poses distintas en RGBA.
    indexed, indexed_remap = _compact_bank(indexed)
    rgba, rgba_remap = _compact_bank(rgba)
    rgba, cross_remap = _merge_identical_rgba(indexed, rgba, palette)
    remap = indexed_remap + [cross_remap[index] for index in rgba_remap]
    sequences = [[None if i is None else remap[i] for i in seq] for seq in sequences]
    intervals = [struct.unpack_from("<f", template_bytes, info["intervals_off"] + i * 4)[0]
                 for i in range(info["actions"])]
    sprite_types = [0] * len(indexed) + [1] * len(rgba)
    dimensions = [(w,h) for w,h,_ in indexed + rgba]
    out_act = _build_act(sequences, dimensions, actions=info["actions"], intervals=intervals,
                         sprite_types=sprite_types, frame_offsets=offsets)
    version = _spr_encoding(indexed)
    # Cabecera SPR 2.x y paleta fija, más dimensiones y píxeles por celda.
    uncompressed_bytes = 8 + 1024 + sum(4 + len(pixels) for _,_,pixels in indexed + rgba)
    name = safe_name(output_name)
    output = Path(output_dir) if output_dir is not None else Path(root) / "RESULTADOS"
    output.mkdir(parents=True, exist_ok=True)
    spr_path, act_path = output / f"{name}.spr", output / f"{name}.act"
    if not overwrite and (spr_path.exists() or act_path.exists()):
        raise FileExistsError(f"Ya existe {name} en RESULTADOS.")
    with tempfile.TemporaryDirectory(prefix="template_", dir=output) as temp:
        temp_spr, temp_act = Path(temp)/spr_path.name, Path(temp)/act_path.name
        write_spr(temp_spr, version, indexed, rgba, palette)
        temp_act.write_bytes(out_act)
        check_ver, check_idx, check_rgba, check_palette = read_spr(temp_spr)
        act_data, check = parse_act(temp_act)
        if (check_ver, check_idx, check_rgba, check_palette) != (version,indexed,rgba,palette):
            raise RuntimeError("La lectura del SPR no coincide con los píxeles codificados.")
        output_counts = [0] * check["actions"]
        referenced = set()
        for frame in check["frames"]:
            action, pos = frame["action"], frame["frame"]
            output_counts[action] += 1
            if len(frame["layers"]) != int(sequences[action][pos] is not None):
                raise RuntimeError("No se conservaron los frames vacíos de la plantilla.")
            for offset in frame["layers"]:
                index = struct.unpack_from("<i",act_data,offset+8)[0]
                typ = struct.unpack_from("<i",act_data,offset+32)[0]
                bank_data = check_idx if typ==0 else check_rgba
                if typ not in (0,1) or not 0<=index<len(bank_data):
                    raise RuntimeError("Referencia ACT/SPR inválida.")
                if struct.unpack_from("<ii",act_data,offset+36)!=bank_data[index][:2]:
                    raise RuntimeError("Dimensiones ACT/SPR inválidas.")
                if struct.unpack_from("<ii",act_data,offset) != offsets[action][pos]:
                    raise RuntimeError("No se conservó la posición del frame recortado.")
                absolute = index if typ == 0 else len(check_idx) + index
                if absolute != sequences[action][pos]:
                    raise RuntimeError("No se conservó el remapeo de las celdas SPR.")
                referenced.add(absolute)
        if (len(check_idx)>indexed_budget or len(check_rgba)>rgba_budget or
                output_counts != frame_counts or len(referenced) != len(check_idx)+len(check_rgba)):
            raise RuntimeError("La salida excede los cupos SPR, contiene celdas sin uso o altera los frames ACT.")
        if act_data[check["intervals_off"]:] != template_bytes[info["intervals_off"]:]:
            raise RuntimeError("Los intervalos ACT no coinciden con la plantilla.")
        validation = analyze_pair(temp_spr,temp_act)
        if validation["invalid_sprite_references"]:
            raise RuntimeError("La validación encontró referencias ACT/SPR inválidas.")
        if not overwrite and (spr_path.exists() or act_path.exists()):
            raise FileExistsError(f"Ya existe {name} en RESULTADOS.")
        plan_path=export_animation_sources(temp_spr,temp_act,preparation_dir) if preparation_dir is not None else None
        spr_bytes = temp_spr.stat().st_size
        temp_spr.replace(spr_path)
        temp_act.replace(act_path)
    actual_cells = len(check_idx) + len(check_rgba)
    structure = {"source_spr": str(template_spr), "source_act": str(template_act),
                 "act_actions": info["actions"], "source_frames": len(info["frames"]),
                 "output_act_actions": check["actions"], "output_act_frames": len(check["frames"]),
                 "frame_counts_per_action": frame_counts, "source_indexed_sprites": indexed_budget,
                 "source_rgba_sprites": rgba_budget, "output_indexed_sprites": len(check_idx),
                 "output_rgba_sprites": len(check_rgba), "within_sprite_budget": True,
                 "exact_act_counts": True, "exact_counts": (len(check_idx),len(check_rgba)) == (indexed_budget,rgba_budget),
                 "intervals_preserved": True, "unused_budget": sprite_budget-actual_cells,
                 "spare_sprite_slots": 0, "unreferenced_sprite_slots": 0,
                 "unique_candidate_poses": len(images), "retained_unique_poses": actual_cells,
                 "encoded_duplicates_removed": len(bank)-actual_cells,
                 "spr_version": f"0x{version:04X}", "spr_bytes": spr_bytes,
                 "spr_bytes_uncompressed_cropped": uncompressed_bytes,
                 "rle_saved_bytes": uncompressed_bytes-spr_bytes,
                 "max_sprite_dimensions": [max(w for w,h in dimensions),max(h for w,h in dimensions)],
                 "transparent_margins_trimmed": True, "composite_layers": True,
                 "note": "Cupos SPR máximos, tiempos ACT exactos; capas compuestas sin copiar efectos ni anatomía."}
    report = {"new_mob":name, "created_with_template":True, "created_without_template":False,
              "indexed_sprites":len(indexed),"rgba_sprites":len(rgba),"source_pngs":len(positions),
              "act_actions":check["actions"],"act_frames":len(check["frames"]),
              "output_spr":str(spr_path), "output_act":str(act_path), "template_structure":structure,
              "animation_validation":validation, "animation_complete":False,
              "visual_review_pending":True,
              "output_integrity":{"valid":True,"issues":[]},
              "note":"Cupos SPR y tiempos ACT verificados; la calidad de movimiento requiere prueba visual."}
    if plan_path:
        report["animation_plan"]=plan_path
        report["sprite_cells_folder"]=str(Path(plan_path).parent/"CELDAS")
        if progress:progress(f"Preparación: {actual_cells} PNG únicas y plan ACT.")
    if progress:
        progress(f"SPR: {actual_cells}/{sprite_budget} imágenes, {spr_bytes/1024:.1f} KiB "
                 f"({'RLE' if version==0x0201 else 'sin RLE'}); ACT: {check['actions']} acciones y {len(check['frames'])} frames intactos.")
    return report
