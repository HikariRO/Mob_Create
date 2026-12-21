"""Pruebas con arte sintético original, sin utilizar recursos de juego."""
import sys
import tempfile
import unittest
import struct
import subprocess
from unittest.mock import patch
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from graphic_enhancer import (filter_frame, compare_filters, enhance_input_pair,
                              enhance_input_batch, METHODS)
from illustration_preparation import prepare_illustration
from hikariro_toolkit import write_spr, read_spr, parse_act, scale_act
from mob_builder import _build_act
from size_scaler import load_real_size_calibration
from processing_report import result_status,format_batch_summary,format_batch_report

def art():
    # Criatura geométrica de prueba: contornos, reflejos, gradiente y un hueco.
    palette=bytearray(1024)
    colors=[(0,0,0,0),(35,46,74,255),(63,112,159,255),(76,125,170,255),
            (90,138,181,255),(136,203,222,255),(242,210,119,255),(215,130,103,127)]
    for i,c in enumerate(colors):palette[i*4:i*4+4]=bytes(c)
    im=Image.new("L",(24,24));d=ImageDraw.Draw(im)
    d.polygon([(12,1),(20,6),(22,15),(17,21),(6,21),(2,15),(4,6)],fill=1)
    d.polygon([(12,3),(18,7),(20,15),(16,19),(7,19),(4,15),(6,7)],fill=2)
    d.polygon([(12,3),(18,7),(17,12),(12,16),(7,12),(6,7)],fill=3)
    d.polygon([(12,4),(16,7),(12,11),(8,7)],fill=4)
    d.polygon([(12,5),(14,7),(12,9),(10,7)],fill=5)
    d.rectangle((8,13,9,14),fill=6);d.rectangle((15,13,16,14),fill=6)
    d.rectangle((10,17,13,18),fill=0);d.point((3,4),fill=7)
    values=np.asarray(im)
    rgba=np.frombuffer(palette,np.uint8).reshape(256,4)[values].tobytes()
    return im.tobytes(),rgba,bytes(palette)

def pair(root,name="Original_Cristal"):
    indexed,rgba,palette=art()
    spr=root/(name+".spr");act=spr.with_suffix(".act")
    write_spr(spr,0x0201,[(24,24,indexed)],[(24,24,rgba)],palette)
    sequences=[[0,1,0] for _ in range(8)]+[[1,0,None,1] for _ in range(8)]
    act.write_bytes(_build_act(sequences,[(24,24),(24,24)],sprite_types=[0,1],
        intervals=[2.5+i/8 for i in range(len(sequences))]))
    return spr,act

class GraphicEnhancerTests(unittest.TestCase):
    def test_automatic_preparation_small_reference_only(self):
        _,rgba,_=art()
        im=Image.frombytes("RGBA",(24,24),rgba)
        improved,report=prepare_illustration(im)
        self.assertEqual(improved.size,(48,48))
        self.assertEqual(report["method"],"scale2x")
        self.assertGreater(report["changed_pixels_vs_nearest"],0)
        np.testing.assert_array_equal(np.asarray(improved)[:,:,3],
            np.asarray(im.resize((48,48),Image.Resampling.NEAREST))[:,:,3])
        large=im.resize((96,96),Image.Resampling.NEAREST)
        unchanged,report=prepare_illustration(large)
        self.assertEqual(report["method"],"native_resolution")
        self.assertEqual(unchanged.tobytes(),large.tobytes())

    def test_compare_three_algorithms_both_banks_exact_opacity(self):
        indexed,rgba,palette=art()
        for kind,raw,channels in (("indexed",indexed,1),("rgba",rgba,4)):
            with self.subTest(kind=kind):
                _,_,near=filter_frame(kind,24,24,raw,palette,"nearest")
                base=np.frombuffer(near,np.uint8).reshape(48,48,channels)
                for method in METHODS:
                    w,h,pix=filter_frame(kind,24,24,raw,palette,method)
                    self.assertEqual((w,h),(48,48))
                    result=np.frombuffer(pix,np.uint8).reshape(48,48,channels)
                    if channels==1:
                        self.assertTrue(set(pix)<=set(raw))
                        alpha=np.frombuffer(palette,np.uint8).reshape(256,4)[:,3]
                        np.testing.assert_array_equal(alpha[result],alpha[base])
                    else:
                        np.testing.assert_array_equal(result[:,:,3],base[:,:,3])
                    if method=="scale2x":self.assertNotEqual(pix,near)
                    self.assertEqual(filter_frame(kind,24,24,raw,palette,method)[2],pix)

    def test_transparent_cells_and_holes_unchanged(self):
        for kind,c in (("indexed",1),("rgba",4)):
            for method in METHODS:
                self.assertEqual(filter_frame(kind,1,1,bytes(c),bytes(1024),method),(2,2,bytes(c*4)))

    def test_comparison_nonpersistent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spr,act=pair(root)
            before={p.name:p.read_bytes() for p in root.iterdir()}
            preview=compare_filters(spr,act)
            self.assertEqual(set(preview["images"]),set(METHODS))
            self.assertEqual(preview["metrics"]["nearest"]["changed_pixels_vs_nearest"],0)
            self.assertGreater(preview["metrics"]["scale2x"]["changed_pixels_vs_nearest"],0)
            self.assertEqual({p.name:p.read_bytes() for p in root.iterdir()},before)

    def test_export_preserves_original_pair_and_act_contract(self):
        for method in METHODS:
            with self.subTest(method=method), tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);spr,act=pair(root)
                before=(spr.read_bytes(),act.read_bytes())
                calibration=load_real_size_calibration(root)
                result=enhance_input_pair(spr,act,root,{"height_cm":30},calibration,
                                            method=method,processing_confirmed=True)
                scaling=result["scaling"]
                self.assertAlmostEqual(scaling["actual_visible_height_px"],22,delta=2)
                self.assertEqual(result["graphics"]["cells"],2)
                self.assertEqual(result_status(result),"visual_review_pending")
                self.assertEqual(before,(spr.read_bytes(),act.read_bytes()))
                version,indexed,rgba,palette=read_spr(result["output_spr"])
                self.assertEqual((version,len(indexed),len(rgba)),(0x0201,1,1))
                self.assertEqual(palette,art()[2])
                self.assertTrue(all((w,h)==(48,48) for w,h,_ in indexed+rgba))
                data,info=parse_act(act)
                output,output_info=parse_act(result["output_act"])
                factor=scaling["target_visible_height_px"]/scaling["source_visible_height_px"]
                self.assertEqual(output,scale_act(data,info,factor,raster_factor=2))
                self.assertEqual(output_info["actions"],16)
                self.assertEqual(len(output_info["frames"]),56)
                self.assertTrue(Path(result["generation_report_path"]).is_file())

    def test_automatic_bank_selection_and_exact_act23_compatibility(self):
        from test_act_23 import make_pair
        from graphic_enhancer import AUTO_BANK_METHODS
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spr,act=pair(root)
            ix,rgba,palette=art()
            result=enhance_input_pair(spr,act,root,{"height_cm":30},
                load_real_size_calibration(root),processing_confirmed=True)
            self.assertEqual(result["graphics"]["method"],"auto")
            self.assertEqual(result["graphics"]["methods_by_bank"],AUTO_BANK_METHODS)
            self.assertEqual(result["graphics"]["method_counts"],{"scale2x":1,"soft":1})
            _,outix,outrgba,outpal=read_spr(result["output_spr"])
            self.assertEqual(outpal,palette)
            self.assertEqual(outix[0],filter_frame("indexed",24,24,ix,palette,"scale2x"))
            self.assertEqual(outrgba[0],filter_frame("rgba",24,24,rgba,palette,"soft"))
            for anchored,rgba_bank in ((False,False),(True,True)):
                spr,act,_,_=make_pair(root,anchored=anchored,raw_type=int(rgba_bank),rgba=rgba_bank)
                before=(spr.read_bytes(),act.read_bytes())
                data,info=parse_act(act)
                result=enhance_input_pair(spr,act,root,{"height_cm":30},
                    load_real_size_calibration(root),processing_confirmed=True,overwrite=True)
                output,output_info=parse_act(result["output_act"])
                self.assertEqual(output_info["version"],0x0203)
                self.assertEqual(output_info["anchors_present"],anchored)
                self.assertEqual(output,scale_act(data,info,22/12,raster_factor=2,
                    bank_sizes=(int(not rgba_bank),int(rgba_bank))))
                self.assertAlmostEqual(result["scaling"]["actual_visible_height_px"],22,delta=2)
                self.assertEqual(before,(spr.read_bytes(),act.read_bytes()))

    def test_confirmation_and_output_alias_protection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spr,act=pair(root)
            with self.assertRaisesRegex(ValueError,"Confirma el permiso"):
                enhance_input_pair(spr,act,root,{"height_cm":30},load_real_size_calibration(root))
            self.assertFalse((root/"RESULTADOS").exists())
            out=root/"RESULTADOS";out.mkdir()
            existing_spr,existing_act=pair(out)
            before=(existing_spr.read_bytes(),existing_act.read_bytes())
            with self.assertRaisesRegex(ValueError,"coincidir"):
                enhance_input_pair(existing_spr,existing_act,root,{"height_cm":30},
                    load_real_size_calibration(root),processing_confirmed=True,overwrite=True)
            self.assertEqual(before,(existing_spr.read_bytes(),existing_act.read_bytes()))

    def test_same_supplied_pixels_produce_same_output_regardless_of_filename(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);calibration=load_real_size_calibration(root)
            first,first_act=pair(root,"Synthetic_01")
            second,second_act=pair(root,"Template_043")
            # A local animation template can have the same basename without
            # affecting a strictly raster-only operation. Synthetic fixture.
            templates=root/"PLANTILLAS_MOB";templates.mkdir()
            pair(templates,"Template_043")
            before=(first.read_bytes(),first_act.read_bytes(),second.read_bytes(),second_act.read_bytes())
            with patch("urllib.request.urlopen",side_effect=AssertionError("no web access")), \
                 patch("socket.create_connection",side_effect=AssertionError("no network")), \
                 patch("visual_references._catalogue_identity",side_effect=AssertionError("no identity lookup")):
                a=enhance_input_pair(first,first_act,root,{"height_cm":30},calibration,processing_confirmed=True)
                b=enhance_input_pair(second,second_act,root,{"height_cm":30},calibration,processing_confirmed=True)
            for ext in ("spr","act"):
                self.assertEqual(Path(a["output_"+ext]).read_bytes(),Path(b["output_"+ext]).read_bytes())
            self.assertEqual(before,(first.read_bytes(),first_act.read_bytes(),second.read_bytes(),second_act.read_bytes()))
            self.assertTrue(a["graphics"]["source_only"])
            self.assertEqual(a["graphics"]["new_cells_created"],0)
            self.assertEqual(a["graphics"]["new_poses_created"],0)
            self.assertEqual(a["graphics"]["engine"],"direct_input_raster_filters")

    def test_graphic_engine_import_has_no_generation_dependencies(self):
        code="""import sys
import graphic_enhancer
blocked={'creator','visual_references','bulk_processor','illustration_rig',
         'illustration_preparation','procedural_creatures','template_builder','mob_builder'}
assert not blocked.intersection(sys.modules), blocked.intersection(sys.modules)
"""
        result=subprocess.run([sys.executable,"-c",code],cwd=ROOT/"src",
                              capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_invalid_ref_and_texture_limits_preserve_previous_result(self):
        for failure in ("reference","dimension","rle"):
            with self.subTest(failure=failure),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);spr,act=pair(root);out=root/"RESULTADOS";out.mkdir()
                for path in (spr,act):(out/path.name).write_bytes(b"previous")
                if failure=="reference":
                    data,info=parse_act(act);data=bytearray(data)
                    struct.pack_into("<i",data,info["frames"][-1]["layers"][0]+8,123)
                    act.write_bytes(data)
                else:
                    dim=129 if failure=="dimension" else 128
                    write_spr(spr,0x0201,[(dim,dim,bytes([1])*dim*dim)],[],art()[2])
                    act.write_bytes(_build_act([[0]],[(dim,dim)]))
                with self.assertRaises(ValueError):
                    enhance_input_pair(spr,act,root,{"height_cm":30},load_real_size_calibration(root),
                                          processing_confirmed=True,overwrite=True)
                for path in (spr,act):self.assertEqual((out/path.name).read_bytes(),b"previous")

    def test_batch_all_valid_inputs_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spr,act=pair(root);other,other_act=pair(root,"Local_Input_02")
            settings={"sizes":{spr.stem:{"height_cm":30},other.stem:{"height_cm":110}},
                      "calibration":load_real_size_calibration(root)}
            report=enhance_input_batch([(spr,act),(other,other_act),(root/"Missing.spr",None)],root,
                    settings,processing_confirmed=True)
            self.assertEqual(report["graphics_enhanced"],2)
            self.assertEqual(report["visual_review_pending"],2)
            self.assertEqual(report["reference_authorization_required"],0)
            self.assertNotIn("pendientes de referencia",format_batch_summary(report))
            self.assertEqual(report["pending_references"],[])
            self.assertEqual(len(report["errors"]),1)
            self.assertTrue((root/"RESULTADOS"/other.name).is_file())
            self.assertIn("Falta ACT",format_batch_report(report))
            # Refusing permission leaves even previous outputs intact.
            before=(root/"RESULTADOS"/other.name).read_bytes()
            denied=enhance_input_batch([(other,other_act)],root,settings,overwrite=True)
            self.assertEqual(denied["processed"],0)
            self.assertEqual(len(denied["errors"]),1)
            self.assertEqual(denied["pending_references"],[])
            self.assertEqual(before,(root/"RESULTADOS"/other.name).read_bytes())

if __name__=="__main__":unittest.main()
