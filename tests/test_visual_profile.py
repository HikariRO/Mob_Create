"""Perfiles gruesos, orientación web opcional y generación local sin bloqueos."""
import hashlib
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from visual_profile import VisualProfile,analyze_visual_pair,analyze_isolated_image
from procedural_creatures import make_design,render_pose,ProceduralFrames
from bulk_processor import process_template_at_real_size,process_template_batch,discover_official_templates,ProceduralGuidance
from hikariro_toolkit import write_spr,parse_act,read_spr
from mob_builder import _build_act
from mob_profiles import ARCHETYPES
from size_scaler import load_real_size_calibration,calibrated_visual_height


def make_pair(path, rgb=(68,172,78), box=(12,15,37,35), rgba=False):
    image=Image.new("RGBA",(50,50),(250,0,240,0))
    draw=ImageDraw.Draw(image)
    draw.ellipse(box,fill=(*rgb,255),outline=(18,21,24,255),width=1)
    if rgba:
        write_spr(path,0x0200,[],[(50,50,image.tobytes())],bytes(1024))
    else:
        raw=bytes(0 if a==0 else 2 if (r,g,b)==(18,21,24) else 1 for r,g,b,a in image.getdata())
        palette=bytes([250,0,240,255,*rgb,255,18,21,24,255])+bytes(1024-12)
        write_spr(path,0x0200,[(50,50,raw)],[],palette)
    act=path.with_suffix(".act")
    act.write_bytes(_build_act([[0,0] for _ in range(8)],[(50,50)],sprite_types=[int(rgba)]))
    return path,act


class GuidedTests(unittest.TestCase):
    def template(self,kind):
        return next((ROOT/"PLANTILLAS_MOB"/(stem+".spr"),ROOT/"PLANTILLAS_MOB"/(stem+".act"))
                    for stem in ARCHETYPES[kind] if (ROOT/"PLANTILLAS_MOB"/(stem+".act")).is_file())

    def test_transparency_color_and_shape_in_indexed_and_rgba(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for rgba in (True,False):
                a=make_pair(root/"green.spr",box=(5,18,44,31),rgba=rgba)
                b=make_pair(root/"blue.spr",rgb=(38,95,205),box=(19,5,30,44),rgba=rgba)
                green,n=analyze_visual_pair(*a)
                blue,m=analyze_visual_pair(*b)
                self.assertEqual((green.tone,green.shape,n),("verde","ancha",8))
                self.assertEqual((blue.tone,blue.shape,m),("azul","alta",8))
                self.assertIn(green.mass,("densa","abierta"))

    def test_same_categories_not_pixels_control_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            a=make_pair(root/"a.spr",rgb=(55,170,75),box=(5,18,44,31))
            b=make_pair(root/"b.spr",rgb=(85,190,103),box=(7,19,42,30))
            pa,_=analyze_visual_pair(*a);pb,_=analyze_visual_pair(*b)
            self.assertEqual(pa,pb)
            first=make_design("test","quadruped",visual_profile=pa)
            same=make_design("test","quadruped",visual_profile=pb)
            self.assertEqual(first,same)
            self.assertEqual(render_pose(first,0).tobytes(),render_pose(same,0).tobytes())
            variant=make_design("test","quadruped",1,visual_profile=pa)
            self.assertNotEqual(first.seed,variant.seed)
            self.assertEqual(first.visual_profile,variant.visual_profile)
            remote=make_design("test","quadruped",visual_profile=pa,inspiration_tone="azul")
            self.assertEqual(remote.visual_profile,pa)
            self.assertNotEqual(remote.accent,first.accent)

    def test_guided_six_families_exact_structure_and_size_offline(self):
        sizes={"quadruped":20,"flying":110,"jumping":60,"floating":880,"melee":170,"ranged":145}
        cal=load_real_size_calibration(ROOT)
        with tempfile.TemporaryDirectory() as tmp,patch("bulk_processor.search_visual_references") as search:
            root=Path(tmp)
            for i,(kind,height) in enumerate(sizes.items()):
                with self.subTest(kind=kind):
                    src,act=make_pair(root/(kind+".spr"),rgba=i%2==0)
                    before=(src.read_bytes(),act.read_bytes())
                    template=self.template(kind)
                    result=process_template_at_real_size(src,act,root,{"height_cm":height},cal,
                                official_template_pair=template,classification={"archetype":kind})
                    self.assertTrue(result["output_integrity"]["valid"])
                    self.assertEqual(result["procedural_design"]["engine"],"organic_category_v2")
                    self.assertEqual(result["source_visual_analysis"]["profile"]["tone"],"verde")
                    self.assertEqual(result["web_guidance"]["status"],"disabled")
                    self.assertFalse(result["source_original_pixels_used"])
                    self.assertFalse(result["source_original_animation_used"])
                    self.assertEqual(before,(src.read_bytes(),act.read_bytes()))
                    structure=result["template_structure"]
                    self.assertTrue(structure["within_sprite_budget"])
                    self.assertTrue(structure["intervals_preserved"])
                    self.assertTrue(structure["exact_act_counts"])
                    self.assertAlmostEqual(result["scaling"]["actual_visible_height_px"],
                                           calibrated_visual_height(height,cal),delta=2)
            search.assert_not_called()

    def test_online_reference_applies_only_general_inspiration_and_preserves_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src,act=make_pair(root/"Poke_001_Test.spr")
            web=root/"illustration.png"
            im=Image.new("RGBA",(64,64));ImageDraw.Draw(im).ellipse((10,12,52,48),fill=(43,98,204,255));im.save(web)
            response={"search_status":"found","reference_count":1,"reference_folder":str(root),
                      "search_providers":{"Wikimedia":"found"},"references":[{"file":web.name,
                      "title":"Lizard illustration","source_url":"https://example.org/illustration",
                      "artist":"Example","license":"CC BY 4.0","search_provider":"Wikimedia"}]}
            with patch("bulk_processor.search_visual_references",return_value=response) as search:
                result=process_template_at_real_size(src,act,root,{"height_cm":70},load_real_size_calibration(ROOT),
                    official_template_pair=self.template("quadruped"),online_guidance=True)
            self.assertEqual(search.call_args.args[0],"lizard")
            self.assertTrue(search.call_args.kwargs["quick"])
            self.assertFalse(search.call_args.kwargs["catalogue_lookup"])
            self.assertEqual(result["web_guidance"]["status"],"used")
            self.assertEqual(result["procedural_design"]["inspiration_tone"],"azul")
            self.assertEqual(result["procedural_design"]["visual_profile"]["tone"],"verde")
            self.assertEqual(result["reference_count"],0)
            self.assertTrue(result["output_integrity"]["valid"])
            self.assertFalse(result["source_original_pixels_used"])

    def test_batch_continues_after_search_failure_and_reuses_negative_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);shutil.copyfile(ROOT/"PERFILES_MOBS.json",root/"PERFILES_MOBS.json")
            mobs=[make_pair(root/(name+".spr")) for name in ("Poke_001_Test","Poke_002_Test")]
            sizes={spr.stem:{"height_cm":70} for spr,_ in mobs}
            with patch("bulk_processor.discover_official_templates",return_value=discover_official_templates(ROOT)), \
                 patch("bulk_processor.search_visual_references",side_effect=TimeoutError("Error temporal")) as search:
                report=process_template_batch(mobs,root,size_settings={"sizes":sizes,"calibration":load_real_size_calibration(ROOT)},online_guidance=True)
            search.assert_called_once()
            self.assertEqual(report["processed"],2)
            self.assertEqual(report["errors"],[])
            self.assertEqual(report["pending_references"],[])
            self.assertEqual(report["structure_validated"],2)
            self.assertEqual(report["web_guidance_fallback"],2)
            self.assertEqual(report["web_guidance_used"],0)
            for result in report["results"]:
                self.assertEqual(result["web_guidance"]["status"],"unavailable")
                self.assertEqual(result["source_visual_analysis"]["status"],"used")
                self.assertEqual(result["procedural_design"]["engine"],"organic_category_v2")

    def test_reference_unusable_falls_back_automatically(self):
        with tempfile.TemporaryDirectory() as tmp,patch("bulk_processor.search_visual_references",return_value={"reference_count":0,"search_status":"no_reusable_reference"}) as search:
            guide=ProceduralGuidance()
            for _ in range(3):
                profile,report=guide.profile("flying",Path(tmp))
                self.assertIsNone(profile)
                self.assertEqual(report["status"],"no_reusable_reference")
            search.assert_called_once()


if __name__=="__main__":unittest.main()
