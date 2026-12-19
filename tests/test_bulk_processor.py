import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from bulk_processor import _extract_act_sequences, _create_procedural_missing_actions, _prepare_new_mob_frames, _map_semantic_frames_to_template, _transfer_template_motion_to_character, discover_official_templates, default_official_template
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
        spr = ROOT / "PLANTILLAS_MOB" / "poporing.spr"
        act = ROOT / "PLANTILLAS_MOB" / "poporing.act"
        with tempfile.TemporaryDirectory() as tmp:
            report = _extract_act_sequences(spr, act, Path(tmp) / "ANIMACIONES")
            self.assertEqual(report["source_actions"], 72)
            self.assertEqual(len(report["frames_by_action"]), 72)
            self.assertGreater(report["extracted_frames"], 0)
            self.assertEqual(len(report["action_intervals"]), 72)
            self.assertTrue((Path(tmp) / "ANIMACIONES" / "action_071").is_dir())

    def test_template_motion_retargeting_preserves_act_action_frames_and_canvas(self):
        from bulk_processor import _retarget_template_motion
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "ANIMACIONES"
            idle = source / "idle" / "0"
            idle.mkdir(parents=True)
            character = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
            for x in range(48, 80):
                for y in range(28, 118):
                    character.putpixel((x, y), (220, 80, 40, 255))
            character.save(idle / "base.png")
            spr = ROOT / "tests" / "fixtures" / "Poke_001_Bulbizarre.spr"
            act = ROOT / "tests" / "fixtures" / "Poke_001_Bulbizarre.act"
            report = _retarget_template_motion(spr, act, source, source)
            self.assertEqual(report["template_actions"], 40)
            self.assertGreater(report["frames_assigned"], 0)
            output_frames = list(source.glob("action_*/*.png"))
            self.assertEqual(len(output_frames), report["frames_assigned"])
            self.assertTrue(output_frames)
            with Image.open(output_frames[0]) as frame:
                self.assertEqual(frame.size, (160, 160))
                self.assertIsNotNone(frame.getchannel("A").getbbox())
            self.assertEqual(report["motion_transfer"]["method"], "opencv_farneback_dense_optical_flow")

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
            self.assertTrue((root / "ANIMACIONES" / "idle" / "0").is_dir())
            self.assertEqual(len(list((root / "ANIMACIONES" / "idle" / "0").glob("*.png"))), 1)
            self.assertFalse((root / "ANIMACIONES" / "idle" / "1").exists())
            self.assertFalse((root / "ANIMACIONES" / "walk").exists())
            self.assertFalse((root / "ANIMACIONES" / "attack").exists())

    def test_existing_mob_pipeline_uses_original_2x_spr_act_processor(self):
        from unittest.mock import patch
        from bulk_processor import process_all_mobs
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spr = root / "Poporing.spr"
            act = root / "Poporing.act"
            spr.write_bytes(b"spr")
            act.write_bytes(b"act")
            report = {
                "factor": 2,
                "act_actions": 72,
                "act_frames": 180,
                "spr_dimensions_before": [[32, 40]],
                "spr_dimensions_after": [[64, 80]],
            }
            validation = {
                "action_count": 72,
                "actions": [{"frames": 180}],
                "invalid_sprite_references": [],
                "static_actions": [],
                "empty_actions": [],
            }
            with patch("hikariro_toolkit.process_pair", return_value=report) as process:
                with patch("bulk_processor.analyze_pair", return_value=validation):
                    result = process_all_mobs([(spr, act)], root)
            process.assert_called_once()
            self.assertEqual(process.call_args.args[:3], (spr, act, root.resolve()))
            item = result["results"][0]
            self.assertEqual(item["factor"], 2)
            self.assertEqual(item["spr_dimensions_after"], [[64, 80]])
            self.assertTrue(item["output_integrity"]["valid"])
            self.assertEqual(result["processed"], 1)

    def test_existing_mob_is_incomplete_when_scaled_output_integrity_fails(self):
        from unittest.mock import patch
        from bulk_processor import process_all_mobs
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            spr = root / "Poporing.spr"
            act = root / "Poporing.act"
            spr.write_bytes(b"spr")
            act.write_bytes(b"act")
            report = {"factor": 2, "act_actions": 71, "act_frames": 179}
            validation = {
                "action_count": 72,
                "actions": [{"frames": 180}],
                "invalid_sprite_references": [3],
                "static_actions": [],
                "empty_actions": [],
            }
            with patch("hikariro_toolkit.process_pair", return_value=report):
                with patch("bulk_processor.analyze_pair", return_value=validation):
                    result = process_all_mobs([(spr, act)], root)
            item = result["results"][0]
            self.assertFalse(item["output_integrity"]["valid"])
            self.assertFalse(item["animation_complete"])
            self.assertEqual(result["incomplete"], 1)
            self.assertEqual(result["errors"], [])

    def test_missing_semantic_actions_remain_empty_instead_of_reusing_idle(self):
        from mob_builder import _load_animation_sources
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            idle = root / "idle" / "0"
            idle.mkdir(parents=True)
            image = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
            for x in range(10, 22):
                for y in range(5, 28):
                    image.putpixel((x, y), (220, 80, 40, 255))
            image.save(idle / "idle_000.png")
            images, sequences, meta = _load_animation_sources(root)
            self.assertEqual(len(sequences), 40)
            self.assertEqual(len(images), 1)
            self.assertTrue(all(len(sequence) == 1 for sequence in sequences[:8]))
            self.assertTrue(all(not sequence for sequence in sequences[8:]))
            self.assertEqual(meta["missing_action_groups"], ["walk", "attack", "damage", "death"])
            self.assertEqual(len(meta["missing_action_slots"]), 32)

    def test_identical_retargeted_frames_share_one_spr_image(self):
        from mob_builder import _load_animation_sources
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            action = root / "action_000"
            action.mkdir()
            image = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
            for x in range(60, 100):
                for y in range(30, 145):
                    image.putpixel((x, y), (220, 80, 40, 255))
            image.save(action / "frame_0000.png")
            image.save(action / "frame_0001.png")
            images, sequences, _ = _load_animation_sources(root)
            self.assertEqual(len(images), 1)
            self.assertEqual(sequences[0], [0, 0])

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


    def test_long_reference_gif_preserves_all_real_frames(self):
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
            self.assertEqual(result["source_animation_frames"], 24)
            self.assertEqual(result["idle_direction_frames"], 24)
            self.assertEqual(result["generated_sprite_frame_estimate"], 24)
            self.assertEqual(result["native_direction_slots"], [0])
            self.assertEqual(result["procedural_actions"], [])
            self.assertFalse((root / "ANIMACIONES" / "walk").exists())


    def test_action_specific_reference_is_kept_as_walk_sequence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            refs = root / "refs"
            refs.mkdir()
            frames = []
            for index in range(6):
                frame = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
                for x in range(7 + index, 18 + index):
                    for y in range(8, 25):
                        frame.putpixel((x, y), (220, 80, 40, 255))
                frames.append(frame)
            frames[0].save(refs / "walk.gif", save_all=True, append_images=frames[1:],
                           duration=90, loop=0, disposal=2)
            idle = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
            for x in range(10, 22):
                for y in range(8, 25):
                    idle.putpixel((x, y), (80, 160, 220, 255))
            idle.save(refs / "idle.png")
            result = _prepare_new_mob_frames(
                {"reference_folder": str(refs), "references": [
                    {"file": "idle.png", "title": "Bulbasaur idle", "search_term": "Bulbasaur sprite"},
                    {"file": "walk.gif", "title": "Bulbasaur walking animation", "search_term": "Bulbasaur walk animation sprite"},
                ]}, root / "ANIMACIONES")
            self.assertEqual(result["action_frame_counts"]["walk"]["0"], 6)
            self.assertTrue(any((root / "ANIMACIONES" / "walk" / "0").glob("*.png")))

    def test_template_mapping_uses_semantic_action_and_direction_slots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "ANIMACIONES"
            for action, direction in (("idle", 0), ("walk", 0), ("attack", 4), ("death", 0)):
                folder = root / action / str(direction)
                folder.mkdir(parents=True)
                Image.new("RGBA", (16, 16), (90, 120, 180, 255)).save(folder / "frame.png")
            result = _map_semantic_frames_to_template(root, 40)
            self.assertEqual(result["assigned_slots"], {"0": 1, "8": 1, "20": 1, "32": 1})
            self.assertEqual(result["frames_assigned"], 4)
            self.assertEqual(result["missing_slots"][0], 1)
            self.assertTrue((root / "action_000" / "frame.png").is_file())
            self.assertTrue((root / "action_008" / "frame.png").is_file())
            self.assertTrue((root / "action_020" / "frame.png").is_file())
            self.assertTrue((root / "action_032" / "frame.png").is_file())

    def test_poporing_template_profile_exposes_unclassified_actions_and_missing_death(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "ANIMACIONES"
            for action, direction in (("idle", 0), ("walk", 0), ("attack", 0), ("damage", 0)):
                folder = root / action / str(direction)
                folder.mkdir(parents=True)
                Image.new("RGBA", (16, 16), (90, 120, 180, 255)).save(folder / "frame.png")
            result = _map_semantic_frames_to_template(root, 72, action_frame_counts=[1] * 72)
            self.assertEqual(result["available_semantic_groups"], ["idle", "walk", "attack", "damage"])
            self.assertEqual(result["missing_semantic_groups"], ["death"])
            self.assertEqual(result["unclassified_template_actions"], list(range(40, 72)))

    def test_template_uses_only_actions_present_in_source_act(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "ANIMACIONES"
            for action, direction in (("idle", 0), ("walk", 0), ("attack", 4), ("death", 0)):
                folder = root / action / str(direction)
                folder.mkdir(parents=True)
                Image.new("RGBA", (16, 16), (90, 120, 180, 255)).save(folder / "frame.png")
            # Una plantilla de 8 acciones solo tiene los ocho slots direccionales del primer bloque.
            result = _map_semantic_frames_to_template(root, 8)
            self.assertEqual(result["assigned_slots"], {"0": 1})
            self.assertEqual(result["frames_assigned"], 1)
            self.assertEqual(result["missing_slots"], [1, 2, 3, 4, 5, 6, 7])
            self.assertEqual(result["slot_layout"], "idle_walk_attack_damage_death_x_8_directions")
            self.assertTrue((root / "action_000" / "frame.png").is_file())
            self.assertFalse((root / "action_008").exists())


    def test_template_frame_counts_limit_long_web_gifs_to_act_timing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "ANIMACIONES"
            folder = root / "idle" / "0"
            folder.mkdir(parents=True)
            for frame in range(12):
                Image.new("RGBA", (16, 16), (frame * 15, 80, 120, 255)).save(folder / f"frame_{frame:03d}.png")
            walk = root / "walk" / "0"
            walk.mkdir(parents=True)
            for frame in range(3):
                Image.new("RGBA", (16, 16), (20, 80 + frame, 120, 255)).save(walk / f"walk_{frame:03d}.png")
            result = _map_semantic_frames_to_template(root, 8, action_frame_counts=[4] + [0] * 7)
            self.assertEqual(result["assigned_slots"], {"0": 4})
            self.assertEqual(result["frames_assigned"], 4)
            self.assertEqual(result["selected_frame_counts"]["0"]["template_frames"], 4)
            self.assertEqual(len(list((root / "action_000").glob("*.png"))), 4)
            self.assertFalse(list((root / "action_001").glob("*.png")))


    def test_default_template_matches_combat_and_locomotion_archetypes(self):
        templates = [
            {"name": "raydric", "type": "MOB", "spr": Path("raydric.spr"), "act": Path("raydric.act")},
            {"name": "c_raydric_archer", "type": "MOB", "spr": Path("c_raydric_archer.spr"), "act": Path("c_raydric_archer.act")},
            {"name": "poporing", "type": "MOB", "spr": Path("poporing.spr"), "act": Path("poporing.act")},
            {"name": "1_f_01", "type": "NPC", "spr": Path("1_f_01.spr"), "act": Path("1_f_01.act")},
        ]
        self.assertEqual(default_official_template(templates, "melee")["name"], "raydric")
        self.assertEqual(default_official_template(templates, "ranged")["name"], "c_raydric_archer")
        self.assertEqual(default_official_template(templates, "jumping")["name"], "poporing")
        self.assertIsNone(default_official_template(templates[:1], "ranged"))
        with self.assertRaises(ValueError):
            default_official_template(templates, "unknown")

    def test_official_template_catalogue_discovers_valid_spr_act_pairs(self):
        templates = discover_official_templates(ROOT)
        names = {item["name"] for item in templates if not item.get("error")}
        self.assertIn("poporing", names)
        poporing = next(item for item in templates if item["name"] == "poporing")
        self.assertEqual(poporing["type"], "MOB")
        self.assertEqual(poporing["actions"], 72)
        self.assertEqual(len(poporing["frame_counts"]), 72)
        self.assertGreater(poporing["total_frames"], 0)
        npc = next(item for item in templates if item["name"] == "1_f_01")
        self.assertEqual(npc["type"], "NPC")
        # Algunas parejas NPC usan variantes ACT antiguas aún no soportadas.
        if not npc.get("error"):
            self.assertGreater(npc["actions"], 0)

    def test_template_mapping_pads_real_sequences_to_exact_act_frame_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "ANIMACIONES"
            folder = root / "idle" / "0"
            folder.mkdir(parents=True)
            for index in range(2):
                image = Image.new("RGBA", (16, 16), (90 + index * 20, 120, 180, 255))
                image.save(folder / f"frame_{index:03d}.png")
            result = _map_semantic_frames_to_template(
                root, 8, action_frame_counts=[5] + [0] * 7)
            output = list((root / "action_000").glob("*.png"))
            self.assertEqual(len(output), 5)
            self.assertEqual(result["assigned_slots"], {"0": 5})
            self.assertEqual(result["selected_frame_counts"]["0"]["source_frames"], 2)
            self.assertEqual(result["selected_frame_counts"]["0"]["output_frames"], 5)
            self.assertEqual(result["duplicated_frames_by_slot"], {"0": 3})
            self.assertEqual(result["duplicated_frame_count"], 3)


    def test_create_from_zero_requires_and_uses_selected_official_template(self):
        from unittest.mock import patch
        from bulk_processor import process_new_mob
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            template = (root / "PLANTILLAS_MOB" / "poporing.spr", root / "PLANTILLAS_MOB" / "poporing.act")
            with self.assertRaisesRegex(ValueError, "Selecciona una plantilla"):
                process_new_mob("NuevoMob", root)
            with patch("bulk_processor._process_from_references", return_value={"new_mob": "NuevoMob"}) as pipeline:
                result = process_new_mob("NuevoMob", root, official_template_pair=template,generation_mode="references")
            self.assertEqual(result["new_mob"], "NuevoMob")
            args, kwargs = pipeline.call_args
            self.assertEqual(args[:4], ("NuevoMob", root.resolve(), "_NEW", "PREPARACION"))
            self.assertEqual(kwargs["template_pair"], template)


    def test_template_motion_transfer_uses_each_original_act_action(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            animations = root / "ANIMACIONES"
            idle = animations / "idle" / "0"
            idle.mkdir(parents=True)
            character = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
            for x in range(50, 78):
                for y in range(45, 105):
                    character.putpixel((x, y), (220, 80, 40, 255))
            character.save(idle / "base.png")

            fake_template = root / "template.spr"
            fake_act = root / "template.act"
            fake_template.write_bytes(b"spr")
            fake_act.write_bytes(b"act")

            def fake_extract(_spr, _act, destination, progress=None):
                destination = Path(destination)
                for index, box in enumerate(((40, 30, 60, 70), (30, 20, 70, 90))):
                    folder = destination / f"action_{index:03d}"
                    folder.mkdir(parents=True, exist_ok=True)
                    frame = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
                    for x in range(box[0], box[2]):
                        for y in range(box[1], box[3]):
                            frame.putpixel((x, y), (80, 160, 220, 255))
                    frame.save(folder / "frame_0000.png")
                return {"extracted_frames": 2}

            act_info = {"actions": 3, "frames": []}
            with patch("bulk_processor._extract_act_sequences", side_effect=fake_extract):
                with patch("bulk_processor.parse_act", return_value=(b"", act_info)):
                    result = _transfer_template_motion_to_character(
                        fake_template, fake_act, animations, animations
                    )

            self.assertEqual(result["assigned_slots"], {"0": 1, "1": 1})
            self.assertTrue((animations / "action_002").is_dir())
            self.assertEqual(list((animations / "action_002").glob("*.png")), [])
            self.assertEqual(result["motion_transfer"]["transferred_actions"], 2)
            self.assertEqual(result["missing_slots"], [2])
            first = Image.open(animations / "action_000" / "frame_0000.png").getchannel("A").getbbox()
            second = Image.open(animations / "action_001" / "frame_0000.png").getchannel("A").getbbox()
            self.assertNotEqual(first, second)


if __name__ == "__main__":
    unittest.main()
