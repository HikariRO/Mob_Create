import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bulk_processor import _extract_act_sequences, _create_procedural_missing_actions, _prepare_new_mob_frames
from PIL import Image


class BulkProcessorTests(unittest.TestCase):
    def test_extracts_real_act_frames_into_action_and_direction_folders(self):
        spr = ROOT / "tests" / "fixtures" / "Poke_001_Bulbizarre.spr"
        act = ROOT / "tests" / "fixtures" / "Poke_001_Bulbizarre.act"
        with tempfile.TemporaryDirectory() as tmp:
            report = _extract_act_sequences(spr, act, Path(tmp) / "ANIMACIONES")
            self.assertGreater(report["extracted_frames"], 0)
            self.assertEqual(report["source_actions"], 40)
            self.assertTrue(any((Path(tmp) / "ANIMACIONES").glob("action_*/frame_*.png")))
            self.assertTrue(any(report["frames_by_action"].values()))
            self.assertEqual(len(report["frames_by_action"]), report["source_actions"])
            sizes = {Image.open(path).size for path in (Path(tmp) / "ANIMACIONES").glob("action_*/*.png")}
            self.assertEqual(len(sizes), 1)

    def test_poporing_template_keeps_all_72_actions(self):
        spr = ROOT / "PLANTILLAS" / "poporing.spr"
        act = ROOT / "PLANTILLAS" / "poporing.act"
        with tempfile.TemporaryDirectory() as tmp:
            report = _extract_act_sequences(spr, act, Path(tmp) / "ANIMACIONES")
            self.assertEqual(report["source_actions"], 72)
            self.assertEqual(len(report["frames_by_action"]), 72)
            self.assertGreater(report["extracted_frames"], 0)
            self.assertEqual(len(report["action_intervals"]), 72)
            self.assertTrue((Path(tmp) / "ANIMACIONES" / "action_071").is_dir())

    def test_missing_actions_are_not_fabricated_with_2d_transforms(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "ANIMACIONES"
            idle = root / "idle" / "0"
            idle.mkdir(parents=True)
            native = idle / "native.png"
            Image.new("RGBA", (24, 32), (80, 140, 210, 255)).save(native)
            generated = _create_procedural_missing_actions(root)
            self.assertEqual(generated, [])
            self.assertFalse((root / "walk").exists())
            self.assertFalse((root / "attack").exists())
            self.assertFalse((root / "damage").exists())
            self.assertFalse((root / "death").exists())
            self.assertTrue(native.is_file())

    def test_new_mob_preparation_builds_png_animation_folders_from_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            refs = root / "refs"
            refs.mkdir()
            image_path = refs / "reference.png"
            image = Image.new("RGBA", (48, 48), (0, 0, 0, 0))
            for x in range(12, 36):
                for y in range(8, 40):
                    image.putpixel((x, y), (220, 80, 40, 255))
            image.save(image_path)
            result = _prepare_new_mob_frames(
                {"reference_folder": str(refs), "references": [{"file": "reference.png"}]},
                root / "ANIMACIONES")
            self.assertEqual(result["idle_direction_frames"], 1)
            self.assertEqual(result["native_direction_slots"], [0])
            self.assertEqual(result["procedural_actions"], [])
            self.assertTrue((root / "ANIMACIONES" / "idle" / "0" / "reference_idle_000.png").is_file())
            self.assertFalse((root / "ANIMACIONES" / "idle" / "1").exists())
            self.assertFalse((root / "ANIMACIONES" / "walk").exists())
            self.assertFalse((root / "ANIMACIONES" / "attack").exists())

    def test_existing_mob_pipeline_extracts_original_act_and_preserves_action_count(self):
        from unittest.mock import patch
        from bulk_processor import process_all_mobs
        with tempfile.TemporaryDirectory() as tmp:
            spr = Path(tmp) / "Poporing.spr"
            act = Path(tmp) / "Poporing.act"
            spr.write_bytes(b"spr")
            act.write_bytes(b"act")
            extraction = {"source_actions": 72, "extracted_frames": 180, "empty_actions": [], "action_intervals": [4.0] * 72}
            generated = {"output_spr": "new.spr", "output_act": "new.act",
                         "animation_complete": True, "act_actions": 72, "act_frames": 180,
                         "animation_validation": {"action_count": 72, "invalid_sprite_references": []}}
            with patch("bulk_processor._extract_act_sequences", return_value=extraction) as extract:
                with patch("bulk_processor.create_from_pngs", return_value=generated) as build:
                    result = process_all_mobs([(spr, act)], Path(tmp))
            self.assertEqual(result["processed"], 1)
            self.assertEqual(extract.call_args.args[0], spr)
            self.assertEqual(extract.call_args.args[1], act)
            self.assertEqual(build.call_args.args[2], "Poporing")
            self.assertTrue(build.call_args.kwargs["overwrite"])
            self.assertEqual(result["results"][0]["source_actions_preserved"], 72)
            self.assertTrue(result["results"][0]["source_original_animation_used"])
            self.assertTrue(result["results"][0]["output_integrity"]["valid"])

    def test_existing_mob_is_incomplete_when_rebuilt_act_loses_actions_or_frames(self):
        from unittest.mock import patch
        from bulk_processor import process_all_mobs
        with tempfile.TemporaryDirectory() as tmp:
            spr = Path(tmp) / "Poporing.spr"
            act = Path(tmp) / "Poporing.act"
            spr.write_bytes(b"spr")
            act.write_bytes(b"act")
            extraction = {"source_actions": 72, "extracted_frames": 180,
                          "empty_actions": [], "action_intervals": [4.0] * 72}
            generated = {"output_spr": "new.spr", "output_act": "new.act",
                         "animation_complete": True, "act_actions": 71, "act_frames": 179,
                         "animation_validation": {"action_count": 71, "invalid_sprite_references": []}}
            with patch("bulk_processor._extract_act_sequences", return_value=extraction):
                with patch("bulk_processor.create_from_pngs", return_value=generated):
                    result = process_all_mobs([(spr, act)], Path(tmp))
            item = result["results"][0]
            self.assertFalse(item["output_integrity"]["valid"])
            self.assertEqual(len(item["output_integrity"]["issues"]), 3)
            self.assertFalse(item["animation_complete"])
            self.assertEqual(result["incomplete"], 1)
            self.assertEqual(result["errors"], [])

    def test_create_from_pngs_skips_fully_transparent_frames(self):
        from mob_builder import _load_animation_sources
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            idle = root / "idle"
            idle.mkdir()
            Image.new("RGBA", (16, 16), (0, 0, 0, 0)).save(idle / "00_empty.png")
            visible = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
            for x in range(4, 12):
                for y in range(3, 13):
                    visible.putpixel((x, y), (220, 90, 40, 255))
            visible.save(idle / "01_visible.png")
            images, sequences, meta = _load_animation_sources(root)
            self.assertEqual(len(images), 1)
            self.assertEqual(images[0].size, (8, 10))
            self.assertEqual(len(sequences), 40)
            self.assertTrue(all(index == 0 for seq in sequences for index in seq))

    def test_create_from_pngs_rejects_only_transparent_frames_with_clear_message(self):
        from mob_builder import _load_animation_sources
        with tempfile.TemporaryDirectory() as tmp:
            idle = Path(tmp) / "idle"
            idle.mkdir()
            Image.new("RGBA", (16, 16), (0, 0, 0, 0)).save(idle / "empty.png")
            with self.assertRaisesRegex(ValueError, "no contiene archivos PNG de reposo"):
                _load_animation_sources(Path(tmp))


    def test_pokemon_static_identity_resolves_salameche_by_numeric_id(self):
        from creator import pokemon_asset_identity
        self.assertEqual(pokemon_asset_identity("Poke_004_Salameche"), (4, "charmander"))
        self.assertEqual(pokemon_asset_identity("Salameche"), (4, "charmander"))

    def test_spriters_resource_parser_extracts_asset_names_and_absolute_links(self):
        from creator import _SpritersAssetParser
        parser = _SpritersAssetParser()
        parser.feed('<a href="/pc_computer/ragnarokonline/asset/127208/"><span>Flora</span></a>')
        self.assertEqual(len(parser.assets), 1)
        self.assertEqual(parser.assets[0]["name"], "Flora")
        self.assertEqual(parser.assets[0]["url"],
                         "https://www.spriters-resource.com/pc_computer/ragnarokonline/asset/127208/")

    def test_spriters_resource_catalogue_matches_exact_ro_mob_names_only(self):
        from creator import rank_spriters_resource_assets
        assets = [
            {"name": "Poring", "url": "https://www.spriters-resource.com/pc_computer/ragnarokonline/asset/1/"},
            {"name": "Poporing", "url": "https://www.spriters-resource.com/pc_computer/ragnarokonline/asset/2/"},
            {"name": "Railway Wagon", "url": "https://www.spriters-resource.com/pc_computer/ragnarokonline/asset/3/"},
        ]
        matches = rank_spriters_resource_assets("Mob_001_Poring", assets)
        self.assertEqual([item["name"] for item in matches], ["Poring"])
        self.assertEqual(matches[0]["match_score"], 100)

    def test_reference_relevance_rejects_unrelated_train_image(self):
        from bulk_processor import _reference_relevance
        self.assertGreater(_reference_relevance("Poke_004_Salameche", {"title": "Charmander sprite.png"}), 0)
        self.assertEqual(_reference_relevance("Poke_004_Salameche", {"title": "Old railway train wagon.jpg"}), 0)

    def test_reference_preparation_prefers_animated_gif_over_static_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            refs = root / "refs"
            refs.mkdir()
            frame_a = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
            frame_b = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
            for y in range(5, 27):
                for x in range(10, 22):
                    frame_a.putpixel((x, y), (230, 80, 20, 255))
                    frame_b.putpixel((min(x + 1, 21), y), (230, 80, 20, 255))
            frame_a.save(refs / "animated.gif", save_all=True, append_images=[frame_b], duration=120, loop=0, transparency=0)
            frame_a.save(refs / "static.png")
            result = _prepare_new_mob_frames(
                {"reference_folder": str(refs), "references": [
                    {"file": "static.png"}, {"file": "animated.gif"}]},
                root / "ANIMACIONES")
            self.assertEqual(result["selected_reference"], "animated.gif")
            self.assertGreaterEqual(result["source_animation_frames"], 1)


    def test_long_reference_gif_is_sampled_to_four_frames_and_ro_sized_cycles(self):
        from bulk_processor import _prepare_new_mob_frames
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            refs = root / "refs"
            refs.mkdir()
            frames = []
            for index in range(24):
                frame = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
                for x in range(8 + (index % 5), 20 + (index % 5)):
                    for y in range(6, 26):
                        frame.putpixel((x, y), (220, 80 + index, 40, 255))
                frames.append(frame)
            frames[0].save(refs / "long.gif", save_all=True, append_images=frames[1:],
                           duration=80, loop=0, disposal=2)
            result = _prepare_new_mob_frames(
                {"reference_folder": str(refs), "references": [{"file": "long.gif"}]},
                root / "ANIMACIONES")
            self.assertEqual(result["source_animation_frames_available"], 24)
            self.assertLessEqual(result["source_animation_frames"], 4)
            self.assertEqual(result["idle_direction_frames"], 4)
            self.assertEqual(result["generated_sprite_frame_estimate"], 4)
            self.assertEqual(result["native_direction_slots"], [0])
            self.assertEqual(result["procedural_actions"], [])
            self.assertFalse((root / "ANIMACIONES" / "walk").exists())

if __name__ == "__main__":
    unittest.main()
