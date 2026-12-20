import sys
import json
import struct
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from size_scaler import (scale_pair_to_real_height, measure_visible_height,
                         load_real_size_calibration, calibrated_visual_height, _scale_indexed_frame, DEFAULT_REFERENCE_VISIBLE_HEIGHT_PX)
from hikariro_toolkit import parse_act, read_spr, scale_act, write_spr
from mob_builder import _build_act


class RealSizeScalingTests(unittest.TestCase):
    def test_scales_on_global_calibration_and_keeps_action_timing(self):
        spr = ROOT / "tests" / "fixtures" / "Poke_001_Bulbizarre.spr"
        act = ROOT / "tests" / "fixtures" / "Poke_001_Bulbizarre.act"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = scale_pair_to_real_height(
                spr, act, root, target_height_cm=170,
                output_name="Poke_001_Bulbizarre",
                size_info={"source":"test","height_cm":170},
            )
            scaling = result["scaling"]
            target = calibrated_visual_height(170, load_real_size_calibration(root))
            self.assertAlmostEqual(scaling["factor"], target / scaling["source_visible_height_px"], places=5)
            self.assertAlmostEqual(scaling["target_visible_height_px"], target)
            self.assertAlmostEqual(scaling["actual_visible_height_px"], target, delta=2)
            self.assertEqual(result["scaling"]["method"], "linear_visual_calibration_safe_spr_act_scaling")
            self.assertEqual(result["scaling"]["size_lookup"]["source"], "test")
            output_spr = root / "RESULTADOS" / "Poke_001_Bulbizarre.spr"
            output_act = root / "RESULTADOS" / "Poke_001_Bulbizarre.act"
            self.assertTrue(output_spr.is_file())
            self.assertTrue(output_act.is_file())
            source_data, source_info = parse_act(act)
            output_data, output_info = parse_act(output_act)
            self.assertEqual(source_info["actions"], output_info["actions"])
            self.assertEqual(len(source_info["frames"]), len(output_info["frames"]))
            _, source_indexed, source_rgba, _ = read_spr(spr)
            _, output_indexed, output_rgba, _ = read_spr(output_spr)
            self.assertEqual(len(source_indexed), len(output_indexed))
            self.assertEqual(len(source_rgba), len(output_rgba))
            self.assertEqual(output_indexed, [_scale_indexed_frame(w,h,pix,2) for w,h,pix in source_indexed])
            self.assertEqual(scaling["spr_raster_factor"], 2.0)
            for original, scaled in zip(source_info["frames"], output_info["frames"]):
                for old, new in zip(original["layers"], scaled["layers"]):
                    self.assertEqual(source_data[old+8:old+20], output_data[new+8:new+20])
                    self.assertEqual(source_data[old+28:old+source_info["layer_size"]], output_data[new+28:new+output_info["layer_size"]])
                    for old_v, new_v in zip(struct.unpack_from("<ff",source_data,old+20),
                                              struct.unpack_from("<ff",output_data,new+20)):
                        self.assertAlmostEqual(new_v, old_v * scaling["act_layer_factor"], places=5)
                    for old_v,new_v in zip(struct.unpack_from("<ii",source_data,old),
                                            struct.unpack_from("<ii",output_data,new)):
                        self.assertAlmostEqual(new_v, old_v * scaling["factor"], delta=0.51)
            source_intervals = [
                source_data[source_info["intervals_off"] + i * 4:source_info["intervals_off"] + (i + 1) * 4]
                for i in range(source_info["actions"])
            ]
            output_intervals = [
                output_data[output_info["intervals_off"] + i * 4:output_info["intervals_off"] + (i + 1) * 4]
                for i in range(output_info["actions"])
            ]
            self.assertEqual(source_intervals, output_intervals)
            self.assertTrue((root / "PROYECTOS" / "Poke_001_Bulbizarre" / "ESCALADO_TAMANO_REAL.json").is_file())

    def test_rattata_reference_matches_tarou_and_uses_global_line(self):
        spr=ROOT/"PLANTILLAS_MOB"/"tarou.spr"
        _,indexed,rgba,_=read_spr(spr)
        act_data,act_info=parse_act(spr.with_suffix(".act"))
        height=measure_visible_height(indexed,rgba,act_data,act_info)
        self.assertEqual(height,22.0)
        calibration=load_real_size_calibration(ROOT)
        self.assertAlmostEqual(calibrated_visual_height(30,calibration),height)
        self.assertAlmostEqual(calibration["reference_visible_height_px"],DEFAULT_REFERENCE_VISIBLE_HEIGHT_PX)
        self.assertLess(calibrated_visual_height(20,calibration),height)

    def test_upper_reference_matches_existing_c_raydric(self):
        spr = ROOT / "PLANTILLAS_MOB" / "c_raydric.spr"
        _, indexed, rgba, _ = read_spr(spr)
        act_data, act_info = parse_act(spr.with_suffix(".act"))
        self.assertEqual(measure_visible_height(indexed, rgba, act_data, act_info), 164.125)
        self.assertEqual(load_real_size_calibration(ROOT)["reference_max_visible_height_px"], 164.125)

    def test_interpolation_preserves_order_and_uniform_differences(self):
        calibration = load_real_size_calibration(ROOT)
        self.assertEqual(calibrated_visual_height(20, calibration), DEFAULT_REFERENCE_VISIBLE_HEIGHT_PX)
        self.assertEqual(calibrated_visual_height(880, calibration), 164.125)
        self.assertAlmostEqual(calibrated_visual_height(450, calibration), (DEFAULT_REFERENCE_VISIBLE_HEIGHT_PX + 164.125) / 2)
        self.assertAlmostEqual(calibrated_visual_height(300, calibration) - calibrated_visual_height(200, calibration),
                               calibrated_visual_height(800, calibration) - calibrated_visual_height(700, calibration))

    def test_different_source_silhouettes_use_one_proportional_scale(self):
        examples = [
            ("Poke_050_Taupiqueur", 20),
            ("Poke_021_Piafabec", 30),
            ("Poke_019_Rattata", 30),
            ("Poke_039_Rondoudou", 50),
            ("Poke_007_Carapuce", 50),
            ("Poke_004_Salameche", 60),
            ("Poke_017_Roucoups", 110),
            ("Poke_130_Leviator", 650),
            ("Poke_095_Onix", 880),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, cm in examples:
                with self.subTest(name=name):
                    spr = ROOT / "ENTRADA" / (name + ".spr")
                    act = spr.with_suffix(".act")
                    source_data = (spr.read_bytes(), act.read_bytes())
                    result = scale_pair_to_real_height(spr, act, root, cm)
                    scaling = result["scaling"]
                    expected = calibrated_visual_height(cm, load_real_size_calibration(root))
                    self.assertAlmostEqual(scaling["target_visible_height_px"], expected)
                    self.assertAlmostEqual(scaling["actual_visible_height_px"], expected, delta=2)
                    self.assertEqual(scaling["spr_dimensions_after"], [(100,100)])
                    self.assertEqual(scaling["spr_raster_factor"], 2.0)
                    self.assertEqual((spr.read_bytes(), act.read_bytes()), source_data)
            # Ejecutar la misma pareja por separado (incluso sin otros mobs).
            name, cm = examples[1]
            spr = ROOT / "ENTRADA" / (name + ".spr")
            with tempfile.TemporaryDirectory() as single:
                scale_pair_to_real_height(spr, spr.with_suffix(".act"), Path(single), cm)
                for ext in (".spr", ".act"):
                    self.assertEqual((root / "RESULTADOS" / (name+ext)).read_bytes(),
                                     (Path(single) / "RESULTADOS" / (name+ext)).read_bytes())

    def test_smaller_mob_requires_global_recalibration(self):
        spr = ROOT / "tests" / "fixtures" / "Poke_001_Bulbizarre.spr"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(ValueError, "referencia global"):
                scale_pair_to_real_height(spr, spr.with_suffix(".act"), root, 10)
            self.assertFalse((root / "RESULTADOS").exists())
            (root / "ESCALA_TAMANO_REAL.json").write_text(json.dumps({
                "reference_min_height_cm": 10, "reference_visible_height_px": 26.5,
                "reference_max_height_cm": 880, "reference_max_visible_height_px": 164.125
            }), encoding="utf-8")
            result = scale_pair_to_real_height(spr, spr.with_suffix(".act"), root, 10)
            self.assertEqual(result["scaling"]["target_visible_height_px"], 26.5)

    def test_measurement_ignores_padding_and_respects_act_layers(self):
        # Capa indexada: 2 px de altura visible en un lienzo de 10x10.
        indexed = [(10, 10, bytes(40) + bytes([1])*20 + bytes(40))]
        # Capa RGBA: 3 px visibles en un lienzo de 8x8; RGB no cuenta.
        rgba = [(8, 8, bytes([255,0,0,0])*24 + bytes([0,0,0,255])*24 + bytes([255,0,0,0])*16)]
        layer = lambda y, typ, sy, alpha=255: struct.pack(
            "<iiiI4Bffiiii", 0,y,0,0,255,255,255,alpha,1.0,sy,0,typ,0,0)
        data = layer(0,0,2.0) + layer(5,1,1.0) + layer(100,0,1.0,alpha=0)
        info = {"layer_size":44, "frames":[{"action":0,"layers":[0,44,88]}]}
        # Primera capa ocupa [-2, 2], segunda ocupa [4, 7].
        self.assertEqual(measure_visible_height(indexed, rgba, data, info), 9)

    def test_outside_maximum_needs_global_recalibration(self):
        spr = ROOT / "tests" / "fixtures" / "Poke_001_Bulbizarre.spr"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(ValueError, "referencia global"):
                scale_pair_to_real_height(spr, spr.with_suffix(".act"), root, 900)
            self.assertFalse((root / "RESULTADOS").exists())

    def test_act_25_dimensions_track_texture_while_geometry_tracks_visual_scale(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spr = root / "synthetic.spr"
            act = spr.with_suffix(".act")
            write_spr(spr, 0x0200, [(60,40,bytes([1])*2400)], [], bytes(1024))
            act.write_bytes(_build_act([[0]], [(60,40)]))
            result = scale_pair_to_real_height(spr, act, root, 880)
            scaling = result["scaling"]
            out, info = parse_act(result["output_act"])
            layer = info["frames"][0]["layers"][0]
            self.assertEqual(struct.unpack_from("<ii",out,layer+36),(120,80))
            self.assertEqual(struct.unpack_from("<ii",out,layer),(0,round(-20*scaling["factor"])))
            self.assertAlmostEqual(struct.unpack_from("<f",out,layer+20)[0],scaling["factor"]/2,places=5)
            self.assertAlmostEqual(scaling["actual_visible_height_px"],164.125,delta=1)

    def test_rle_overflow_keeps_original_texture_and_adjusts_act(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spr = root / "synthetic.spr"
            act = spr.with_suffix(".act")
            # Una celda 128x128 completamente opaca necesitaría 65536
            # bytes RLE al duplicarse, superior al uint16 de SPR 2.1.
            write_spr(spr, 0x0201, [(128,128,bytes([1])*16384)], [], bytes(1024))
            act.write_bytes(_build_act([[0]],[(128,128)]))
            result = scale_pair_to_real_height(spr, act, root, 880)
            scaling = result["scaling"]
            self.assertEqual(scaling["spr_raster_factor"], 1.0)
            self.assertEqual(scaling["spr_dimensions_after"], [(128,128)])
            self.assertEqual(Path(result["output_spr"]).read_bytes(),spr.read_bytes())
            self.assertAlmostEqual(scaling["actual_visible_height_px"],164.125,delta=1)

    def test_large_existing_texture_is_not_enlarged_or_reduced(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spr = root / "synthetic.spr"
            act = spr.with_suffix(".act")
            write_spr(spr,0x0200,[(160,160,bytes([1])*25600)],[],bytes(1024))
            act.write_bytes(_build_act([[0]],[(160,160)]))
            result=scale_pair_to_real_height(spr,act,root,20)
            self.assertEqual(result["scaling"]["spr_dimensions_after"],[(160,160)])
            self.assertEqual(Path(result["output_spr"]).read_bytes(),spr.read_bytes())
            self.assertAlmostEqual(result["scaling"]["actual_visible_height_px"],DEFAULT_REFERENCE_VISIBLE_HEIGHT_PX,delta=1)


if __name__ == "__main__":
    unittest.main()
