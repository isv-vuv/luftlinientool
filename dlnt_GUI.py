## @package dlnt_GUI
# @brief Graphical User Interface for the Direct-Line Network Tool
#
# This module provides the wxPython graphical interface for the Direct-Line Network Tool (DLNT),
# allowing users to interactively:
# - Import zone data from a PTV Visum model
# - Configure zone attributes and CFL calculation parameters
# - Execute direct-line network calculations
# - Export matrices and link networks back into PTV Visum
# - Browse user and code documentation in a multilingual help popup
#
# @author MaS
# @date 2022
#
# @note This GUI is implemented using the wxPython framework.
# See DirectLineNetworkCalculator for the underlying calculation logic.


import sys
from pathlib import Path


_SCRIPT_DIR = Path(__file__).resolve().parent
if str(_SCRIPT_DIR) in sys.path:
    sys.path.remove(str(_SCRIPT_DIR))
sys.path.insert(0, str(_SCRIPT_DIR))

# PTV Visum keeps one embedded Python interpreter alive across script runs.
# Clear cached local modules on direct script launch so updated files or runs
# from another folder always load the modules next to this dlnt_GUI.py.
if __name__ == "__main__":
    for _mod_name in ("localisation.language_management", "localisation", "cfl_directlinenetwork_tool"):
        sys.modules.pop(_mod_name, None)

import wx
import wx.grid
import wx.html2
import logging
import warnings

import cfl_directlinenetwork_tool as dlnt
from localisation.language_management import Translator, detect_visum_language


def _configure_file_logging(visum=None) -> Path:
    """Route all logging to dlnt_GUI.log next to this script (file only).

    Removing StreamHandlers prevents Visum's embedded Python from intercepting
    sys.stderr writes as modal Warning popups or deadlocking the wx UI loop.
    """
    path_logfile = _SCRIPT_DIR / Path(__file__).name.replace(".py", ".log")

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    for existing_h in root_logger.handlers[:]:
        root_logger.removeHandler(existing_h)
        try:
            existing_h.close()
        except Exception:
            pass

    logger_format = logging.Formatter("%(asctime)s [%(levelname)-7s] %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
    file_handler = logging.FileHandler(path_logfile, mode="w", encoding="utf-8")
    file_handler.setFormatter(logger_format)
    root_logger.addHandler(file_handler)

    # Redirect Python warnings (e.g. pandas FutureWarning during export_net) away from
    # Visum's sys.stderr modal Warning popup interceptor directly into dlnt_GUI.log.
    def _log_warning(message, category, filename, lineno, file=None, line=None):
        logging.warning("%s:%s: %s: %s", filename, lineno, category.__name__, message)

    warnings.showwarning = _log_warning
    warnings.filterwarnings("ignore", category=FutureWarning)
    return path_logfile


# ---------------------------------------------------------------------------
# UI palette & custom flat widgets
# ---------------------------------------------------------------------------
_UI_BG          = wx.Colour(248, 250, 252)  # #f8fafc
_UI_CARD        = wx.Colour(255, 255, 255)  # #ffffff
_UI_BORDER      = wx.Colour(203, 213, 225)  # #cbd5e1
_UI_BORDER_SOFT = wx.Colour(226, 232, 240)  # #e2e8f0
_UI_TEXT        = wx.Colour(15, 23, 42)     # #0f172a
_UI_BODY        = wx.Colour(51, 65, 85)     # #334155
_UI_MUTED       = wx.Colour(100, 116, 139)  # #64748b
_UI_BLUE        = wx.Colour(37, 99, 235)    # #2563eb
_UI_BLUE_HOVER  = wx.Colour(29, 78, 216)    # #1d4ed8
_UI_GREEN       = wx.Colour(16, 185, 129)   # #10b981
_UI_GREEN_HOVER = wx.Colour(5, 150, 105)    # #059669
_UI_HOVER_BG    = wx.Colour(241, 245, 249)  # #f1f5f9
_UI_DANGER      = wx.Colour(185, 28, 28)    # #b91c1c
_UI_DANGER_BDR  = wx.Colour(254, 202, 202)  # #fecaca
_UI_DANGER_HOV  = wx.Colour(254, 242, 242)  # #fef2f2
_UI_DISABLED_BG = wx.Colour(248, 250, 252)  # #f8fafc
_UI_DISABLED_FG = wx.Colour(148, 163, 184)  # #94a3b8

_WX_APP_REF = None


def _ensure_wx_app():
    """Restore wxPython's global wx.App reference if a Visum COM call (e.g. IO.LoadNet) cleared it."""
    global _WX_APP_REF
    app = wx.GetApp()
    if app is not None:
        _WX_APP_REF = app
    elif _WX_APP_REF is not None:
        try:
            wx.App.SetInstance(_WX_APP_REF)
        except Exception:
            pass


class _FlatButton(wx.Panel):
    """Flat, rounded button with hover/disabled states (drop-in for wx.Button)."""

    def __init__(self, parent, label: str = "", *, variant: str = "secondary", height: int = 38):
        super().__init__(parent, style=wx.NO_BORDER)
        self._label = label
        self._variant = variant
        self._hover = False
        self._pressed = False
        self._enabled = True
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.SetMinSize((-1, height))
        self._cursor_hand = wx.Cursor(wx.CURSOR_HAND)
        self._cursor_arrow = wx.Cursor(wx.CURSOR_ARROW)
        self.SetCursor(self._cursor_hand)

        self.Bind(wx.EVT_PAINT, self._on_paint)
        self.Bind(wx.EVT_ENTER_WINDOW, self._on_enter)
        self.Bind(wx.EVT_LEAVE_WINDOW, self._on_leave)
        self.Bind(wx.EVT_LEFT_DOWN, self._on_down)
        self.Bind(wx.EVT_LEFT_UP, self._on_up)

    def SetLabel(self, label: str):
        self._label = str(label)
        self.Refresh()

    def GetLabel(self) -> str:
        return self._label

    def Enable(self, enable: bool = True):
        new_state = bool(enable)
        self._enabled = new_state
        try:
            self.SetCursor(self._cursor_hand if self._enabled else self._cursor_arrow)
        except Exception:
            pass
        super().Enable(self._enabled)
        self.Refresh()
        return True

    def _palette(self):
        if not self._enabled:
            return _UI_DISABLED_BG, _UI_BORDER_SOFT, _UI_DISABLED_FG, False
        if self._variant == "green":
            bg = _UI_GREEN_HOVER if (self._hover or self._pressed) else _UI_GREEN
            return bg, _UI_GREEN_HOVER, _UI_CARD, True
        if self._variant == "blue":
            bg = _UI_BLUE_HOVER if (self._hover or self._pressed) else _UI_BLUE
            return bg, _UI_BLUE_HOVER, _UI_CARD, True
        if self._variant == "danger":
            bg = _UI_DANGER_HOV if (self._hover or self._pressed) else _UI_CARD
            return bg, _UI_DANGER_BDR, _UI_DANGER, False
        bg = _UI_HOVER_BG if (self._hover or self._pressed) else _UI_CARD
        return bg, _UI_BORDER, _UI_BODY, False

    def _on_enter(self, _evt):
        if self._enabled:
            self._hover = True
            self.Refresh()

    def _on_leave(self, _evt):
        self._hover = False
        self._pressed = False
        self.Refresh()

    def _on_down(self, _evt):
        if self._enabled:
            self.SetFocus()
            self._pressed = True
            self.Refresh()

    def _on_up(self, _evt):
        if self._enabled and self._pressed:
            self._pressed = False
            self.Refresh()
            evt = wx.CommandEvent(wx.wxEVT_BUTTON, self.GetId())
            evt.SetEventObject(self)
            self.GetEventHandler().ProcessEvent(evt)

    def _on_paint(self, _evt):
        _ensure_wx_app()
        dc = wx.AutoBufferedPaintDC(self)
        try:
            w, h = self.GetClientSize()
            dc.SetBackground(wx.Brush(self.GetParent().GetBackgroundColour()))
            dc.Clear()

            bg, border, fg, is_bold = self._palette()
            dc.SetBrush(wx.Brush(bg))
            dc.SetPen(wx.Pen(border, 1))
            dc.DrawRoundedRectangle(0, 0, max(1, w), max(1, h), 6)

            font = self.GetFont()
            font.SetPointSize(9)
            if is_bold:
                font.SetWeight(wx.FONTWEIGHT_BOLD)
            dc.SetFont(font)
            dc.SetTextForeground(fg)
            lines = self._label.splitlines() or [""]
            extents = [dc.GetTextExtent(line) for line in lines]
            line_gap = 2
            total_h = sum(th for _, th in extents) + line_gap * max(0, len(lines) - 1)
            y = int((h - total_h) / 2)
            for line, (tw, th) in zip(lines, extents):
                dc.DrawText(line, int((w - tw) / 2), y)
                y += th + line_gap
        except Exception:
            pass


class _FlatProgressBar(wx.Panel):
    """Slim full-width progress bar (#e2e8f0 track, #2563eb fill)."""

    def __init__(self, parent, height: int = 6):
        super().__init__(parent, style=wx.NO_BORDER)
        self._value = 0
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.SetMinSize((-1, height))
        self.Bind(wx.EVT_PAINT, self._on_paint)

    def SetValue(self, pct: int):
        self._value = max(0, min(100, int(pct)))
        self.Refresh()

    def _on_paint(self, _evt):
        _ensure_wx_app()
        try:
            dc = wx.AutoBufferedPaintDC(self)
            w, h = self.GetClientSize()
            dc.SetBackground(wx.Brush(_UI_BORDER_SOFT))
            dc.Clear()
            if self._value > 0:
                fill_w = int(round(w * (self._value / 100.0)))
                dc.SetPen(wx.TRANSPARENT_PEN)
                dc.SetBrush(wx.Brush(_UI_BLUE))
                dc.DrawRectangle(0, 0, fill_w, h)
        except Exception:
            pass


class _SegmentedToggle(wx.Panel):
    """Modern segmented pill toggle (e.g. EN | DE) for instant language switching."""

    def __init__(self, parent, options: list[tuple[str, str]], selected_key: str, on_change, height: int = 34):
        super().__init__(parent, style=wx.NO_BORDER)
        self._options = list(options)
        self._selected = selected_key
        self._hover_idx = -1
        self._enabled = True
        self._on_change = on_change
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.SetMinSize((190, height))
        self._cursor_hand = wx.Cursor(wx.CURSOR_HAND)
        self._cursor_arrow = wx.Cursor(wx.CURSOR_ARROW)
        self.SetCursor(self._cursor_hand)

        self.Bind(wx.EVT_PAINT, self._on_paint)
        self.Bind(wx.EVT_LEFT_DOWN, self._on_click)
        self.Bind(wx.EVT_MOTION, self._on_motion)
        self.Bind(wx.EVT_LEAVE_WINDOW, self._on_leave)

    def Enable(self, enable: bool = True):
        """Enable or disable the segmented toggle and update its visual state."""
        new_state = bool(enable)
        self._enabled = new_state
        if not self._enabled:
            self._hover_idx = -1
        try:
            self.SetCursor(self._cursor_hand if self._enabled else self._cursor_arrow)
        except Exception:
            pass
        super().Enable(self._enabled)
        self.Refresh()
        return True

    def set_selected(self, key: str):
        if key != self._selected:
            self._selected = key
            self.Refresh()

    def _hit_index(self, x: int) -> int:
        w = max(1, self.GetClientSize().width)
        n = max(1, len(self._options))
        idx = int(x * n // w)
        return max(0, min(n - 1, idx))

    def _on_motion(self, evt):
        if not self._enabled:
            return
        idx = self._hit_index(evt.GetX())
        if idx != self._hover_idx:
            self._hover_idx = idx
            self.Refresh()

    def _on_leave(self, _evt):
        if self._hover_idx != -1:
            self._hover_idx = -1
            self.Refresh()

    def _on_click(self, evt):
        if not self._enabled:
            return
        try:
            self.SetFocus()
            idx = self._hit_index(evt.GetX())
            key = self._options[idx][0]
            if key != self._selected:
                self._selected = key
                self.Refresh()
                if self._on_change is not None:
                    self._on_change(key)
        except Exception:
            logging.exception("Error handling segmented toggle click")

    def _on_paint(self, _evt):
        _ensure_wx_app()
        try:
            dc = wx.AutoBufferedPaintDC(self)
            w, h = self.GetClientSize()
            dc.SetBackground(wx.Brush(self.GetParent().GetBackgroundColour()))
            dc.Clear()

            # Outer pill track
            track_border = _UI_BORDER if self._enabled else _UI_BORDER_SOFT
            track_bg = _UI_BG if self._enabled else _UI_DISABLED_BG
            dc.SetPen(wx.Pen(track_border, 1))
            dc.SetBrush(wx.Brush(track_bg))
            dc.DrawRoundedRectangle(0, 0, w, h, 8)

            n = max(1, len(self._options))
            pad = 3
            seg_w = (w - 2 * pad) / float(n)
            font_active = wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
            font_normal = wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL)

            for i, (key, label) in enumerate(self._options):
                sx = int(round(pad + i * seg_w))
                sw = int(round(pad + (i + 1) * seg_w)) - sx
                is_sel = (key == self._selected)
                if not self._enabled:
                    if is_sel:
                        dc.SetPen(wx.TRANSPARENT_PEN)
                        dc.SetBrush(wx.Brush(_UI_BORDER_SOFT))
                        dc.DrawRoundedRectangle(sx, pad, sw, h - 2 * pad, 6)
                        dc.SetFont(font_active)
                        dc.SetTextForeground(_UI_MUTED)
                    else:
                        dc.SetFont(font_normal)
                        dc.SetTextForeground(_UI_DISABLED_FG)
                elif is_sel:
                    dc.SetPen(wx.TRANSPARENT_PEN)
                    dc.SetBrush(wx.Brush(_UI_BLUE))
                    dc.DrawRoundedRectangle(sx, pad, sw, h - 2 * pad, 6)
                    dc.SetFont(font_active)
                    dc.SetTextForeground(wx.Colour(255, 255, 255))
                else:
                    if i == self._hover_idx:
                        dc.SetPen(wx.TRANSPARENT_PEN)
                        dc.SetBrush(wx.Brush(wx.Colour(226, 232, 240)))
                        dc.DrawRoundedRectangle(sx, pad, sw, h - 2 * pad, 6)
                    dc.SetFont(font_normal)
                    dc.SetTextForeground(_UI_BODY)
                tw, th = dc.GetTextExtent(label)
                dc.DrawText(label, sx + (sw - tw) // 2, (h - th) // 2)
        except Exception:
            logging.exception("Error painting segmented toggle")


def _max_translated_text_width(window: wx.Window, font: wx.Font, keys: list[str], translator) -> int:
    """Measure the widest translated string across all languages for the given keys."""
    dc = wx.ClientDC(window)
    dc.SetFont(font)
    max_w = 0
    all_langs = getattr(translator, "translations", {}) or {}
    if all_langs:
        for lang_dict in all_langs.values():
            for key in keys:
                text = str(lang_dict.get(key, "") or "")
                for line in text.splitlines() or [""]:
                    if line:
                        max_w = max(max_w, dc.GetTextExtent(line)[0])
    else:
        for key in keys:
            text = str(translator.translate(key) or "")
            for line in text.splitlines() or [""]:
                if line:
                    max_w = max(max_w, dc.GetTextExtent(line)[0])
    return max_w


def _make_card(parent, title: str):
    """Create a white card with a crisp 1px border and bold header."""
    border_wrap = wx.Panel(parent)
    border_wrap.SetBackgroundColour(_UI_BORDER_SOFT)
    wrap_sizer = wx.BoxSizer(wx.VERTICAL)

    card = wx.Panel(border_wrap)
    card.SetBackgroundColour(_UI_CARD)
    card_sizer = wx.BoxSizer(wx.VERTICAL)

    title_lbl = wx.StaticText(card, -1, title)
    t_font = title_lbl.GetFont()
    t_font.SetPointSize(10)
    t_font.SetWeight(wx.FONTWEIGHT_BOLD)
    title_lbl.SetFont(t_font)
    title_lbl.SetForegroundColour(_UI_TEXT)
    card_sizer.Add(title_lbl, 0, wx.LEFT | wx.RIGHT | wx.TOP, 14)

    divider = wx.Panel(card, size=(-1, 1), style=wx.NO_BORDER)
    divider.SetMinSize((-1, 1))
    divider.SetMaxSize((-1, 1))
    divider.SetBackgroundColour(_UI_BORDER_SOFT)
    card_sizer.Add(divider, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.TOP, 10)

    content_sizer = wx.BoxSizer(wx.VERTICAL)
    card_sizer.Add(content_sizer, 1, wx.EXPAND | wx.ALL, 14)
    card.SetSizer(card_sizer)

    wrap_sizer.Add(card, 1, wx.EXPAND | wx.ALL, 1)
    border_wrap.SetSizer(wrap_sizer)
    return border_wrap, card, title_lbl, content_sizer


class _GridBoolProxy:
    """Thin adapter exposing a CheckBox-like API backed by column 0 of a wx.grid.Grid."""

    def __init__(self, grid: wx.grid.Grid, row: int, label: str):
        self._grid = grid
        self._row = row
        self.Label = label

    def IsChecked(self) -> bool:
        return self._grid.GetCellValue(self._row, 0) == "1"

    @property
    def Value(self) -> int:
        return 1 if self.IsChecked() else 0

    def SetValue(self, val: bool):
        self._grid.SetCellValue(self._row, 0, "1" if val else "")

    def SetLabel(self, label: str):
        self.Label = label


class _GridIntProxy:
    """Thin adapter exposing a SpinCtrl-like API backed by a numeric column of a wx.grid.Grid."""

    def __init__(self, grid: wx.grid.Grid, row: int, col: int):
        self._grid = grid
        self._row = row
        self._col = col
        self._min = 0
        self._max = 999999

    @property
    def Value(self) -> int:
        try:
            return int(float(self._grid.GetCellValue(self._row, self._col) or 0))
        except (ValueError, TypeError):
            return 0

    def GetValue(self) -> int:
        return self.Value

    def SetValue(self, val: int):
        clamped = max(self._min, min(self._max, int(val)))
        self._grid.SetCellValue(self._row, self._col, str(clamped))

    def SetRange(self, min_val: int, max_val: int):
        self._min = int(min_val)
        self._max = max(int(min_val), int(max_val))

    def Enable(self, enable: bool = True):
        self._grid.SetReadOnly(self._row, self._col, not bool(enable))
        self._grid.SetCellBackgroundColour(
            self._row, self._col, _UI_CARD if enable else _UI_DISABLED_BG
        )
        self._grid.SetCellTextColour(
            self._row, self._col, _UI_TEXT if enable else _UI_DISABLED_FG
        )


class _CenteredBoolRenderer(wx.grid.GridCellRenderer):
    """Draws a crisp, pixel-perfect centered checkbox inside column 0."""

    def Draw(self, grid, attr, dc, rect, row, col, isSelected):
        _ensure_wx_app()
        try:
            bg = grid.GetSelectionBackground() if isSelected else attr.GetBackgroundColour()
            dc.SetPen(wx.TRANSPARENT_PEN)
            dc.SetBrush(wx.Brush(bg))
            dc.DrawRectangle(rect)

            checked = grid.GetCellValue(row, col) == "1"
            box = 15
            bx = rect.x + (rect.width - box) // 2
            by = rect.y + (rect.height - box) // 2

            if checked:
                dc.SetPen(wx.Pen(_UI_BLUE, 1))
                dc.SetBrush(wx.Brush(_UI_BLUE))
                dc.DrawRoundedRectangle(bx, by, box, box, 3)
                dc.SetPen(wx.Pen(wx.Colour(255, 255, 255), 2))
                dc.DrawLine(bx + 3, by + 8, bx + 6, by + 11)
                dc.DrawLine(bx + 6, by + 11, bx + 12, by + 4)
            else:
                dc.SetPen(wx.Pen(_UI_BORDER, 1))
                dc.SetBrush(wx.Brush(_UI_CARD))
                dc.DrawRoundedRectangle(bx, by, box, box, 3)
        except Exception:
            logging.exception("Error drawing centered checkbox cell")

    def GetBestSize(self, grid, attr, dc, row, col):
        return wx.Size(24, 24)

    def Clone(self):
        return _CenteredBoolRenderer()


# ===== Helper Functions =====
## Loads all Visum zone attributes.
#  @param Visum The Visum instance to get attributes from.
#  @return A list of all zone attribute IDs.
def get_attr_zones(Visum):
    list_attr = Visum.Net.Zones.Attributes.GetAll
    list_attr_id = [attr.ID for attr in list_attr]

    return list_attr_id


# ======= Classes ======

## @class DirectLineNetworkToolFrame
#  @brief Defines the complete window, creates the individual components and connects them with the logic.
#
#  The `DirectLineNetworkToolFrame` class is the main window of the application.
#  It creates and manages all UI components,
#  handles user interactions, and connects the UI with the underlying logic.
class DirectLineNetworkToolFrame(wx.Frame):
    ## Initializes the main application window.
    #  @param translator The translator object to handle language localisation.
    def __init__(self, translator):
        super().__init__(parent=None, style=wx.DEFAULT_FRAME_STYLE | wx.STAY_ON_TOP)
        _ensure_wx_app()

        self.translator = translator # Pointer to translator

        # ===== Attributes =====
        self.buttons_value_n_supplier = None
        self.cb_origin = None
        self.cb_destination = None
        self.cb_cfl = None
        self.buttons_cfl_value = None
        self.buttons_value_k_neighbor_cfl = None
        self.button_cfl_active = None
        self.dln_calculator = None
        self.default_k_neighbor = 1
        self.default_no_supplier = 0
        self.attr_cfl = "TypeNo"
        self.attr_origin = None
        self.attr_destination = None

        # If Visum exists -> do nothing
        # otherwise open a window to select a file
        try:
            # tests if the variable Visum exists
            global Visum
            Visum
        except NameError:
            import win32com.client as com
            defDir = Path.cwd()
            with wx.FileDialog(self,
                               self.translator.translate('file_selection'),
                               str(defDir),
                               wildcard=(self.translator.translate('ver_files')+ " (*.ver)|*.ver"), # Use self.translator
                               style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST) as file_dlg:
                if file_dlg.ShowModal() == wx.ID_CANCEL:
                    return  # the user changed their mind
                source = Path(file_dlg.Path)

            if source.suffix == ".ver":
                version = 250
                Visum = com.Dispatch(f"Visum.Visum.{version}")
                logging.info('open visum file: {}'.format(source))
                Visum.LoadVersion(source)

        self.visum = Visum
        _configure_file_logging(self.visum)
        visum_lang = detect_visum_language(self.visum, default=self.translator.get_selected_language())
        self.translator.update_selected_language(visum_lang)
        try:
            raw_vlang = self.visum.GetCurrentLanguage()
        except Exception:
            raw_vlang = "unknown"
        logging.info("GUI language set to '%s' (Visum: %s)", visum_lang, raw_vlang)
        self.list_attr = get_attr_zones(self.visum)

        self.attr_origin = None
        self.attr_destination = None
        self.attr_cfl = "TypeNo"
        self.attr_dist_fcn = "euclidean"

        self.__set_layout__()
        self.__set_properties__()
        self.__bind_events__()

        self.Show()

        # Fit to best size so Export to Visum & Tools are 100% visible on open without resizing
        self.panel.Layout()
        best = self.panel.GetBestSize()
        min_w = max(1320, best.width + 36)
        min_h = max(620, best.height + 64)
        self.SetMinSize((min_w, min_h))
        self.SetSize((min_w, min_h))
        self.CentreOnScreen()
        self.Layout()
        self.SendSizeEvent()

        self.Raise()
        self.SetFocus()

        # Auto-import data once the wx MainLoop is active
        wx.CallAfter(self.event_import_data, None)

    ## Sets the properties of the main window.
    #  Configures window title, size, and initializes default values.
    def __set_properties__(self):
        self.SetTitle(self.translator.translate('app_title'))
        self.__set_values_cfl_buttons__()
        self.event_set_default()

    ## Sets up the layout of the main window.
    #  Creates and arranges all UI components with a full-width progress bar.
    def __set_layout__(self):
        self.SetBackgroundColour(_UI_BG)
        self.panel = wx.Panel(self)
        self.panel.SetBackgroundColour(_UI_BG)

        root_sizer = wx.BoxSizer(wx.VERTICAL)

        # ---- Main content (directly inside panel, no redundant header or Notebook tab) ----
        self.tabMain = MainTab(self.panel, self.translator)

        # ---- Right action card ----
        side_wrap, self.side_panel, self._lbl_side_title, side_sizer = _make_card(
            self.panel, "Tools"
        )
        _lang_opts = [("en", "English"), ("de", "Deutsch")]
        side_btn_font = wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL)
        side_w = max(
            190,
            _max_translated_text_width(
                self.side_panel,
                side_btn_font,
                [
                    'menu_reset_calculations',
                    'menu_set_defaults',
                    'menu_info',
                    'toolbar_filter_inserted_links',
                    'toolbar_delete_inserted_links',
                ],
                self.translator,
            ) + 28,
        )

        self.lang_toggle = _SegmentedToggle(
            self.side_panel,
            _lang_opts,
            selected_key=self.translator.get_selected_language(),
            on_change=self.set_language,
            height=34,
        )
        self.lang_toggle.SetMinSize((side_w, 34))
        side_sizer.Add(self.lang_toggle, 0, wx.EXPAND | wx.BOTTOM, 12)

        self.btn_side_reset = _FlatButton(self.side_panel, self.translator.translate('menu_reset_calculations'), height=36)
        self.btn_side_defaults = _FlatButton(self.side_panel, self.translator.translate('menu_set_defaults'), height=36)
        self.btn_side_info = _FlatButton(self.side_panel, self.translator.translate('menu_info'), height=36)
        self.btn_side_filter = _FlatButton(self.side_panel, self.translator.translate('toolbar_filter_inserted_links'), height=36)
        self.btn_side_delete = _FlatButton(self.side_panel, self.translator.translate('toolbar_delete_inserted_links'), variant="danger", height=36)

        for btn in (self.btn_side_reset,
                    self.btn_side_defaults, self.btn_side_info, self.btn_side_filter, self.btn_side_delete):
            btn.SetMinSize((side_w, 36))
            side_sizer.Add(btn, 0, wx.EXPAND | wx.BOTTOM, 8)

        side_wrap.SetMinSize((side_w + 30, -1))
        side_wrap.SetMaxSize((side_w + 30, -1))

        side_sizer.AddStretchSpacer()

        body_sizer = wx.BoxSizer(wx.HORIZONTAL)
        body_sizer.Add(self.tabMain, 1, wx.EXPAND | wx.ALL, 12)
        body_sizer.Add(side_wrap, 0, wx.EXPAND | wx.TOP | wx.RIGHT | wx.BOTTOM, 12)
        root_sizer.Add(body_sizer, 1, wx.EXPAND)

        # ---- Full-width slim progress bar across the entire window ----
        self.progress_bar = _FlatProgressBar(self.panel, height=5)
        root_sizer.Add(self.progress_bar, 0, wx.EXPAND)

        self.panel.SetSizer(root_sizer)
        self.CreateStatusBar()


    ## Binds event handlers to UI elements.
    # Sets up all event bindings for menu items, toolbar buttons, and other UI elements.
    ## Binds event handlers to UI elements in the main tab.
    #  Sets up all event bindings for buttons and combo boxes in the main tab,
    #  connecting them to the appropriate event handlers in the parent frame.
    def __bind_events__(self):
        # Event Handler
        # bind the menu event to an event handler, share QuitBtn event
        self.Bind(wx.EVT_CLOSE, self.event_quit_button)

        # Side panel buttons
        self.btn_side_reset.Bind(wx.EVT_BUTTON, self.event_reset)
        self.btn_side_defaults.Bind(wx.EVT_BUTTON, self.event_set_default)
        self.btn_side_info.Bind(wx.EVT_BUTTON, self.event_info)
        self.btn_side_filter.Bind(wx.EVT_BUTTON, self.event_filter)
        self.btn_side_delete.Bind(wx.EVT_BUTTON, self.event_delete_links)

        self.panel.Bind(wx.EVT_LEFT_DOWN, lambda evt: (self.tabMain.commit_grid_edits(), evt.Skip()))
        self.side_panel.Bind(wx.EVT_LEFT_DOWN, lambda evt: (self.tabMain.commit_grid_edits(), evt.Skip()))


    ## Sets the values and ranges for the CFL buttons.
    #  Configures the range and initial values for the CFL value buttons based on the maximum value of the selected attribute.
    def __set_values_cfl_buttons__(self):
        max_value_cfl = int(self.visum.Net.AttValue(f"Max:Zones\\{self.attr_cfl}"))
        idx = 0
        for btn in self.buttons_cfl_value.values():
            btn.SetRange(0, max_value_cfl)
            btn.SetValue(idx)
            idx += 1

    ## Switches the UI language immediately without a popup dialog.
    def set_language(self, selected_language: str):
        if getattr(self, "tabMain", None) is not None:
            self.tabMain.commit_grid_edits()
        if selected_language != self.translator.get_selected_language():
            self.translator.update_selected_language(selected_language)
            self.refresh_gui_text()
            if self.dln_calculator is not None:
                self.dln_calculator.update_label_cfl()

    ## Event handler for setting default values.
    #  Resets all input fields to their default values, including neighbor counts,
    #  supplier counts, and attribute selections.
    #  @param event The event object (optional).
    def event_set_default(self, event=None):
        # functional, may need to add default attribute values for CFL
        if getattr(self, "tabMain", None) is not None:
            self.tabMain.commit_grid_edits()

        self.buttons_value_k_neighbor_cfl['cfl_0'].SetValue(self.default_k_neighbor) # Reverted to 'cfl_0'
        self.buttons_value_k_neighbor_cfl['cfl_1'].SetValue(self.default_k_neighbor)
        self.buttons_value_k_neighbor_cfl['cfl_2'].SetValue(self.default_k_neighbor)
        self.buttons_value_k_neighbor_cfl['cfl_3'].SetValue(self.default_k_neighbor)
        self.buttons_value_k_neighbor_cfl['cfl_4'].SetValue(self.default_k_neighbor)
        self.buttons_value_k_neighbor_cfl['cfl_5'].SetValue(self.default_k_neighbor)

        for key in ('cfl_0', 'cfl_1', 'cfl_2', 'cfl_3', 'cfl_4', 'cfl_5'):
            self.buttons_value_n_supplier[key].SetValue(self.default_no_supplier)

        self.cb_cfl.SetValue("TypeNo")
        self.cb_origin.SetSelection(0)
        self.cb_destination.SetSelection(0)

        self.SetStatusText(self.translator.translate('status_set_defaults'))

    ## Event handler for attribute selection changes.
    #  Updates the appropriate attribute based on which combo box triggered the event,
    #  reinitializes the calculator with the new attributes, and updates the status bar.
    #  @param event The event object.
    def event_choose_attr(self, event):
        attr = event.GetEventObject().GetStringSelection()

        if event.GetEventObject().Label == 'attr_cfl':
            self.attr_cfl = attr
            # Adjust buttons for attribute values
            self.__set_values_cfl_buttons__()

        elif event.GetEventObject().Label == 'attr_origin':
            if attr == 'None':
                self.attr_origin = None
            else:
                self.attr_origin = attr
        elif event.GetEventObject().Label == 'attr_destination':
            if attr == 'None':
                self.attr_destination = None
            else:
                self.attr_destination = attr
        elif event.GetEventObject().Label == 'attr_dist_fcn':
            self.attr_dist_fcn = attr
        else:
            logging.warning("should never happen")

        # Creating a new Calculator instance
        if self.visum is not None:
            # Initialize Calculator instance
            self.dln_calculator = dlnt.DirectLineNetworkCalculator(self.visum, attr_cfl=self.attr_cfl, max_distance=1,
                                                                   no_suppliers=0, attr_orig=self.attr_origin,
                                                                   attr_dest=self.attr_destination,
                                                                   translator=self.translator)
            # Pass current parameters
            self.update_param_cfl()
        else:
            logging.warning("Handling of file type is not implemented")
        self.SetStatusText(self.translator.translate('status_attribute_applied_reimport_reset'))

    def set_progress(self, current: int, total: int, message: str = ""):
        """Update the full-width progress bar and status bar without re-entering Visum's UI loop."""
        _ensure_wx_app()
        gauge = getattr(self, "progress_bar", None)
        if gauge is not None:
            total = max(1, int(total))
            pct = max(0, min(100, int(round(100.0 * current / total))))
            gauge.SetValue(pct)
            gauge.Update()
        if message:
            self.SetStatusText(message)
        sb = self.GetStatusBar()
        if sb is not None:
            sb.Refresh()
            sb.Update()

    ## Event handler for the calculate button.
    #  Updates the parameters from the UI, performs the main calculation,
    #  and updates the status bar to indicate completion.
    #  @param event The event object.
    def event_calculate(self, event):

        if self.dln_calculator is None:
            logging.warning("There is no calculator instance defined")
            wx.MessageBox(self.translator.translate('error_no_calculator_instance'), 'Info', wx.OK | wx.ICON_INFORMATION)
            return

        wx.BeginBusyCursor()
        try:
            self.update_param_cfl(log_settings=True)
            self.set_progress(0, 1, "Calculating...")
            self.dln_calculator.calculate_main(
                on_progress=lambda cur, tot, label: self.set_progress(
                    cur, tot, f"Calculating {label} ({cur}/{tot})..." if label else "Calculating..."
                )
            )
            self.set_progress(1, 1, self.translator.translate('status_calculation_performed'))
        except Exception as exc:
            logging.exception("Calculation failed: %s", exc)
            self.set_progress(0, 1, f"Calculation failed: {exc}")
            wx.MessageBox(f"Calculation failed:\n{exc}", "Error", wx.OK | wx.ICON_ERROR)
        finally:
            try:
                if wx.IsBusy():
                    wx.EndBusyCursor()
            except Exception:
                pass
            for handler in logging.getLogger().handlers:
                try:
                    handler.flush()
                except Exception:
                    pass

    ## Event handler for the quit button or window close event.
    #  Destroys the panel and frame, and exits the application's main loop.
    #  @param event The event object.
    def event_quit_button(self, event):
        root_logger = logging.getLogger()
        for handler in root_logger.handlers[:]:
            root_logger.removeHandler(handler)
            try:
                handler.close()
            except Exception:
                pass
        self.panel.Destroy()
        self.Destroy()
        wx.GetApp().ExitMainLoop()

    ## Event handler for importing data.
    #  Creates a new DirectLineNetworkCalculator instance with the current attributes,
    #  updates parameters, and updates the status bar.
    #  @param event The event object.
    def event_import_data(self, event):
        # Show loading feedback in status bar and busy cursor while data is being imported
        self.SetStatusText(self.translator.translate('status_loading_data') if
                           self.translator.translate('status_loading_data') != 'status_loading_data'
                           else "Loading data, please wait...")
        self.Refresh()
        self.Update()
        wx.BeginBusyCursor()
        try:
            if self.visum is not None:
                logging.info("=== Data Import ===")
                self.dln_calculator = dlnt.DirectLineNetworkCalculator(
                    self.visum,
                    attr_cfl=self.attr_cfl,
                    max_distance=1,
                    no_suppliers=0,
                    attr_orig=self.attr_origin,
                    attr_dest=self.attr_destination,
                    translator=self.translator,
                )
                self.update_param_cfl()
                self.SetStatusText(self.translator.translate('status_data_imported'))
            else:
                logging.warning("Handling of file type is not implemented")
                self.SetStatusText("No Visum connection available.")
        except Exception as exc:
            logging.exception("Failed to import data from Visum: %s", exc)
            self.SetStatusText(f"Import failed: {exc}")
            wx.MessageBox(f"Data import failed:\n{exc}", "Error", wx.OK | wx.ICON_ERROR)
        finally:
            try:
                if wx.IsBusy():
                    wx.EndBusyCursor()
            except Exception:
                pass
            for handler in logging.getLogger().handlers:
                try:
                    handler.flush()
                except Exception:
                    pass

    ## Event handler for the Info button.
    #  @param event The event object.
    def event_info(self, event):
        doc_base = _SCRIPT_DIR
        HelpPopUp(self, self.translator, doc_base)

    ## Event handler for resetting calculations.
    #  Initializes the results in the calculator, effectively clearing any previous calculations,
    #  and updates the status bar.
    #  @param event The event object.
    def event_reset(self, event):
        if self.dln_calculator is not None:
            self.dln_calculator.init_results()

        self.SetStatusText(self.translator.translate('status_results_deleted_may_reimport'))

    ## Event handler for exporting all results at once.
    #  Exports both matrix and network results for all CFL levels, deletes unused nodes,
    #  and updates the status bar.
    #  @param event The event object.
    def event_export_master(self, event):
        if self.dln_calculator is None:
            return
        wx.BeginBusyCursor()
        try:
            self.update_param_cfl()
            overwrite = bool(self.tabMain.cb_overwrite_matrix.GetValue())
            logging.info("=== Export All (matrices + network, overwrite=%s) ===", overwrite)
            self.set_progress(1, 3, "Exporting matrices...")
            self.dln_calculator.export_matrix(overwrite_existing=overwrite, log_header=False)
            _ensure_wx_app()
            self.set_progress(2, 3, "Exporting link network...")
            self.dln_calculator.export_net(links_additive=True)
            _ensure_wx_app()
            self.dln_calculator.delete_unused_nodes()
            _ensure_wx_app()
            self.tabMain.mark_exported()
            self.set_progress(3, 3, self.translator.translate('status_combined_results_imported'))
        except Exception as exc:
            logging.exception("Combined export failed: %s", exc)
            self.set_progress(0, 1, f"Export failed: {exc}")
            wx.MessageBox(f"Export failed:\n{exc}", "Error", wx.OK | wx.ICON_ERROR)
        finally:
            try:
                if wx.IsBusy():
                    wx.EndBusyCursor()
            except Exception:
                pass
            for handler in logging.getLogger().handlers:
                try:
                    handler.flush()
                except Exception:
                    pass

    ## Event handler for exporting MTX results for all currently checked CFL levels.
    #  Iterates over checked CFL checkboxes and exports the matrix for each selected level.
    #  @param event The event object.
    def event_export_mtx_selected(self, event):
        if self.dln_calculator is None:
            return
        self.update_param_cfl()
        selected = [cfl_level for cfl_level, cb in self.button_cfl_active.items() if cb.Value > 0]
        if not selected:
            wx.MessageBox(self.translator.translate('error_no_calculator_instance'), 'Info', wx.OK | wx.ICON_INFORMATION)
            return
        wx.BeginBusyCursor()
        try:
            overwrite = bool(self.tabMain.cb_overwrite_matrix.GetValue())
            total = len(selected)
            logging.info("=== Matrix Export (%d matrices, overwrite=%s) ===", total, overwrite)
            for idx, cfl_level in enumerate(selected, start=1):
                lbl = self.button_cfl_active[cfl_level].Label
                self.set_progress(idx - 1, total, f"Exporting matrix {lbl} ({idx}/{total})...")
                self.dln_calculator.export_matrix(list_cfl=[cfl_level], overwrite_existing=overwrite, log_header=False)
                _ensure_wx_app()
                self.set_progress(idx, total, f"Exported matrix {lbl} ({idx}/{total})")
            names = ", ".join(self.button_cfl_active[c].Label for c in selected)
            self.set_progress(total, total, f"{names}: {self.translator.translate('status_matrix_loaded_into_visum')}")
            self.tabMain.mark_exported(selected)
        except Exception as exc:
            logging.exception("Matrix export failed: %s", exc)
            self.set_progress(0, 1, f"Export failed: {exc}")
            wx.MessageBox(f"Matrix export failed:\n{exc}", "Error", wx.OK | wx.ICON_ERROR)
        finally:
            try:
                if wx.IsBusy():
                    wx.EndBusyCursor()
            except Exception:
                pass
            for handler in logging.getLogger().handlers:
                try:
                    handler.flush()
                except Exception:
                    pass

    ## Event handler for exporting Net results for all currently checked CFL levels.
    #  Iterates over checked CFL checkboxes and exports the network for each selected level.
    #  @param event The event object.
    def event_export_net_selected(self, event):
        if self.dln_calculator is None:
            return
        self.update_param_cfl()
        selected = [cfl_level for cfl_level, cb in self.button_cfl_active.items() if cb.Value > 0]
        if not selected:
            wx.MessageBox(self.translator.translate('error_no_calculator_instance'), 'Info', wx.OK | wx.ICON_INFORMATION)
            return
        wx.BeginBusyCursor()
        try:
            logging.info("=== Network Export (%d CFLs) ===", len(selected))
            self.set_progress(1, 3, "Exporting link network...")
            self.dln_calculator.export_net(links_additive=True, list_cfl=selected)
            _ensure_wx_app()
            self.set_progress(2, 3, "Cleaning unused nodes...")
            self.dln_calculator.delete_unused_nodes()
            _ensure_wx_app()
            names = ", ".join(self.button_cfl_active[c].Label for c in selected)
            self.tabMain.mark_exported(selected)
            self.set_progress(3, 3, f"{names}: {self.translator.translate('status_net_exported_imported')}")
        except Exception as exc:
            logging.exception("Failed to export link network: %s", exc)
            self.set_progress(0, 1, f"Export failed: {exc}")
            wx.MessageBox(f"Link network export failed:\n{exc}", "Error", wx.OK | wx.ICON_ERROR)
        finally:
            try:
                if wx.IsBusy():
                    wx.EndBusyCursor()
            except Exception:
                pass
            for handler in logging.getLogger().handlers:
                try:
                    handler.flush()
                except Exception:
                    pass

    ## Event handler for filtering links.
    #  Applies a filter to show only the links created by the calculator.
    #  @param event The event object.
    def event_filter(self, event):
        if self.dln_calculator is not None:
            self.dln_calculator.filter_links_cfl()
            _ensure_wx_app()

    ## Event handler for deleting links.
    #  Deletes all links created by the calculator and removes any unused nodes.
    #  @param event The event object.
    def event_delete_links(self, event):
        if self.dln_calculator is not None:
            self.dln_calculator.delete_added_links()
            _ensure_wx_app()
            self.dln_calculator.delete_unused_nodes()
            _ensure_wx_app()

    ## Updates the calculator parameters from the UI.
    #  Collects the current values from the UI controls and updates the calculator's parameters,
    #  including CFL levels, supplier counts, neighbor counts, and distance formula. Also logs the current settings.
    def update_param_cfl(self, log_settings: bool = False):
        if getattr(self, "tabMain", None) is not None:
            self.tabMain.commit_grid_edits()
        if self.dln_calculator is not None:
            # Use stable, language-independent keys ('cfl_0', 'cfl_1', etc.) for internal logic
            active_cfls = sorted(cfl_level for cfl_level, item in self.button_cfl_active.items() if item.Value > 0)
            dict_num_suppliers = {cfl_level: self.buttons_value_n_supplier[cfl_level].Value for cfl_level in active_cfls}
            dict_max_neighbor = {cfl_level: self.buttons_value_k_neighbor_cfl[cfl_level].Value for cfl_level in active_cfls}
            dict_cfl_values = {cfl_level: self.buttons_cfl_value[cfl_level].Value for cfl_level in active_cfls}

            self.dln_calculator.deg_neighbourhood_cfl = dict_max_neighbor
            self.dln_calculator.num_suppliers_cfl = dict_num_suppliers
            self.dln_calculator.cfl = dict_cfl_values
            self.dln_calculator.formula_dist = self.attr_dist_fcn

            # Update/Assign labels for user-friendly export names
            self.dln_calculator.update_label_cfl()

            if log_settings:
                logging.info(
                    "Settings: centrality=%s | origin=%s | destination=%s | dist=%s",
                    self.dln_calculator.attr_central_level,
                    self.dln_calculator.attr_is_from_zone,
                    self.dln_calculator.attr_is_to_zone,
                    self.dln_calculator.formula_dist,
                )


    ## Updates all text elements in the GUI to the current language.
    #  Also triggers refresh_gui_text on child components.
    def refresh_gui_text(self):
        # 1. Update main window title & header
        title = self.translator.translate('app_title')
        self.SetTitle(title)

        # 2. Update side panel controls
        self.lang_toggle.set_selected(self.translator.get_selected_language())
        self.btn_side_reset.SetLabel(self.translator.translate('menu_reset_calculations'))
        self.btn_side_defaults.SetLabel(self.translator.translate('menu_set_defaults'))
        self.btn_side_info.SetLabel(self.translator.translate('menu_info'))
        self.btn_side_filter.SetLabel(self.translator.translate('toolbar_filter_inserted_links'))
        self.btn_side_delete.SetLabel(self.translator.translate('toolbar_delete_inserted_links'))

        # 3. Update MainTab
        self.tabMain.refresh_gui_text()

        # Update the status text
        self.SetStatusText(self.translator.translate('status_set_defaults'))

        # Important: Force layout and refresh after text changes
        self.Layout()
        self.Refresh()


## @class MainTab
#  @brief Specifies and manages the tab with input and action options.
#
#  The `MainTab` class creates and manages the main tab of the application, which contains
#  all the input fields, buttons, and other controls for configuring and executing the
#  air-line calculations.
class MainTab(wx.Panel):
    ## Initializes the main tab panel.
    #  @param parent The parent window that contains this panel.
    #  @param translator The translator object to handle language localisation.
    def __init__(self, parent, translator):
        wx.Panel.__init__(self, parent)

        self.translator = translator
        # Initialize instance attributes for widgets and sizers that need to be updated
        self.gridbagsizer1 = None
        self.static_text_centrality = None
        self.static_text_origin = None
        self.static_text_destination = None
        self.static_text_cfl_label = None
        self.static_text_attr_cfl = None
        self.static_text_exchange_fcn = None
        self.static_text_supply_fcn = None
        self.static_text_dist_fcn_label = None
        self.btn_export_master = None # Ensure it's initialized
        self._box_zone_attrs = None
        self._box_cfl = None
        self._box_export = None
        self.static_text_status_header = None
        self._cfl_status = {}            # {cfl_key: str}  internal state
        self.btn_calculate = None        # new Calculate button
        self._committing_grid_edit = False
        self._bound_editor_ids = set()

        self.__set_layout__()
        self.__bind_events__()

    ## Sets up the layout of the main tab panel.
    #  Creates and arranges all UI components including zone attribute selection,
    #  connectivity function level parameters, status column, calculate button,
    #  and a separate export section.
    def __set_layout__(self):
        self.SetBackgroundColour(_UI_BG)
        vbox_outer = wx.BoxSizer(wx.VERTICAL)

        # ---- Card 1: Zone Attribute Selection (3 strictly equal-width columns) ----
        zone_wrap, zone_card, self._box_zone_attrs, zone_body = _make_card(
            self, self.translator.translate('zone_attributes')
        )
        zone_grid = wx.GridSizer(rows=1, cols=3, vgap=0, hgap=16)

        sorted_attrs = sorted(self.TopLevelParent.list_attr)
        optional_attrs = ["None"] + sorted_attrs

        self.cb_cfl = wx.ComboBox(zone_card, choices=sorted_attrs,
                                  style=wx.CB_DROPDOWN | wx.CB_READONLY)
        self.cb_cfl.Label = 'attr_cfl'
        self.TopLevelParent.cb_cfl = self.cb_cfl

        self.cb_origin = wx.ComboBox(zone_card, choices=optional_attrs,
                                     style=wx.CB_DROPDOWN | wx.CB_READONLY)
        self.cb_origin.Label = 'attr_origin'
        self.TopLevelParent.cb_origin = self.cb_origin

        self.cb_destination = wx.ComboBox(zone_card, choices=optional_attrs,
                                          style=wx.CB_DROPDOWN | wx.CB_READONLY)
        self.cb_destination.Label = 'attr_destination'
        self.TopLevelParent.cb_destination = self.cb_destination

        self.static_text_centrality = wx.StaticText(zone_card, -1, self.translator.translate('setting_zone_attribute_centrality'))
        self.static_text_origin = wx.StaticText(zone_card, -1, self.translator.translate('setting_zone_attribute_origin'))
        self.static_text_destination = wx.StaticText(zone_card, -1, self.translator.translate('setting_zone_attribute_destination'))

        for lbl, cb in (
            (self.static_text_centrality, self.cb_cfl),
            (self.static_text_origin, self.cb_origin),
            (self.static_text_destination, self.cb_destination),
        ):
            lbl.SetForegroundColour(_UI_BODY)
            cb.SetMinSize((-1, 30))
            col_box = wx.BoxSizer(wx.VERTICAL)
            col_box.Add(lbl, 0, wx.BOTTOM, 6)
            col_box.AddStretchSpacer(1)
            col_box.Add(cb, 0, wx.EXPAND)
            zone_grid.Add(col_box, 1, wx.EXPAND)

        zone_body.Add(zone_grid, 0, wx.EXPAND)

        # ---- Card 2: CFL/VFS Settings (Visum-style table with multi-cell editing) ----
        cfl_wrap, cfl_card, self._box_cfl, self._gridbox_sizer = _make_card(
            self, self.translator.translate('cfl_vfs_settings')
        )

        self._cfl_keys = ["cfl_0", "cfl_1", "cfl_2", "cfl_3", "cfl_4", "cfl_5"]
        str_cfl = self.translator.translate('cfl')
        self._grid_header_specs = [
            ("", ""),
            ("", ""),
            ("", ""),
            ("", ""),
            ("", ""),
            ("", ""),
        ]
        self._last_grid_width = -1
        self._resizing_grid = False

        # Crisp 1px flat border around the entire grid (ensures all 4 sides incl. left border are visible, no 3D shadow)
        grid_border = wx.Panel(cfl_card, style=wx.NO_BORDER)
        grid_border.SetBackgroundColour(_UI_BORDER)
        grid_border_sizer = wx.BoxSizer(wx.VERTICAL)

        self.cfl_grid = wx.grid.Grid(grid_border, style=wx.BORDER_NONE)
        self.cfl_grid.CreateGrid(len(self._cfl_keys), 6)
        self.cfl_grid.EnableEditing(True)
        self.cfl_grid.EnableDragRowSize(False)
        self.cfl_grid.EnableDragColMove(False)
        self.cfl_grid.EnableDragColSize(False)
        self.cfl_grid.SetMargins(0, 0)
        self.cfl_grid.ShowScrollbars(wx.SHOW_SB_NEVER, wx.SHOW_SB_NEVER)
        self.cfl_grid.SetRowLabelSize(0)
        self.cfl_grid.SetColLabelSize(46)
        self.cfl_grid.SetDefaultRowSize(32, True)
        self.cfl_grid.SetGridLineColour(_UI_BORDER_SOFT)
        self.cfl_grid.SetLabelBackgroundColour(wx.Colour(226, 232, 240))
        self.cfl_grid.SetLabelTextColour(_UI_TEXT)
        self.cfl_grid.SetSelectionBackground(wx.Colour(219, 234, 254))
        self.cfl_grid.SetSelectionForeground(_UI_TEXT)
        self.cfl_grid.SetDefaultCellBackgroundColour(_UI_CARD)
        self.cfl_grid.SetDefaultCellTextColour(_UI_TEXT)
        self.cfl_grid.SetDefaultCellAlignment(wx.ALIGN_CENTER, wx.ALIGN_CENTER)
        self.cfl_grid.SetCellHighlightColour(_UI_BLUE)
        self.cfl_grid.SetCellHighlightPenWidth(1)

        # Custom flat, shadow-free two-line header painter (bold title + thin subtitle)
        col_lbl_win = self.cfl_grid.GetGridColLabelWindow()
        col_lbl_win.Bind(wx.EVT_PAINT, self._on_col_label_paint)
        col_lbl_win.Bind(wx.EVT_ERASE_BACKGROUND, lambda e: None)

        self._apply_grid_headers()

        # Compute text-based equal minimum width across all 5 data columns (cols 1..5)
        self._min_data_col_w = self._compute_min_data_col_width()
        self.cfl_grid.SetColSize(0, 44)
        for col_idx in range(1, 6):
            self.cfl_grid.SetColSize(col_idx, self._min_data_col_w)

        self.button_cfl_active = {}
        self.buttons_cfl_value = {}
        self.buttons_value_k_neighbor_cfl = {}
        self.buttons_value_n_supplier = {}

        cfl_num_font = self.cfl_grid.GetDefaultCellFont()
        cfl_num_font.SetWeight(wx.FONTWEIGHT_BOLD)

        for row_idx, cfl_key in enumerate(self._cfl_keys):
            # Col 0: Active checkbox (centered style)
            self.cfl_grid.SetCellRenderer(row_idx, 0, _CenteredBoolRenderer())
            self.cfl_grid.SetCellEditor(row_idx, 0, wx.grid.GridCellBoolEditor())
            self.cfl_grid.SetCellAlignment(row_idx, 0, wx.ALIGN_CENTER, wx.ALIGN_CENTER)
            self.cfl_grid.SetCellValue(row_idx, 0, "")
            # Col 1: CFL number only (read-only, centered)
            self.cfl_grid.SetCellValue(row_idx, 1, str(row_idx))
            self.cfl_grid.SetReadOnly(row_idx, 1, True)
            self.cfl_grid.SetCellAlignment(row_idx, 1, wx.ALIGN_CENTER, wx.ALIGN_CENTER)
            self.cfl_grid.SetCellFont(row_idx, 1, cfl_num_font)
            # Cols 2, 3, 4: Direct plain-text numeric editing (no SpinCtrl arrows)
            for col_idx in (2, 3, 4):
                self.cfl_grid.SetCellEditor(row_idx, col_idx, wx.grid.GridCellTextEditor())
            # Col 5: Status (read-only)
            self.cfl_grid.SetReadOnly(row_idx, 5, True)

            self.button_cfl_active[cfl_key] = _GridBoolProxy(self.cfl_grid, row_idx, f"{str_cfl} {row_idx}")
            self.buttons_cfl_value[cfl_key] = _GridIntProxy(self.cfl_grid, row_idx, 2)
            self.buttons_value_k_neighbor_cfl[cfl_key] = _GridIntProxy(self.cfl_grid, row_idx, 3)
            self.buttons_value_n_supplier[cfl_key] = _GridIntProxy(self.cfl_grid, row_idx, 4)

            self._cfl_status[cfl_key] = 'inactive'
            self._set_row_status(cfl_key, 'inactive')
            self.buttons_cfl_value[cfl_key].Enable(False)
            self.buttons_value_k_neighbor_cfl[cfl_key].Enable(False)
            self.buttons_value_n_supplier[cfl_key].Enable(False)
            self._apply_row_visual_state(row_idx, False)

        grid_h = 46 + len(self._cfl_keys) * 32
        self.cfl_grid.SetMinSize((44 + 5 * self._min_data_col_w, grid_h))
        self.cfl_grid.SetMaxSize((-1, grid_h))
        grid_border_sizer.Add(self.cfl_grid, 0, wx.EXPAND | wx.ALL, 1)
        grid_border.SetSizer(grid_border_sizer)
        grid_border.SetMaxSize((-1, grid_h + 2))

        # Share references with TopLevelParent
        self.TopLevelParent.button_cfl_active = self.button_cfl_active
        self.TopLevelParent.buttons_cfl_value = self.buttons_cfl_value
        self.TopLevelParent.buttons_value_k_neighbor_cfl = self.buttons_value_k_neighbor_cfl
        self.TopLevelParent.buttons_value_n_supplier = self.buttons_value_n_supplier

        self._gridbox_sizer.Add(grid_border, 0, wx.EXPAND | wx.BOTTOM, 10)
        self._gridbox_sizer.AddStretchSpacer(1)

        # Clean 1px hairline divider above bottom strip
        calc_div = wx.Panel(cfl_card, size=(-1, 1), style=wx.NO_BORDER)
        calc_div.SetMinSize((-1, 1))
        calc_div.SetMaxSize((-1, 1))
        calc_div.SetBackgroundColour(_UI_BORDER_SOFT)
        self._gridbox_sizer.Add(calc_div, 0, wx.EXPAND | wx.BOTTOM, 10)

        # --- Bottom strip: compact muted distance info text + green Calculate button ---
        self.static_text_dist_fcn_label = wx.StaticText(cfl_card, -1, self.translator.translate('label_distance_calculation_function'))
        d_font = self.static_text_dist_fcn_label.GetFont()
        d_font.SetPointSize(8)
        self.static_text_dist_fcn_label.SetFont(d_font)
        self.static_text_dist_fcn_label.SetForegroundColour(_UI_MUTED)

        self.btn_calculate = _FlatButton(cfl_card, self.translator.translate('btn_calculate'), variant="green", height=40)
        self.btn_calculate.SetMinSize((200, 40))

        _bottom_strip = wx.BoxSizer(wx.HORIZONTAL)
        _bottom_strip.Add(self.static_text_dist_fcn_label, 1, wx.ALIGN_CENTER_VERTICAL)
        _bottom_strip.Add(self.btn_calculate, 0, wx.ALIGN_CENTER_VERTICAL)
        self._gridbox_sizer.Add(_bottom_strip, 0, wx.EXPAND)

        # ---- Card 3: Export to Visum ----
        export_wrap, export_card, self._box_export, self._export_sizer = _make_card(
            self, self.translator.translate('export_to_visum_section')
        )
        self._export_wrap = export_wrap

        self.btn_export_mtx = _FlatButton(export_card, self.translator.translate('btn_export_mtx'), variant="secondary", height=40)
        self.cb_overwrite_matrix = wx.CheckBox(export_card, -1, self.translator.translate('setting_overwrite_matrix'))
        self.cb_overwrite_matrix.SetValue(True)
        self.cb_overwrite_matrix.SetForegroundColour(_UI_BODY)
        self.btn_export_net = _FlatButton(export_card, self.translator.translate('btn_export_net'), variant="secondary", height=40)
        self.btn_export_master = _FlatButton(export_card, self.translator.translate('setting_import_to_visum'), variant="blue", height=40)
        self.btn_export_master.cfl_level = 'all'

        cb_w = _max_translated_text_width(
            export_card, self.cb_overwrite_matrix.GetFont(), ['setting_overwrite_matrix'], self.translator
        ) + 32
        title_w = _max_translated_text_width(
            export_card, self._box_export.GetFont(), ['export_to_visum_section'], self.translator
        )
        btn_font = wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
        btn_w = _max_translated_text_width(
            export_card, btn_font, ['btn_export_mtx', 'btn_export_net', 'setting_import_to_visum'], self.translator
        ) + 28
        export_w = max(185, cb_w + 12, title_w, btn_w)

        _btn_size = (export_w, 40)
        self.btn_export_mtx.SetMinSize(_btn_size)
        self._export_sizer.Add(self.btn_export_mtx, 0, wx.EXPAND | wx.BOTTOM, 6)

        self.cb_overwrite_matrix.SetMinSize((export_w - 12, -1))
        self._export_sizer.Add(self.cb_overwrite_matrix, 0, wx.EXPAND | wx.LEFT | wx.BOTTOM, 12)

        self.btn_export_net.SetMinSize(_btn_size)
        self._export_sizer.Add(self.btn_export_net, 0, wx.EXPAND | wx.BOTTOM, 8)

        self.btn_export_master.SetMinSize(_btn_size)
        self._export_sizer.Add(self.btn_export_master, 0, wx.EXPAND)
        self._export_sizer.AddStretchSpacer()

        self._box_export.SetMinSize((export_w, -1))
        export_wrap.SetMinSize((export_w + 30, -1))
        export_wrap.SetMaxSize((export_w + 30, -1))

        # Start with export buttons disabled in muted style
        self._set_export_buttons_state(enabled=False)

        # ---- Horizontal container: calculation card + export card ----
        hbox_main = wx.BoxSizer(wx.HORIZONTAL)
        hbox_main.Add(cfl_wrap, 3, wx.EXPAND | wx.RIGHT, 12)
        hbox_main.Add(export_wrap, 0, wx.EXPAND)

        vbox_outer.Add(zone_wrap, 0, wx.EXPAND | wx.BOTTOM, 12)
        vbox_outer.Add(hbox_main, 1, wx.EXPAND)

        self.SetSizer(vbox_outer)

        for bg_win in (self, zone_card, cfl_card, export_card):
            bg_win.Bind(wx.EVT_LEFT_DOWN, self._on_background_click)

        # ==== Event binding

    def _apply_grid_headers(self):
        """Apply translated titles and subtitles to the CFL grid column headers."""
        def _pair(title_key, sub_key):
            t = self.translator.translate(title_key)
            s = self.translator.translate(sub_key) if sub_key else ""
            return (t, s)

        self._grid_header_specs = [
            ("", ""),
            _pair('setting_cfl', 'setting_cfl_sub'),
            _pair('setting_attribute_value_CFL', 'setting_attribute_value_CFL_sub'),
            _pair('setting_exchange_function', 'setting_exchange_function_sub'),
            _pair('setting_supply_function', 'setting_supply_function_sub'),
            _pair('setting_status', 'setting_status_sub'),
        ]
        for idx, (t, s) in enumerate(self._grid_header_specs):
            self.cfl_grid.SetColLabelValue(idx, f"{t}\n{s}" if s else t)
        self.cfl_grid.GetGridColLabelWindow().Refresh()

    def _compute_min_data_col_width(self) -> int:
        """Measure header titles & subtitles across all languages to find a uniform column width."""
        dc = wx.ClientDC(self.cfl_grid)
        title_font = wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
        sub_font = wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL)
        keys = [
            ('setting_cfl', 'setting_cfl_sub'),
            ('setting_attribute_value_CFL', 'setting_attribute_value_CFL_sub'),
            ('setting_exchange_function', 'setting_exchange_function_sub'),
            ('setting_supply_function', 'setting_supply_function_sub'),
            ('setting_status', 'setting_status_sub'),
        ]
        max_w = 130
        all_langs = getattr(self.translator, 'translations', {}) or {}
        if all_langs:
            for lang_dict in all_langs.values():
                for tk, sk in keys:
                    t = str(lang_dict.get(tk, '') or '')
                    s = str(lang_dict.get(sk, '') or '')
                    if t:
                        dc.SetFont(title_font)
                        max_w = max(max_w, dc.GetTextExtent(t)[0] + 22)
                    if s:
                        dc.SetFont(sub_font)
                        max_w = max(max_w, dc.GetTextExtent(s)[0] + 22)
        else:
            for t, s in self._grid_header_specs[1:]:
                if t:
                    dc.SetFont(title_font)
                    max_w = max(max_w, dc.GetTextExtent(t)[0] + 22)
                if s:
                    dc.SetFont(sub_font)
                    max_w = max(max_w, dc.GetTextExtent(s)[0] + 22)
        return max_w

    def _on_col_label_paint(self, event):
        """Paint flat two-line column headers for the CFL grid."""
        _ensure_wx_app()
        try:
            win = self.cfl_grid.GetGridColLabelWindow()
            dc = wx.PaintDC(win)
            w, h = win.GetClientSize()

            # Flat slightly darker-gray header background (no 3D bevel/shadow)
            header_bg = wx.Colour(226, 232, 240)
            dc.SetPen(wx.TRANSPARENT_PEN)
            dc.SetBrush(wx.Brush(header_bg))
            dc.DrawRectangle(0, 0, w, h)

            title_font = wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
            sub_font = wx.Font(8, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL)
            border_pen = wx.Pen(_UI_BORDER, 1)

            x = 0
            num_cols = self.cfl_grid.GetNumberCols()
            for col in range(num_cols):
                cw = self.cfl_grid.GetColSize(col)
                title, sub = self._grid_header_specs[col] if col < len(self._grid_header_specs) else ("", "")

                # Clip text strictly inside this column so nothing can ever bleed into the next cell
                dc.SetClippingRegion(x, 0, max(1, cw - 1), h)
                if title and sub:
                    dc.SetFont(title_font)
                    tw, th = dc.GetTextExtent(title)
                    dc.SetFont(sub_font)
                    sw, sh = dc.GetTextExtent(sub)
                    total_h = th + 2 + sh
                    top_y = max(2, (h - total_h) // 2)

                    dc.SetFont(title_font)
                    dc.SetTextForeground(_UI_TEXT)
                    dc.DrawText(title, x + max(4, (cw - tw) // 2), top_y)

                    dc.SetFont(sub_font)
                    dc.SetTextForeground(_UI_BODY)
                    dc.DrawText(sub, x + max(4, (cw - sw) // 2), top_y + th + 2)
                elif title:
                    dc.SetFont(title_font)
                    tw, th = dc.GetTextExtent(title)
                    dc.SetTextForeground(_UI_TEXT)
                    dc.DrawText(title, x + max(4, (cw - tw) // 2), max(2, (h - th) // 2))
                dc.DestroyClippingRegion()

                # Crisp 1px vertical column divider
                if col < num_cols - 1:
                    dc.SetPen(border_pen)
                    dc.DrawLine(x + cw - 1, 0, x + cw - 1, h)
                x += cw

            # Crisp 1px bottom line separating header from lighter rows below
            dc.SetPen(border_pen)
            dc.DrawLine(0, h - 1, w, h - 1)
        except Exception:
            logging.exception("Error painting grid column headers")

    ## Binds event handlers to UI elements in the main tab.
    #  Sets up all event bindings for buttons and combo boxes in the main tab,
    #  connecting them to the appropriate event handlers in the parent frame.
    def __bind_events__(self):
        self.btn_export_mtx.Bind(wx.EVT_BUTTON, self.TopLevelParent.event_export_mtx_selected)
        self.btn_export_net.Bind(wx.EVT_BUTTON, self.TopLevelParent.event_export_net_selected)
        self.btn_export_master.Bind(wx.EVT_BUTTON, self.TopLevelParent.event_export_master)
        self.btn_calculate.Bind(wx.EVT_BUTTON, self.on_calculate)

        self.cb_cfl.Bind(wx.EVT_COMBOBOX, self.TopLevelParent.event_choose_attr)
        self.cb_origin.Bind(wx.EVT_COMBOBOX, self.TopLevelParent.event_choose_attr)
        self.cb_destination.Bind(wx.EVT_COMBOBOX, self.TopLevelParent.event_choose_attr)

        self.cfl_grid.Bind(wx.grid.EVT_GRID_CELL_LEFT_CLICK, self._on_grid_cell_click)
        self.cfl_grid.Bind(wx.grid.EVT_GRID_CELL_CHANGED, self._on_grid_cell_changed)
        self.cfl_grid.Bind(wx.grid.EVT_GRID_EDITOR_CREATED, self._on_grid_editor_created)
        self.cfl_grid.Bind(wx.EVT_SIZE, self._on_grid_resize)

    def commit_grid_edits(self):
        """Commit and close any active inline cell editor in the CFL grid."""
        if self._committing_grid_edit:
            return
        try:
            if not self or not getattr(self, "cfl_grid", None):
                return
            if self.cfl_grid.IsCellEditControlEnabled() or self.cfl_grid.IsCellEditControlShown():
                self._committing_grid_edit = True
                try:
                    self.cfl_grid.DisableCellEditControl()
                finally:
                    self._committing_grid_edit = False
        except Exception:
            self._committing_grid_edit = False
            logging.exception("Error committing active CFL grid cell edit")

    def _on_grid_editor_created(self, event):
        """Bind focus-loss handling whenever the grid instantiates a cell editor control."""
        ctrl = event.GetControl()
        if ctrl is not None:
            ctrl_id = ctrl.GetId()
            if ctrl_id not in self._bound_editor_ids:
                ctrl.Bind(wx.EVT_KILL_FOCUS, self._on_grid_editor_kill_focus)
                self._bound_editor_ids.add(ctrl_id)
        event.Skip()

    def _on_grid_editor_kill_focus(self, event):
        """Schedule a deferred commit when an inline grid editor loses focus."""
        if not self._committing_grid_edit:
            ctrl = event.GetEventObject()
            ctrl_id = ctrl.GetId() if ctrl is not None else None
            wx.CallAfter(self._commit_if_editor_unfocused, ctrl_id)
        event.Skip()

    def _commit_if_editor_unfocused(self, lost_ctrl_id):
        """Commit the open grid editor only if focus has left that editor control."""
        if not self or not getattr(self, "cfl_grid", None):
            return
        if not (self.cfl_grid.IsCellEditControlEnabled() or self.cfl_grid.IsCellEditControlShown()):
            return
        focused = wx.Window.FindFocus()
        if focused is not None and lost_ctrl_id is not None and focused.GetId() == lost_ctrl_id:
            return
        row = self.cfl_grid.GetGridCursorRow()
        col = self.cfl_grid.GetGridCursorCol()
        editor = self.cfl_grid.GetCellEditor(row, col)
        try:
            active_ctrl = editor.GetControl() if editor is not None else None
        finally:
            if editor is not None:
                editor.DecRef()
        if active_ctrl is not None and lost_ctrl_id is not None and active_ctrl.GetId() != lost_ctrl_id:
            return
        self.commit_grid_edits()

    def _on_background_click(self, event):
        """Commit any pending grid cell edit when clicking background panels."""
        self.commit_grid_edits()
        event.Skip()

    def _on_grid_resize(self, event):
        """Proportionally resize CFL grid columns to fill the available panel width."""
        try:
            if self._resizing_grid:
                event.Skip()
                return
            total_w = self.cfl_grid.GetClientSize().width
            if total_w > 260 and total_w != self._last_grid_width:
                self._resizing_grid = True
                self._last_grid_width = total_w
                w_active = 44
                rem = max(5 * self._min_data_col_w, total_w - w_active)
                col_w = rem // 5
                last_w = rem - 4 * col_w
                self.cfl_grid.SetColSize(0, w_active)
                for c in range(1, 5):
                    self.cfl_grid.SetColSize(c, col_w)
                self.cfl_grid.SetColSize(5, last_w)
                self.cfl_grid.GetGridColLabelWindow().Refresh()
                self._resizing_grid = False
        except Exception:
            self._resizing_grid = False
            logging.exception("Error resizing CFL grid")
        event.Skip()

    def _selected_cells(self) -> list[tuple[int, int]]:
        """Return a sorted list of all currently selected (row, col) cell coordinates."""
        cells: set[tuple[int, int]] = set()
        for coord in self.cfl_grid.GetSelectedCells():
            cells.add((coord.GetRow(), coord.GetCol()))
        for tl, br in zip(
            self.cfl_grid.GetSelectionBlockTopLeft(),
            self.cfl_grid.GetSelectionBlockBottomRight(),
        ):
            for r in range(tl.GetRow(), br.GetRow() + 1):
                for c in range(tl.GetCol(), br.GetCol() + 1):
                    cells.add((r, c))
        for r in self.cfl_grid.GetSelectedRows():
            for c in range(self.cfl_grid.GetNumberCols()):
                cells.add((r, c))
        return sorted(cells)

    def _apply_row_visual_state(self, row: int, enabled: bool):
        """Keep checkbox column (col 0) white; toggle cols 1..5 between white (active) and soft gray (inactive)."""
        self.cfl_grid.SetCellBackgroundColour(row, 0, _UI_CARD)
        bg = _UI_CARD if enabled else _UI_DISABLED_BG
        for col in range(1, 6):
            self.cfl_grid.SetCellBackgroundColour(row, col, bg)
        self.cfl_grid.SetCellTextColour(row, 1, _UI_TEXT if enabled else _UI_DISABLED_FG)

    def _toggle_row_active(self, row: int, enabled: bool):
        """Enable or disable a CFL row and update its cell editors and status."""
        cfl_key = self._cfl_keys[row]
        self.cfl_grid.SetCellValue(row, 0, "1" if enabled else "")
        self.buttons_cfl_value[cfl_key].Enable(enabled)
        self.buttons_value_k_neighbor_cfl[cfl_key].Enable(enabled)
        self.buttons_value_n_supplier[cfl_key].Enable(enabled)
        self._apply_row_visual_state(row, enabled)
        if enabled:
            if self._cfl_status[cfl_key] == 'inactive':
                self._set_row_status(cfl_key, 'not_calculated')
        else:
            self._set_row_status(cfl_key, 'inactive')

    def _on_grid_cell_click(self, event):
        """Handle checkbox toggling in column 0, including multi-row selections."""
        try:
            row, col = event.GetRow(), event.GetCol()
            if col == 0 and 0 <= row < len(self._cfl_keys):
                self.commit_grid_edits()
                new_state = not (self.cfl_grid.GetCellValue(row, 0) == "1")
                sel = self._selected_cells()
                target_rows = sorted({r for r, c in sel if c == 0}) if (row, 0) in sel and len(sel) > 1 else [row]
                for r in target_rows:
                    self._toggle_row_active(r, new_state)
                self._refresh_export_button_state()
                self.cfl_grid.ForceRefresh()
                return
        except Exception:
            logging.exception("Error handling CFL grid cell click")
        event.Skip()

    def _on_grid_cell_changed(self, event):
        """Validate numeric edits, apply multi-cell fills, and mark calculated rows outdated."""
        try:
            row, col = event.GetRow(), event.GetCol()
            if col == 0:
                self._toggle_row_active(row, self.cfl_grid.GetCellValue(row, 0) == "1")
                self._refresh_export_button_state()
                self.cfl_grid.ForceRefresh()
                return
            if col in (2, 3, 4):
                val_str = self.cfl_grid.GetCellValue(row, col).strip()
                try:
                    val_int = max(0, int(float(val_str)))
                except (ValueError, TypeError):
                    val_int = 0
                # Visum-style multi-cell fill: if multiple editable numeric cells are selected, apply value to all of them
                sel = self._selected_cells()
                targets = [(r, c) for r, c in sel if c in (2, 3, 4) and not self.cfl_grid.IsReadOnly(r, c)]
                if (row, col) not in targets:
                    targets.append((row, col))
                for r, c in targets:
                    self.cfl_grid.SetCellValue(r, c, str(val_int))
                    cfl_key = self._cfl_keys[r]
                    if self._cfl_status.get(cfl_key) in ('calculated', 'exported'):
                        self._set_row_status(cfl_key, 'outdated')
                self._refresh_export_button_state()
                self.cfl_grid.ForceRefresh()
        except Exception:
            logging.exception("Error handling CFL grid cell change")
        event.Skip()

    ## Performs the calculation and updates status labels.
    def on_calculate(self, event):
        self.commit_grid_edits()
        self.TopLevelParent.event_calculate(event)
        for cfl_key, cb in self.button_cfl_active.items():
            if cb.IsChecked():
                self._set_row_status(cfl_key, 'calculated')
        self._refresh_export_button_state()

    ## Sets the status of a single CFL row and updates its cell colour.
    def _set_row_status(self, cfl_key, status):
        self._cfl_status[cfl_key] = status
        row_idx = self._cfl_keys.index(cfl_key)
        _colors = {
            'not_calculated': wx.Colour(180, 80, 0),
            'calculated':     wx.Colour(5, 150, 105),
            'outdated':       wx.Colour(180, 130, 0),
            'exported':       _UI_BLUE,
            'inactive':       _UI_MUTED,
        }
        _keys = {
            'not_calculated': 'status_not_calculated',
            'calculated':     'status_calculated',
            'outdated':       'status_outdated',
            'exported':       'status_exported',
            'inactive':       'status_inactive',
        }
        self.cfl_grid.SetCellValue(row_idx, 5, self.translator.translate(_keys[status]))
        self.cfl_grid.SetCellTextColour(row_idx, 5, _colors.get(status, _UI_TEXT))
        self.cfl_grid.ForceRefresh()

    ## Enables or greys-out the export buttons depending on whether all active rows are 'calculated' or 'exported'.
    def _refresh_export_button_state(self):
        active_statuses = [
            self._cfl_status[k] for k, cb in self.button_cfl_active.items() if cb.IsChecked()
        ]
        all_ready = active_statuses and all(s in ('calculated', 'exported') for s in active_statuses)
        self._set_export_buttons_state(all_ready)

    ## Enables or disables (greys out) the export buttons in style.
    def _set_export_buttons_state(self, enabled: bool):
        for btn in (self.btn_export_mtx, self.btn_export_net, self.btn_export_master):
            btn.Enable(enabled)

    ## Marks all active rows as 'exported'; called after a successful export.
    def mark_exported(self, cfl_keys=None):
        if cfl_keys is None:
            cfl_keys = [k for k, cb in self.button_cfl_active.items() if cb.IsChecked()]
        for k in cfl_keys:
            if self._cfl_status.get(k) in ('calculated', 'exported'):
                self._set_row_status(k, 'exported')
        self._refresh_export_button_state()

    ## Updates all text elements in the main tab to the current language.
    def refresh_gui_text(self):
        self._box_zone_attrs.SetLabel(self.translator.translate('zone_attributes'))
        self._box_cfl.SetLabel(self.translator.translate('cfl_vfs_settings'))
        self._box_export.SetLabel(self.translator.translate('export_to_visum_section'))

        self.static_text_centrality.SetLabel(self.translator.translate('setting_zone_attribute_centrality'))
        self.static_text_origin.SetLabel(self.translator.translate('setting_zone_attribute_origin'))
        self.static_text_destination.SetLabel(self.translator.translate('setting_zone_attribute_destination'))
        self.static_text_dist_fcn_label.SetLabel(self.translator.translate('label_distance_calculation_function'))

        self._apply_grid_headers()
        str_cfl = self.translator.translate('cfl')
        for row_idx, key in enumerate(self._cfl_keys):
            self.cfl_grid.SetCellValue(row_idx, 1, str(row_idx))
            self.button_cfl_active[key].SetLabel(f"{str_cfl} {row_idx}")

        for cfl_key, status in self._cfl_status.items():
            self._set_row_status(cfl_key, status)

        self.btn_calculate.SetLabel(self.translator.translate('btn_calculate'))
        self.btn_export_master.SetLabel(self.translator.translate('setting_import_to_visum'))
        self.btn_export_mtx.SetLabel(self.translator.translate('btn_export_mtx'))
        self.btn_export_net.SetLabel(self.translator.translate('btn_export_net'))
        self.cb_overwrite_matrix.SetLabel(self.translator.translate('setting_overwrite_matrix'))

        self.Layout()
        self.Refresh()


class _HelpTabButton(wx.Panel):
    """Flat tab button used in the HelpPopUp header row."""

    def __init__(self, parent, tab_key: str, label: str, on_click, all_labels: list[str] | None = None):
        super().__init__(parent, style=wx.NO_BORDER)
        self._tab_key = tab_key
        self._label = label
        self._all_labels = list(all_labels) if all_labels else [label]
        self._active = False
        self._hover = False
        self._on_click = on_click
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.SetCursor(wx.Cursor(wx.CURSOR_HAND))
        self._update_min_size()

        self.Bind(wx.EVT_PAINT, self._on_paint)
        self.Bind(wx.EVT_ENTER_WINDOW, self._on_enter)
        self.Bind(wx.EVT_LEAVE_WINDOW, self._on_leave)
        self.Bind(wx.EVT_LEFT_DOWN, self._on_down)

    def set_active(self, active: bool):
        """Set whether this tab is currently selected and refresh."""
        if self._active != bool(active):
            self._active = bool(active)
            self._update_min_size()
            self.Refresh()

    def SetLabel(self, label: str):
        """Update the tab label and recalculate minimum width."""
        self._label = str(label)
        if self._label not in self._all_labels:
            self._all_labels.append(self._label)
        self._update_min_size()
        self.Refresh()

    def _update_min_size(self):
        dc = wx.ClientDC(self)
        font = wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_BOLD)
        dc.SetFont(font)
        tw = max((dc.GetTextExtent(lbl)[0] for lbl in self._all_labels), default=0)
        self.SetMinSize((max(80, tw + 24), 38))

    def _on_enter(self, _evt):
        self._hover = True
        self.Refresh()

    def _on_leave(self, _evt):
        self._hover = False
        self.Refresh()

    def _on_down(self, _evt):
        if self._on_click is not None:
            self._on_click(self._tab_key)

    def _on_paint(self, _evt):
        _ensure_wx_app()
        try:
            dc = wx.AutoBufferedPaintDC(self)
            w, h = self.GetClientSize()
            bg = _UI_HOVER_BG if (self._hover and not self._active) else _UI_CARD
            dc.SetBackground(wx.Brush(bg))
            dc.Clear()

            font = wx.Font(
                9,
                wx.FONTFAMILY_DEFAULT,
                wx.FONTSTYLE_NORMAL,
                wx.FONTWEIGHT_BOLD if self._active else wx.FONTWEIGHT_NORMAL,
            )
            dc.SetFont(font)
            dc.SetTextForeground(_UI_BLUE if self._active else _UI_BODY)
            tw, th = dc.GetTextExtent(self._label)
            dc.DrawText(self._label, max(8, (w - tw) // 2), (h - th) // 2)

            if self._active:
                dc.SetPen(wx.TRANSPARENT_PEN)
                dc.SetBrush(wx.Brush(_UI_BLUE))
                dc.DrawRectangle(0, max(0, h - 2), w, 2)
        except Exception:
            logging.exception("Error painting help tab button")


## @class HelpPopUp
#  @brief A popup window for displaying documentation pages.
#
#  The `HelpPopUp` class creates a wxPython-based window that embeds user and code
#  documentation pages using `wx.html2.WebView`, with a top tab bar and an inline
#  language toggle (active for Application/Foundations, disabled for Code Documentation).
class HelpPopUp(wx.Frame):
    _TAB_LABELS = {
        "en": {
            "title": "Help",
            "application": "Application",
            "foundations": "Foundations",
            "documentation_code": "Code Documentation",
            "nav_back_tip": "Back",
            "nav_forward_tip": "Forward",
            "nav_home": "Home",
            "nav_home_tip": "Back to start page",
        },
        "de": {
            "title": "Hilfe",
            "application": "Anwendung",
            "foundations": "Grundlagen",
            "documentation_code": "Codedokumentation",
            "nav_back_tip": "Zurück",
            "nav_forward_tip": "Vorwärts",
            "nav_home": "Start",
            "nav_home_tip": "Zur Startseite",
        },
    }

    ## Initialises the documentation popup.
    #  @param parent The parent wx object.
    #  @param translator The translator object to determine the initial language.
    #  @param file_dir The directory containing the documentation files.
    def __init__(self, parent, translator, file_dir: Path):
        self._translator = translator
        self._file_dir = Path(file_dir)
        lang = translator.get_selected_language()
        self._doc_lang = lang if lang in self._TAB_LABELS else "en"
        self._active_tab = "application"
        self._code_doc_loaded = False

        super(HelpPopUp, self).__init__(
            parent,
            title=self._TAB_LABELS[self._doc_lang]["title"],
            size=(950, 880),
        )
        self.SetBackgroundColour(_UI_BG)

        main_sizer = wx.BoxSizer(wx.VERTICAL)

        # ---- Top tab bar with right-aligned language toggle ----
        self._top_bar = wx.Panel(self)
        top_bar = self._top_bar
        top_bar.SetBackgroundColour(_UI_CARD)
        top_sizer = wx.BoxSizer(wx.HORIZONTAL)

        self._tab_buttons = {}
        labels = self._TAB_LABELS[self._doc_lang]
        for tab_key in ("application", "foundations", "documentation_code"):
            all_tab_labels = [lang_dict[tab_key] for lang_dict in self._TAB_LABELS.values()]
            btn = _HelpTabButton(top_bar, tab_key, labels[tab_key], self._select_tab, all_labels=all_tab_labels)
            self._tab_buttons[tab_key] = btn
            top_sizer.Add(btn, 0, wx.EXPAND | wx.LEFT, 4)

        top_sizer.AddStretchSpacer(1)

        self.btn_nav_back = _FlatButton(top_bar, "\u2190", variant="secondary", height=30)
        self.btn_nav_back.SetMinSize((34, 30))
        self.btn_nav_back.SetToolTip(labels["nav_back_tip"])
        self.btn_nav_forward = _FlatButton(top_bar, "\u2192", variant="secondary", height=30)
        self.btn_nav_forward.SetMinSize((34, 30))
        self.btn_nav_forward.SetToolTip(labels["nav_forward_tip"])
        self.btn_nav_home = _FlatButton(top_bar, labels["nav_home"], variant="secondary", height=30)
        nav_dc = wx.ClientDC(top_bar)
        nav_dc.SetFont(wx.Font(9, wx.FONTFAMILY_DEFAULT, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))
        home_w = max(54, max(nav_dc.GetTextExtent(d["nav_home"])[0] for d in self._TAB_LABELS.values()) + 24)
        self.btn_nav_home.SetMinSize((home_w, 30))
        self.btn_nav_home.SetToolTip(labels["nav_home_tip"])

        self.btn_nav_back.Bind(wx.EVT_BUTTON, self._on_nav_back)
        self.btn_nav_forward.Bind(wx.EVT_BUTTON, self._on_nav_forward)
        self.btn_nav_home.Bind(wx.EVT_BUTTON, self._on_nav_home)

        top_sizer.Add(self.btn_nav_back, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        top_sizer.Add(self.btn_nav_forward, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 4)
        top_sizer.Add(self.btn_nav_home, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)

        self.lang_toggle = _SegmentedToggle(
            top_bar,
            [("en", "English"), ("de", "Deutsch")],
            selected_key=self._doc_lang,
            on_change=self._on_language_change,
            height=30,
        )
        self.lang_toggle.SetMinSize((160, 30))
        top_sizer.Add(self.lang_toggle, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)
        top_bar.SetSizer(top_sizer)
        main_sizer.Add(top_bar, 0, wx.EXPAND)

        divider = wx.Panel(self, size=(-1, 1), style=wx.NO_BORDER)
        divider.SetMinSize((-1, 1))
        divider.SetMaxSize((-1, 1))
        divider.SetBackgroundColour(_UI_BORDER_SOFT)
        main_sizer.Add(divider, 0, wx.EXPAND)

        # ---- Content area with one WebView per tab ----
        self._content_panel = wx.Panel(self)
        self._content_panel.SetBackgroundColour(_UI_CARD)
        self._content_sizer = wx.BoxSizer(wx.VERTICAL)
        self._webviews = {}

        for tab_key in ("application", "foundations", "documentation_code"):
            html_view = wx.html2.WebView.New(self._content_panel)
            html_view.Bind(wx.html2.EVT_WEBVIEW_NAVIGATED, lambda _evt: self._update_nav_buttons())
            if tab_key == "documentation_code":
                html_view.Bind(wx.html2.EVT_WEBVIEW_LOADED, self._on_code_doc_loaded)
            else:
                html_view.Bind(wx.html2.EVT_WEBVIEW_LOADED, lambda _evt: self._update_nav_buttons())
            self._webviews[tab_key] = html_view
            self._content_sizer.Add(html_view, 1, wx.EXPAND | wx.ALL, 4)

        self._content_panel.SetSizer(self._content_sizer)
        main_sizer.Add(self._content_panel, 1, wx.EXPAND)
        self.SetSizer(main_sizer)

        self._reload_doc_pages()
        self._select_tab("application")
        self.Show()

    def _doc_path(self, tab_key: str) -> Path:
        """Resolve the HTML file path for the given documentation tab."""
        if tab_key == "application":
            return self._file_dir / "documentation" / self._doc_lang / "application.html"
        if tab_key == "foundations":
            return self._file_dir / "documentation" / self._doc_lang / "foundations.html"
        return self._file_dir / "documentation" / "code" / "html" / "index.html"

    def _load_tab_page(self, tab_key: str, file_path: Path):
        """Load an HTML documentation file (or an error notice) into the tab's WebView."""
        html_view = self._webviews[tab_key]
        if file_path.suffix == ".html":
            if file_path.exists():
                wx.CallAfter(html_view.LoadURL, str(file_path.resolve()))
            else:
                html_view.SetPage(f"<h3>Error: File {file_path} not found!</h3>", "")
        else:
            html_view.SetPage("<h3>Error: Unsupported file format.</h3>", "")

    def _reload_doc_pages(self):
        """Reload the language-specific Application and Foundations HTML pages."""
        for tab_key in ("application", "foundations"):
            self._load_tab_page(tab_key, self._doc_path(tab_key))

    def _ensure_doxygen_sidebar_visible(self):
        """Ensure Doxygen's treeview sidebar is not collapsed to 0px from a hidden load or stale cookie."""
        view = self._webviews.get("documentation_code")
        if view is None:
            return
        js = (
            "(function(){"
            "var s=document.getElementById('side-nav');"
            "var c=document.getElementById('doc-content');"
            "if(s && c && s.offsetWidth < 120){"
            "  try{localStorage.removeItem('width');}catch(e){}"
            "  try{document.cookie='width=250; path=/';}catch(e){}"
            "  s.style.width='250px';"
            "  c.style.marginLeft='250px';"
            "  try{window.dispatchEvent(new Event('resize'));}catch(e){}"
            "}"
            "})();"
        )
        try:
            view.RunScript(js)
        except Exception:
            pass

    def _on_code_doc_loaded(self, _evt):
        """Restore Doxygen sidebar width and refresh nav buttons after Code Documentation finishes loading."""
        self._ensure_doxygen_sidebar_visible()
        self._update_nav_buttons()

    def _select_tab(self, tab_key: str):
        """Switch the visible documentation tab, toggle nav buttons, and lazy-load Code Documentation."""
        self._active_tab = tab_key
        for key, btn in self._tab_buttons.items():
            btn.set_active(key == tab_key)
        for key, view in self._webviews.items():
            view.Show(key == tab_key)
        self._content_panel.Layout()

        is_code_doc = (tab_key == "documentation_code")
        for nav_btn in (self.btn_nav_back, self.btn_nav_forward, self.btn_nav_home):
            nav_btn.Show(is_code_doc)
        self.lang_toggle.Enable(not is_code_doc)
        self._top_bar.Layout()

        if is_code_doc:
            if not self._code_doc_loaded:
                self._code_doc_loaded = True
                self._load_tab_page("documentation_code", self._doc_path("documentation_code"))
            else:
                wx.CallAfter(self._ensure_doxygen_sidebar_visible)
        self._update_nav_buttons()

    def _update_nav_buttons(self):
        """Update enabled states of Back and Forward buttons for the active WebView."""
        view = self._webviews.get(self._active_tab)
        if view is None:
            return
        try:
            self.btn_nav_back.Enable(bool(view.CanGoBack()))
            self.btn_nav_forward.Enable(bool(view.CanGoForward()))
        except Exception:
            pass

    def _on_nav_back(self, _evt):
        """Navigate one page back in the active documentation WebView."""
        view = self._webviews.get(self._active_tab)
        if view is not None:
            try:
                if view.CanGoBack():
                    view.GoBack()
            except Exception:
                logging.exception("Error navigating back in HelpPopUp")
            self._update_nav_buttons()

    def _on_nav_forward(self, _evt):
        """Navigate one page forward in the active documentation WebView."""
        view = self._webviews.get(self._active_tab)
        if view is not None:
            try:
                if view.CanGoForward():
                    view.GoForward()
            except Exception:
                logging.exception("Error navigating forward in HelpPopUp")
            self._update_nav_buttons()

    def _on_nav_home(self, _evt):
        """Return the active documentation tab to its start page."""
        self._load_tab_page(self._active_tab, self._doc_path(self._active_tab))
        self._update_nav_buttons()

    def _on_language_change(self, lang: str):
        """Switch documentation tab language between English and German."""
        if lang not in self._TAB_LABELS or lang == self._doc_lang:
            return
        self._doc_lang = lang
        labels = self._TAB_LABELS[self._doc_lang]
        self.SetTitle(labels["title"])
        for tab_key, btn in self._tab_buttons.items():
            btn.SetLabel(labels[tab_key])
        self.btn_nav_back.SetToolTip(labels["nav_back_tip"])
        self.btn_nav_forward.SetToolTip(labels["nav_forward_tip"])
        self.btn_nav_home.SetLabel(labels["nav_home"])
        self.btn_nav_home.SetToolTip(labels["nav_home_tip"])
        self._top_bar.Layout()
        self._reload_doc_pages()



if __name__ == '__main__':
    _translations_path = _SCRIPT_DIR / "localisation" / "translations.json"
    translator = Translator(_translations_path, language="en")
    app = wx.App()
    _ensure_wx_app()
    frame = DirectLineNetworkToolFrame(translator)
    app.MainLoop()