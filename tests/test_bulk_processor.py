import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bulk_processor import _extract_act_sequences, _create_procedural_missing_actions
from PIL import Image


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

    def test_procedural_fallback_creates_missing_action_cycles_without_overwriting_native(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "ANIMACIONES"
            for direction in range(8):
                folder = root / "idle" / str(direction)
                folder.mkdir(parents=True)
                Image.new("RGBA", (24, 32), (80, 140, 210, 255)).save(folder / "idle.png")
            native = root / "walk" / "0"
            native.mkdir(parents=True)
            native_file = native / "native.png"
            Image.new("RGBA", (24, 32), (10, 200, 30, 255)).save(native_file)
            generated = _create_procedural_missing_actions(root)
            self.assertEqual(len(generated), 31)
            self.assertTrue(native_file.is_file())
            self.assertEqual(len(list((root / "attack" / "0").glob("*.png"))), 4)
            self.assertEqual(len(list((root / "death" / "7").glob("*.png"))), 4)


if __name__ == "__main__":
    unittest.main()
