import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bulk_processor import _extract_act_sequences


class BulkProcessorTests(unittest.TestCase):
    def test_extracts_real_act_frames_into_action_and_direction_folders(self):
        spr = ROOT / "tests" / "fixtures" / "Poke_001_Bulbizarre.spr"
        act = ROOT / "tests" / "fixtures" / "Poke_001_Bulbizarre.act"
        with tempfile.TemporaryDirectory() as tmp:
            report = _extract_act_sequences(spr, act, Path(tmp) / "ANIMACIONES")
            self.assertGreater(report["extracted_frames"], 0)
            self.assertEqual(report["source_actions"], 40)
            self.assertTrue(any((Path(tmp) / "ANIMACIONES").glob("*/[0-7]/*.png")))
            self.assertTrue(any(report["frames_by_group"].values()))


if __name__ == "__main__":
    unittest.main()
