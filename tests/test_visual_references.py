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
from visual_references import import_visual_reference, search_visual_references, name_variants, import_reference_folder, missing_reference_message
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

    def test_busy_commons_retries_then_recovers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            busy={"error":{"code":"cirrussearch-too-busy-error","info":"<html>technical details</html>"}}
            ok={"query":{"pages":[]}}
            with patch("visual_references._commons_available_after",0), \
                 patch("visual_references.time.sleep") as sleep, \
                 patch("visual_references.get_json",side_effect=[busy,busy,ok,ok]) as fetch:
                result=search_visual_references("Moss beast",root)
            self.assertEqual(fetch.call_count,4)
            self.assertEqual([x.args[0] for x in sleep.call_args_list],[2,4])
            self.assertEqual(result["search_status"],"no_reusable_reference")

    def test_busy_commons_cooldown_does_not_cache_empty_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            busy={"error":{"code":"cirrussearch-too-busy-error","info":"technical details"}}
            with patch("visual_references._commons_available_after",0), \
                 patch("visual_references.time.sleep"), \
                 patch("visual_references.get_json",return_value=busy) as fetch:
                result=search_visual_references("Moss beast",root)
                later=search_visual_references("Cloud beast",root)
                self.assertEqual(fetch.call_count,3)
            self.assertEqual(result["search_status"],"service_unavailable")
            self.assertEqual(later["search_status"],"service_unavailable")
            msg=missing_reference_message("Moss beast",result)
            self.assertIn("temporalmente",msg)
            self.assertNotIn("cirrussearch",msg)
            self.assertNotIn("technical details",msg)
            with patch("visual_references._commons_available_after",0), \
                 patch("visual_references.get_json",return_value={"query":{"pages":[]}}) as fetch:
                retry=search_visual_references("Moss beast",root)
            self.assertGreater(fetch.call_count,0)
            self.assertEqual(retry["search_status"],"no_reusable_reference")

    def test_failed_refresh_preserves_good_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            data={"query":{"pages":[page("File:Moss beast original illustration.png")]}}
            with patch("visual_references._commons_available_after",0), \
                 patch("visual_references.get_json",return_value=data), \
                 patch("visual_references._download_image",side_effect=lambda u,p:sample_image(p.with_suffix(".png")) or p.with_suffix(".png").rename(p)):
                first=search_visual_references("Moss beast",root)
            with patch("visual_references._commons_available_after",0), \
                 patch("visual_references.time.sleep"), \
                 patch("visual_references.get_json",return_value={"error":{"code":"cirrussearch-too-busy-error"}}):
                retry=search_visual_references("Moss beast",root,force_refresh=True)
            self.assertEqual(retry["refresh_status"],"service_unavailable")
            self.assertEqual(retry["references"],first["references"])
            with patch("visual_references.get_json",side_effect=AssertionError("network")):
                cached=search_visual_references("Moss beast",root)
            self.assertEqual(cached["references"],first["references"])

    def test_legacy_empty_cache_is_not_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            folder=root/"PROYECTOS"/"moss_beast"/"REFERENCIAS_VISUALES_WEB"
            folder.mkdir(parents=True)
            (folder/"REFERENCIAS_VISUALES.json").write_text(json.dumps({
                "query":"Moss beast","source_type":"licensed_web_illustration",
                "references":[],"reference_count":0,"search_errors":["cirrussearch-too-busy-error"]}),encoding="utf-8")
            with patch("visual_references._commons_available_after",0), \
                 patch("visual_references.get_json",return_value={"query":{"pages":[]}}) as fetch:
                result=search_visual_references("Moss beast",root)
            self.assertGreater(fetch.call_count,0)
            self.assertEqual(result["search_status"],"no_reusable_reference")

    def test_folder_import_matches_aliases_and_rejects_ambiguous_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);folder=root/"art";folder.mkdir()
            shutil.copyfile(ROOT/"ALTURAS_POKEMON.json",root/"ALTURAS_POKEMON.json")
            for name in ("Bulbasaur.png","Poke_017_Roucoups.png","Pidgeotto.png","Cloud beast.png","Cloud beast.webp"):
                sample_image(folder/name)
            names=["Poke_001_Bulbizarre","Poke_017_Roucoups","Cloud beast","Missing"]
            with self.assertRaisesRegex(ValueError,"adaptar"):
                import_reference_folder(names,root,folder,False)
            result=import_reference_folder(names,root,folder,True)
            self.assertEqual([i["mob"] for i in result["imported"]],names[:2])
            self.assertEqual([Path(i["file"]).name for i in result["imported"]],["Bulbasaur.png","Poke_017_Roucoups.png"])
            self.assertEqual([i["mob"] for i in result["pending"]],names[2:])
            with patch("visual_references.get_json",side_effect=AssertionError("network")):
                for name in names[:2]:
                    refs=search_visual_references(name,root)
                    self.assertEqual(refs["source_type"],"user_authorized_image")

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
