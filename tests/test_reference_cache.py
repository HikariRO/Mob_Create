import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from creator import search_web_references, fetch_static_pokemon_references, lookup_character_height


class ReferenceCacheTests(unittest.TestCase):
    def test_web_reference_manifest_is_reused_without_network_search(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "PROYECTOS" / "poke_003_florizarre" / "REFERENCIAS_WEB"
            folder.mkdir(parents=True)
            Image.new("RGBA", (8, 8), (20, 120, 40, 255)).save(folder / "cached.png")
            manifest = {
                "query": "Poke_003_Florizarre",
                "clean_name": "Florizarre",
                "search_variants": ["Florizarre walk animation sprite"],
                "source": "Wikimedia Commons",
                "reference_count": 1,
                "references": [{"file": "cached.png", "title": "Cached Venusaur", "search_term": "walk animation"}],
                "search_errors": [],
            }
            (folder / "REFERENCIAS_WEB.json").write_text(json.dumps(manifest), encoding="utf-8")
            with patch("creator.get_json", side_effect=AssertionError("network should not be called")):
                result = search_web_references(
                    "Poke_003_Florizarre", root, manifest_name="REFERENCIAS_WEB.json")
            self.assertEqual(result["reference_count"], 1)
            self.assertEqual(result["references"][0]["file"], "cached.png")

    def test_pokemon_static_assets_are_reused_without_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "PROYECTOS" / "poke_003_florizarre" / "REFERENCIAS_WEB"
            folder.mkdir(parents=True)
            Image.new("RGBA", (8, 8), (20, 120, 40, 255)).save(folder / "pokemon_showdown.gif")
            manifest = {
                "query": "Poke_003_Florizarre", "canonical_name": "venusaur", "pokemon_id": 3,
                "references": [{"file": "pokemon_showdown.gif", "mime": "image/gif"}],
            }
            (folder / "REFERENCIAS.json").write_text(json.dumps(manifest), encoding="utf-8")
            with patch("creator.download", side_effect=AssertionError("download should not be called")):
                result = fetch_static_pokemon_references("Poke_003_Florizarre", root)
            self.assertEqual(result["reference_count"], 1)
            self.assertEqual(result["references"][0]["file"], "pokemon_showdown.gif")

    def test_cached_height_is_reused_without_api_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "PROYECTOS" / "poke_003_florizarre"
            folder.mkdir(parents=True)
            cached = {
                "query": "Poke_003_Florizarre", "height_cm": 200, "source": "PokeAPI",
                "result": {"height_cm": 200, "source": "PokeAPI", "source_url": "https://pokeapi.co/"},
            }
            (folder / "ALTURA_FISICA.json").write_text(json.dumps(cached), encoding="utf-8")
            with patch("creator.get_json", side_effect=AssertionError("API should not be called")):
                result = lookup_character_height("Poke_003_Florizarre", root=root)
            self.assertEqual(result["height_cm"], 200)


    def test_wikimedia_animated_gif_uses_original_url_not_thumbnail(self):
        import io
        from unittest.mock import patch
        from creator import search_web_references
        frame_a = Image.new("RGBA", (12, 12), (255, 0, 0, 255))
        frame_b = Image.new("RGBA", (12, 12), (0, 255, 0, 255))
        buffer = io.BytesIO()
        frame_a.save(buffer, format="GIF", save_all=True, append_images=[frame_b], duration=100, loop=0)
        gif_bytes = buffer.getvalue()
        payload = {"query": {"pages": [{
            "title": "File:Creature walk.gif",
            "imageinfo": [{
                "mime": "image/gif",
                "thumburl": "https://thumb.example/flattened.gif",
                "url": "https://original.example/creature-walk.gif",
                "descriptionurl": "https://commons.wikimedia.org/wiki/File:Creature_walk.gif",
                "extmetadata": {},
            }],
        }]}}
        with tempfile.TemporaryDirectory() as tmp:
            with patch("creator.get_json", return_value=payload):
                def fake_download(url, path):
                    self.assertEqual(url, "https://original.example/creature-walk.gif")
                    Path(path).write_bytes(gif_bytes)
                with patch("creator.download", side_effect=fake_download):
                    result = search_web_references("Creature", Path(tmp), limit=1, manifest_name="REFERENCIAS_WEB.json")
            self.assertEqual(result["reference_count"], 1)
            with Image.open(Path(result["reference_folder"]) / result["references"][0]["file"]) as image:
                self.assertEqual(image.n_frames, 2)



if __name__ == "__main__":
    unittest.main()
