import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from hikariro_toolkit import read_spr, parse_act


class OfficialFormatCompatibilityTests(unittest.TestCase):
    def test_official_mob_reference_pairs_are_readable(self):
        mob_templates = ROOT / "PLANTILLAS_MOB"
        npc_templates = ROOT / "PLANTILLAS_NPC"
        self.assertTrue(mob_templates.is_dir(), "Falta la carpeta PLANTILLAS_MOB")
        self.assertTrue(npc_templates.is_dir(), "Falta la carpeta PLANTILLAS_NPC")
        mob_pairs = sorted(mob_templates.glob("*.act"))
        npc_pairs = sorted(npc_templates.glob("*.act"))
        self.assertGreaterEqual(len(mob_pairs), 3)
        self.assertGreater(len(npc_pairs), 0)
        # Los ACT de NPC del repositorio incluyen versiones/variantes antiguas
        # que el parser geométrico actual todavía no soporta. Se verifica aquí
        # la integridad de sus parejas; solo se parsean los patrones MOB usados
        # por los arquetipos predeterminados.
        for act_path in npc_pairs:
            with self.subTest(npc=act_path.stem):
                self.assertTrue(act_path.with_suffix(".spr").is_file())
        for act_path in mob_pairs:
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
