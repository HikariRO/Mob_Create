"""Rig local, fuente gráfica real y rutas automáticas (sin red)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from illustration_rig import IllustrationRig, IllustrationFrames, Pose, restore_interior_detail, texture_mode, sample_texture, MAX_REFERENCE_SIDE
from bulk_processor import process_template_at_real_size, process_template_batch, discover_official_templates, AutomaticIllustrations, _prepare_visual_pose, process_image_mob
from mob_profiles import load_profiles
from size_scaler import load_real_size_calibration, calibrated_visual_height
from hikariro_toolkit import parse_act, read_spr
from visual_references import import_visual_reference, MissingVisualReference


def original_art(path):
    # Figura sintética original, sin recursos ni personajes de juegos.
    image=Image.new("RGBA",(120,100));d=ImageDraw.Draw(image)
    d.ellipse((25,27,105,73),fill=(76,155,165,255),outline=(24,48,62,255),width=3)
    for x in (29,49,78,94):
        d.rounded_rectangle((x,62,x+12,91),radius=4,fill=(61,122,133,255))
    d.ellipse((9,17,54,60),fill=(113,194,183,255),outline=(24,48,62,255),width=3)
    d.ellipse((22,28,30,36),fill=(20,38,53,255))
    d.polygon([(90,40),(114,17),(114,52)],fill=(220,161,75,255))
    image.save(path)
    return image


class IllustrationTests(unittest.TestCase):
    def test_recovered_pixel_texture_uses_only_original_colors(self):
        import numpy as np
        import cv2
        image=Image.new("RGBA",(48,48));d=ImageDraw.Draw(image)
        d.rounded_rectangle((7,8,40,39),radius=6,fill=(38,88,115,255))
        d.rectangle((19,15,22,32),fill=(234,187,86,255))
        d.rectangle((26,20,29,25),fill=(12,15,20,255))
        self.assertEqual(texture_mode(image),"pixel_art")
        rig=IllustrationRig(image,"floating",0)
        source_colors=set(rig.base.getdata())
        for direction in range(8):
            pose=rig.render(direction,Pose(step=.7,flap=.8,strike=.6))
            self.assertTrue(set(pose.getdata())<=source_colors)
        # Compare with previous bilinear sampler on the same subpixel grid.
        mx=(rig.xx+.45).astype(np.float32);my=(rig.yy+.35).astype(np.float32)
        old=cv2.remap(rig.raw,mx,my,cv2.INTER_LINEAR)
        new=sample_texture(rig.raw,mx,my,"pixel_art")
        self.assertTrue(np.any((old[:,:,3]>0)&(old[:,:,3]<1)))
        self.assertFalse(np.any((new[:,:,3]>0)&(new[:,:,3]<1)))

    def test_detailed_reference_and_neutral_pose_keep_original_appearance(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/"original.png"
            # Original high resolution gradient and antialiased edge.
            im=Image.new("RGBA",(240,220));d=ImageDraw.Draw(im)
            d.ellipse((18,10,221,210),fill=(65,125,155,255))
            for x in range(30,211):
                d.line((x,85,x,145),fill=(x,158,220-x//2,255))
            im=im.resize((239,219),Image.Resampling.LANCZOS)
            im.save(path)
            refs=import_visual_reference("Original gradient creature",root,str(path),"pc",True)
            prep=_prepare_visual_pose(refs,root/"prepared")
            self.assertEqual(prep["graphic_preparation"]["texture_mode"],"illustration")
            self.assertEqual(max(prep["prepared_dimensions"]),MAX_REFERENCE_SIDE)
            pair=tuple(ROOT/"PLANTILLAS_MOB"/("cramp"+ext) for ext in (".spr",".act"))
            with Image.open(root/"prepared"/"idle"/"0"/"base.png") as original:
                provider=IllustrationFrames(original,"quadruped",0,pair[1],texture="illustration")
            first,_,_=provider({"action":0,"frame":0})
            self.assertEqual(first.tobytes(),provider.rig.base.tobytes())
            self.assertNotEqual(first.tobytes(),provider({"action":8,"frame":1})[0].tobytes())
            # No halo ni pérdida de alfa por el nuevo muestreo interior.
            rig=provider.rig;mx=(rig.xx+.43).astype(np.float32);my=(rig.yy+.51).astype(np.float32)
            import cv2
            old=cv2.remap(rig.raw,mx,my,cv2.INTER_LINEAR)
            new=sample_texture(rig.raw,mx,my,"illustration")
            np.testing.assert_array_equal(new[:,:,3],old[:,:,3])
            self.assertTrue(np.all(new[:,:,:3]<=new[:,:,3:4]+1e-6))

    def test_interior_detail_preserves_opacity_and_bounds(self):
        import numpy as np
        import cv2
        rgb=np.zeros((24,24,3),np.float32)
        rgb[4:20,4:20]=.4
        rgb[8:16,11:13]=.75
        alpha=np.zeros((24,24),np.float32);alpha[4:20,4:20]=1
        detail=restore_interior_detail(rgb,alpha)
        edge=cv2.erode((alpha>=.98).astype(np.uint8),np.ones((3,3),np.uint8))==0
        np.testing.assert_array_equal(detail[edge],rgb[edge])
        self.assertTrue(np.all(detail>=cv2.erode(rgb,np.ones((3,3),np.uint8))))
        self.assertTrue(np.all(detail<=cv2.dilate(rgb,np.ones((3,3),np.uint8))))
        # Una rampa suavizada tiene gradiente interior que sí puede reforzarse.
        blur=cv2.GaussianBlur(rgb,(5,5),.9)
        detail=restore_interior_detail(blur,alpha)
        self.assertGreater(float(np.abs(np.diff(detail[11,7:17],axis=0)).max()),
                           float(np.abs(np.diff(blur[11,7:17],axis=0)).max()))

    def test_explicit_original_animation_only_applies_to_labelled_action_and_direction(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);path=root/"original_idle.gif"
            frames=[]
            for x in (11,13,16):
                im=Image.new("RGBA",(44,42));d=ImageDraw.Draw(im)
                d.ellipse((6,7,36,32),fill=(65,160,185,255),outline=(10,30,40,255),width=2)
                d.rectangle((x,15,x+5,19),fill=(240,200,90,255))
                frames.append(im)
            frames[0].save(path,save_all=True,append_images=frames[1:],duration=100,loop=0,disposal=2)
            refs=import_visual_reference("Original moth",root,str(path),"pc",True)
            prep=_prepare_visual_pose(refs,root/"prepared")
            self.assertEqual(prep["native_animation"]["group"],0)
            self.assertEqual(len(prep["native_animation"]["frames"]),3)
            pair=tuple(ROOT/"PLANTILLAS_MOB"/("cramp"+ext) for ext in (".spr",".act"))
            imp=root/"prepared"/"idle"/"0"/"base.png"
            with Image.open(imp) as im:
                provider=IllustrationFrames(im,"quadruped",0,pair[1],native_animation=prep["native_animation"])
            provider({"action":0,"frame":0})
            self.assertIn(("observed",0),provider.cache)
            count=len([k for k in provider.cache if k[0]=="observed"])
            provider({"action":8,"frame":0})
            provider({"action":1,"frame":0})
            self.assertEqual(len([k for k in provider.cache if k[0]=="observed"]),count)
            result=process_image_mob("Original moth",root,str(path),"pc",True,{"height_cm":70},
                                     load_real_size_calibration(ROOT),pair,classification={"archetype":"quadruped"})
            self.assertEqual(result["illustration_rig"]["native_animation"]["action_group"],0)
            self.assertEqual(result["act_frames"],600)
            self.assertLessEqual(result["indexed_sprites"],28)
            self.assertTrue(result["template_structure"]["intervals_preserved"])
            self.assertAlmostEqual(result["scaling"]["actual_visible_height_px"],
                                   result["scaling"]["target_visible_height_px"],delta=2)

    def test_rig_native_pose_articulates_and_marks_unobserved_views(self):
        with tempfile.TemporaryDirectory() as tmp:
            image=original_art(Path(tmp)/"art.png")
            for kind in ("quadruped","flying","floating","jumping","melee","ranged"):
                with self.subTest(kind=kind):
                    rig=IllustrationRig(image,kind,1)
                    self.assertGreaterEqual(len(rig.joints),2)
                    neutral=rig.render(1)
                    self.assertEqual(neutral.tobytes(),rig.base.tobytes())
                    self.assertNotEqual(neutral.tobytes(),rig.render(1,Pose(step=1,flap=1,strike=.6)).tobytes())
                    self.assertEqual(rig.metadata()["native_directions"],[1])
                    self.assertEqual(len(rig.metadata()["approximate_directions"]),7)
                    for d in range(8):
                        self.assertTrue(rig.render(d,Pose(fall=1)).getchannel("A").getbbox())
        sheet=Image.new("RGBA",(100,100));draw=ImageDraw.Draw(sheet)
        draw.rectangle((0,0,20,20),fill="red");draw.rectangle((79,79,99,99),fill="red")
        with self.assertRaisesRegex(ValueError,"separadas"):
            IllustrationRig(sheet,"quadruped")

    def test_online_reference_and_all_six_template_budgets_and_heights(self):
        calibration=load_real_size_calibration(ROOT)
        templates={"quadruped":("cramp",20),"flying":("creamy",110),"jumping":("poporing",60),
                   "floating":("crystal_1",880),"melee":("raydric",170),"ranged":("c_raydric_archer",145)}
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);art=root/"art.png";original_art(art)
            refs=import_visual_reference("DistinctCreature",root,str(art),"pc",True)
            for kind,(template,height) in templates.items():
                with self.subTest(kind=kind):
                    source=root/(kind+".spr");act=source.with_suffix(".act")
                    source.write_bytes(b"untouched");act.write_bytes(b"untouched")
                    pair=tuple(ROOT/"PLANTILLAS_MOB"/(template+ext) for ext in (".spr",".act"))
                    with patch("bulk_processor.search_visual_references",return_value=refs) as search:
                        result=process_template_at_real_size(source,act,root,{"height_cm":height},calibration,
                            official_template_pair=pair,classification={"archetype":kind},generation_mode="illustrated",online_guidance=True)
                    search.assert_called_once()
                    self.assertTrue(search.call_args.kwargs["quick"])
                    self.assertTrue(result["illustration_search"]["used"])
                    self.assertEqual(result["generation_method"],"illustration_articulated_local_rig")
                    self.assertEqual(result["selected_reference"]["sha256"],refs["references"][0]["sha256"])
                    self.assertTrue(result["output_integrity"]["valid"])
                    self.assertFalse(result["source_original_pixels_used"])
                    self.assertEqual(source.read_bytes(),b"untouched")
                    self.assertTrue(Path(result["rig_preview_path"]).is_file())
                    self.assertTrue(Path(result["preview_path"]).is_file())
                    self.assertTrue(result["template_structure"]["intervals_preserved"])
                    import json
                    plan_path=Path(result["animation_plan"])
                    plan=json.loads(plan_path.read_text(encoding="utf-8"))
                    self.assertEqual(bytes.fromhex(plan["act_hex"]),Path(result["output_act"]).read_bytes())
                    self.assertEqual(len(plan["cells"]),result["indexed_sprites"]+result["rgba_sprites"])
                    self.assertEqual(sum(len(a["frames"]) for a in plan["actions"]),result["act_frames"])
                    for cell in plan["cells"]:
                        self.assertTrue((plan_path.parent/cell["png"]).is_file())
                    self.assertIn("graphic_preparation",result)
                    self.assertTrue(result["template_structure"]["within_sprite_budget"])
                    self.assertEqual(result["template_structure"]["unreferenced_sprite_slots"],0)
                    self.assertEqual(result["scaling"]["spr_raster_factor"],1)
                    self.assertAlmostEqual(result["scaling"]["actual_visible_height_px"],calibrated_visual_height(height,calibration),delta=2)
                    a,ai=parse_act(pair[1]);b,bi=parse_act(result["output_act"])
                    self.assertEqual(ai["actions"],bi["actions"])
                    self.assertEqual([(f["action"],f["frame"]) for f in ai["frames"]],[(f["action"],f["frame"]) for f in bi["frames"]])
                    self.assertEqual(a[ai["intervals_off"]:],b[bi["intervals_off"]:])
                    _,ix,rg,_=read_spr(pair[0]);_,oi,og,_=read_spr(result["output_spr"])
                    self.assertLessEqual(len(oi),len(ix));self.assertLessEqual(len(og),len(rg))

    def test_automatic_batch_keeps_duplicates_and_failures_pending(self):
        names=("Moss quadruped","Stone quadruped","Dune quadruped")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);art=root/"art.png";original_art(art)
            refs=import_visual_reference("Moss quadruped",root,str(art),"pc",True)
            pairs=[(root/(name+".spr"),root/(name+".act")) for name in names]
            def search(name,*args,**kwargs):
                if name in names[:2]:return refs
                raise TimeoutError("simulated offline provider")
            settings={"sizes":{name:{"height_cm":100} for name in names},"calibration":load_real_size_calibration(ROOT)}
            with patch("bulk_processor.discover_official_templates",return_value=discover_official_templates(ROOT)), \
                 patch("bulk_processor.search_visual_references",side_effect=search) as mocked:
                result=process_template_batch(pairs,root,size_settings=settings,generation_mode="illustrated",online_guidance=True)
            self.assertEqual(result["errors"],[])
            self.assertEqual(result["processed"],1)
            self.assertEqual(result["illustration_used"],1)
            self.assertEqual(result["illustration_fallback"],0)
            self.assertEqual([r["status"] for r in result["pending_references"]],["duplicate_reference","service_unavailable"])
            self.assertEqual([call.args[0] for call in mocked.call_args_list],list(names))
            self.assertFalse((root/"RESULTADOS"/"Stone_quadruped.spr").exists())

    def test_known_game_slot_searches_metadata_by_name_without_generating(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);art=root/"art.png";original_art(art)
            refs=import_visual_reference("Independent creature",root,str(art),"pc",True)
            pair=tuple(ROOT/"PLANTILLAS_MOB"/("cramp"+ext) for ext in (".spr",".act"))
            out=root/"RESULTADOS";out.mkdir()
            existing=out/"Poke_001_Bulbizarre.spr";existing.write_bytes(b"previous")
            with patch("bulk_processor.search_visual_references",return_value=refs) as search, \
                 patch("bulk_processor._process_procedural",side_effect=AssertionError("no substitution")):
                with self.assertRaises(MissingVisualReference) as exc:
                    process_template_at_real_size(root/"Poke_001_Bulbizarre.spr",root/"Poke_001_Bulbizarre.act",
                        root,{"height_cm":70},load_real_size_calibration(ROOT),official_template_pair=pair,
                        generation_mode="illustrated",online_guidance=True,overwrite=True)
            self.assertEqual(search.call_args.args[0],"Poke_001_Bulbizarre")
            self.assertTrue(search.call_args.kwargs["catalogue_lookup"])
            self.assertEqual(exc.exception.status,"requires_original_design")
            self.assertEqual(existing.read_bytes(),b"previous")
            self.assertFalse(existing.with_suffix(".act").exists())

if __name__=="__main__":unittest.main()
