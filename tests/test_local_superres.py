"""Modelos reales y arte original sintético, sin solicitudes de red."""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from local_superres import (MODEL_DIR, _load_pixel, learned_indices, _smooth,
                           _select_network, _neural_rgb, prepare_local_ai)
from graphic_enhancer import enhance_input_pair, enhance_input_batch
from hikariro_toolkit import read_spr, write_spr, parse_act, scale_act
from size_scaler import load_real_size_calibration
from processing_report import format_batch_report
from benchmark_graphics import original_cases, PALETTE
from test_hd_references import make_act, original_pair, register


def build(root, kind, size, version):
    case = next(a for name,k,a in original_cases() if k==kind)
    a = np.asarray(Image.fromarray(case).resize((size,size),Image.Resampling.NEAREST))
    b = a[:,::-1].copy()
    bank = [(size,size,im.tobytes()) for im in (a,b)]
    spr = root/"Original_Test.spr"
    write_spr(spr,0x201,bank if kind=="indexed" else [],bank if kind=="rgba" else [],PALETTE)
    act = spr.with_suffix(".act")
    act.write_bytes(make_act(version,int(kind=="rgba")))
    return spr,act,bank


class LocalAITests(unittest.TestCase):
    def install(self, root):
        shutil.copytree(ROOT/MODEL_DIR, root/MODEL_DIR)

    def test_learned_model_independent_color_indices_and_exact_alpha(self):
        model = _load_pixel(ROOT/MODEL_DIR/"pixel_shape_model.npz")
        alpha = np.full(256,255,np.uint8);alpha[0]=0;alpha[7]=127
        case=next(a for n,k,a in original_cases() if k=="indexed")
        for f in (2,4):
            a=np.asarray(Image.fromarray(case).resize((48//f,48//f),Image.Resampling.NEAREST))
            enhanced=learned_indices(a,f,model,alpha)
            near=np.repeat(np.repeat(a,f,0),f,1)
            self.assertTrue(set(enhanced.ravel())<=set(a.ravel()))
            np.testing.assert_array_equal(alpha[enhanced],alpha[near])
            perm=np.arange(256,dtype=np.uint8);perm[1:7]=perm[1:7][::-1]
            np.testing.assert_array_equal(learned_indices(perm[a],f,model,alpha),perm[enhanced])

    def test_real_pixel_model_full_export_exact_act(self):
        for size, version in ((12,0x203),(24,0x205)):
            with self.subTest(size=size),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);self.install(root);spr,act,bank=build(root,"indexed",size,version)
                before=(spr.read_bytes(),act.read_bytes())
                with patch("urllib.request.urlopen",side_effect=AssertionError("network")),patch("socket.create_connection",side_effect=AssertionError("network")):
                    report=enhance_input_pair(spr,act,root,{"height_cm":30},load_real_size_calibration(root),processing_confirmed=True)
                gfx=report["graphics"];scale=report["scaling"]
                self.assertEqual(gfx["local_ai"]["status"],"used",gfx)
                self.assertEqual(gfx["local_ai"]["backend"],"CPU")
                self.assertEqual(gfx["new_cells_created"],0)
                self.assertEqual((report["act_actions"],report["act_frames"]),(40,100))
                self.assertEqual(before,(spr.read_bytes(),act.read_bytes()))
                _,idx,rgba,pal=read_spr(report["output_spr"])
                self.assertEqual((len(idx),len(rgba),pal),(2,0,PALETTE))
                f=4 if size==12 else 2
                self.assertEqual(scale["spr_raster_factor"],f)
                data,info=parse_act(act)
                self.assertEqual(Path(report["output_act"]).read_bytes(),scale_act(data,info,scale["target_visible_height_px"]/scale["source_visible_height_px"],raster_factor=f,bank_sizes=(2,0)))
                self.assertAlmostEqual(scale["actual_visible_height_px"],22,delta=2)
                for (_,_,raw), (w,h,pix) in zip(bank,idx):
                    a=np.frombuffer(raw,np.uint8).reshape(size,size)
                    self.assertEqual((w,h),(size*f,size*f))
                    np.testing.assert_array_equal(np.frombuffer(pix,np.uint8).reshape(h,w)==0,np.repeat(np.repeat(a,f,0),f,1)==0)

    def test_real_espcn_export_and_alpha(self):
        import cv2
        if not hasattr(cv2,"dnn_superres"):
            self.skipTest("OpenCV contrib no instalado")
        for size in (12,24):
            with self.subTest(size=size),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);self.install(root);spr,act,bank=build(root,"rgba",size,0x203)
                report=enhance_input_pair(spr,act,root,{"height_cm":30},load_real_size_calibration(root),processing_confirmed=True)
                gfx=report["graphics"];scale=report["scaling"]
                self.assertEqual(gfx["local_ai"]["status"],"used",gfx)
                self.assertEqual(gfx["local_ai"]["model"],"espcn")
                self.assertTrue(gfx["local_ai"]["hardware_trials"][0]["valid"])
                f=4 if size==12 else 2
                _,idx,rgba,pal=read_spr(report["output_spr"])
                self.assertEqual((len(idx),len(rgba)),(0,2))
                self.assertEqual(scale["spr_raster_factor"],f)
                self.assertAlmostEqual(scale["actual_visible_height_px"],22,delta=2)
                for (_,_,raw),(w,h,pix) in zip(bank,rgba):
                    a=np.frombuffer(raw,np.uint8).reshape(size,size,4)
                    b=np.frombuffer(pix,np.uint8).reshape(h,w,4)
                    np.testing.assert_array_equal(b[:,:,3],np.repeat(np.repeat(a[:,:,3],f,0),f,1))
                data,info=parse_act(act)
                self.assertEqual(Path(report["output_act"]).read_bytes(),scale_act(data,info,scale["target_visible_height_px"]/scale["source_visible_height_px"],raster_factor=f,bank_sizes=(0,2)))

    def test_missing_and_corrupt_weights_fallback_without_overwriting_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);spr,act,bank=build(root,"indexed",12,0x203)
            calibration=load_real_size_calibration(root)
            a=enhance_input_pair(spr,act,root,{"height_cm":30},calibration,processing_confirmed=True)
            self.assertEqual(a["graphics"]["local_ai"]["status"],"fallback")
            self.install(root);(root/MODEL_DIR/"pixel_shape_model.npz").write_bytes(b"bad")
            b=enhance_input_pair(spr,act,root,{"height_cm":30},calibration,processing_confirmed=True,overwrite=True)
            self.assertIn("no verificados",b["graphics"]["local_ai"]["reason"])
            self.assertEqual(b["scaling"]["spr_raster_factor"],2)

    def test_fail_inference_and_hardware_memory_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.install(root);spr,act,_=build(root,"rgba",24,0x203)
            with patch("local_superres._select_network",side_effect=RuntimeError("driver no operativo")):
                _,report=prepare_local_ai(spr,root)
                self.assertEqual(report["status"],"fallback")
                self.assertIn("driver no operativo",report["reason"])
            with patch("local_superres._available_memory",return_value=1):
                _,report=prepare_local_ai(spr,root)
                self.assertEqual(report["status"],"fallback")
                self.assertIn("Memoria insuficiente",report["reason"])

    def test_hd_priority_and_batch_reporting(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);self.install(root);spr,act,images=original_pair(root)
            register(root,spr,images)
            spr2,act2,_=build(root,"indexed",12,0x203)
            settings={"sizes":{s.stem:{"height_cm":30} for s in (spr,spr2)},"calibration":load_real_size_calibration(root)}
            batch=enhance_input_batch([(spr,act),(spr2,act2)],root,settings,processing_confirmed=True)
            self.assertEqual(batch["errors"],[])
            self.assertEqual(batch["hd_reference_used"],1)
            self.assertEqual(batch["local_ai_used"],1)
            self.assertIn("1 con IA local; 0 solo filtros",format_batch_report(batch))
            self.assertEqual(batch["results"][0]["graphics"]["local_ai"]["status"],"not_requested")

if __name__=="__main__":
    unittest.main()
