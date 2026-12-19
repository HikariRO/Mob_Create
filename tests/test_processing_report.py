import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
from processing_report import (result_status, summarize_results, format_batch_summary,
                               format_batch_report, item_summary, animation_details)

TEMPLATE_REPORT = {
    "mob": "GeneratedMob",
    "act_actions": 40, "act_frames": 720,
    "output_spr": "RESULTADOS/GeneratedMob.spr",
    "output_act": "RESULTADOS/GeneratedMob.act",
    "animation_complete": False,
    "output_integrity": {"valid": True, "issues": []},
    "template_structure": {
        "source_spr":"PLANTILLAS_MOB/creamy.spr",
        "within_sprite_budget": True,"exact_act_counts":True,"intervals_preserved":True,
        "output_indexed_sprites": 36,"output_rgba_sprites":0,"retained_unique_poses":36,
        "unused_budget":0,"spr_bytes":46611,"spr_version":"0x0201",
        "max_sprite_dimensions":[64,78],
    },
    "classification": {"archetype":"flying","confidence":"profile"},
    "animation_validation":{"static_actions":[2],"empty_actions":[],
                             "invalid_sprite_references":[],"repeated_action_sequences":[]},
    "direction_fallbacks":[4],
}


class ProcessingReportTests(unittest.TestCase):
    def test_all_151_valid_sprites_are_pending_review_not_incomplete(self):
        results=[{**TEMPLATE_REPORT,"mob":f"Mob_{n:03}"} for n in range(151)]
        report=summarize_results(results,[],151)
        self.assertEqual(report["structure_validated"],151)
        self.assertEqual(report["visual_review_pending"],151)
        self.assertEqual(report["animation_complete"],0)
        self.assertEqual(report["incomplete"],0)
        summary=format_batch_summary(report)
        self.assertIn("151/151 generados",summary)
        self.assertIn("151 con estructura validada",summary)
        self.assertIn("151 pendientes de revisión visual",summary)
        self.assertIn("0 incidencias",summary)
        self.assertIn("0 errores",summary)

    def test_missing_references_are_pending_not_generation_errors(self):
        pending=[{"mob":"A","error":"No hay imagen","status":"requires_authorized_image"},
                 {"mob":"B","error":"Buscadores en pausa","status":"service_unavailable"}]
        report=summarize_results([TEMPLATE_REPORT],[],3,pending_references=pending)
        text=format_batch_summary(report)
        self.assertIn("2 pendientes de referencia",text)
        self.assertIn("1 requieren imagen propia/autorizada",text)
        self.assertIn("1 por fallo temporal de búsqueda",text)
        self.assertIn("0 errores",text)
        self.assertIn("PENDIENTE A: No hay imagen",format_batch_report(report))

    def test_failed_checks_are_not_hidden_by_review_status(self):
        for key in ["within_sprite_budget","exact_act_counts","intervals_preserved"]:
            item=copy.deepcopy(TEMPLATE_REPORT)
            item["template_structure"][key]=False
            self.assertEqual(result_status(item),"incomplete")
        item=copy.deepcopy(TEMPLATE_REPORT)
        item["animation_validation"]["invalid_sprite_references"]=[1]
        self.assertEqual(result_status(item),"structural_issue")
        item=copy.deepcopy(TEMPLATE_REPORT)
        item["output_integrity"]["valid"]=False
        self.assertEqual(result_status(item),"structural_issue")
        summary=summarize_results([item],[],1)
        self.assertEqual(summary["incomplete"],1)
        self.assertEqual(summary["structure_validated"],0)
        self.assertEqual(summary["visual_review_pending"],0)

    def test_original_animation_incidents_remain_distinct(self):
        items=[
            TEMPLATE_REPORT,
            {"animation_complete":True,"output_integrity":{"valid":True}},
            {"animation_complete":False,"output_integrity":{"valid":True}},
            {"animation_complete":False,"output_integrity":{"valid":False}},
        ]
        summary=summarize_results(items,[{"mob":"MissingAct","error":"Falta ACT"}],5)
        self.assertEqual(summary["structure_validated"],3)
        self.assertEqual(summary["visual_review_pending"],1)
        self.assertEqual(summary["animation_complete"],1)
        self.assertEqual(summary["incomplete"],2)
        self.assertEqual(len(summary["errors"]),1)

    def test_template_real_size_is_visible_in_summary_and_report(self):
        item=copy.deepcopy(TEMPLATE_REPORT)
        item["scaling"]={"target_height_cm":110,"source_visible_height_px":37,
                         "actual_visible_height_px":41,"target_visible_height_px":40.9,
                         "reference_min_height_cm":20,"reference_max_height_cm":880,
                         "reference_visible_height_px":26.5,"reference_max_visible_height_px":164.125,
                         "spr_raster_factor":1,"act_layer_factor":1.1054,
                         "size_lookup":{"source":"PokeAPI_local_catalogue"}}
        summary=summarize_results([item],[],1)
        self.assertEqual(summary["real_size_applied"],1)
        self.assertIn("1 ajustados a tamaño real",format_batch_summary(summary))
        report=format_batch_report(summary)
        self.assertIn("Altura física: 110 cm",report)
        self.assertIn("fuente: PokeAPI_local_catalogue",report)
        self.assertIn("Figura visible: 37 → 41 px",report)

    def test_report_uses_real_newlines_and_hides_nonapplicable_scale(self):
        text=format_batch_report(summarize_results([TEMPLATE_REPORT],[],1))
        self.assertIn("\n  SPR: RESULTADOS/",text)
        self.assertNotIn(r"\n",text)
        self.assertNotIn("factor ?x",text)
        self.assertNotIn("[] → []",text)
        self.assertIn("Dimensiones máximas de celdas SPR: 64 × 78 px",text)
        self.assertIn("Acciones estáticas: 1",text)
        self.assertIn("Direcciones con fallback: 1",text)
        self.assertIn("factor 2x",item_summary({**TEMPLATE_REPORT,"factor":2}))
        self.assertIn("ANIMACIÓN NO EVALUADA",item_summary({"new_mob":"ScaleOnly"}))

if __name__=="__main__":
    unittest.main()
