import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hikariro_toolkit import read_spr, parse_act


class OfficialFormatCompatibilityTests(unittest.TestCase):
    def test_official_reference_pairs_are_readable(self):
        templates = ROOT / "PLANTILLAS"
        self.assertTrue(templates.is_dir(), "Falta la carpeta PLANTILLAS")
        pairs = sorted(templates.glob("*.act"))
        self.assertGreaterEqual(len(pairs), 3)
        for act_path in pairs:
            spr_path = act_path.with_suffix(".spr")
            with self.subTest(mob=act_path.stem):
                self.assertTrue(spr_path.is_file(), f"Falta {spr_path.name}")
                spr_version, indexed, rgba, _ = read_spr(spr_path)
                self.assertEqual(spr_version, 0x0201)
                self.assertGreater(len(indexed) + len(rgba), 0)
                _, act_info = parse_act(act_path)
                self.assertIn(act_info["version"], (0x0204, 0x0205))
                self.assertGreater(act_info["actions"], 0)
                self.assertGreater(len(act_info["frames"]), 0)


if __name__ == "__main__":
    unittest.main()
