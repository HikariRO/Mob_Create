import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from size_scaler import scale_pair_to_real_height
from hikariro_toolkit import parse_act, read_spr


class RealSizeScalingTests(unittest.TestCase):
    def test_scales_on_generated_baseline_and_keeps_action_timing(self):
        spr = ROOT / "tests" / "fixtures" / "Poke_001_Bulbizarre.spr"
        act = ROOT / "tests" / "fixtures" / "Poke_001_Bulbizarre.act"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = scale_pair_to_real_height(
                spr, act, root, target_height_cm=170,
                base_height_cm=170, output_name="Poke_001_Bulbizarre",
                size_info={"source":"test","height_cm":170},
            )
            self.assertAlmostEqual(result["scaling"]["factor"], 2.0, places=3)
            self.assertEqual(result["scaling"]["method"], "existing_generated_scale_relative_height")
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


if __name__ == "__main__":
    unittest.main()
