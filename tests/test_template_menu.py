"""Desktop regression: existing SPR/ACT only, with an automatic local filter."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import gui


class ExistingMenuTests(unittest.TestCase):
    def make_app(self,root):
        app=gui.App.__new__(gui.App)
        spr=root/"Original_Lantern.spr";act=spr.with_suffix(".act")
        app.items=[("id",spr,act)]
        app.tree=Mock();app.tree.selection.return_value=["id"]
        app.choose_operation=Mock(return_value="enhance")
        app.real_size_settings=Mock(return_value={"sizes":{spr.stem:{"height_cm":110}},
                                                "calibration":{"test":True}})
        app.q=Mock();app._log=Mock();app.busy=False
        app.start=lambda text,job:job()
        return app,spr,act

    def test_single_main_view_no_creation_tabs(self):
        app=gui.App.__new__(gui.App)
        app.root=Mock();app.btn=Mock();app.lab=Mock()
        app._load_brand_logo_async=Mock();app.existing_ui=Mock()
        with patch.object(gui.tk,"Frame"),patch.object(gui.tk,"Label"), \
             patch.object(gui.tk,"Text"),patch.object(gui.ttk,"Panedwindow"), \
             patch.object(gui.ttk,"Scrollbar"),patch.object(gui.ttk,"Progressbar"), \
             patch.object(gui.ttk,"Notebook") as notebook:
            app.ui()
        notebook.assert_not_called()
        app.existing_ui.assert_called_once()
        self.assertFalse(hasattr(app,"new_ui"))
        self.assertFalse(hasattr(app,"image_ui"))

    def test_operation_dialog_has_three_choices_and_cancel(self):
        actions=[("ESCALADO 2X","2x"),("TAMAÑO REAL","real"),
                 ("MEJORA GRÁFICA A TAMAÑO REAL","enhance"),("Cancelar","")]
        for label,expected in actions:
            with self.subTest(label=label):
                app=gui.App.__new__(gui.App);app.root=Mock();app.lab=Mock()
                commands={}
                def make_button(parent,text,command,*args,**kwargs):
                    commands[text]=command
                    return Mock()
                app.btn=make_button
                win=Mock();win.wait_window.side_effect=lambda:commands[label]()
                class Var:
                    def __init__(self,value):self.value=value
                    def set(self,value):self.value=value
                    def get(self):return self.value
                with patch.object(gui.tk,"Toplevel",return_value=win), \
                     patch.object(gui.tk,"StringVar",Var),patch.object(gui.tk,"Frame"), \
                     patch.object(gui.tk,"Button",side_effect=make_button):
                    self.assertEqual(app.choose_operation(),expected)
                self.assertEqual(list(commands),[a[0] for a in actions])

    def test_individual_automatic_enhancement_uses_local_height(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);app,spr,act=self.make_app(root)
            with patch.object(gui,"ROOT",root),patch.object(gui,"OUT_DIR",root/"RESULTADOS"), \
                 patch.object(gui.messagebox,"askyesno",return_value=True), \
                 patch.object(gui,"enhance_input_pair") as enhance:
                app.one()
            app.real_size_settings.assert_called_once_with([spr.stem],force_refresh=False,offline=True)
            enhance.assert_called_once()
            self.assertEqual(enhance.call_args.args,(spr,act,root,{"height_cm":110},{"test":True}))
            self.assertEqual(enhance.call_args.kwargs["method"],"auto")
            self.assertTrue(enhance.call_args.kwargs["processing_confirmed"])
            self.assertFalse(enhance.call_args.kwargs["overwrite"])

    def test_individual_confirmation_and_overwrite_cancellation(self):
        for answers in ([False],[True,False],[True,True]):
            with self.subTest(answers=answers),tempfile.TemporaryDirectory() as tmp:
                root=Path(tmp);app,spr,act=self.make_app(root)
                out=root/"RESULTADOS";out.mkdir();(out/spr.name).touch()
                with patch.object(gui,"ROOT",root),patch.object(gui,"OUT_DIR",out), \
                     patch.object(gui.messagebox,"askyesno",side_effect=answers), \
                     patch.object(gui,"enhance_input_pair") as enhance:
                    app.one()
                if answers==[True,True]:
                    enhance.assert_called_once()
                    self.assertTrue(enhance.call_args.kwargs["overwrite"])
                else:enhance.assert_not_called()

    def test_input_name_is_not_used_to_reject_local_processing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);app,spr,act=self.make_app(root)
            templates=root/"PLANTILLAS_MOB";templates.mkdir()
            (templates/spr.name).touch()
            with patch.object(gui,"ROOT",root),patch.object(gui,"OUT_DIR",root/"RESULTADOS"), \
                 patch.object(gui.messagebox,"askyesno",return_value=True), \
                 patch.object(gui,"enhance_input_pair") as enhance:
                app.one()
            enhance.assert_called_once()
            app.real_size_settings.assert_called_once_with([spr.stem],force_refresh=False,offline=True)

    def test_batch_same_filter_all_complete_pairs_before_height(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);app,spr,act=self.make_app(root)
            other=root/"Input_002.spr";missing=root/"Incomplete.spr"
            app.items+=[("other",other,other.with_suffix(".act")),("missing",missing,None)]
            app.real_size_settings.return_value["sizes"][other.stem]={"height_cm":40}
            with patch.object(gui,"ROOT",root),patch.object(gui,"OUT_DIR",root/"RESULTADOS"), \
                 patch.object(gui.messagebox,"askyesno",return_value=True), \
                 patch.object(gui,"enhance_input_batch") as enhance:
                app.all()
            app.real_size_settings.assert_called_once_with([spr.stem,other.stem],force_refresh=False,offline=True)
            enhance.assert_called_once()
            self.assertEqual(enhance.call_args.args[:2],([(spr,act),(other,other.with_suffix(".act")),(missing,None)],root))
            self.assertEqual(enhance.call_args.kwargs["method"],"auto")
            self.assertTrue(enhance.call_args.kwargs["processing_confirmed"])

    def test_batch_without_complete_pair_does_not_prompt_for_confirmation_or_height(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);app,spr,_=self.make_app(root)
            app.items=[("id",spr,None)]
            with patch.object(gui,"ROOT",root),patch.object(gui,"OUT_DIR",root/"RESULTADOS"), \
                 patch.object(gui.messagebox,"askyesno") as ask, \
                 patch.object(gui,"enhance_input_batch") as enhance:
                app.all()
            app.real_size_settings.assert_not_called();ask.assert_not_called()
            enhance.assert_called_once()
            self.assertFalse(enhance.call_args.kwargs["processing_confirmed"])

    def test_batch_cancellation_before_height_or_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);app,_,_=self.make_app(root)
            with patch.object(gui,"ROOT",root),patch.object(gui,"OUT_DIR",root/"RESULTADOS"), \
                 patch.object(gui.messagebox,"askyesno",return_value=False), \
                 patch.object(gui,"enhance_input_batch") as enhance:
                app.all()
            enhance.assert_not_called()
            app.real_size_settings.assert_not_called()

    def test_real_and_2x_routes_keep_scaling(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);app,spr,act=self.make_app(root)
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

if __name__=="__main__":
    unittest.main()
