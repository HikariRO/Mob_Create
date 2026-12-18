import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mob_builder import create_from_template, discover_templates
from hikariro_toolkit import read_spr, parse_act


class TemplateMobBuilderTests(unittest.TestCase):
    def setUp(self):
        fixture = ROOT / "tests" / "fixtures"
        self.spr = fixture / "Poke_001_Bulbizarre.spr"
        self.act = fixture / "Poke_001_Bulbizarre.act"

    def _frames(self, folder, count=8):
        folder.mkdir(parents=True, exist_ok=True)
        for i in range(count):
            image = Image.new("RGBA", (32, 40), (0, 0, 0, 0))
            for y in range(8, 32):
                for x in range(8, 24):
                    image.putpixel((x, y), (30 + i * 10, 160, 70, 255))
            image.save(folder / f"frame_{i:03d}.png")

    def test_create_new_mob_preserves_template_and_exports_pair(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = root / "new_frames"
            self._frames(frames)
            before_spr = hashlib.sha256(self.spr.read_bytes()).hexdigest()
            before_act = hashlib.sha256(self.act.read_bytes()).hexdigest()

            result = create_from_template(
                self.spr, self.act, frames, root, "TEST_NEW_MOB"
            )

            output = root / "RESULTADOS"
            out_spr = output / "TEST_NEW_MOB.spr"
            out_act = output / "TEST_NEW_MOB.act"
            self.assertTrue(out_spr.is_file())
            self.assertTrue(out_act.is_file())
            self.assertTrue((output / "TEST_NEW_MOB_VALIDACION.json").is_file())
            self.assertTrue(result["original_template_untouched"])

            version, indexed, rgba, _ = read_spr(out_spr)
            _, act_info = parse_act(out_act)
            self.assertEqual(len(indexed), 8)
            self.assertEqual(len(rgba), 0)
            self.assertEqual(act_info["actions"], 40)
            self.assertEqual(len(act_info["frames"]), 560)
            self.assertEqual(hashlib.sha256(self.spr.read_bytes()).hexdigest(), before_spr)
            self.assertEqual(hashlib.sha256(self.act.read_bytes()).hexdigest(), before_act)

    def test_wrong_png_count_stops_before_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = root / "frames"
            self._frames(frames, count=7)
            with self.assertRaisesRegex(ValueError, "necesita 8 PNG"):
                create_from_template(self.spr, self.act, frames, root, "BAD_COUNT")
            self.assertFalse((root / "RESULTADOS" / "BAD_COUNT.spr").exists())

    def test_existing_output_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = root / "frames"
            self._frames(frames)
            output = root / "RESULTADOS"
            output.mkdir()
            existing = output / "KEEP_ME.spr"
            existing.write_bytes(b"original-output")
            with self.assertRaises(FileExistsError):
                create_from_template(self.spr, self.act, frames, root, "KEEP_ME")
            self.assertEqual(existing.read_bytes(), b"original-output")


if __name__ == "__main__":
    unittest.main()
