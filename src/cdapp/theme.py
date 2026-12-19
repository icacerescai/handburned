"""Colours and type. Blue is the dye of a burned CD-R and is kept for the music on the disc.

Windows decides two things here: how large the text is, and the colours of a contrast theme.
"""

import ctypes
import sys
import winreg
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication, QStyleFactory, QWidget


@dataclass(frozen=True)
class Look:
    paper: str = "#E6EAED"
    field: str = "#F6F8F9"
    line: str = "#C5CDD3"
    ink: str = "#141B24"
    quiet: str = "#47535F"
    accent: str = "#1F4B99"
    on_accent: str = "#FFFFFF"
    ink_soft: str = "#2C3744"
    on_ink: str = "#FFFFFF"
    warn: str = "#A8321C"
    scale: float = 1.0  # of the text
    contrast: bool = False


_look = Look()


def look() -> Look:
    return _look


def follow_windows() -> bool:
    """Read the Windows settings again. True if something changed."""
    global _look
    before = _look
    colors = _contrast_colors()
    _look = Look(scale=_text_scale(), **colors, contrast=bool(colors))
    return _look != before


def _text_scale() -> float:
    """Settings, Accessibility, Text size."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Accessibility") as key:
            percent = winreg.QueryValueEx(key, "TextScaleFactor")[0]
    except OSError:
        return 1.0
    return min(2.25, max(1.0, percent / 100))


def _contrast_colors() -> dict[str, str]:
    """The colours of a contrast theme, or nothing when there is none."""

    class HighContrast(ctypes.Structure):
        _fields_ = [
            ("size", ctypes.c_uint),
            ("flags", ctypes.c_uint),
            ("scheme", ctypes.c_wchar_p),
        ]

    user = ctypes.windll.user32
    state = HighContrast(ctypes.sizeof(HighContrast))
    user.SystemParametersInfoW(0x0042, state.size, ctypes.byref(state), 0)
    if not state.flags & 1:
        return {}
    window, text, highlight, on_highlight, disabled = (
        QColor(value & 0xFF, value >> 8 & 0xFF, value >> 16 & 0xFF).name()
        for value in (user.GetSysColor(index) for index in (5, 8, 13, 14, 17))
    )
    return {
        **{"paper": window, "field": window, "on_ink": window},
        **{"ink": text, "quiet": text, "ink_soft": text, "warn": text},
        **{"accent": highlight, "on_accent": on_highlight, "line": disabled},
    }


def style() -> str:
    now = _look
    edge = now.ink if now.contrast else "transparent"
    touch = QColor(now.ink)
    over, down = (f"rgba({touch.red()}, {touch.green()}, {touch.blue()}, {a})" for a in (18, 40))
    return f"""
QWidget {{ color: {now.ink}; }}
#window {{ background: {now.paper}; }}
QLabel, QCheckBox {{ background: transparent; }}
QLabel[tone="quiet"] {{ color: {now.quiet}; }}
QLabel[tone="warn"] {{ color: {now.warn}; }}
QPushButton {{
    background: transparent; border: 2px solid {edge}; border-radius: 8px;
    padding: 8px 14px; color: {now.ink};
}}
QPushButton:hover {{ background: {over}; }}
QPushButton:pressed {{ background: {down}; }}
QPushButton[ring="true"] {{ border-color: {now.accent}; }}
QPushButton[kind="main"] {{ background: {now.ink}; color: {now.on_ink}; padding: 10px 30px; }}
QPushButton[kind="main"]:hover {{ background: {now.ink_soft}; }}
QPushButton[kind="main"]:pressed {{ background: {now.quiet}; }}
QPushButton[kind="main"]:disabled {{ background: {now.line}; color: {now.quiet}; }}
QPushButton[kind="pick"] {{ border-color: {now.ink if now.contrast else now.line}; }}
QPushButton[kind="pick"][ring="true"] {{ border-color: {now.accent}; }}
QLineEdit {{
    background: transparent; border: 2px solid transparent; border-radius: 6px;
    padding: 3px 6px; placeholder-text-color: {now.quiet};
    selection-background-color: {now.accent}; selection-color: {now.on_accent};
}}
QLineEdit[kind="cd"] {{ background: {now.field}; border-color: {now.line}; padding: 1px 6px; }}
QLineEdit:hover {{ background: {now.field}; border-color: {edge}; }}
QLineEdit:focus {{ background: {now.field}; border-color: {now.accent}; }}
QLineEdit:disabled {{ color: {now.quiet}; }}
QScrollArea, #songs {{ background: transparent; border: none; }}
#songs > QWidget {{ border-bottom: 1px solid {now.line}; }}
#songs > QWidget[held="true"] {{ background: {now.field}; border-bottom-color: {now.accent}; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{
    background: {now.ink if now.contrast else now.line}; border-radius: 5px; min-height: 40px;
}}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QPlainTextEdit {{
    background: {now.field}; border: 2px solid {now.line}; border-radius: 8px; padding: 8px;
}}
QPlainTextEdit:focus {{ border-color: {now.accent}; }}
#strip {{ background: {now.ink}; }}
#strip QLabel, #strip QPushButton {{ color: {now.on_ink}; }}
#strip QPushButton[ring="true"] {{ border-color: {now.on_ink}; }}
"""


def _palette() -> QPalette:
    now, made, role = _look, QPalette(), QPalette.ColorRole
    for roles, color in (
        ((role.Window, role.Button, role.AlternateBase), now.paper),
        ((role.Base, role.ToolTipBase), now.field),
        ((role.WindowText, role.Text, role.ButtonText, role.ToolTipText), now.ink),
        ((role.Highlight, role.Accent), now.accent),
        ((role.HighlightedText,), now.on_accent),
        ((role.PlaceholderText,), now.quiet),
    ):
        for each in roles:
            made.setColor(each, QColor(color))
    for each in (role.WindowText, role.Text, role.ButtonText):
        made.setColor(QPalette.ColorGroup.Disabled, each, QColor(now.quiet))
    return made


def dress(app: QApplication) -> None:
    """Colours for the few controls that Qt draws, such as lists to choose from."""
    if app.style().name() != "fusion":
        app.setStyle(QStyleFactory.create("Fusion"))
    app.setPalette(_palette())


def load_font() -> None:
    QFontDatabase.addApplicationFont(str(Path(__file__).parent / "assets" / "Archivo.ttf"))


def scaled(pixels: float) -> int:
    """Large text grows less than small text, as Windows does with its own."""
    share = min(1.0, 18 / pixels) if pixels < 40 else 1.0
    return round(pixels * (1 + (_look.scale - 1) * share))


def fit(window: QWidget, width: int, height: int) -> QSize:
    """Larger text gets a larger window, as far as the screen allows."""
    room = window.screen().availableSize() * 0.94
    return QSize(scaled(width), scaled(height)).boundedTo(room)


def font(pixels: int, weight=QFont.Weight.Normal, width: float = 100) -> QFont:
    made = QFont("Archivo")
    made.setPixelSize(pixels)
    made.setWeight(weight)
    made.setVariableAxis(QFont.Tag("wdth"), width)
    made.setFeature(QFont.Tag("tnum"), 1)
    return made


def typed(widget: QWidget, pixels: int, weight=QFont.Weight.Normal, width: float = 100) -> QWidget:
    """Give a widget its type, and remember it for when the size of the text changes."""
    widget.type_spec = (pixels, weight, width)
    widget.setFont(font(scaled(pixels), weight, width))
    return widget


def retype(root: QWidget) -> None:
    for widget in root.findChildren(QWidget):
        if hasattr(widget, "type_spec"):
            typed(widget, *widget.type_spec)


def set_tone(widget: QWidget, tone: str) -> None:
    if widget.property("tone") != tone:
        widget.setProperty("tone", tone)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


def motion_allowed() -> bool:
    """Follow the Windows setting "Animation effects"."""
    if sys.platform != "win32":
        return True
    enabled = ctypes.c_int(1)
    ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)
    return bool(enabled.value)
