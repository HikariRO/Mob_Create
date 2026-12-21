import json
import shutil
import sys
import tempfile
import unittest
import urllib.error
from urllib.parse import urlparse, parse_qs
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from visual_references import import_visual_reference, search_visual_references, name_variants, import_reference_folder, missing_reference_message
from bulk_processor import process_mob_from_template, process_image_mob, process_new_mob, process_template_batch, discover_official_templates
from mob_profiles import load_profiles
from visual_references import _openverse_query, _OpenverseUnavailable, MissingVisualReference, _own_reference, _match_reference, _image_quality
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
    def setUp(self):
        # Tests of the older provider must never make live requests.
        patcher=patch("visual_references._openverse_query",return_value=[])
        self.openverse=patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def openverse_item(title="Moss beast original illustration",license="by",category="illustration",
                       identifier="d6d3bf32-0bd1-477e-bbc4-94b80374d4b8"):
        return {"id":identifier,"title":title,"license":license,"license_version":"4.0",
                "license_url":f"https://creativecommons.org/licenses/{license}/4.0/",
                "creator":"Example Artist","category":category,"mature":False,
                "source":"example_collection","foreign_landing_url":"https://example.org/art/"+identifier,
                "url":"https://example.org/img/art.png","thumbnail":"https://untrusted.example/img",
                "tags":[{"name":"original creature"}]}

    def test_quick_search_limits_requests_and_falls_back_without_waiting(self):
        with tempfile.TemporaryDirectory() as tmp, \
             patch("visual_references._commons_available_after",0), \
             patch("visual_references.time.sleep") as sleep, \
             patch("visual_references.get_json",return_value={"error":{"code":"cirrussearch-too-busy-error"}}) as fetch:
            result=search_visual_references("lizard",Path(tmp),quick=True)
            self.assertEqual(result["reference_count"],0)
            self.assertEqual(result["search_status"],"service_unavailable")
            fetch.assert_called_once()
            self.assertEqual(fetch.call_args.kwargs["timeout"],4)
            self.openverse.assert_called_once()
            sleep.assert_not_called()

    def test_openverse_fallback_when_commons_busy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            items=[
                self.openverse_item("Moss beast game sprite sheet",identifier="a6d3bf32-0bd1-477e-bbc4-94b80374d4b8"),
                self.openverse_item(license="by-nc",identifier="b6d3bf32-0bd1-477e-bbc4-94b80374d4b8"),
                self.openverse_item("Unrelated creature",identifier="c6d3bf32-0bd1-477e-bbc4-94b80374d4b8"),
                self.openverse_item()]
            self.openverse.return_value=items
            with patch("visual_references._commons_available_after",0), \
                 patch("visual_references.time.sleep"), \
                 patch("visual_references.get_json",return_value={"error":{"code":"cirrussearch-too-busy-error"}}), \
                 patch("visual_references._download_image",side_effect=lambda u,p:sample_image(p.with_suffix(".png")) or p.with_suffix(".png").rename(p)) as download:
                result=search_visual_references("Moss beast",root)
            self.assertEqual(result["search_status"],"found")
            self.assertEqual(result["search_providers"],{"Wikimedia":"unavailable","Openverse":"found"})
            self.assertEqual(result["reference_count"],1)
            self.assertEqual(result["references"][0]["search_provider"],"Openverse")
            self.assertTrue(result["references"][0]["license_metadata_requires_review"])
            self.assertEqual(download.call_args.args[0],"https://api.openverse.org/v1/images/d6d3bf32-0bd1-477e-bbc4-94b80374d4b8/thumb/")
            with patch("visual_references.get_json",side_effect=AssertionError("network")):
                cached=search_visual_references("Moss beast",root)
            self.assertEqual(cached["references"],result["references"])

    def test_openverse_fallback_when_commons_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.openverse.return_value=[self.openverse_item()]
            with patch("visual_references.get_json",return_value={"query":{"pages":[]}}), \
                 patch("visual_references._download_image",side_effect=lambda u,p:sample_image(p.with_suffix(".png")) or p.with_suffix(".png").rename(p)):
                result=search_visual_references("Moss beast",Path(tmp))
            self.assertEqual(result["search_providers"],{"Wikimedia":"searched","Openverse":"found"})

    def test_openverse_fallback_when_commons_background_is_not_usable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.openverse.return_value=[self.openverse_item()]
            def download(url,path):
                if "wikimedia" in url:
                    im=Image.new("RGB",(32,32),"white")
                    im.putpixel((0,0),(0,0,0))
                    im.save(path,format="PNG")
                else:
                    sample_image(path.with_suffix(".png"))
                    path.with_suffix(".png").rename(path)
            data={"query":{"pages":[page("File:Moss beast original illustration.png")]}}
            with patch("visual_references.get_json",return_value=data), \
                 patch("visual_references._download_image",side_effect=download):
                result=search_visual_references("Moss beast",root)
            self.assertEqual(result["search_providers"]["Openverse"],"found")
            self.assertEqual(result["reference_count"],1)

    def test_openverse_api_uses_filters_and_honors_rate_limit(self):
        with patch("visual_references._openverse_available_after",0), \
             patch("visual_references._openverse_last_request",None), \
             patch("visual_references.time.sleep"), \
             patch("visual_references.get_json",return_value={"results":[]}) as fetch:
            self.assertEqual(_openverse_query("Moss beast illustration"),[])
            params=parse_qs(urlparse(fetch.call_args.args[0]).query)
            self.assertEqual(params["license"],["cc0,by"])
            self.assertEqual(params["category"],["illustration"])
            fetch.side_effect=urllib.error.HTTPError("https://api.openverse.org/v1/images/",429,"rate limit",{"Retry-After":"120"},None)
            with self.assertRaisesRegex(_OpenverseUnavailable,"HTTP 429"):
                _openverse_query("Creature illustration")
            with self.assertRaisesRegex(_OpenverseUnavailable,"pausa"):
                _openverse_query("Other creature illustration")
            self.assertEqual(fetch.call_count,2)

    def test_known_identity_generation_is_pending_without_online_calls(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            shutil.copyfile(ROOT/"ALTURAS_POKEMON.json",root/"ALTURAS_POKEMON.json")
            name="Poke_001_Bulbizarre"
            with patch("visual_references.get_json",side_effect=AssertionError("network")), \
                 patch("bulk_processor.discover_official_templates",return_value=discover_official_templates(ROOT)), \
                 patch("bulk_processor.load_profiles",return_value=load_profiles(ROOT)):
                report=process_template_batch([(root/(name+".spr"),root/(name+".act"))],root,
                    size_settings={"sizes":{name:{"height_cm":70}},"calibration":load_real_size_calibration(ROOT)},generation_mode="references")
            self.openverse.assert_not_called()
            self.assertEqual(report["processed"],0)
            self.assertEqual(report["errors"],[])
            self.assertEqual(report["pending_references"][0]["status"],"requires_original_design")
            self.assertFalse((root/"RESULTADOS").exists())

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
            self.openverse.assert_not_called()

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
            self.assertEqual(result["search_status"],"requires_original_design")
            self.assertTrue(any("Roucoups" in q for q in result["search_variants"]))
            self.assertTrue(any("pidgeotto" in q for q in result["search_variants"]))
            self.assertTrue(all("image_url" not in candidate for candidate in result["candidates"]))
            (root/"ENTRADA").mkdir()
            (root/"ENTRADA"/"Poke_017_Roucoups.spr").touch()
            self.assertIn("pidgeotto",[x.casefold() for x in name_variants("Roucoups",root)])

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
                    refs=_own_reference(name,root)
                    self.assertEqual(refs["source_type"],"user_authorized_image")
                    blocked=search_visual_references(name,root,catalogue_lookup=False)
                    self.assertEqual(blocked["search_status"],"requires_original_design")
                    self.assertEqual(blocked["reference_count"],0)

    def test_clean_name_and_explicit_aliases_are_not_generic_synonyms(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"ALIAS_REFERENCIAS.json").write_text(json.dumps({"aliases":{
                "Elven Tree":["Arbol Élfico","Elvenwood Sentinel"]}}),encoding="utf-8")
            self.assertEqual(name_variants("Mob_001_ElvenTree.spr",root),
                             ["Elven Tree","Arbol Élfico","Elvenwood Sentinel"])
            self.assertEqual(name_variants("Mobster",root),["Mobster"])
            self.assertEqual(name_variants("Mob_003_Golem2",root),["Golem2"])
            (root/"ALIAS_REFERENCIAS.json").write_text(json.dumps({"aliases":{
                "Elven Tree":["Forest Sentinel"],"Stone Tree":["Forest Sentinel"]}}),encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"ambiguo"):
                name_variants("Elven Tree",root)

    def test_alias_search_ranks_exact_and_rejects_partial_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"ALIAS_REFERENCIAS.json").write_text(json.dumps({"aliases":{
                "Moss beast":["Verdant guardian"]}}),encoding="utf-8")
            titles=["File:Baby Moss beast illustration.png","File:Moss beast and stone beast drawing.png",
                    "File:Moss beast fan-art.png","File:Verdant guardian full body illustration.png"]
            def download(url,path,**kwargs):sample_image(path.with_suffix(".png"));path.with_suffix(".png").rename(path)
            with patch("visual_references._commons_available_after",0), \
                 patch("visual_references.get_json",return_value={"query":{"pages":[page(t) for t in titles]}}), \
                 patch("visual_references._download_image",side_effect=download) as fetch:
                result=search_visual_references("Mob_001_MossBeast",root,quick=True)
            self.assertEqual(result["reference_count"],1)
            self.assertEqual(result["references"][0]["matched_name"],"Verdant guardian")
            self.assertEqual(fetch.call_count,1)
            self.assertEqual([r["selection_status"] for r in result["candidates"]],
                             ["nombre_no_coincidente","nombre_no_coincidente","contenido_de_juego_o_no_apto","downloaded"])

    def test_quick_mode_tries_multiple_ranked_figures_and_prefers_full_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            titles=["File:Moss beast portrait illustration.png","File:Moss beast full body illustration.png",
                    "File:Moss beast isolated drawing.png"]
            pages=[page(t) for t in titles]
            for i,p in enumerate(pages):p["imageinfo"][0]["url"]=f"https://upload.wikimedia.org/art{i}.png"
            def download(url,path,**kwargs):
                if url.endswith("art1.png"):
                    im=Image.new("RGBA",(100,100));d=ImageDraw.Draw(im)
                    d.rectangle((0,0,20,20),fill="red");d.rectangle((70,70,90,90),fill="red")
                    im.save(path,format="PNG")
                elif url.endswith("art2.png"):
                    im=Image.new("RGBA",(180,180));ImageDraw.Draw(im).ellipse((10,10,169,169),fill="blue");im.save(path,format="PNG")
                else:
                    sample_image(path.with_suffix(".png"));path.with_suffix(".png").rename(path)
            with patch("visual_references._commons_available_after",0), \
                 patch("visual_references.get_json",return_value={"query":{"pages":pages}}), \
                 patch("visual_references._download_image",side_effect=download) as fetch:
                result=search_visual_references("Moss beast",root,quick=True)
            self.assertEqual(fetch.call_count,3)
            self.assertEqual(fetch.call_args_list[0].args[0],"https://upload.wikimedia.org/art1.png")
            self.assertEqual(result["reference_count"],2)
            self.assertEqual(result["references"][0]["title"],titles[2])
            self.assertTrue(result["references"][0]["image_quality"]["transparent"])
            self.assertTrue(result["search_errors"])

    def test_own_reference_alias_and_conflict_do_not_query_web(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"ALIAS_REFERENCIAS.json").write_text(json.dumps({"aliases":{
                "Moss beast":["Verdant guardian","Green sentinel"]}}),encoding="utf-8")
            art=root/"original.png";sample_image(art)
            import_visual_reference("Verdant guardian",root,str(art),"pc",True)
            with patch("visual_references.get_json",side_effect=AssertionError("network")):
                found=search_visual_references("Mob_001_MossBeast",root)
                self.assertEqual(found["references"][0]["matched_name"],"Verdant guardian")
                art2=root/"other.png";im=Image.new("RGBA",(64,64));ImageDraw.Draw(im).ellipse((8,8,50,52),fill="blue");im.save(art2)
                import_visual_reference("Green sentinel",root,str(art2),"pc",True)
                pending=search_visual_references("Mob_001_MossBeast",root)
                self.assertEqual(pending["search_status"],"ambiguous_reference")
                self.assertEqual(pending["reference_count"],0)


    def test_missing_reference_never_falls_back_to_original_spr(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            spr=root/"MossBeast.spr";act=spr.with_suffix(".act")
            spr.write_bytes(b"not-a-spr");act.write_bytes(b"not-an-act")
            with patch("bulk_processor.search_visual_references",return_value={"reference_count":0}), \
                 patch("bulk_processor._extract_act_sequences") as extract:
                with self.assertRaisesRegex(RuntimeError,"No hay referencias"):
                    process_mob_from_template(spr,act,root,official_template_pair=(Path("x.spr"),Path("x.act")),generation_mode="references")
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
                                       calibration=calibration,official_template_pair=pair,generation_mode="references")
                third=process_mob_from_template(root/"OwnCreature.spr",root/"OwnCreature.act",root,
                                                 official_template_pair=pair,output_name="OwnCreatureByTemplate",generation_mode="references")
            for r in (first,second,third):
                self.assertEqual(r["reference_source_type"],"user_authorized_image")
                self.assertTrue(r["output_integrity"]["valid"])
                self.assertFalse(r["source_original_pixels_used"])
                self.assertEqual(r["act_frames"],600)
                self.assertEqual(r["generation_method"],"illustration_articulated_local_rig")
                self.assertIn("graphic_preparation",r)
                self.assertTrue(Path(r["animation_plan"]).is_file())
                self.assertEqual(len(r["direction_fallbacks"]),7)
                self.assertEqual(r["selected_reference"]["sha256"],first["selected_reference"]["sha256"])


if __name__=="__main__":unittest.main()
