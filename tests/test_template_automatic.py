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
from bulk_processor import discover_official_templates, process_mob_from_template, process_mob_from_local_poses, process_template_at_real_size, process_template_batch, _extract_act_sequences
from mob_profiles import load_profiles, select_mob_template, classify_mob
from hikariro_toolkit import parse_act, read_spr, write_spr, indexed_image
from template_builder import build_template_pair, _spr_encoding, _trim_pose
from mob_builder import _build_act
from size_scaler import scale_pair_to_real_height, load_real_size_calibration, calibrated_visual_height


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
             patch("bulk_processor.process_template_at_real_size",return_value={"animation_complete":False}) as generate:
            settings={"sizes":{"Poke_017_Roucoups":{"height_cm":110},"Poke_001_Bulbizarre":{"height_cm":70}},
                      "calibration":load_real_size_calibration(ROOT)}
            report=process_template_batch(inputs,ROOT,size_settings=settings)
        self.assertEqual(report["processed"],2)
        self.assertEqual(len(report["errors"]),1)
        self.assertEqual([call.kwargs["official_template_pair"][0].stem for call in generate.call_args_list],
                         ["creamy","cramp"])

    def test_bounded_sprite_banks_exact_action_frames_and_intervals_for_every_mob_template(self):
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
                self.assertLessEqual(len(out_i),len(orig_indexed))
                self.assertLessEqual(len(out_r),len(orig_rgba))
                self.assertEqual(len(out_i)+len(out_r),8)
                self.assertTrue(result["template_structure"]["within_sprite_budget"])
                self.assertTrue(result["template_structure"]["exact_act_counts"])
                self.assertEqual(result["template_structure"]["unreferenced_sprite_slots"],0)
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
            result=process_mob_from_local_poses(self.fixture,self.fixture.with_suffix(".act"),tmp,
                                             official_template_pair=selection["pair"], classification=selection)
            self.assertEqual(result["reference_source_type"],"local_existing_spr_act")
            self.assertEqual(result["classification"]["template"],"cramp")
            self.assertTrue(result["template_structure"]["within_sprite_budget"])
            self.assertTrue(result["template_structure"]["exact_act_counts"])
            self.assertTrue(result["visual_review_pending"])
            from processing_report import summarize_results
            summary=summarize_results([result],[],1)
            self.assertEqual(summary["structure_validated"],1)
            self.assertEqual(summary["visual_review_pending"],1)
            self.assertEqual(summary["incomplete"],0)
            self.assertLessEqual(result["indexed_sprites"],28)
            self.assertEqual((result["act_actions"],result["act_frames"]),(40,600))
            self.assertEqual(before,(self.fixture.read_bytes(),self.fixture.with_suffix(".act").read_bytes()))


    def test_template_generation_always_applies_real_size_in_combined_pipeline(self):
        selection=select_mob_template(self.fixture.stem,self.templates,self.profiles)
        calibration=load_real_size_calibration(ROOT)
        with tempfile.TemporaryDirectory() as tmp:
            from visual_references import import_visual_reference
            art=Path(tmp)/"original_art.png"
            canvas=Image.new("RGBA",(64,64),(0,0,0,0))
            ImageDraw.Draw(canvas).ellipse((12,8,50,52), fill=(240,60,120,255))
            canvas.save(art)
            # La ilustración de prueba representa una criatura original y no un personaje de juego.
            original=Path(tmp)/"MossBeast.spr"
            import_visual_reference(original.stem,tmp,str(art),"pc",True)
            result=process_template_at_real_size(
                original,original.with_suffix(".act"),tmp,{"height_cm":70,"source":"test"},
                calibration,official_template_pair=selection["pair"],classification=selection,generation_mode="references")
            self.assertTrue(result["output_integrity"]["valid"])
            self.assertTrue(result["visual_review_pending"])
            self.assertEqual(result["scaling"]["spr_raster_factor"],1)
            self.assertEqual(result["scaling"]["target_visible_height_px"],calibrated_visual_height(70,calibration))
            self.assertAlmostEqual(result["scaling"]["actual_visible_height_px"],result["scaling"]["target_visible_height_px"],delta=1)
            self.assertEqual(result["act_frames"],600)
            self.assertEqual(Path(result["output_spr"]).parent.resolve(),(Path(tmp)/"RESULTADOS").resolve())
            self.assertEqual(Path(result["output_spr"]).stat().st_size,result["template_structure"]["spr_bytes"])
            report=Path(result["generation_report_path"])
            saved=json.loads(report.read_text())
            self.assertEqual(saved["scaling"]["target_height_cm"],70)
            self.assertFalse(saved["source_original_pixels_used"])
            self.assertEqual(saved["reference_source_type"],"user_authorized_image")
            self.assertEqual(saved["output_spr"],result["output_spr"])

    def test_missing_height_and_failed_scaling_do_not_publish_raw_sprite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            selection=select_mob_template(self.fixture.stem,self.templates,self.profiles)
            calibration=load_real_size_calibration(ROOT)
            def staged(*args,output_dir,**kwargs):
                spr,act=output_dir/self.fixture.name,output_dir/self.fixture.with_suffix(".act").name
                spr.write_bytes(b"stage");act.write_bytes(b"stage")
                return {"output_spr":str(spr),"output_act":str(act)}
            with patch("bulk_processor.process_mob_from_template",side_effect=staged) as generate, \
                 patch("bulk_processor.scale_pair_to_real_height",side_effect=RuntimeError("test failure")):
                with self.assertRaises(ValueError):
                    process_template_at_real_size(self.fixture,self.fixture.with_suffix(".act"),root,
                                                  {"height_cm":1000},calibration)
                generate.assert_not_called()
                with self.assertRaisesRegex(RuntimeError,"test failure"):
                    process_template_at_real_size(self.fixture,self.fixture.with_suffix(".act"),root,
                                                  {"height_cm":70},calibration,official_template_pair=selection["pair"])
            self.assertFalse((root/"RESULTADOS"/self.fixture.name).exists())

    def _test_template(self, root, indexed_count=6, rgba_count=0, sequence=None):
        """Plantilla binaria sintética para probar geometría sin arte ajeno."""
        spr, act = root/"test.spr", root/"test.act"
        palette = bytes((0,0,0,0)) + bytes((255,0,0,255))*255
        write_spr(spr,0x0200,[(2,2,b"\x01"*4)]*indexed_count,
                  [(2,2,bytes((255,0,0,255))*4)]*rgba_count,palette)
        sequence = [0,0,None,0] if sequence is None else sequence
        act.write_bytes(_build_act([sequence],[(2,2)]*(indexed_count+rgba_count),
                                  intervals=[3.5],sprite_types=[0]*indexed_count+[1]*rgba_count))
        return spr,act

    def test_translated_single_pose_is_one_cell_and_preserves_every_pixel_position(self):
        for size in [(160,160),(159,161)]:
            for indexed_count,rgba_count in [(6,0),(0,6)]:
                with self.subTest(size=size,banks=(indexed_count,rgba_count)), tempfile.TemporaryDirectory() as tmp:
                    root=Path(tmp)
                    template=self._test_template(root,indexed_count,rgba_count)
                    frames=root/"frames"/"action_000"
                    frames.mkdir(parents=True)
                    originals={}
                    for frame,(x,y) in [(0,(10,20)),(1,(24,37)),(3,(size[0]-7,size[1]-9))]:
                        # RGB en la zona transparente no debe impedir deduplicar.
                        im=Image.new("RGBA",size,(frame*10,99,33,0))
                        ImageDraw.Draw(im).rectangle((x,y,x+6,y+8),fill=(255,0,0,255))
                        im.save(frames/f"frame_{frame:04d}.png")
                        originals[frame]=im
                    result=build_template_pair(frames.parent,template,root,"compact")
                    ver,indexed,rgba,palette=read_spr(result["output_spr"])
                    data,info=parse_act(result["output_act"])
                    self.assertEqual(len(indexed)+len(rgba),1)
                    self.assertEqual(len(info["frames"]),4)
                    self.assertFalse(info["frames"][2]["layers"])
                    self.assertEqual(result["template_structure"]["unused_budget"],5)
                    self.assertEqual(result["template_structure"]["unreferenced_sprite_slots"],0)
                    self.assertEqual(result["animation_validation"]["static_actions"],[])
                    self.assertEqual(result["template_structure"]["max_sprite_dimensions"],
                                     [8 if size[0]%2==0 else 7,10 if size[1]%2==0 else 9])
                    if indexed:
                        im=indexed_image(*indexed[0],palette)
                    else:
                        w,h,raw=rgba[0]; im=Image.frombytes("RGBA",(w,h),raw)
                    for frame in info["frames"]:
                        if not frame["layers"]:
                            continue
                        x,y=struct.unpack_from("<ii",data,frame["layers"][0])
                        canvas=Image.new("RGBA",size,(0,0,0,0))
                        canvas.alpha_composite(im,(x-im.width//2+size[0]//2,
                                                   y-im.height//2+2*(size[1]//2)))
                        expected=Image.new("RGBA",size,(0,0,0,0))
                        expected.alpha_composite(originals[frame["frame"]])
                        self.assertEqual(canvas.tobytes(),expected.tobytes())
                    # El compositor de la aplicación tiene que reconstruir las
                    # posiciones de cliente incluso con celdas recortadas.
                    extracted=_extract_act_sequences(result["output_spr"],result["output_act"],root/"preview")
                    ox,oy=extracted["canvas_origin"]
                    for entry in extracted["frame_map"]:
                        with Image.open(entry["file"]) as preview:
                            canvas=Image.new("RGBA",size,(0,0,0,0))
                            canvas.alpha_composite(preview.convert("RGBA"),
                                                   (ox+size[0]//2,oy+2*(size[1]//2)))
                        expected=Image.new("RGBA",size,(0,0,0,0))
                        expected.alpha_composite(originals[entry["frame"]])
                        self.assertEqual(canvas.tobytes(),expected.tobytes())
                    before=Path(result["output_spr"]).read_bytes()
                    scaled=scale_pair_to_real_height(result["output_spr"],result["output_act"],root,110,
                                                     output_name="real",allow_raster_2x=False)
                    self.assertEqual(scaled["scaling"]["spr_raster_factor"],1)
                    self.assertEqual(Path(scaled["output_spr"]).read_bytes(),before)
                    self.assertAlmostEqual(scaled["scaling"]["actual_visible_height_px"],
                                           scaled["scaling"]["target_visible_height_px"],delta=1)

    def test_rle_only_when_smaller_and_representable(self):
        self.assertEqual(_spr_encoding([(32,32,bytes(1024))]),0x0201)
        self.assertEqual(_spr_encoding([(32,32,b"\x01"*1024)]),0x0200)
        self.assertEqual(_spr_encoding([(256,256,b"\x01"*65536)]),0x0200)
        self.assertEqual(_spr_encoding([]),0x0200)
        # Una celda demasiado larga inhibe RLE para el archivo completo.
        self.assertEqual(_spr_encoding([(256,256,b"\x01"*65536),
                                        (256,256,bytes(65536))]),0x0200)

    def test_compacts_quantized_duplicates_in_mixed_bank(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            template=self._test_template(root,2,1,sequence=[0,1,2])
            folder=root/"frames"/"action_000";folder.mkdir(parents=True)
            for i in range(3):
                im=Image.new("RGBA",(32,32),(0,0,0,0))
                ImageDraw.Draw(im).rectangle((5,5,14,14),fill=(100+i,20,20,255))
                im.save(folder/f"frame_{i:04d}.png")
            with patch("template_builder._to_indices",side_effect=lambda im,pal: b"\x01"*(im.width*im.height)):
                result=build_template_pair(folder.parent,template,root,"mixed")
            _,indexed,rgba,_=read_spr(result["output_spr"])
            self.assertEqual((len(indexed),len(rgba)),(1,1))
            self.assertEqual(result["template_structure"]["encoded_duplicates_removed"],1)
            self.assertEqual(result["template_structure"]["unreferenced_sprite_slots"],0)
            self.assertEqual(result["act_frames"],3)

    def test_identical_rendered_cells_in_both_banks_share_indexed_cell(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            template=self._test_template(root,1,1,sequence=[0,1])
            folder=root/"frames"/"action_000";folder.mkdir(parents=True)
            for i,red in enumerate([250,255]):
                im=Image.new("RGBA",(16,16),(0,0,0,0))
                ImageDraw.Draw(im).rectangle((4,4,9,9),fill=(red,0,0,255))
                im.save(folder/f"frame_{i:04d}.png")
            palette=bytes((0,0,0,0))+bytes((255,0,0,255))*255
            with patch("template_builder._build_palette",return_value=palette):
                result=build_template_pair(folder.parent,template,root,"merged")
            _,indexed,rgba,_=read_spr(result["output_spr"])
            self.assertEqual((len(indexed),len(rgba)),(1,0))
            self.assertEqual(result["template_structure"]["encoded_duplicates_removed"],1)
            self.assertEqual(result["act_frames"],2)

    def test_rle_roundtrip_reduces_actual_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            template=self._test_template(root,6,0,sequence=[0])
            folder=root/"frames"/"action_000";folder.mkdir(parents=True)
            im=Image.new("RGBA",(160,160),(0,0,0,0))
            ImageDraw.Draw(im).line((14,20,110,130),fill=(200,40,50,255),width=2)
            im.save(folder/"frame_0000.png")
            result=build_template_pair(folder.parent,template,root,"compressed")
            ver,indexed,_,_=read_spr(result["output_spr"])
            self.assertEqual(ver,0x0201)
            stats=result["template_structure"]
            self.assertGreater(stats["rle_saved_bytes"],0)
            self.assertEqual(Path(result["output_spr"]).stat().st_size,stats["spr_bytes"])
            self.assertEqual(len(indexed),1)


if __name__=="__main__":
    unittest.main()
