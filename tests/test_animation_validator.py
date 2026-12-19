import sys
import tempfile
import unittest
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from mob_builder import create_from_pngs
from animation_validator import analyze_pair


class AnimationValidatorTests(unittest.TestCase):
    def test_detects_static_actions_in_generated_placeholder_act(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            frames = root / "frames"
            frames.mkdir()
            Image.new("RGBA", (16, 16), (255, 0, 0, 255)).save(frames / "frame_000.png")
            Image.new("RGBA", (16, 16), (0, 255, 0, 255)).save(frames / "frame_001.png")
            create_from_pngs(frames, root, "STATIC_TEST")
            report = analyze_pair(
                root / "RESULTADOS" / "STATIC_TEST.spr",
                root / "RESULTADOS" / "STATIC_TEST.act",
            )
            self.assertEqual(report["action_count"], 40)
            self.assertEqual(report["animation_status"], "INCOMPLETE")
            self.assertEqual(len(report["repeated_action_sequences"]), 1)
            self.assertEqual(len(report["repeated_action_sequences"][0]), 8)
            self.assertEqual(len(report["static_actions"]), 0)
            self.assertEqual(len(report["empty_actions"]), 32)
            self.assertTrue(all(x["unique_visual_frames"] == 2 for x in report["actions"][:8]))
            self.assertTrue(all(x["empty"] for x in report["actions"][8:]))


if __name__ == "__main__":
    unittest.main()
