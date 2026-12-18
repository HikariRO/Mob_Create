import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mob_builder import create_from_pngs
from hikariro_toolkit import read_spr, parse_act


class StandaloneMobBuilderTests(unittest.TestCase):
    def _frames(self, folder, count=3):
        folder.mkdir(parents=True, exist_ok=True)
        for i in range(count):
            image = Image.new("RGBA", (32 + i, 40), (0, 0, 0, 0))
            for y in range(8, 32):
                for x in range(8, 24):
                    image.putpixel((x, y), (30 + i * 40, 160, 70, 255))
            image.save(folder / f"frame_{i:03d}.png")

    def test_create_spr_act_without_any_template(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = root / "new_frames"
            self._frames(frames, 3)
            result = create_from_pngs(frames, root, "TEST_NEW_MOB")
            output = root / "RESULTADOS"
            spr = output / "TEST_NEW_MOB.spr"
            act = output / "TEST_NEW_MOB.act"
            self.assertTrue(spr.is_file())
            self.assertTrue(act.is_file())
            self.assertTrue((output / "TEST_NEW_MOB_VALIDACION.json").is_file())
            self.assertTrue(result["created_without_template"])
            version, indexed, rgba, _ = read_spr(spr)
            self.assertEqual(version, 0x0200)
            self.assertEqual(len(indexed), 3)
            self.assertEqual(len(rgba), 0)
            self.assertTrue(all(any(pixels) for _, _, pixels in indexed))
            _, info = parse_act(act)
            self.assertEqual(info["actions"], 40)
            self.assertEqual(len(info["frames"]), 120)

    def test_single_reference_image_creates_valid_standalone_pair(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = root / "reference"
            self._frames(frames, 1)
            result = create_from_pngs(frames, root, "ONE_IMAGE")
            self.assertEqual(result["indexed_sprites"], 1)
            self.assertEqual(result["rgba_sprites"], 0)
            _, info = parse_act(root / "RESULTADOS" / "ONE_IMAGE.act")
            self.assertEqual(info["actions"], 40)
            self.assertEqual(len(info["frames"]), 40)

    def test_existing_output_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = root / "frames"
            self._frames(frames, 1)
            result = create_from_pngs(frames, root, "KEEP_ME")
            out = root / "RESULTADOS" / "KEEP_ME.spr"
            before = hashlib.sha256(out.read_bytes()).hexdigest()
            with self.assertRaises(FileExistsError):
                create_from_pngs(frames, root, "KEEP_ME")
            self.assertEqual(hashlib.sha256(out.read_bytes()).hexdigest(), before)

    def test_empty_png_folder_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = root / "empty"
            frames.mkdir()
            with self.assertRaisesRegex(ValueError, "no contiene archivos PNG"):
                create_from_pngs(frames, root, "EMPTY")


if __name__ == "__main__":
    unittest.main()
