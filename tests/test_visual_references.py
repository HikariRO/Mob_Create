import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from visual_references import import_visual_reference, search_visual_references, name_variants
from bulk_processor import process_mob_from_template, process_image_mob, process_new_mob
from size_scaler import load_real_size_calibration


def sample_image(path):
    im=Image.new("RGBA",(64,64),(0,0,0,0))
    ImageDraw.Draw(im).ellipse((8,12,56,52),fill=(234,20,110,255))
    im.save(path)


def page(title,license_url="https://creativecommons.org/licenses/by/4.0/"):
    return {"title":title,"imageinfo":[{"mime":"image/png",
        "url":"https://upload.wikimedia.org/example.png","descriptionurl":"https://commons.wikimedia.org/wiki/"+title,
        "extmetadata":{"LicenseShortName":{"value":"CC BY 4.0"},"LicenseUrl":{"value":license_url},
                       "Artist":{"value":"Example author"},"ImageDescription":{"value":"Original creature illustration"}}}]}


class VisualReferenceTests(unittest.TestCase):
    def test_import_authorization_and_reuse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);art=root/"original.png";sample_image(art)
            with self.assertRaisesRegex(ValueError,"permiso"):
                import_visual_reference("MyCreature",root,str(art),"pc",False)
            saved=import_visual_reference("MyCreature",root,str(art),"pc",True)
            with patch("visual_references.get_json",side_effect=AssertionError("network")):
                cached=search_visual_references("MyCreature",root)
            self.assertEqual(saved["manifest"],cached["manifest"])
            self.assertEqual(cached["source_type"],"user_authorized_image")

    def test_search_filters_unlicensed_and_unrelated_and_reuses_license_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            data={"query":{"pages":[page("File:Moss beast original illustration.png"),
                                     page("File:Moss beast copied game sprite screenshot.png"),
                                     page("File:Moss beast illustration unavailable.png","https://creativecommons.org/licenses/by-nc/4.0/"),
                                     page("File:Unrelated monster drawing.png")]}}
            with patch("visual_references.get_json",return_value=data), \
                 patch("visual_references._download_image",side_effect=lambda u,p:sample_image(p.with_suffix(".png")) or p.with_suffix(".png").rename(p)) as download:
                result=search_visual_references("Moss beast",root)
            self.assertEqual(result["reference_count"],1)
            self.assertEqual(download.call_count,1)
            self.assertEqual(result["references"][0]["license"],"CC BY 4.0")
            self.assertEqual(result["references"][0]["artist"],"Example author")

    def test_known_game_identity_is_catalogue_only_and_aliases_include_canonical(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            shutil.copyfile(ROOT/"ALTURAS_POKEMON.json",root/"ALTURAS_POKEMON.json")
            aliases=name_variants("Poke_017_Roucoups",root)
            self.assertIn("pidgeotto",[x.casefold() for x in aliases])
            with patch("visual_references.get_json",return_value={"query":{"pages":[page("File:Pidgeotto illustration.png")]}}), \
                 patch("visual_references._download_image") as download:
                result=search_visual_references("Poke_017_Roucoups",root)
            download.assert_not_called()
            self.assertEqual(result["reference_count"],0)
            self.assertTrue(result["candidates"])

    def test_missing_reference_never_falls_back_to_original_spr(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            spr=root/"MossBeast.spr";act=spr.with_suffix(".act")
            spr.write_bytes(b"not-a-spr");act.write_bytes(b"not-an-act")
            with patch("bulk_processor.search_visual_references",return_value={"reference_count":0}), \
                 patch("bulk_processor._extract_act_sequences") as extract:
                with self.assertRaisesRegex(RuntimeError,"No hay referencias"):
                    process_mob_from_template(spr,act,root,official_template_pair=(Path("x.spr"),Path("x.act")))
            extract.assert_not_called()
            self.assertFalse((root/"RESULTADOS").exists())

    def test_all_three_modes_use_same_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);art=root/"original.png";sample_image(art)
            pair=(ROOT/"PLANTILLAS_MOB"/"cramp.spr",ROOT/"PLANTILLAS_MOB"/"cramp.act")
            calibration=load_real_size_calibration(ROOT)
            name="OwnCreature"
            first=process_image_mob(name,root,str(art),"pc",True,{"height_cm":100},calibration,pair)
            # Name and template routes reuse the explicitly imported image; the
            # input pair need not even contain readable original art.
            with patch("visual_references.get_json",side_effect=AssertionError("network")):
                second=process_new_mob(name,root,output_name="OwnCreatureByName",size_info={"height_cm":100},
                                       calibration=calibration,official_template_pair=pair)
                third=process_mob_from_template(root/"OwnCreature.spr",root/"OwnCreature.act",root,
                                                 official_template_pair=pair,output_name="OwnCreatureByTemplate")
            for r in (first,second,third):
                self.assertEqual(r["reference_source_type"],"user_authorized_image")
                self.assertTrue(r["output_integrity"]["valid"])
                self.assertFalse(r["source_original_pixels_used"])
                self.assertEqual(r["act_frames"],600)
                self.assertEqual(r["selected_reference"]["sha256"],first["selected_reference"]["sha256"])


if __name__=="__main__":unittest.main()
