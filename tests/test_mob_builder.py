import hashlib
import sys
import struct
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
            self.assertEqual(sorted(path.suffix.lower() for path in output.iterdir()), [".act", ".spr"])
            self.assertTrue((root / "PROYECTOS" / "CREAR_TEST_NEW_MOB" / "VALIDACION_GENERACION.json").is_file())
            self.assertTrue(result["created_without_template"])
            version, indexed, rgba, _ = read_spr(spr)
            self.assertEqual(version, 0x0201)
            self.assertEqual(len(indexed), 3)
            self.assertEqual(len(rgba), 0)
            self.assertTrue(all(any(pixels) for _, _, pixels in indexed))
            _, info = parse_act(act)
            self.assertEqual(info["version"], 0x0205)
            self.assertTrue(info["anchors_present"])
            self.assertEqual(info["actions"], 40)
            self.assertEqual(len(info["frames"]), 24)
            self.assertEqual(len(info["empty_actions"]), 0) if "empty_actions" in info else None
            # ACT 2.5 layer: both scales must be 1.0 and dimensions must
            # match the indexed SPR frame (zero dimensions collapse rendering).
            act_data = act.read_bytes()
            first_layer = info["frames"][0]["layers"][0]
            scale_x, scale_y = struct.unpack_from("<ff", act_data, first_layer + 20)
            width, height = struct.unpack_from("<ii", act_data, first_layer + 36)
            self.assertEqual((scale_x, scale_y), (1.0, 1.0))
            self.assertEqual((width, height), indexed[0][:2])
            # Center the cropped PNG around the ground anchor so its lower
            # half is not hidden below the map plane in the RO client.
            layer_y = struct.unpack_from("<i", act_data, first_layer + 4)[0]
            self.assertEqual(layer_y, -(height // 2))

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
            self.assertEqual(len(info["frames"]), 8)


    def test_action_folders_build_distinct_act_sequences(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = root / "organized"
            colors = {
                "idle": (220, 30, 30, 255),
                "walk": (30, 220, 30, 255),
                "attack": (30, 30, 220, 255),
                "damage": (220, 220, 30, 255),
                "death": (220, 30, 220, 255),
            }
            for action, color in colors.items():
                folder = frames / action
                folder.mkdir(parents=True)
                Image.new("RGBA", (16, 16), color).save(folder / "frame_000.png")
            result = create_from_pngs(frames, root, "ORGANIZED")
            self.assertEqual(result["missing_action_groups"], [])
            self.assertEqual(len(result["direction_fallbacks"]), 40)
            self.assertFalse(result["animation_complete"])
            act_path = root / "RESULTADOS" / "ORGANIZED.act"
            data, info = parse_act(act_path)
            self.assertEqual(info["actions"], 40)
            first_refs = []
            for action in (0, 8, 16, 24, 32):
                layer = info["frames"][action]["layers"][0]
                first_refs.append(int.from_bytes(data[layer + 8:layer + 12], "little", signed=True))
            self.assertEqual(first_refs, [0, 1, 2, 3, 4])


    def test_eight_direction_folders_are_used_per_action(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = root / "directional"
            for action_index, action in enumerate(("idle", "walk", "attack", "damage", "death")):
                for direction in range(8):
                    folder = frames / action / str(direction)
                    folder.mkdir(parents=True)
                    color = (action_index * 40, direction * 25, 100, 255)
                    Image.new("RGBA", (12, 12), color).save(folder / "frame_001.png")
                    second = (min(255, color[0] + 15), color[1], color[2], 255)
                    Image.new("RGBA", (12, 12), second).save(folder / "frame_002.png")
            result = create_from_pngs(frames, root, "DIRECTIONAL")
            self.assertEqual(result["missing_action_groups"], [])
            self.assertEqual(result["direction_fallbacks"], [])
            self.assertTrue(result["animation_complete"])
            _, info = parse_act(root / "RESULTADOS" / "DIRECTIONAL.act")
            self.assertEqual(info["actions"], 40)
            self.assertEqual(len(info["frames"]), 80)

    def test_numeric_action_folders_preserve_variable_act_action_count_and_canvas(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = root / "actions"
            for action in range(72):
                folder = frames / f"action_{action:03d}"
                folder.mkdir(parents=True)
                for frame in range(2):
                    image = Image.new("RGBA", (64, 80), (0, 0, 0, 0))
                    x = 20 + ((action + frame) % 8)
                    for y in range(15, 65):
                        for px in range(x, x + 12):
                            image.putpixel((px, y), (action % 255, frame * 100, 90, 255))
                    image.save(folder / f"frame_{frame:03d}.png")
            result = create_from_pngs(frames, root, "SEVENTY_TWO", action_intervals=[1.25] * 72)
            self.assertEqual(result["act_actions"], 72)
            self.assertEqual(result["act_frames"], 144)
            self.assertTrue(result["animation_complete"])
            _, info = parse_act(root / "RESULTADOS" / "SEVENTY_TWO.act")
            self.assertEqual(info["actions"], 72)
            self.assertEqual(len(info["frames"]), 144)
            act_data = (root / "RESULTADOS" / "SEVENTY_TWO.act").read_bytes()
            intervals = struct.unpack_from("<72f", act_data, info["intervals_off"])
            self.assertEqual(intervals, (1.25,) * 72)
            self.assertTrue(result["preserved_canvas"])
            _, indexed, _, _ = read_spr(root / "RESULTADOS" / "SEVENTY_TWO.spr")
            self.assertTrue(all((w, h) == (64, 80) for w, h, _ in indexed))

    def test_builder_records_official_template_metadata_in_validation_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = root / "actions"
            action = frames / "action_000"
            self._frames(action, 2)
            template_info = {
                "source_actions": 1,
                "output_actions": 1,
                "source_action_frame_counts": [2],
                "action_intervals": [3.5],
            }
            result = create_from_pngs(
                frames, root, "WITH_TEMPLATE",
                action_intervals=[3.5], template_info=template_info)
            self.assertFalse(result["created_without_template"])
            self.assertTrue(result["created_with_template"])
            self.assertEqual(result["template_structure"], template_info)
            report_path = root / "PROYECTOS" / "CREAR_WITH_TEMPLATE" / "VALIDACION_GENERACION.json"
            import json
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertFalse(report["created_without_template"])
            self.assertTrue(report["created_with_template"])
            self.assertEqual(report["template_structure"], template_info)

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
