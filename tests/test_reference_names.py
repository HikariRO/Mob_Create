import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from creator import _clean_mob_name, _reference_queries


class ReferenceNameTests(unittest.TestCase):
    def test_strips_poke_prefix_and_numeric_id(self):
        self.assertEqual(_clean_mob_name("Poke_004_Salameche"), "Salameche")

    def test_adds_canonical_pokemon_alias(self):
        queries = _reference_queries("Poke_004_Salameche")
        self.assertIn("Salameche", queries)
        self.assertIn("Charmander", queries)
        self.assertIn("Charmander Pokemon", queries)
        self.assertIn("Charmander Ragnarok Online", queries)

    def test_preserves_normal_ragnarok_mob_name(self):
        self.assertEqual(_clean_mob_name("Mob_001_Poring"), "Poring")
        self.assertIn("Poring Ragnarok Online", _reference_queries("Mob_001_Poring"))


if __name__ == "__main__":
    unittest.main()
