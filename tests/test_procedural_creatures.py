"""Originalidad del motor, direcciones y compatibilidad estructural SPR/ACT."""
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from procedural_creatures import FAMILIES, make_design, render_pose, ProceduralFrames, infer_archetype, Pose
from bulk_processor import (process_template_at_real_size, process_template_batch, process_new_mob,
                            discover_official_templates)
from mob_profiles import load_profiles, ARCHETYPES
from size_scaler import load_real_size_calibration, calibrated_visual_height
from creator import lookup_character_height
from hikariro_toolkit import parse_act, read_spr
from processing_report import format_batch_report


class ProceduralTests(unittest.TestCase):
    def template(self,kind):
        return next((ROOT/"PLANTILLAS_MOB"/(stem+".spr"),ROOT/"PLANTILLAS_MOB"/(stem+".act"))
                    for stem in ARCHETYPES[kind] if (ROOT/"PLANTILLAS_MOB"/(stem+".act")).is_file())

    def test_seed_reproducibility_and_variant_diversity(self):
        for kind in FAMILIES:
            first=make_design("Original 001",kind,0)
            again=make_design("Original 001",kind,0)
            different=make_design("Original 001",kind,1)
            self.assertEqual(first,again)
            self.assertNotEqual(first.seed,different.seed)
            self.assertEqual(render_pose(first,0).tobytes(),render_pose(again,0).tobytes())
            self.assertNotEqual(render_pose(first,0).tobytes(),render_pose(different,0).tobytes())
            views=[hashlib.sha256(render_pose(first,i).tobytes()).hexdigest() for i in range(8)]
            self.assertEqual(len(set(views)),8)
            self.assertNotEqual(render_pose(first,2).tobytes(),render_pose(first,2,Pose(step=1,flap=1,strike=.6)).tobytes())
        with self.assertRaises(ValueError): make_design("A","missing")
        with self.assertRaises(ValueError): make_design("A","flying",-1)

    def test_selected_template_controls_archetype(self):
        self.assertEqual(infer_archetype(self.template("flying"),{"archetype":"melee"},load_profiles(ROOT)),"flying")

    def test_all_six_families_exact_counts_intervals_banks_and_size(self):
        heights={"quadruped":20,"flying":110,"jumping":60,"floating":880,"melee":170,"ranged":145}
        calibration=load_real_size_calibration(ROOT)
        with tempfile.TemporaryDirectory() as tmp, patch("bulk_processor.search_visual_references",side_effect=AssertionError("network or image search")):
            root=Path(tmp)
            for kind,height in heights.items():
                with self.subTest(kind=kind):
                    pair=self.template(kind)
                    src=root/(kind+".spr");act=src.with_suffix(".act")
                    # Invalid source pair: the original organic fallback must still work.
                    src.write_bytes(b"not sprite");act.write_bytes(b"not act")
                    result=process_template_at_real_size(src,act,root,{"height_cm":height},calibration,
                        official_template_pair=pair,classification={"archetype":kind},variant=7)
                    self.assertTrue(result["output_integrity"]["valid"])
                    self.assertEqual(result["reference_source_type"],"procedural_original")
                    self.assertFalse(result["source_original_pixels_used"])
                    self.assertFalse(result["source_original_animation_used"])
                    self.assertEqual(result["reference_count"],0)
                    self.assertTrue(Path(result["preview_path"]).is_file())
                    self.assertEqual(result["procedural_design"]["variant"],7)
                    self.assertTrue(result["procedural_design"]["original_design"])
                    self.assertEqual(result["procedural_design"]["visual_profile_origin"],"generic")
                    self.assertEqual(src.read_bytes(),b"not sprite")
                    structure=result["template_structure"]
                    self.assertTrue(structure["within_sprite_budget"])
                    self.assertEqual(structure["unreferenced_sprite_slots"],0)
                    self.assertTrue(structure["intervals_preserved"])
                    src_data,src_act=parse_act(pair[1]);out_data,out_act=parse_act(result["output_act"])
                    self.assertEqual(src_act["actions"],out_act["actions"])
                    self.assertEqual([(f["action"],f["frame"]) for f in src_act["frames"]],
                                     [(f["action"],f["frame"]) for f in out_act["frames"]])
                    self.assertEqual(src_data[src_act["intervals_off"]:],out_data[out_act["intervals_off"]:])
                    _,src_ix,src_rg,_=read_spr(pair[0]);_,out_ix,out_rg,_=read_spr(result["output_spr"])
                    self.assertLessEqual(len(out_ix),len(src_ix)); self.assertLessEqual(len(out_rg),len(src_rg))
                    self.assertEqual(result["scaling"]["spr_raster_factor"],1)
                    self.assertAlmostEqual(result["scaling"]["actual_visible_height_px"],calibrated_visual_height(height,calibration),delta=2)
                    self.assertFalse(result["animation_validation"]["invalid_sprite_references"])
                    self.assertEqual(set(result["direction_fallbacks"]),set())
                    # No PNG per ACT frame; only a review sheet.
                    self.assertEqual(len(list(Path(result["reference_folder"]).glob("*.png"))),1)

    def test_procedural_batch_uses_local_profiles_and_height_without_references(self):
        calibration=load_real_size_calibration(ROOT)
        names=["Poke_001_Bulbizarre","Poke_017_Roucoups","Poke_039_Rondoudou"]
        with tempfile.TemporaryDirectory() as tmp, patch("bulk_processor.search_visual_references",side_effect=AssertionError("network")):
            root=Path(tmp)
            for f in ("ALTURAS_POKEMON.json","PERFILES_MOBS.json"):
                shutil.copyfile(ROOT/f,root/f)
            with patch("bulk_processor.discover_official_templates",return_value=discover_official_templates(ROOT)):
                mobs=[(root/(name+".spr"),root/(name+".act")) for name in names]
                sizes={name:lookup_character_height(name,root=root,offline=True) for name in names}
                report=process_template_batch(mobs,root,size_settings={"sizes":sizes,"calibration":calibration},variant=2)
            self.assertEqual(report["processed"],3)
            self.assertEqual(report["errors"],[])
            self.assertEqual(report["pending_references"],[])
            self.assertEqual(report["structure_validated"],3)
            self.assertIn("Diseño original procedural",format_batch_report(report))
            self.assertEqual(len({r["procedural_design"]["seed"] for r in report["results"]}),3)

    def test_new_mode_offline_and_declared_height(self):
        with tempfile.TemporaryDirectory() as tmp, patch("creator.get_json",side_effect=AssertionError("network")), \
             patch("bulk_processor.search_visual_references",side_effect=AssertionError("network")):
            root=Path(tmp)
            self.assertIsNone(lookup_character_height("Invented Original",root=root,offline=True))
            result=process_new_mob("Invented Original",root,official_template_pair=self.template("melee"),
                                   size_info={"height_cm":120},calibration=load_real_size_calibration(ROOT))
            self.assertTrue(result["output_integrity"]["valid"])
            self.assertEqual(result["reference_source_type"],"procedural_original")


if __name__=="__main__":unittest.main()
