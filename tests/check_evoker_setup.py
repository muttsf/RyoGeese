"""Run python -B tests/check_evoker_setup.py PACKAGE after preparing a local payload."""
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

# UI imports validate the packaged source lock, so target a fresh build explicitly.
if __name__ != "__main__":
    raise unittest.SkipTest("Run check_evoker_setup.py with an assembled package directory")
package = Path(sys.argv.pop(1)).resolve(strict=True)
sys.path.insert(0, str(package))
from app_support import ROOT
assert package == ROOT
from augmentation.window import Window, button_keys
from flameshaper.priority import NAMES
from main_window import MainWindow
from desktop_app import DesktopApp
from templates import AVAILABLE


class EvokerSetup(unittest.TestCase):
    def test_short_template_names(self):
        owner = Mock(source_trial=True)
        self.assertEqual([DesktopApp.picker_label(owner,t) for t in AVAILABLE], ["暗牧","恶魔术"])

    def test_selection_by_display_name(self):
        ui = MainWindow.__new__(MainWindow)
        ui.owner = Mock(template=AVAILABLE[0])
        ui.owner.picker_label.side_effect=lambda t:t.short_label
        ui.template_var = Mock()
        ui.spec_openers = {name: Mock() for name in ("浩劫","增辉","湮灭")}
        for name, opener in ui.spec_openers.items():
            ui.template_var.get.return_value = name
            ui._template_changed()
            opener.assert_called_once_with()
            ui.template_var.set.assert_called_with("暗牧")
        ui.owner.change_template.assert_not_called()
        ui.template_var.get.return_value = '恶魔术'
        ui._template_changed()
        ui.owner.change_template.assert_called_once_with(AVAILABLE[1].id)

    def test_older_replacement_keys(self):
        values = dict(azure_strike="6",azure_sweep="8",dragonrage="",unbound_flame="Q",other="7")
        actual = button_keys(NAMES,values)
        self.assertEqual(actual,{"azure_strike":"6","dragonrage":"Q"})
        self.assertEqual(button_keys(NAMES,actual),actual)
        self.assertEqual(values["azure_sweep"],"8")
        self.assertEqual(button_keys(NAMES,dict(unbound_flame=None,azure_sweep="")),{})
        self.assertEqual(button_keys({"living_flame":"时序烈焰"}, {"living_flame":"4","azure_sweep":"7"}), {"living_flame":"4"})

    def test_devastation_binding_and_display(self):
        ui = Window.__new__(Window)
        ui.spec,ui.names,ui.keys,ui.keys_dialog = "devastation",NAMES,dict(azure_strike="6",dragonrage="F"),None
        ui.overlay,ui.monitoring,ui.hold = None,False,False
        with patch("augmentation.window.KeyMappingDialog") as dialog:
            ui.open_keys()
            labels = dialog.call_args.args[1]
        self.assertEqual(set(labels),set(NAMES)-{"unbound_flame","azure_sweep"})
        self.assertEqual(len(labels),8)
        for spell,key in (("azure_strike","6"),("azure_sweep","6"),("dragonrage","F"),("unbound_flame","F")):
            ui.display(spell,"")
            self.assertEqual((ui.view().skill,ui.view().skill_name,ui.view().key),(spell,NAMES[spell],key))
        ui.keys.clear()
        ui.display("unbound_flame","")
        self.assertEqual(ui.view().key,"")
        self.assertEqual(ui.view().skill_name,"释缚烈焰")


unittest.main()
