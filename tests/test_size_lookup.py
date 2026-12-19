import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from creator import lookup_character_height


class CharacterHeightLookupTests(unittest.TestCase):
    def test_pokemon_height_uses_pokeapi_without_sprite_reference(self):
        with patch("creator.get_json", return_value={"height": 20}) as get_json:
            result = lookup_character_height("Poke_003_Florizarre")
        self.assertEqual(result["height_cm"], 200)
        self.assertEqual(result["source"], "PokeAPI")
        self.assertIn("/pokemon/3/", get_json.call_args.args[0])

    def test_wikidata_height_is_used_only_with_matching_label_and_metric_unit(self):
        def fake_json(url):
            if "wbsearchentities" in url:
                return {"search": [{"id": "Q123", "label": "Deep Sea Sedora"}]}
            return {"entities": {"Q123": {"claims": {"P2048": [{
                "mainsnak": {"datavalue": {"value": {
                    "amount": "+1.28", "unit": "http://www.wikidata.org/entity/Q11573"
                }}}
            }]}}}}
        with patch("creator.get_json", side_effect=fake_json):
            result = lookup_character_height("Deep Sea Sedora")
        self.assertEqual(result["height_cm"], 128)
        self.assertEqual(result["source"], "Wikidata")

    def test_known_project_estimate_is_labeled_as_estimate(self):
        with patch("creator.get_json", side_effect=RuntimeError("offline")):
            result = lookup_character_height("Deep Sea Sedora")
        self.assertEqual(result["height_cm"], 128)
        self.assertEqual(result["source"], "project_estimate")
        self.assertIn("uncertainty", result)


if __name__ == "__main__":
    unittest.main()
