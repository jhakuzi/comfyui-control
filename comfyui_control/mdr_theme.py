"""Shared MDR Render color tokens, typography helpers, QPalette, and flat QSS."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPainter, QPainterPath, QPalette, QPixmap
from PySide6.QtWidgets import QDialogButtonBox, QFrame, QLabel, QPushButton, QVBoxLayout, QWidget

# MDR default design tokens
WINDOW_BG = "#121212"
TITLEBAR_BG = "#141416"
PANEL_BG = "#1C1C1C"
CONSOLE_BG = "#151517"
CONTROL_BG = "#1C1C1F"
CONTROL_HOVER = "#242428"
CONTROL_SELECTED = "#28282C"
BORDER = "#2C2C2C"
DIVIDER = "#26262A"

TEXT_PRIMARY = "#F5F5F7"
TEXT_SECONDARY = "#E5E5EA"
TEXT_MUTED = "#8E8E93"
TEXT_DISABLED = "#5C5C62"

ACCENT_BLUE = "#0A84FF"
ACCENT_BLUE_HOVER = "#2B95FF"
ACCENT_BLUE_PRESSED = "#006FE0"

STATUS_READY = "#30D158"
STATUS_WARNING = "#FF9F0A"
STATUS_ERROR = "#FF453A"

CONTROL_RADIUS = 8
PANEL_RADIUS = 14

_ASSETS_DIR = Path(__file__).with_name("assets")
_HEADING_FALLBACKS = ("Plus Jakarta Sans", "Lato", "Noto Sans", "Liberation Sans", "DejaVu Sans")
_UI_FALLBACKS = ("DM Sans", "Lato", "Noto Sans", "Liberation Sans", "DejaVu Sans")
_MONO_FALLBACKS = ("JetBrains Mono", "Liberation Mono", "DejaVu Sans Mono")


def _first_available(candidates: tuple[str, ...], fallback: str) -> str:
    available = {name.casefold(): name for name in QFontDatabase.families()}
    for candidate in candidates:
        matched = available.get(candidate.casefold())
        if matched:
            return matched
    return fallback


def heading_family() -> str:
    default = QFontDatabase.systemFont(QFontDatabase.SystemFont.TitleFont).family()
    return _first_available(_HEADING_FALLBACKS, default)


def ui_family() -> str:
    default = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()
    return _first_available(_UI_FALLBACKS, default)


def mono_family() -> str:
    default = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()
    return _first_available(_MONO_FALLBACKS, default)


def heading_font(point_size: int = 13, weight: QFont.Weight = QFont.Weight.DemiBold) -> QFont:
    font = QFont(heading_family(), point_size)
    font.setWeight(weight)
    return font


def ui_font(point_size: int = 10, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont(ui_family(), point_size)
    font.setWeight(weight)
    return font


def mono_font(point_size: int = 10, weight: QFont.Weight = QFont.Weight.Normal) -> QFont:
    font = QFont(mono_family(), point_size)
    font.setWeight(weight)
    font.setStyleHint(QFont.StyleHint.Monospace)
    return font


def build_mdr_palette() -> QPalette:
    palette = QPalette()
    window = QColor(WINDOW_BG)
    panel = QColor(PANEL_BG)
    console = QColor(CONSOLE_BG)
    control = QColor(CONTROL_BG)
    selected = QColor(CONTROL_SELECTED)
    border = QColor(BORDER)
    primary = QColor(TEXT_PRIMARY)
    secondary = QColor(TEXT_SECONDARY)
    muted = QColor(TEXT_MUTED)
    disabled = QColor(TEXT_DISABLED)
    accent = QColor(ACCENT_BLUE)

    for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
        palette.setColor(group, QPalette.ColorRole.Window, window)
        palette.setColor(group, QPalette.ColorRole.WindowText, primary)
        palette.setColor(group, QPalette.ColorRole.Base, console)
        palette.setColor(group, QPalette.ColorRole.AlternateBase, panel)
        palette.setColor(group, QPalette.ColorRole.ToolTipBase, QColor(TITLEBAR_BG))
        palette.setColor(group, QPalette.ColorRole.ToolTipText, primary)
        palette.setColor(group, QPalette.ColorRole.PlaceholderText, muted)
        palette.setColor(group, QPalette.ColorRole.Text, secondary)
        palette.setColor(group, QPalette.ColorRole.Button, control)
        palette.setColor(group, QPalette.ColorRole.ButtonText, primary)
        palette.setColor(group, QPalette.ColorRole.BrightText, primary)
        palette.setColor(group, QPalette.ColorRole.Highlight, accent)
        palette.setColor(group, QPalette.ColorRole.HighlightedText, primary)
        palette.setColor(group, QPalette.ColorRole.Link, accent)
        palette.setColor(group, QPalette.ColorRole.Mid, border)
        palette.setColor(group, QPalette.ColorRole.Dark, border)
        palette.setColor(group, QPalette.ColorRole.Shadow, QColor("#000000"))

    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Window, window)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText, disabled)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Base, console)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, disabled)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Button, QColor("#17171A"))
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, disabled)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Highlight, selected)
    palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.HighlightedText, muted)
    return palette


def build_mdr_stylesheet() -> str:
    ui = ui_family().replace('"', "'")
    heading = heading_family().replace('"', "'")
    mono = mono_family().replace('"', "'")
    check_icon = (_ASSETS_DIR / "mdr-check.png").as_posix()
    check_disabled_icon = (_ASSETS_DIR / "mdr-check-disabled.png").as_posix()
    chevron_down_icon = (_ASSETS_DIR / "mdr-chevron-down.png").as_posix()
    chevron_up_icon = (_ASSETS_DIR / "mdr-chevron-up.png").as_posix()
    return f"""
    QMainWindow#MdrMainWindow {{
        background: transparent;
    }}

    QWidget#MdrCentralRoot {{
        background: transparent;
        color: {TEXT_PRIMARY};
        font-family: "{ui}", sans-serif;
    }}

    QDialog,
    QMessageBox,
    QInputDialog {{
        background-color: {WINDOW_BG};
        color: {TEXT_PRIMARY};
        font-family: "{ui}", sans-serif;
    }}

    QDialog#MdrSettingsDialog {{
        background: transparent;
    }}

    QWidget {{
        color: {TEXT_PRIMARY};
    }}

    QLabel {{
        background: transparent;
        color: {TEXT_PRIMARY};
    }}

    QLabel:disabled {{
        color: {TEXT_DISABLED};
    }}

    QMessageBox QLabel {{
        background: transparent;
        color: {TEXT_PRIMARY};
    }}

    QMessageBox QTextEdit {{
        background-color: {CONSOLE_BG};
        color: {TEXT_SECONDARY};
        border: 1px solid {BORDER};
        border-radius: {CONTROL_RADIUS}px;
        padding: 8px;
        font-family: "{mono}", monospace;
    }}

    QLabel[role="heading"] {{
        font-family: "{heading}", "{ui}", sans-serif;
        font-size: 14px;
        font-weight: 600;
        color: {TEXT_PRIMARY};
    }}

    QLabel[role="section-title"] {{
        font-family: "{heading}", "{ui}", sans-serif;
        font-size: 13px;
        font-weight: 600;
        color: {TEXT_PRIMARY};
    }}

    QLabel[role="hero-title"] {{
        font-family: "{heading}", "{ui}", sans-serif;
        font-size: 17px;
        font-weight: 600;
        color: {TEXT_PRIMARY};
    }}

    QLabel[role="secondary"] {{
        color: {TEXT_SECONDARY};
    }}

    QLabel[role="muted"] {{
        color: {TEXT_MUTED};
        font-size: 12px;
    }}

    QLabel[role="tile-label"] {{
        color: {TEXT_MUTED};
        font-size: 11px;
        font-weight: 500;
    }}

    QLabel[role="mono"],
    QLabel[role="tile-value"] {{
        font-family: "{mono}", monospace;
        color: {TEXT_PRIMARY};
    }}

    QLabel[role="tile-value"] {{
        font-size: 14px;
        font-weight: 600;
    }}

    QLabel[role="mono-muted"] {{
        font-family: "{mono}", monospace;
        font-size: 11px;
        color: {TEXT_MUTED};
    }}

    QWidget#MdrTitleBar {{
        background: transparent;
        border: none;
    }}

    QLabel#MdrTitleName {{
        font-family: "{heading}", "{ui}", sans-serif;
        font-size: 13px;
        font-weight: 600;
        color: {TEXT_PRIMARY};
    }}

    QLabel#MdrTitleSubtlePill {{
        background-color: {CONTROL_BG};
        border: 1px solid {BORDER};
        border-radius: 6px;
        padding: 1px 7px;
        color: {TEXT_MUTED};
        font-size: 11px;
    }}

    QFrame[panel="card"] {{
        background-color: {PANEL_BG};
        border: 1px solid {BORDER};
        border-radius: {PANEL_RADIUS}px;
    }}

    QFrame[panel="tile"] {{
        background-color: {CONSOLE_BG};
        border: 1px solid {DIVIDER};
        border-radius: 10px;
    }}

    QFrame[panel="banner-warning"] {{
        background-color: #211B12;
        border: 1px solid #593B12;
        border-radius: {PANEL_RADIUS}px;
    }}

    QFrame[panel="banner-error"] {{
        background-color: #241517;
        border: 1px solid #632422;
        border-radius: {PANEL_RADIUS}px;
    }}

    QFrame[divider="true"] {{
        background-color: {DIVIDER};
        border: none;
        min-height: 1px;
        max-height: 1px;
    }}

    QLabel[pill="status"] {{
        border-radius: 8px;
        padding: 4px 10px;
        font-size: 12px;
        font-weight: 600;
    }}

    StatusPill[pill="status"] {{
        background: transparent;
        border: 1px solid transparent;
    }}

    QLabel[pill="status"][tone="ready"] {{
        background-color: #14281B;
        border: 1px solid #235334;
        color: {STATUS_READY};
    }}

    QLabel[pill="status"][tone="warning"] {{
        background-color: #292012;
        border: 1px solid #5C4218;
        color: {STATUS_WARNING};
    }}

    QLabel[pill="status"][tone="error"] {{
        background-color: #2A1617;
        border: 1px solid #632422;
        color: {STATUS_ERROR};
    }}

    QLabel[pill="status"][tone="accent"] {{
        background-color: #122236;
        border: 1px solid #1E477A;
        color: #6BB6FF;
    }}

    QLabel[pill="status"][tone="muted"] {{
        background-color: {CONTROL_BG};
        border: 1px solid {BORDER};
        color: {TEXT_MUTED};
    }}

    QPushButton {{
        background-color: {CONTROL_BG};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER};
        border-radius: {CONTROL_RADIUS}px;
        padding: 6px 12px;
        min-height: 20px;
        font-weight: 500;
    }}

    QPushButton:hover {{
        background-color: {CONTROL_HOVER};
        border-color: #3A3A40;
    }}

    QPushButton:pressed,
    QPushButton:checked {{
        background-color: {CONTROL_SELECTED};
        border-color: #46464E;
    }}

    QPushButton:focus {{
        border: 1.5px solid {ACCENT_BLUE};
    }}

    QPushButton:disabled {{
        background-color: #161618;
        color: {TEXT_DISABLED};
        border-color: #222226;
    }}

    QPushButton[variant="primary"] {{
        background-color: {ACCENT_BLUE};
        color: #FFFFFF;
        border: 1px solid {ACCENT_BLUE};
        font-weight: 600;
    }}

    QPushButton[variant="primary"]:hover {{
        background-color: {ACCENT_BLUE_HOVER};
        border-color: {ACCENT_BLUE_HOVER};
    }}

    QPushButton[variant="primary"]:pressed {{
        background-color: {ACCENT_BLUE_PRESSED};
        border-color: {ACCENT_BLUE_PRESSED};
    }}

    QPushButton[variant="primary"]:focus {{
        border: 2px solid #99CEFF;
    }}

    QPushButton[variant="primary"]:disabled {{
        background-color: #172738;
        border-color: #1E3854;
        color: #6D88A6;
    }}

    QPushButton[variant="accent-outline"] {{
        background-color: #132131;
        color: #7DC0FF;
        border: 1px solid #244E7D;
        font-weight: 600;
    }}

    QPushButton[variant="accent-outline"]:hover {{
        background-color: #192B40;
        border-color: {ACCENT_BLUE};
        color: {TEXT_PRIMARY};
    }}

    QPushButton[variant="accent-outline"]:focus {{
        border: 1.5px solid #99CEFF;
    }}

    QPushButton[variant="accent-outline"]:disabled {{
        background-color: #141A22;
        border-color: #202A36;
        color: #506072;
    }}

    QPushButton[variant="danger"] {{
        background-color: #2A1617;
        color: #FF827B;
        border: 1px solid #632422;
        font-weight: 600;
    }}

    QPushButton[variant="danger"]:hover {{
        background-color: #381C1E;
        border-color: {STATUS_ERROR};
        color: {TEXT_PRIMARY};
    }}

    QPushButton[variant="danger"]:focus {{
        border: 1.5px solid #FF9B95;
    }}

    QPushButton[variant="ghost"] {{
        background-color: transparent;
        color: {TEXT_SECONDARY};
        border: 1px solid transparent;
        padding: 4px 8px;
    }}

    QPushButton[variant="ghost"]:hover {{
        background-color: {CONTROL_HOVER};
        border-color: {BORDER};
        color: {TEXT_PRIMARY};
    }}

    QPushButton[variant="ghost"]:checked {{
        background-color: {CONTROL_SELECTED};
        border-color: {BORDER};
        color: {TEXT_PRIMARY};
    }}

    QPushButton[variant="ghost"]:focus {{
        border: 1.5px solid {ACCENT_BLUE};
    }}

    QToolButton {{
        background-color: {CONTROL_BG};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER};
        border-radius: {CONTROL_RADIUS}px;
        padding: 5px 10px;
        min-height: 20px;
        font-weight: 500;
    }}

    QToolButton:hover {{
        background-color: {CONTROL_HOVER};
        border-color: #3A3A40;
    }}

    QToolButton:pressed,
    QToolButton:checked {{
        background-color: {CONTROL_SELECTED};
        border-color: #46464E;
    }}

    QToolButton:focus {{
        border: 1.5px solid {ACCENT_BLUE};
    }}

    QToolButton:disabled {{
        background-color: #161618;
        color: {TEXT_DISABLED};
        border-color: #222226;
    }}

    QToolButton[variant="titlebar"],
    QToolButton[variant="titlebar-close"] {{
        background-color: transparent;
        border: 1px solid transparent;
        border-radius: {CONTROL_RADIUS}px;
        padding: 0px;
    }}

    QToolButton[variant="titlebar"]:hover {{
        background-color: {CONTROL_HOVER};
        border-color: {BORDER};
    }}

    QToolButton[variant="titlebar"]:pressed {{
        background-color: {CONTROL_SELECTED};
    }}

    QToolButton[variant="titlebar-close"]:hover {{
        background-color: #4A1C1B;
        border-color: {STATUS_ERROR};
    }}

    QToolButton[variant="titlebar-close"]:pressed {{
        background-color: #6B2320;
    }}

    QToolButton[variant="titlebar"]:focus,
    QToolButton[variant="titlebar-close"]:focus {{
        border: 1.5px solid {ACCENT_BLUE};
    }}

    QLineEdit,
    QSpinBox,
    QDoubleSpinBox {{
        background-color: {CONSOLE_BG};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER};
        border-radius: {CONTROL_RADIUS}px;
        padding: 6px 10px;
        min-height: 20px;
        selection-background-color: {ACCENT_BLUE};
        selection-color: #FFFFFF;
    }}

    QLineEdit:hover,
    QSpinBox:hover,
    QDoubleSpinBox:hover {{
        border-color: #3A3A40;
        background-color: #18181B;
    }}

    QLineEdit:focus,
    QSpinBox:focus,
    QDoubleSpinBox:focus {{
        border: 1.5px solid {ACCENT_BLUE};
        background-color: #18181B;
    }}

    QLineEdit:read-only {{
        background-color: #161618;
        color: {TEXT_SECONDARY};
        border-color: {DIVIDER};
    }}

    QLineEdit:disabled,
    QSpinBox:disabled,
    QDoubleSpinBox:disabled {{
        background-color: #161618;
        color: {TEXT_DISABLED};
        border-color: #222226;
    }}

    QSpinBox,
    QDoubleSpinBox {{
        padding-right: 26px;
    }}

    QSpinBox::up-button,
    QDoubleSpinBox::up-button {{
        subcontrol-origin: border;
        subcontrol-position: top right;
        width: 22px;
        border-left: 1px solid {BORDER};
        border-top-right-radius: {CONTROL_RADIUS}px;
        background-color: {CONTROL_BG};
    }}

    QSpinBox::down-button,
    QDoubleSpinBox::down-button {{
        subcontrol-origin: border;
        subcontrol-position: bottom right;
        width: 22px;
        border-left: 1px solid {BORDER};
        border-top: 1px solid {DIVIDER};
        border-bottom-right-radius: {CONTROL_RADIUS}px;
        background-color: {CONTROL_BG};
    }}

    QSpinBox::up-button:hover,
    QSpinBox::down-button:hover,
    QDoubleSpinBox::up-button:hover,
    QDoubleSpinBox::down-button:hover {{
        background-color: {CONTROL_HOVER};
    }}

    QSpinBox::up-button:pressed,
    QSpinBox::down-button:pressed,
    QDoubleSpinBox::up-button:pressed,
    QDoubleSpinBox::down-button:pressed {{
        background-color: {CONTROL_SELECTED};
    }}

    QSpinBox::up-button:disabled,
    QSpinBox::down-button:disabled,
    QDoubleSpinBox::up-button:disabled,
    QDoubleSpinBox::down-button:disabled {{
        background-color: #161618;
        border-color: #222226;
    }}

    QSpinBox::up-arrow,
    QDoubleSpinBox::up-arrow {{
        image: url("{chevron_up_icon}");
        width: 10px;
        height: 10px;
    }}

    QSpinBox::down-arrow,
    QDoubleSpinBox::down-arrow {{
        image: url("{chevron_down_icon}");
        width: 10px;
        height: 10px;
    }}

    QPlainTextEdit {{
        background-color: {CONSOLE_BG};
        color: {TEXT_SECONDARY};
        border: 1px solid {BORDER};
        border-radius: {CONTROL_RADIUS}px;
        padding: 8px 10px;
        selection-background-color: {ACCENT_BLUE};
        selection-color: #FFFFFF;
    }}

    QPlainTextEdit:focus {{
        border: 1.5px solid {ACCENT_BLUE};
    }}

    QPlainTextEdit:disabled {{
        background-color: #161618;
        color: {TEXT_DISABLED};
        border-color: #222226;
    }}

    QComboBox {{
        background-color: {CONTROL_BG};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER};
        border-radius: {CONTROL_RADIUS}px;
        padding: 5px 10px;
        min-height: 20px;
    }}

    QComboBox:hover {{
        background-color: {CONTROL_HOVER};
        border-color: #3A3A40;
    }}

    QComboBox:focus {{
        border: 1.5px solid {ACCENT_BLUE};
    }}

    QComboBox:disabled {{
        background-color: #161618;
        color: {TEXT_DISABLED};
        border-color: #222226;
    }}

    QComboBox::drop-down {{
        border: none;
        width: 22px;
    }}

    QComboBox::down-arrow {{
        image: url("{chevron_down_icon}");
        width: 12px;
        height: 12px;
    }}

    QComboBox QAbstractItemView {{
        background-color: {PANEL_BG};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER};
        selection-background-color: {CONTROL_SELECTED};
        selection-color: {TEXT_PRIMARY};
        outline: 0;
    }}

    QCheckBox {{
        spacing: 8px;
        color: {TEXT_PRIMARY};
        background: transparent;
        border: 1px solid transparent;
        border-radius: 6px;
        padding: 2px 4px;
    }}

    QCheckBox:disabled {{
        color: {TEXT_DISABLED};
    }}

    QCheckBox:focus {{
        color: #FFFFFF;
        border: 1px solid {ACCENT_BLUE};
    }}

    QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 4px;
        border: 1px solid #3A3A40;
        background-color: {CONSOLE_BG};
    }}

    QCheckBox::indicator:hover {{
        border-color: #52525C;
        background-color: {CONTROL_HOVER};
    }}

    QCheckBox::indicator:checked {{
        background-color: {ACCENT_BLUE};
        border-color: {ACCENT_BLUE};
        image: url("{check_icon}");
    }}

    QCheckBox::indicator:checked:hover {{
        background-color: {ACCENT_BLUE_HOVER};
        border-color: {ACCENT_BLUE_HOVER};
    }}

    QCheckBox::indicator:disabled {{
        background-color: #161618;
        border-color: #26262C;
    }}

    QCheckBox::indicator:checked:disabled {{
        background-color: #1B3046;
        border-color: #24405C;
        image: url("{check_disabled_icon}");
    }}

    QGroupBox {{
        background-color: {CONSOLE_BG};
        border: 1px solid {BORDER};
        border-radius: {CONTROL_RADIUS}px;
        margin-top: 12px;
        padding: 14px 12px 12px 12px;
        font-weight: 600;
    }}

    QGroupBox::title {{
        subcontrol-origin: margin;
        subcontrol-position: top left;
        left: 10px;
        padding: 0 6px;
        color: {TEXT_PRIMARY};
        background-color: {PANEL_BG};
        border-radius: 4px;
    }}

    QGroupBox::title:disabled {{
        color: {TEXT_DISABLED};
    }}

    QGroupBox::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 4px;
        border: 1px solid #3A3A40;
        background-color: {CONSOLE_BG};
    }}

    QGroupBox::indicator:hover {{
        border-color: #52525C;
        background-color: {CONTROL_HOVER};
    }}

    QGroupBox::indicator:checked {{
        background-color: {ACCENT_BLUE};
        border-color: {ACCENT_BLUE};
        image: url("{check_icon}");
    }}

    QGroupBox::indicator:disabled {{
        background-color: #161618;
        border-color: #26262C;
    }}

    QGroupBox::indicator:checked:disabled {{
        background-color: #1B3046;
        border-color: #24405C;
        image: url("{check_disabled_icon}");
    }}

    QProgressBar {{
        background-color: #232328;
        border: none;
        border-radius: 2px;
        min-height: 4px;
        max-height: 4px;
    }}

    SmoothProgressBar,
    ActivityProgressBar {{
        background: transparent;
        border: none;
        min-height: 4px;
        max-height: 4px;
    }}

    QProgressBar::chunk {{
        background-color: {ACCENT_BLUE};
        border-radius: 2px;
    }}

    QProgressBar[tone="ready"]::chunk {{
        background-color: {STATUS_READY};
    }}

    QProgressBar[tone="warning"]::chunk {{
        background-color: {STATUS_WARNING};
    }}

    QProgressBar[tone="error"]::chunk {{
        background-color: {STATUS_ERROR};
    }}

    QPlainTextEdit#MdrConsoleLog {{
        background-color: {CONSOLE_BG};
        color: {TEXT_SECONDARY};
        border: 1px solid {DIVIDER};
        border-radius: {CONTROL_RADIUS}px;
        padding: 4px 8px;
        font-family: "{mono}", monospace;
        selection-background-color: {ACCENT_BLUE};
        selection-color: #FFFFFF;
    }}

    QScrollArea,
    QScrollArea#MdrMainScroll,
    QScrollArea#MdrSettingsScroll {{
        background: transparent;
        border: none;
    }}

    QScrollArea > QWidget > QWidget,
    QScrollArea#MdrMainScroll > QWidget > QWidget {{
        background: transparent;
        border: none;
    }}

    QScrollArea#MdrSettingsScroll > QWidget,
    QScrollArea#MdrSettingsScroll > QWidget > QWidget,
    QWidget#MdrSettingsScrollContent {{
        background-color: {WINDOW_BG};
        border: none;
    }}

    QScrollArea[panel="scroll-well"] {{
        background-color: {CONSOLE_BG};
        border: 1px solid {DIVIDER};
        border-radius: {CONTROL_RADIUS}px;
    }}

    QScrollArea[panel="scroll-well"] > QWidget > QWidget {{
        background-color: {CONSOLE_BG};
    }}

    QScrollArea QWidget#qt_scrollarea_vcontainer,
    QScrollArea QWidget#qt_scrollarea_hcontainer,
    QAbstractScrollArea::corner {{
        background-color: {WINDOW_BG};
        border: none;
    }}

    QPlainTextEdit QWidget#qt_scrollarea_vcontainer,
    QPlainTextEdit QWidget#qt_scrollarea_hcontainer,
    QPlainTextEdit::corner,
    QScrollArea[panel="scroll-well"] QWidget#qt_scrollarea_vcontainer,
    QScrollArea[panel="scroll-well"] QWidget#qt_scrollarea_hcontainer,
    QScrollArea[panel="scroll-well"]::corner {{
        background-color: {CONSOLE_BG};
        border: none;
    }}

    QScrollBar:vertical {{
        background-color: {WINDOW_BG};
        border: none;
        width: 8px;
        margin: 0px;
        padding: 2px 1px;
    }}

    QScrollBar:horizontal {{
        background-color: {WINDOW_BG};
        border: none;
        height: 8px;
        margin: 0px;
        padding: 1px 2px;
    }}

    QPlainTextEdit QScrollBar:vertical,
    QPlainTextEdit QScrollBar:horizontal,
    QScrollArea[panel="scroll-well"] QScrollBar:vertical,
    QScrollArea[panel="scroll-well"] QScrollBar:horizontal {{
        background-color: {CONSOLE_BG};
        border: none;
    }}

    QScrollBar::handle:vertical {{
        background-color: rgba(142, 142, 147, 0.36);
        border: none;
        border-radius: 3px;
        min-height: 28px;
    }}

    QScrollBar::handle:vertical:hover {{
        background-color: rgba(174, 174, 182, 0.58);
    }}

    QScrollBar::handle:vertical:pressed {{
        background-color: rgba(210, 210, 218, 0.76);
    }}

    QScrollBar::handle:horizontal {{
        background-color: rgba(142, 142, 147, 0.36);
        border: none;
        border-radius: 3px;
        min-width: 28px;
    }}

    QScrollBar::handle:horizontal:hover {{
        background-color: rgba(174, 174, 182, 0.58);
    }}

    QScrollBar::handle:horizontal:pressed {{
        background-color: rgba(210, 210, 218, 0.76);
    }}

    QScrollBar::add-line:vertical,
    QScrollBar::sub-line:vertical,
    QScrollBar::add-line:horizontal,
    QScrollBar::sub-line:horizontal {{
        height: 0px;
        width: 0px;
        border: none;
        background: transparent;
    }}

    QScrollBar::up-arrow:vertical,
    QScrollBar::down-arrow:vertical,
    QScrollBar::left-arrow:horizontal,
    QScrollBar::right-arrow:horizontal {{
        width: 0px;
        height: 0px;
        background: transparent;
        image: none;
    }}

    QScrollBar::add-page:vertical,
    QScrollBar::sub-page:vertical,
    QScrollBar::add-page:horizontal,
    QScrollBar::sub-page:horizontal {{
        background-color: {WINDOW_BG};
        border: none;
    }}

    QPlainTextEdit QScrollBar::add-page:vertical,
    QPlainTextEdit QScrollBar::sub-page:vertical,
    QPlainTextEdit QScrollBar::add-page:horizontal,
    QPlainTextEdit QScrollBar::sub-page:horizontal,
    QScrollArea[panel="scroll-well"] QScrollBar::add-page:vertical,
    QScrollArea[panel="scroll-well"] QScrollBar::sub-page:vertical,
    QScrollArea[panel="scroll-well"] QScrollBar::add-page:horizontal,
    QScrollArea[panel="scroll-well"] QScrollBar::sub-page:horizontal {{
        background-color: {CONSOLE_BG};
        border: none;
    }}

    QToolTip {{
        background-color: {TITLEBAR_BG};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER};
        border-radius: 6px;
        padding: 5px 8px;
    }}
    """


def apply_mdr_theme(window) -> None:
    """Apply the shared MDR palette, base font, and stylesheet to a window or dialog."""
    window.setPalette(build_mdr_palette())
    window.setFont(ui_font(10))
    window.setStyleSheet(build_mdr_stylesheet())


def set_widget_prop(widget: QWidget, name: str, value: str) -> None:
    """Update a dynamic Qt property and repolish only when changed."""
    if widget.property(name) != value:
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


def make_card(
    parent=None,
    *,
    panel: str = "card",
    margins: tuple[int, int, int, int] = (16, 14, 16, 14),
    spacing: int = 10,
) -> tuple[QFrame, QVBoxLayout]:
    """Create a standard MDR card or inset container with a vertical layout."""
    frame = QFrame(parent)
    frame.setProperty("panel", panel)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(*margins)
    layout.setSpacing(spacing)
    return frame, layout


def make_divider(parent=None) -> QFrame:
    """Create a 1px MDR horizontal hairline divider."""
    line = QFrame(parent)
    line.setProperty("divider", "true")
    line.setFixedHeight(1)
    return line


def make_dialog_header(title: str, subtitle: str = "", parent=None) -> QWidget:
    """Create a compact MDR dialog header with title and optional subtitle."""
    header = QWidget(parent)
    layout = QVBoxLayout(header)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(4)

    title_label = QLabel(title, header)
    title_label.setProperty("role", "hero-title")
    title_label.setFont(heading_font(15))
    title_label.setTextFormat(Qt.TextFormat.PlainText)
    title_label.setWordWrap(True)
    layout.addWidget(title_label)

    if subtitle:
        sub_label = QLabel(subtitle, header)
        sub_label.setProperty("role", "secondary")
        sub_label.setTextFormat(Qt.TextFormat.PlainText)
        sub_label.setWordWrap(True)
        layout.addWidget(sub_label)
    return header


def style_dialog_buttons(
    button_box: QDialogButtonBox,
    *,
    primary: QDialogButtonBox.StandardButton | QPushButton | None = None,
    danger: QDialogButtonBox.StandardButton | QPushButton | None = None,
) -> None:
    """Apply consistent MDR heights, widths, and variants to QDialogButtonBox buttons."""
    primary_btn = button_box.button(primary) if isinstance(primary, QDialogButtonBox.StandardButton) else primary
    danger_btn = button_box.button(danger) if isinstance(danger, QDialogButtonBox.StandardButton) else danger
    for button in button_box.buttons():
        button.setMinimumHeight(32)
        if button.text():
            button.setMinimumWidth(88)
        if button is primary_btn:
            set_widget_prop(button, "variant", "primary")
        elif button is danger_btn:
            set_widget_prop(button, "variant", "danger")


def render_mdr_mark(size: int = 20) -> QPixmap:
    """Draw a crisp vector MDR Render mark (rounded blue tile with droplet glyph)."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    radius = max(4.0, size * 0.27)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(ACCENT_BLUE))
    painter.drawRoundedRect(0, 0, size, size, radius, radius)

    # Minimalist white droplet / render diamond inside the rounded tile
    w = float(size)
    path = QPainterPath()
    path.moveTo(w * 0.50, w * 0.20)
    path.cubicTo(w * 0.67, w * 0.43, w * 0.72, w * 0.54, w * 0.72, w * 0.62)
    path.cubicTo(w * 0.72, w * 0.75, w * 0.62, w * 0.82, w * 0.50, w * 0.82)
    path.cubicTo(w * 0.38, w * 0.82, w * 0.28, w * 0.75, w * 0.28, w * 0.62)
    path.cubicTo(w * 0.28, w * 0.54, w * 0.33, w * 0.43, w * 0.50, w * 0.20)
    path.closeSubpath()

    painter.setBrush(QColor(TEXT_PRIMARY))
    painter.drawPath(path)
    painter.end()
    return pixmap
