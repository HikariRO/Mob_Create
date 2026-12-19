"""Regresión de los dos pasos del menú: solo una ruta con escala real."""
import sys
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
        app.choose_operation=Mock(return_value=("template",False,3))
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
            self.assertEqual(generate.call_args.kwargs["generation_mode"],"procedural")
            self.assertEqual(generate.call_args.kwargs["variant"],3)

    def test_batch_menu_uses_combined_pipeline_without_submenu(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            app,spr,act=self.make_app(root)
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
            self.assertEqual(generate.call_args.kwargs["generation_mode"],"procedural")
            self.assertEqual(generate.call_args.kwargs["variant"],3)

if __name__=="__main__":
    unittest.main()
