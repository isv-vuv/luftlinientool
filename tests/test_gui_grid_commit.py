import sys
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import wx
import cfl_directlinenetwork_tool as dlnt
import dlnt_GUI
from localisation import Translator, detect_visum_language


class _StubFrame(wx.Frame):
    """Lightweight parent frame stub for testing MainTab without a Visum instance."""

    def __init__(self):
        super().__init__(None, title="DLNT Test")
        self.list_attr = ["No", "TypeNo"]
        self.observed_in_calc = None
        self.tab = None

    def event_calculate(self, event):
        self.observed_in_calc = (
            self.tab.buttons_value_k_neighbor_cfl["cfl_0"].Value,
            self.tab.cfl_grid.GetCellValue(0, 3),
            self.tab.cfl_grid.IsCellEditControlEnabled(),
        )

    def event_export_mtx_selected(self, event):
        pass

    def event_export_net_selected(self, event):
        pass

    def event_export_master(self, event):
        pass

    def event_choose_attr(self, event):
        pass


class TestProjectStructureAndImports(unittest.TestCase):
    """Verify reorganised modules, localisation loading, and expected asset paths."""

    def test_translator_loads_localisation_files(self):
        """Translator loads localisation/translations.json and translates EN/DE keys."""
        translator = Translator(language="en")
        self.assertEqual(translator.translate("name_tool_short"), "DLNT")
        self.assertEqual(translator.translate("btn_export_net"), "Links")
        self.assertEqual(translator.translate("setting_import_to_visum"), "Both")
        translator.update_selected_language("de")
        self.assertEqual(translator.translate("name_tool_short"), "LLT")
        self.assertEqual(translator.translate("btn_export_net"), "Strecken")
        self.assertEqual(translator.translate("setting_import_to_visum"), "Beides")

    def test_detect_visum_language(self):
        """detect_visum_language maps Visum GetCurrentLanguage() strings to 'de'/'en' with fallback."""
        class _VisumStub:
            def __init__(self, lang):
                self._lang = lang

            def GetCurrentLanguage(self):
                return self._lang

        class _BrokenVisum:
            def GetCurrentLanguage(self):
                raise RuntimeError("COM failure")

        for raw in ("DEU", "DE", "GER", "German", "de_DE"):
            self.assertEqual(detect_visum_language(_VisumStub(raw)), "de")
        for raw in ("ENG", "EN", "English", "en_US"):
            self.assertEqual(detect_visum_language(_VisumStub(raw)), "en")
        self.assertEqual(detect_visum_language(_VisumStub("FRA"), default="en"), "en")
        self.assertEqual(detect_visum_language(None, default="en"), "en")
        self.assertEqual(detect_visum_language(_BrokenVisum(), default="de"), "de")

    def test_core_module_imports_and_paths(self):
        """Core modules import cleanly and moved assets exist at their expected locations."""
        self.assertTrue(hasattr(dlnt, "DirectLineNetworkCalculator"))
        self.assertTrue(hasattr(dlnt_GUI, "MainTab"))
        expected_paths = [
            _REPO_ROOT / "localisation" / "translations.json",
            _REPO_ROOT / "Visum" / "Links_VFS.gpa",
            _REPO_ROOT / "Visum" / "Beispielnetz.ver",
            _REPO_ROOT / "examples" / "example_application_wo_gui.py",
            _REPO_ROOT / "test_scenarios" / "testing_scenarios.py",
            _REPO_ROOT / "test_scenarios" / "Layout.pptx",
            _REPO_ROOT / "test_scenarios" / "Testszenarien.pptx",
        ]
        for path in expected_paths:
            self.assertTrue(path.exists(), f"Expected asset not found: {path}")


class TestMainTabGridCommit(unittest.TestCase):
    """Verify inline cell edits commit without pressing Enter across GUI interactions."""

    @classmethod
    def setUpClass(cls):
        cls.app = wx.App.Get() or wx.App(False)

    def setUp(self):
        self.frame = _StubFrame()
        self.translator = Translator(language="en")
        self.tab = dlnt_GUI.MainTab(self.frame, self.translator)
        self.frame.tab = self.tab
        self.frame.Show()
        wx.Yield()
        self.tab._toggle_row_active(0, True)

    def tearDown(self):
        if self.frame:
            self.frame.Destroy()
            wx.Yield()

    def _open_and_type(self, row: int, col: int, text: str):
        self.tab.cfl_grid.SetGridCursor(row, col)
        wx.Yield()
        self.tab.cfl_grid.EnableCellEditControl(True)
        wx.Yield()
        self.assertTrue(
            self.tab.cfl_grid.IsCellEditControlEnabled(),
            f"Editor did not open for ({row}, {col})",
        )
        editor = self.tab.cfl_grid.GetCellEditor(row, col)
        try:
            ctrl = editor.GetControl()
            self.assertIsNotNone(ctrl, f"Editor control was None for ({row}, {col})")
            ctrl.SetValue(text)
        finally:
            editor.DecRef()

    def test_calculate_button_commits_without_enter(self):
        """Clicking Calculate commits a pending cell edit before running calculation."""
        self._open_and_type(0, 3, "7")
        self.tab.btn_calculate._on_down(None)
        self.tab.btn_calculate._on_up(None)
        wx.Yield()
        self.assertEqual(self.frame.observed_in_calc, (7, "7", False))

    def test_focus_loss_commits_without_enter(self):
        """Moving focus away from the active grid editor commits the typed value."""
        self._open_and_type(0, 4, "3")
        self.tab.cb_overwrite_matrix.SetFocus()
        for _ in range(5):
            wx.Yield()
        self.assertEqual(self.tab.buttons_value_n_supplier["cfl_0"].Value, 3)
        self.assertFalse(self.tab.cfl_grid.IsCellEditControlEnabled())

    def test_invalid_input_sanitized_and_closed(self):
        """Committing non-numeric input sanitizes to '0' and fully closes the editor."""
        self._open_and_type(0, 2, "abc")
        self.tab.commit_grid_edits()
        wx.Yield()
        self.assertEqual(self.tab.cfl_grid.GetCellValue(0, 2), "0")
        self.assertFalse(self.tab.cfl_grid.IsCellEditControlEnabled())
        self.assertFalse(self.tab.cfl_grid.IsCellEditControlShown())

    def test_col0_checkbox_click_commits_active_edit(self):
        """Clicking a row checkbox commits any active edit in another cell."""
        self._open_and_type(0, 3, "9")
        evt = wx.grid.GridEvent(
            self.tab.cfl_grid.GetId(),
            wx.grid.wxEVT_GRID_CELL_LEFT_CLICK,
            self.tab.cfl_grid,
            1,
            0,
        )
        self.tab._on_grid_cell_click(evt)
        wx.Yield()
        self.assertEqual(self.tab.cfl_grid.GetCellValue(0, 3), "9")
        self.assertTrue(self.tab.button_cfl_active["cfl_1"].IsChecked())

    def test_switch_between_cells_keeps_second_editor_open(self):
        """Switching directly from editing one cell to another keeps the second open and commits both."""
        self._open_and_type(0, 3, "12")
        self._open_and_type(0, 4, "5")
        wx.Yield()
        self.assertTrue(self.tab.cfl_grid.IsCellEditControlEnabled())
        self.tab.commit_grid_edits()
        wx.Yield()
        self.assertEqual(self.tab.cfl_grid.GetCellValue(0, 3), "12")
        self.assertEqual(self.tab.cfl_grid.GetCellValue(0, 4), "5")

    def test_export_card_width_stable_across_languages(self):
        """Export card width remains constant when toggling between English and German."""
        self.frame.SetSize((1320, 620))
        self.frame.Layout()
        wx.Yield()
        width_en = self.tab._export_wrap.GetSize().width

        self.translator.update_selected_language("de")
        self.tab.refresh_gui_text()
        self.frame.Layout()
        wx.Yield()
        width_de = self.tab._export_wrap.GetSize().width

        self.translator.update_selected_language("en")
        self.tab.refresh_gui_text()
        self.frame.Layout()
        wx.Yield()
        width_en_back = self.tab._export_wrap.GetSize().width

        self.assertEqual(width_en, width_de)
        self.assertEqual(width_en, width_en_back)


class TestHelpPopUp(unittest.TestCase):
    """Verify HelpPopUp tab switching, inline language toggle, and disabled state on Code Documentation."""

    @classmethod
    def setUpClass(cls):
        cls.app = wx.App.Get() or wx.App(False)

    def setUp(self):
        self.parent = wx.Frame(None, title="Parent")
        self.translator = Translator(language="en")
        self.help_win = dlnt_GUI.HelpPopUp(self.parent, self.translator, _REPO_ROOT)
        wx.Yield()

    def tearDown(self):
        if getattr(self, "help_win", None):
            self.help_win.Destroy()
            wx.Yield()
        if getattr(self, "parent", None):
            self.parent.Destroy()
            wx.Yield()

    def test_language_toggle_disabled_only_on_code_doc(self):
        """Language toggle is disabled and nav buttons are shown only on Code Documentation."""
        nav_buttons = (self.help_win.btn_nav_back, self.help_win.btn_nav_forward, self.help_win.btn_nav_home)

        self.assertEqual(self.help_win._active_tab, "application")
        self.assertTrue(self.help_win.lang_toggle._enabled)
        self.assertFalse(self.help_win._code_doc_loaded)
        for btn in nav_buttons:
            self.assertFalse(btn.IsShown())

        self.help_win._select_tab("foundations")
        self.assertTrue(self.help_win.lang_toggle._enabled)
        for btn in nav_buttons:
            self.assertFalse(btn.IsShown())

        self.help_win._select_tab("documentation_code")
        self.assertFalse(self.help_win.lang_toggle._enabled)
        self.assertTrue(self.help_win._code_doc_loaded)
        for btn in nav_buttons:
            self.assertTrue(btn.IsShown())

        # Clicking toggle while disabled on Code Documentation must not change language
        self.help_win.lang_toggle._on_click(None)
        self.assertEqual(self.help_win._doc_lang, "en")

        self.help_win._select_tab("application")
        self.assertTrue(self.help_win.lang_toggle._enabled)
        for btn in nav_buttons:
            self.assertFalse(btn.IsShown())

    def test_language_switch_updates_tab_labels(self):
        """Switching language updates HelpPopUp title, tab labels, nav controls, and document language."""
        self.assertEqual(self.help_win.btn_nav_home.GetLabel(), "Home")
        self.help_win._on_language_change("de")
        wx.Yield()
        self.assertEqual(self.help_win._doc_lang, "de")
        self.assertEqual(self.help_win.GetTitle(), "Hilfe")
        self.assertEqual(self.help_win.btn_nav_home.GetLabel(), "Start")
        self.assertEqual(self.help_win._tab_buttons["application"]._label, "Anwendung")
        self.assertEqual(self.help_win._tab_buttons["foundations"]._label, "Grundlagen")
        self.assertEqual(self.help_win._tab_buttons["documentation_code"]._label, "Codedokumentation")
        self.help_win._on_nav_home(None)
        wx.Yield()

    def test_ensure_wx_app_recovers_from_cleared_instance(self):
        """_ensure_wx_app restores wx.GetApp() after Visum COM calls (e.g. IO.LoadNet) clear it."""
        dlnt_GUI._ensure_wx_app()
        original_app = wx.GetApp()
        self.assertIsNotNone(original_app)
        try:
            wx.App.SetInstance(None)
            self.assertIsNone(wx.GetApp())
            dlnt_GUI._ensure_wx_app()
            self.assertIs(wx.GetApp(), original_app)
            brush = wx.Brush(wx.Colour(0, 0, 0))
            self.assertTrue(brush.IsOk())
        finally:
            if wx.GetApp() is None and original_app is not None:
                wx.App.SetInstance(original_app)


if __name__ == "__main__":
    unittest.main()
