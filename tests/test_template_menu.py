"""Regresión de los dos pasos del menú: solo una ruta con escala real."""
import sys
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import gui


class TemplateMenuTests(unittest.TestCase):
    def make_app(self, root):
        app=gui.App.__new__(gui.App)
        spr=root/"Poke_017_Roucoups.spr"; act=spr.with_suffix(".act")
        app.items=[("id",spr,act)]
        app.tree=Mock();app.tree.selection.return_value=["id"]
        app.choose_operation=Mock(return_value="template")
        app.choose_template_for_mob=Mock(return_value={"pair":(Path("creamy.spr"),Path("creamy.act"))})
        app.real_size_settings=Mock(return_value={"sizes":{spr.stem:{"height_cm":110}},
                                                "calibration":{"test":True}})
        app.q=Mock();app._log=Mock()
        app.start=lambda text,job:job()
        return app,spr,act

    def test_import_folder_requires_confirmation_and_targets_input_pairs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            app,spr,act=self.make_app(root)
            app.busy=False
            with patch.object(gui,"ROOT",root), \
                 patch.object(gui.filedialog,"askdirectory",return_value=str(root)), \
                 patch.object(gui.messagebox,"askyesno",return_value=False), \
                 patch.object(gui,"import_reference_folder") as register:
                app.import_image_folder()
                register.assert_not_called()
            with patch.object(gui,"ROOT",root), \
                 patch.object(gui.filedialog,"askdirectory",return_value=str(root)), \
                 patch.object(gui.messagebox,"askyesno",return_value=True), \
                 patch.object(gui,"import_reference_folder") as register:
                app.import_image_folder()
                register.assert_called_once()
                self.assertEqual(register.call_args.args,([spr.stem],root,str(root),True))

    def test_individual_template_menu_uses_combined_size_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            app,spr,act=self.make_app(root)
            with patch.object(gui,"ROOT",root),patch.object(gui,"OUT_DIR",root/"RESULTADOS"), \
                 patch.object(gui,"process_template_at_real_size") as generate:
                app.one()
            app.real_size_settings.assert_called_once_with([spr.stem],force_refresh=False,offline=True)
            generate.assert_called_once()
            self.assertEqual(generate.call_args.args[:5],(spr,act,root,{"height_cm":110},{"test":True}))
            self.assertEqual(generate.call_args.kwargs["generation_mode"],"illustrated")
            self.assertTrue(generate.call_args.kwargs["online_guidance"])
            self.assertEqual(generate.call_args.kwargs["variant"],0)

    def test_batch_menu_uses_combined_pipeline_without_submenu(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            app,spr,act=self.make_app(root)
            out=root/"RESULTADOS";out.mkdir()
            (out/spr.name).touch()
            self.write_report(root,spr.stem,17)
            app.choose_design_variant=Mock(side_effect=AssertionError("Un lote no debe preguntar por variantes"))
            with patch.object(gui,"ROOT",root),patch.object(gui,"OUT_DIR",root/"RESULTADOS"), \
                 patch.object(gui,"discover_official_templates",return_value=[]), \
                 patch.object(gui,"load_profiles",return_value={}), \
                 patch.object(gui,"select_mob_template",return_value={"pair":(Path("creamy.spr"),Path("creamy.act"))}), \
                 patch.object(gui.messagebox,"askyesno",return_value=True), \
                 patch.object(gui,"process_template_batch") as generate:
                app.all()
            app.real_size_settings.assert_called_once_with([spr.stem],force_refresh=False,offline=True)
            generate.assert_called_once()
            self.assertEqual(generate.call_args.args[:2],([(spr,act)],root))
            self.assertEqual(generate.call_args.kwargs["size_settings"]["sizes"][spr.stem]["height_cm"],110)
            self.assertEqual(generate.call_args.kwargs["generation_mode"],"illustrated")
            self.assertTrue(generate.call_args.kwargs["online_guidance"])
            self.assertEqual(generate.call_args.kwargs["variant"],0)
            app.choose_design_variant.assert_not_called()

    def run_dialog(self,method,args,label,expected_labels):
        app=gui.App.__new__(gui.App)
        app.root=Mock()
        app.lab=Mock(return_value=Mock())
        commands={}
        def make_button(parent,text,command,*args,**kwargs):
            commands[text]=command
            return Mock()
        app.btn=make_button
        win=Mock()
        win.wait_window.side_effect=lambda:commands[label]()
        class Var:
            def __init__(self,value):self.value=value
            def set(self,value):self.value=value
            def get(self):return self.value
        with patch.object(gui.tk,"Toplevel",return_value=win), \
             patch.object(gui.tk,"StringVar",Var), \
             patch.object(gui.tk,"Frame"), \
             patch.object(gui.tk,"Button",side_effect=make_button), \
             patch.object(gui.tk,"Spinbox") as spin, \
             patch.object(gui.tk,"Checkbutton") as check:
            value=getattr(app,method)(*args)
        self.assertEqual(list(commands),expected_labels)
        spin.assert_not_called()
        check.assert_not_called()
        return value

    def test_operation_dialog_has_exactly_three_choices_and_cancel(self):
        actions=[("ESCALADO 2X","2x"),("TAMAÑO REAL","real"),
                 ("NUEVO DESDE PLANTILLA","template"),("Cancelar","")]
        for label,expected in actions:
            with self.subTest(label=label):
                self.assertEqual(self.run_dialog("choose_operation",(),label,[a[0] for a in actions]),expected)

    def test_alternative_dialog_hides_variant_number_and_handles_wraparound(self):
        actions=[("GENERAR DISEÑO ALTERNATIVO",0),("REPETIR DISEÑO",999999),("Cancelar",None)]
        for label,expected in actions:
            with self.subTest(label=label):
                self.assertEqual(self.run_dialog("choose_design_variant",("mob",999999),label,[a[0] for a in actions]),expected)

    def write_report(self,root,name,variant,valid=True,folder="PLANTILLA",output_name=None):
        report=root/"PROYECTOS"/name/folder/"EJECUCIONES"/str(variant)/"PROCESAMIENTO_PROCEDURAL.json"
        report.parent.mkdir(parents=True,exist_ok=True)
        report.write_text(json.dumps({"output_spr":str(root/"RESULTADOS"/f"{output_name or name}.spr"),
                                      "procedural_design":{"variant":variant},
                                      "output_integrity":{"valid":valid}}),encoding="utf-8")
        return report

    def test_individual_reuses_previous_variant_or_generates_alternative_or_cancels(self):
        for variant in (8,7,None):
            with self.subTest(variant=variant),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                app,spr,act=self.make_app(root)
                out=root/"RESULTADOS";out.mkdir()
                (out/spr.name).touch()
                (out/act.name).touch()
                self.write_report(root,spr.stem,7)
                self.write_report(root,spr.stem,999,valid=False)
                with patch.object(gui,"ROOT",root),patch.object(gui,"OUT_DIR",out), \
                     patch.object(app,"choose_design_variant",return_value=variant) as prompt, \
                     patch.object(gui,"process_template_at_real_size") as generate:
                    app.one()
                prompt.assert_called_once_with(spr.stem,7)
                if variant is None:
                    generate.assert_not_called()
                else:
                    generate.assert_called_once()
                    self.assertEqual(generate.call_args.kwargs["variant"],variant)
                    self.assertTrue(generate.call_args.kwargs["overwrite"])
                    self.assertEqual(generate.call_args.kwargs["official_template_pair"],app.choose_template_for_mob.return_value["pair"])

    def test_batch_reference_action_stays_available_in_image_tab(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            app,spr,act=self.make_app(root)
            with patch.object(gui,"ROOT",root),patch.object(gui,"OUT_DIR",root/"RESULTADOS"), \
                 patch.object(gui,"discover_official_templates",return_value=[]), \
                 patch.object(gui,"load_profiles",return_value={}), \
                 patch.object(gui,"select_mob_template",return_value={"pair":(Path("creamy.spr"),Path("creamy.act"))}), \
                 patch.object(gui.messagebox,"askyesno",return_value=True), \
                 patch.object(gui,"process_template_batch") as generate:
                app.generate_reference_batch()
            app.choose_operation.assert_not_called()
            app.real_size_settings.assert_called_once_with([spr.stem],force_refresh=False,offline=False)
            generate.assert_called_once()
            self.assertEqual(generate.call_args.kwargs["generation_mode"],"references")
            self.assertFalse(generate.call_args.kwargs["online_guidance"])
            self.assertEqual(generate.call_args.kwargs["variant"],0)

    def test_real_and_2x_routes_keep_original_generation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            app,spr,act=self.make_app(root)
            app.process_with_diagnostics=Mock()
            app.choose_operation.return_value="2x"
            with patch.object(gui,"ROOT",root),patch.object(gui,"OUT_DIR",root/"RESULTADOS"):
                app.one()
            app.process_with_diagnostics.assert_called_once_with(spr,act)
            app.real_size_settings.assert_not_called()
            app.choose_operation.return_value="real"
            with patch.object(gui,"ROOT",root),patch.object(gui,"OUT_DIR",root/"RESULTADOS"), \
                 patch.object(gui,"scale_pair_to_real_height") as scale:
                app.one()
            scale.assert_called_once()
            app.real_size_settings.assert_called_once_with([spr.stem],force_refresh=False,offline=False)
            app.choose_template_for_mob.assert_not_called()

    def test_create_new_alternative_and_reference_modes(self):
        for mode,expected in (("procedural",5),("illustrated",5),("references",0)):
            with self.subTest(mode=mode),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp)
                app,spr,act=self.make_app(root)
                name=spr.stem
                app.name=Mock();app.name.get.return_value=name
                app.new_mode=Mock();app.new_mode.get.return_value=mode
                app.new_refresh=Mock();app.new_refresh.get.return_value=True
                out=root/"RESULTADOS";out.mkdir()
                (out/f"{name}_NEW.spr").touch()
                self.write_report(root,name,4,folder="PREPARACION",output_name=name+"_NEW")
                with patch.object(gui,"ROOT",root),patch.object(gui,"OUT_DIR",out), \
                     patch.object(gui.messagebox,"askyesnocancel",return_value=True), \
                     patch.object(app,"choose_design_variant",return_value=5) as alternative, \
                     patch.object(gui,"process_new_mob") as generate:
                    app.create_new()
                generate.assert_called_once()
                self.assertEqual(generate.call_args.kwargs["generation_mode"],mode)
                self.assertEqual(generate.call_args.kwargs["online_guidance"],mode!="references")
                self.assertEqual(generate.call_args.kwargs["variant"],expected)
                self.assertEqual(generate.call_args.kwargs["force_refresh"],mode!="procedural")
                if mode!="references":alternative.assert_called_once_with(name,4,replace_output=True)
                else:alternative.assert_not_called()

if __name__=="__main__":
    unittest.main()
