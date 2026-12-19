import sys
import json
import struct
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from size_scaler import (scale_pair_to_real_height, measure_visible_height,
                         load_real_size_calibration, _scale_indexed_frame)
from hikariro_toolkit import parse_act, read_spr, scale_act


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
            self.assertAlmostEqual(scaling["factor"], 170 * 26.5 / 20 / scaling["source_visible_height_px"], places=5)
            self.assertAlmostEqual(scaling["target_visible_height_px"], 225.25)
            self.assertAlmostEqual(scaling["actual_visible_height_px"], 225.25, delta=2)
            self.assertEqual(result["scaling"]["method"], "direct_spr_frame_scaling_preserve_act")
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

    def test_reference_matches_previous_pidgeotto(self):
        spr = ROOT / "ENTRADA" / "Poke_017_Roucoups.spr"
        act = spr.with_suffix(".act")
        _, indexed, rgba, _ = read_spr(spr)
        act_data, act_info = parse_act(act)
        old_factor = 2 * 110 / 170
        old_sprites = [_scale_indexed_frame(w, h, pix, old_factor) for w, h, pix in indexed]
        previous_height = measure_visible_height(old_sprites, rgba, scale_act(act_data, act_info, old_factor), act_info)
        self.assertEqual(previous_height, 26.5)
        self.assertEqual(load_real_size_calibration(ROOT)["reference_visible_height_px"], previous_height)

    def test_different_source_silhouettes_use_one_proportional_scale(self):
        examples = [
            ("Poke_050_Taupiqueur", 20),
            ("Poke_021_Piafabec", 30),
            ("Poke_017_Roucoups", 110),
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
                    self.assertAlmostEqual(scaling["target_visible_height_px"] / cm, 26.5 / 20)
                    self.assertAlmostEqual(scaling["actual_visible_height_px"], cm * 26.5 / 20, delta=2)
                    self.assertTrue(all(max(w,h) <= 2048 for w,h in scaling["spr_dimensions_after"]))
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
                "reference_min_height_cm": 10, "reference_visible_height_px": 26.5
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

    def test_oversize_is_rejected_without_capping(self):
        spr = ROOT / "tests" / "fixtures" / "Poke_001_Bulbizarre.spr"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaisesRegex(ValueError, "superaría 2048 px"):
                scale_pair_to_real_height(spr, spr.with_suffix(".act"), root, 3000)
            self.assertFalse((root / "RESULTADOS").exists())


if __name__ == "__main__":
    unittest.main()
