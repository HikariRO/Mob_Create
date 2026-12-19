import json
import shutil
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))

from PIL import Image, ImageDraw
from bulk_processor import discover_official_templates, process_mob_from_template, process_template_batch
from mob_profiles import load_profiles, select_mob_template, classify_mob
from hikariro_toolkit import parse_act, read_spr
from template_builder import build_template_pair


class AutomaticTemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.templates = discover_official_templates(ROOT)
        cls.profiles = load_profiles(ROOT)
        cls.fixture = ROOT/"tests"/"fixtures"/"Poke_001_Bulbizarre.spr"

    def test_all_catalogue_profiles_and_six_archetypes(self):
        self.assertEqual(set(self.profiles["pokemon"]),set(range(1,152)))
        choices = [select_mob_template(f"Poke_{i:03d}_Test",self.templates,self.profiles)
                   for i in range(1,152)]
        self.assertEqual({c["archetype"] for c in choices},
                         {"flying","floating","quadruped","jumping","ranged","melee"})
        for number, template in [(1,"cramp"),(17,"creamy"),(39,"poporing"),
                                 (25,"c_raydric_archer"),(81,"crystal_1"),(143,"raydric")]:
            self.assertEqual(choices[number-1]["template"],template)

    def test_override_and_unknown_without_guessing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            data=json.loads((ROOT/"PERFILES_MOBS.json").read_text())
            data["overrides"]={"Poke_017_Roucoups":{"archetype":"floating","template":"crystal_2"}}
            (root/"PERFILES_MOBS.json").write_text(json.dumps(data))
            profiles=load_profiles(root)
            self.assertEqual(select_mob_template("Poke_017_Roucoups",self.templates,profiles)["template"],"crystal_2")
            with self.assertRaisesRegex(ValueError,"sin perfil compatible"):
                select_mob_template("UnknownCreature",self.templates,profiles)

    def test_batch_selects_each_mob_independently_and_reports_unknown(self):
        inputs=[(Path("Poke_017_Roucoups.spr"),Path("Poke_017_Roucoups.act")),
                (Path("Poke_001_Bulbizarre.spr"),Path("Poke_001_Bulbizarre.act")),
                (Path("UnknownCreature.spr"),Path("UnknownCreature.act"))]
        with patch("bulk_processor.discover_official_templates",return_value=self.templates), \
             patch("bulk_processor.load_profiles",return_value=self.profiles), \
             patch("bulk_processor.process_mob_from_template",return_value={"animation_complete":False}) as generate:
            report=process_template_batch(inputs,ROOT)
        self.assertEqual(report["processed"],2)
        self.assertEqual(len(report["errors"]),1)
        self.assertEqual([call.kwargs["official_template_pair"][0].stem for call in generate.call_args_list],
                         ["creamy","cramp"])

    def test_exact_sprite_banks_action_frames_and_intervals_for_every_mob_template(self):
        # Poses originales sintéticas: se prueban los cupos sin reutilizar arte de plantilla.
        for item in self.templates:
            if item.get("type")!="MOB" or item.get("error"):
                continue
            with self.subTest(template=item["name"]), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                template=(item["spr"],item["act"])
                data,info=parse_act(item["act"])
                _,orig_indexed,orig_rgba,_=read_spr(item["spr"])
                frames=root/"frames"
                for f in info["frames"]:
                    if not any(struct.unpack_from("<i",data,o+8)[0]>=0 for o in f["layers"]):
                        continue
                    target=frames/f"action_{f['action']:03d}"
                    target.mkdir(parents=True,exist_ok=True)
                    im=Image.new("RGBA",(24,24),(0,0,0,0))
                    x=f["frame"]%6
                    ImageDraw.Draw(im).rectangle((4+x,5,12+x,18),fill=(20+f["action"]%8*20,129,79,255))
                    im.save(target/f"frame_{f['frame']:04d}.png")
                result=build_template_pair(frames,template,root,"generated")
                _,out_i,out_r,_=read_spr(result["output_spr"])
                act,parsed=parse_act(result["output_act"])
                self.assertEqual((len(out_i),len(out_r)),(len(orig_indexed),len(orig_rgba)))
                self.assertEqual(parsed["actions"],info["actions"])
                self.assertEqual([(f["action"],f["frame"]) for f in parsed["frames"]],
                                 [(f["action"],f["frame"]) for f in info["frames"]])
                self.assertEqual(act[parsed["intervals_off"]:],data[info["intervals_off"]:])
                self.assertFalse(result["animation_validation"]["invalid_sprite_references"])
                self.assertEqual(sum(not f["layers"] for f in parsed["frames"]),
                                 sum(not any(struct.unpack_from("<i",data,o+8)[0]>=0 for o in f["layers"]) for f in info["frames"]))

    def test_local_generation_without_any_web_calls(self):
        selection=select_mob_template(self.fixture.stem,self.templates,self.profiles)
        with tempfile.TemporaryDirectory() as tmp, \
                patch("bulk_processor.search_web_references",side_effect=AssertionError("network")), \
                patch("bulk_processor.search_spriters_resource",side_effect=AssertionError("network")), \
                patch("bulk_processor.fetch_static_pokemon_references",side_effect=AssertionError("network")):
            before=(self.fixture.read_bytes(),self.fixture.with_suffix(".act").read_bytes())
            result=process_mob_from_template(self.fixture,self.fixture.with_suffix(".act"),tmp,
                                             official_template_pair=selection["pair"], classification=selection)
            self.assertEqual(result["reference_source_type"],"local_existing_spr_act")
            self.assertEqual(result["classification"]["template"],"cramp")
            self.assertTrue(result["template_structure"]["exact_counts"])
            self.assertEqual((result["indexed_sprites"],result["act_actions"],result["act_frames"]),(28,40,600))
            self.assertEqual(before,(self.fixture.read_bytes(),self.fixture.with_suffix(".act").read_bytes()))


if __name__=="__main__":
    unittest.main()
