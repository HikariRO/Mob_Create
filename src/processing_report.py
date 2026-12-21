"""Estado estructural y diagnóstico de animación: dos comprobaciones distintas.

La validación de SPR/ACT nunca equivale a una prueba visual dentro del cliente.
Las secuencias transferidas localmente requieren esa revisión aunque sean válidas.
"""
from pathlib import Path
from html import unescape
import re


def result_status(report):
    """No convertir la revisión visual pendiente en un error de generación."""
    integrity = report.get("output_integrity") or {}
    validation = report.get("animation_validation") or {}
    template = report.get("template_structure") or {}
    invalid = integrity.get("valid") is False or bool(validation.get("invalid_sprite_references"))
    if invalid:
        return "structural_issue"
    if report.get("graphics") and integrity.get("valid") is True:
        return "visual_review_pending"
    if template:
        if (integrity.get("valid") is True
                and template.get("within_sprite_budget") is True
                and template.get("exact_act_counts") is True
                and template.get("intervals_preserved") is True):
            return "visual_review_pending"
        # Una plantilla que no haya superado las comprobaciones de estructura
        # no debe confundirse con una generación validada.
        return "incomplete"
    if report.get("animation_complete") is True:
        return "diagnostic_ok"
    if report.get("animation_complete") is False:
        return "incomplete"
    # Un escalado individual sin diagnóstico no permite afirmar que la
    # animación esté completa o incompleta.
    return "unverified"


LABELS = {
    "visual_review_pending": "ESTRUCTURA VALIDADA · revisión visual pendiente",
    "diagnostic_ok": "SIN ALERTAS AUTOMÁTICAS",
    "incomplete": "INCIDENCIAS DE ANIMACIÓN O VALIDACIÓN",
    "structural_issue": "INCIDENCIA ESTRUCTURAL",
    "unverified": "ANIMACIÓN NO EVALUADA",
}


def summarize_results(results, errors, total, pending_references=None):
    """Los contadores de revisión y de incidencias son mutuamente excluyentes."""
    states = [result_status(item) for item in results]
    validated = sum(state == "visual_review_pending" or (
        state != "structural_issue" and not item.get("template_structure")
        and (item.get("output_integrity") or {}).get("valid") is True)
        for state,item in zip(states,results))
    pending=list(pending_references or [])
    web=[(item.get('web_guidance') or {}).get('status') for item in results]
    return {
        "processed": len(results), "total": total, "results": results, "errors": errors,
        "pending_references": pending,
        "reference_duplicate_or_unsuitable": sum(item.get("status") in ("duplicate_reference","unsuitable_illustration","ambiguous_reference") for item in pending),
        "reference_search_unavailable": sum(item.get("status")=="service_unavailable" for item in pending),
        "reference_authorization_required": sum(item.get("status") in ("requires_authorized_image","requires_original_design") for item in pending),
        "graphics_enhanced": sum(bool(item.get("graphics")) or ((item.get("graphic_preparation") or {}).get("method")=="scale2x") for item in results),
        "hd_reference_used": sum((item.get("graphics") or {}).get("reference_status")=="used" for item in results),
        "hd_reference_missing": sum((item.get("graphics") or {}).get("reference_status")=="not_found" for item in results),
        "local_ai_used": sum((item.get("graphics") or {}).get("local_ai",{}).get("status")=="used" for item in results),
        "illustration_used": sum(bool(item.get("illustration_rig")) for item in results),
        "illustration_fallback": sum(bool(item.get("illustration_search")) and not item["illustration_search"].get("used") for item in results),
        "web_guidance_used": web.count("used"),
        "web_guidance_fallback": sum(status not in (None,"disabled","used") for status in web),
        "structure_validated": validated,
        "real_size_applied": sum(bool(item.get("scaling",{}).get("target_height_cm")) for item in results),
        "visual_review_pending": states.count("visual_review_pending"),
        "animation_complete": states.count("diagnostic_ok"),
        "incomplete": states.count("incomplete") + states.count("structural_issue"),
        "unverified": states.count("unverified"),
    }


def format_batch_summary(report):
    # Recalcular desde los resultados para admitir informes antiguos.
    info = summarize_results(report["results"], report.get("errors", []), report["total"], report.get("pending_references"))
    parts = [f"Procesamiento masivo terminado: {info['processed']}/{info['total']} generados",
             f"{info['structure_validated']} con estructura validada"]
    if info["real_size_applied"]:
        parts.append(f"{info['real_size_applied']} ajustados a tamaño real")
    if info["graphics_enhanced"]:
        parts.append(f"{info['graphics_enhanced']} con mejora gráfica local")
    if info["hd_reference_used"] or info["hd_reference_missing"]:
        parts.append(f"{info['hd_reference_used']} con referencia HD; {info['hd_reference_missing']} sin referencia HD")
    if info["hd_reference_missing"]:
        parts.append(f"{info['local_ai_used']} con IA local; {info['hd_reference_missing']-info['local_ai_used']} solo filtros")
    if info["illustration_used"] or info["illustration_fallback"]:
        parts.append(f"{info['illustration_used']} con ilustración articulada y {info['illustration_fallback']} con diseño original alternativo")
    if info["web_guidance_used"] or info["web_guidance_fallback"]:
        parts.append(f"{info['web_guidance_used']} con inspiración web y {info['web_guidance_fallback']} con alternativa local")
    if info["visual_review_pending"]:
        parts.append(f"{info['visual_review_pending']} pendientes de revisión visual")
    if info["animation_complete"]:
        parts.append(f"{info['animation_complete']} sin alertas automáticas")
    if info["unverified"]:
        parts.append(f"{info['unverified']} sin diagnóstico de animación")
    if info["pending_references"]:
        omitted=sum(item.get("operation")=="graphic_enhancement" for item in info["pending_references"])
        if omitted:
            parts.append(f"{omitted} no elegibles para mejora gráfica")
        pending_count=len(info["pending_references"])-omitted
        if pending_count:
            parts.append(f"{pending_count} pendientes de referencia")
            required=info["reference_authorization_required"]-omitted
            if required:
                parts.append(f"{required} requieren imagen propia/autorizada")
            if info["reference_duplicate_or_unsuitable"]:
                parts.append(f"{info['reference_duplicate_or_unsuitable']} con imagen repetida, ambigua o no apta")
            if info["reference_search_unavailable"]:
                parts.append(f"{info['reference_search_unavailable']} por fallo temporal de búsqueda")
    parts.extend([f"{info['incomplete']} incidencias de generación", f"{len(info['errors'])} errores"])
    return "; ".join(parts) + "."


def item_summary(item):
    parts = [str(item.get("mob") or item.get("new_mob") or "Mob/NPC")]
    factor = item.get("factor")
    if factor is None:
        factor = (item.get("scaling") or {}).get("factor")
    if isinstance(factor, (int,float)):
        parts.append(f"factor {factor:g}x")
    if item.get("act_actions") is not None:
        parts.append(f"{item['act_actions']} acciones")
    if item.get("act_frames") is not None:
        parts.append(f"{item['act_frames']} frames")
    status=(item.get("graphics") or {}).get("reference_status")
    if status=="used":parts.append("REFERENCIA HD")
    elif status=="not_found":
        ai=(item.get("graphics") or {}).get("local_ai") or {}
        if ai.get("status")=="used":parts.append(f"IA LOCAL · {ai.get('model')} · {ai.get('backend')}")
        else:parts.append("SOLO FILTROS · sin HD")
    parts.append(LABELS[result_status(item)])
    return parts[0] + ": " + " · ".join(parts[1:])


def animation_details(item):
    """Las alertas son indicios para revisar, no prueba de un fallo anatómico."""
    validation = item.get("animation_validation") or {}
    fields = [
        ("Acciones estáticas", validation.get("static_actions")),
        ("Acciones vacías", validation.get("empty_actions")),
        ("Secuencias repetidas", validation.get("repeated_action_sequences")),
        ("Direcciones con fallback", item.get("direction_fallbacks")),
        ("Referencias SPR inválidas", validation.get("invalid_sprite_references")),
    ]
    text = [f"{label}: {len(values)}" for label,values in fields if values]
    template = item.get("template_structure") or {}
    if template and template.get("unassigned_slots"):
        text.append(f"Acciones sin poses transferidas (incluye vacías de plantilla): {len(template['unassigned_slots'])}")
    if item.get("missing_action_groups"):
        text.append("Grupos sin referencias: " + ", ".join(item["missing_action_groups"]))
    if text:
        return " · ".join(text)
    return ""


def item_report(item):
    lines = [item_summary(item)]
    for ext in ("spr","act"):
        if item.get(f"output_{ext}"):
            lines.append(f"  {ext.upper()}: {item[f'output_{ext}']}")
    classification = item.get("classification") or {}
    template = item.get("template_structure") or {}
    if template:
        lines.append(f"  Arquetipo: {classification.get('archetype') or 'manual'} · plantilla: "
                     f"{Path(template.get('source_spr','')).stem} · confianza: {classification.get('confidence','manual')}")
        if classification.get("confidence") == "approximate":
            lines.append("  Perfil aproximado: comprobar si la locomoción corresponde a la criatura.")
        if template.get("output_indexed_sprites") is not None:
            lines.append(f"  SPR: {template['output_indexed_sprites']} indexadas + "
                         f"{template.get('output_rgba_sprites',0)} RGBA · límite SPR respetado: "
                         f"{'sí' if template.get('within_sprite_budget') else 'sin verificar'}")
        if template.get("retained_unique_poses") is not None:
            parts = [f"Poses distintas conservadas: {template['retained_unique_poses']}"]
            if template.get("unused_budget") is not None:
                parts.append(f"Celdas de plantilla no necesarias: {template['unused_budget']}")
            if template.get("spr_bytes") is not None:
                parts.append(f"Peso SPR: {template['spr_bytes']/1024:.1f} KiB")
            if template.get("spr_version"):
                parts.append(template["spr_version"])
            lines.append("  " + " · ".join(parts))
    graphics=item.get("graphics") or {}
    if graphics:
        lines.append(f"  Mejora gráfica: {graphics['label']} · {graphics['cells']} celdas · {graphics['changed_pixels_vs_nearest']} píxeles distintos del vecino más próximo.")
        palette="conservada" if graphics.get("palette_preserved",True) else "reconstruida desde las celdas HD"
        alpha="conservada" if graphics.get("opacity_mask_preserved",True) else "ajustada a las celdas HD"
        lines.append(f"  Paleta {palette} · máscara alfa {alpha} · SPR {graphics['input_spr_bytes']/1024:.1f} → {graphics['output_spr_bytes']/1024:.1f} KiB.")
        if graphics.get("reference_status")=="used":
            lines.append(f"  Referencia HD local: {graphics['reference_path']} · textura {(item.get('scaling') or {}).get('spr_raster_factor',0):g}x; no se añadieron celdas ni poses.")
        elif graphics.get("reference_status")=="not_found":
            ai=graphics.get("local_ai") or {}
            if ai.get("status")=="used":
                lines.append(f"  IA local: {ai.get('model')} · {ai.get('backend')} · {ai.get('factor')}x · {ai.get('distinct_cells_changed_vs_filters')} celdas distintas de los filtros.")
            else:
                lines.append("  Sin referencia HD local: solamente se aplicaron filtros conservadores." + (" Motivo: "+ai["reason"] if ai.get("reason") else ""))
            if ai.get("hardware"):
                hw=ai["hardware"];lines.append(f"  Hardware: {hw.get('platform')} · {hw.get('logical_cpus')} CPU lógicas · RAM disponible {hw.get('available_ram_mib')} MiB.")
            for trial in ai.get("hardware_trials",[]):
                lines.append(f"  Destino ESPCN {trial['target']}: "+(f"{trial['milliseconds']} ms" if trial.get("valid") else trial.get("reason","no operativo")))
            if ai.get("neural_fallback"):
                lines.append("  ESPCN no aplicado: "+ai["neural_fallback"])
    preparation=item.get("graphic_preparation") or {}
    if preparation:
        lines.append(f"  Preparación gráfica: {preparation.get('label','—')} · {preparation.get('changed_pixels_vs_nearest',0)} píxeles distintos del vecino más próximo.")
    if item.get("animation_plan"):
        lines.append("  Plan de animación y PNG: "+str(item["animation_plan"]))
    design=item.get("procedural_design") or {}
    if design:
        lines.append(f"  Diseño original procedural: {design.get('family')} · {design.get('palette_name')} "
                     f"· variante {design.get('variant')}")
        lines.append(f"  Semilla: {design.get('seed')} · motor: {design.get('engine')}")
        if item.get("preview_path"):
            lines.append("  Vistas: "+str(item["preview_path"]))
        local=item.get("source_visual_analysis") or {}
        profile=local.get("profile") or {}
        if profile:
            lines.append(f"  Perfil visual local: {profile.get('tone')} · {profile.get('shape')} · masa {profile.get('mass')} · {local.get('views',0)} vistas.")
        elif local.get("status")=="unavailable":
            lines.append("  Perfil local no disponible: "+str(local.get("reason","")))
        web=item.get("web_guidance") or {}
        if web.get("status")=="used":
            ref=web.get("reference") or {}
            lines.append(f"  Inspiración web genérica: {web.get('query')} · {ref.get('search_provider')} · {ref.get('license')} · {ref.get('source_url')}")
        elif web.get("status") and web.get("status")!="disabled":
            lines.append(f"  Inspiración web no aplicada ({web.get('status')}); generación local.")
        lines.append("  No se reutilizan píxeles de referencia ni ENTRADA; movimiento articulado propio.")
    attempt=item.get("illustration_search") or {}
    if attempt:
        lines.append(f"  Búsqueda automática de ilustración: {attempt.get('status')} · {attempt.get('query','')}")
        if attempt.get("generic_reference"):lines.append("  Concepto independiente por locomoción; no es una ilustración del personaje original.")
        if attempt.get("reason"):lines.append("  Motivo: "+str(attempt["reason"]))
    rig=item.get("illustration_rig") or {}
    if rig:
        lines.append(f"  Rig 2D local: {len(rig.get('parts',[]))} zonas · una vista observada y {len(rig.get('approximate_directions',[]))} aproximadas.")
        lines.append("  Vistas: "+str(item.get("preview_path","")))
        lines.append("  Rig: "+str(item.get("rig_preview_path","")))
    reference = item.get("selected_reference") or {}
    if reference:
        def plain(value):
            return " ".join(unescape(re.sub(r"<[^>]*>", "", str(value))).split())
        lines.append(f"  Referencia gráfica: {plain(reference.get('title',''))} · "
                     f"licencia: {plain(reference.get('license','sin especificar'))}")
        if reference.get("matched_name"):
            lines.append(f"  Coincidencia de nombre: {plain(reference['matched_name'])} · puntuación heurística: {reference.get('match_score','—')}")
        if reference.get("search_provider"):
            lines.append("  Buscador: " + plain(reference["search_provider"]) + " · colección: " +
                         plain(reference.get("provider_source","sin especificar")))
        if reference.get("license_metadata_requires_review"):
            lines.append("  Verificar licencia en la ficha de origen antes de distribuir.")
        if reference.get("artist"):
            lines.append("  Autor: " + plain(reference["artist"]))
        if reference.get("source_url"):
            lines.append("  Fuente: " + plain(reference["source_url"]))
        if reference.get("license_url"):
            lines.append("  URL de licencia: " + plain(reference["license_url"]))
        if item.get("source_original_pixels_used") is False:
            lines.append("  No se han reutilizado los píxeles de ENTRADA.")
    before = item.get("spr_dimensions_before")
    after = item.get("spr_dimensions_after")
    if before and after:
        lines.append(f"  Dimensiones SPR: {before} → {after}")
    elif template.get("max_sprite_dimensions"):
        w,h = template["max_sprite_dimensions"]
        lines.append(f"  Dimensiones máximas de celdas SPR: {w} × {h} px")
    scaling = item.get("scaling") or {}
    if scaling:
        if scaling.get("target_height_cm") is not None:
            lookup=scaling.get("size_lookup") or {}
            lines.append(f"  Altura física: {scaling['target_height_cm']:g} cm · fuente: {lookup.get('source','sin especificar')}")
        lines.append(f"  Figura visible: {scaling['source_visible_height_px']:g} → "
                     f"{scaling['actual_visible_height_px']:g} px (objetivo {scaling['target_visible_height_px']:g} px)")
        lines.append(f"  Referencia global: {scaling['reference_min_height_cm']:g}–"
                     f"{scaling['reference_max_height_cm']:g} cm = {scaling['reference_visible_height_px']:g}–"
                     f"{scaling['reference_max_visible_height_px']:g} px visibles")
        lines.append(f"  Escala SPR: {scaling['spr_raster_factor']:g}x · "
                     f"escala de capa ACT: {scaling['act_layer_factor']:g}x")
    diagnostics = animation_details(item)
    if diagnostics:
        lines.append("  Diagnóstico: " + diagnostics)
    for issue in (item.get("output_integrity") or {}).get("issues", []):
        lines.append("  Verificación: " + issue)
    return lines


def format_batch_report(report):
    lines = ["INFORME DE PROCESAMIENTO MASIVO", format_batch_summary(report), ""]
    for item in report["results"]:
        lines.extend(item_report(item))
        lines.append("")
    for pending in report.get("pending_references", []):
        label="NO ELEGIBLE" if pending.get("operation")=="graphic_enhancement" else "PENDIENTE"
        lines.append(f"{label} {pending['mob']}: {pending['error']}")
        if pending.get("queries"):lines.append("  Búsquedas: "+", ".join(pending["queries"]))
        if pending.get("manifest"):lines.append("  Informe de selección: "+str(pending["manifest"]))
        if pending.get("reason"):lines.append("  Motivo: "+str(pending["reason"]))
        if pending.get("previous_output_preserved"):lines.append("  La salida anterior se conserva; no se considera regenerada.")
    for error in report.get("errors", []):
        label = error.get("mob",error.get("file","?"))
        lines.append(f"ERROR {label}: {error['error']}")
    return "\n".join(lines)
