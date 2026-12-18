"""Shared MDR Render design tokens and font resolution exposed to QML."""
from __future__ import annotations

from PySide6.QtCore import Property, QObject, Qt, Signal, Slot
from PySide6.QtGui import QFontDatabase, QGuiApplication, QWindow

from ..mdr_motion import BAR_EASE_MS, COLLAPSE_MS, CONSOLE_REVEAL_MS, TOAST_WAVE_MS, is_reduced_motion, set_reduced_motion
from ..mdr_theme import (
    ACCENT_BLUE,
    ACCENT_BLUE_HOVER,
    ACCENT_BLUE_PRESSED,
    BORDER,
    CONSOLE_BG,
    CONTROL_BG,
    CONTROL_HOVER,
    CONTROL_RADIUS,
    CONTROL_SELECTED,
    DIVIDER,
    PANEL_BG,
    PANEL_RADIUS,
    STATUS_ERROR,
    STATUS_READY,
    STATUS_WARNING,
    TEXT_DISABLED,
    TEXT_MUTED,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    TITLEBAR_BG,
    WINDOW_BG,
    heading_family,
    mono_family,
    ui_family,
)
from ..window_chrome import should_use_custom_frame


class MdrThemeTokens(QObject):
    """Centralized colour, geometry, typography, and motion tokens for QML."""

    reducedMotionChanged = Signal()
    nativeChromeChanged = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._heading_family = heading_family()
        self._ui_family = ui_family()
        self._mono_family = mono_family()
        self._reduced_motion = is_reduced_motion()
        self._native_chrome = not should_use_custom_frame()

    # Colours
    @Property(str, constant=True)
    def windowBg(self) -> str:
        return WINDOW_BG

    @Property(str, constant=True)
    def titlebarBg(self) -> str:
        return TITLEBAR_BG

    @Property(str, constant=True)
    def panelBg(self) -> str:
        return PANEL_BG

    @Property(str, constant=True)
    def consoleBg(self) -> str:
        return CONSOLE_BG

    @Property(str, constant=True)
    def controlBg(self) -> str:
        return CONTROL_BG

    @Property(str, constant=True)
    def controlHover(self) -> str:
        return CONTROL_HOVER

    @Property(str, constant=True)
    def controlSelected(self) -> str:
        return CONTROL_SELECTED

    @Property(str, constant=True)
    def border(self) -> str:
        return BORDER

    @Property(str, constant=True)
    def divider(self) -> str:
        return DIVIDER

    @Property(str, constant=True)
    def textPrimary(self) -> str:
        return TEXT_PRIMARY

    @Property(str, constant=True)
    def textSecondary(self) -> str:
        return TEXT_SECONDARY

    @Property(str, constant=True)
    def textMuted(self) -> str:
        return TEXT_MUTED

    @Property(str, constant=True)
    def textDisabled(self) -> str:
        return TEXT_DISABLED

    @Property(str, constant=True)
    def accentBlue(self) -> str:
        return ACCENT_BLUE

    @Property(str, constant=True)
    def accentBlueHover(self) -> str:
        return ACCENT_BLUE_HOVER

    @Property(str, constant=True)
    def accentBluePressed(self) -> str:
        return ACCENT_BLUE_PRESSED

    @Property(str, constant=True)
    def statusReady(self) -> str:
        return STATUS_READY

    @Property(str, constant=True)
    def statusWarning(self) -> str:
        return STATUS_WARNING

    @Property(str, constant=True)
    def statusError(self) -> str:
        return STATUS_ERROR

    # Radii & Timings
    @Property(int, constant=True)
    def panelRadius(self) -> int:
        return PANEL_RADIUS

    @Property(int, constant=True)
    def controlRadius(self) -> int:
        return CONTROL_RADIUS

    @Property(int, constant=True)
    def consoleRevealMs(self) -> int:
        return CONSOLE_REVEAL_MS

    @Property(int, constant=True)
    def barEaseMs(self) -> int:
        return BAR_EASE_MS

    @Property(int, constant=True)
    def collapseMs(self) -> int:
        return COLLAPSE_MS

    @Property(int, constant=True)
    def toastDitherMs(self) -> int:
        return TOAST_WAVE_MS

    # Font families
    @Property(str, constant=True)
    def headingFamily(self) -> str:
        return self._heading_family

    @Property(str, constant=True)
    def uiFamily(self) -> str:
        return self._ui_family

    @Property(str, constant=True)
    def monoFamily(self) -> str:
        return self._mono_family

    # Reactive motion & chrome toggles
    @Property(bool, notify=reducedMotionChanged)
    def reducedMotion(self) -> bool:
        return self._reduced_motion

    @Slot(bool)
    def setReducedMotion(self, enabled: bool) -> None:
        enabled = bool(enabled)
        set_reduced_motion(enabled)
        if enabled != self._reduced_motion:
            self._reduced_motion = enabled
            self.reducedMotionChanged.emit()

    def sync_reduced_motion(self) -> None:
        actual = is_reduced_motion()
        if actual != self._reduced_motion:
            self._reduced_motion = actual
            self.reducedMotionChanged.emit()

    @Property(bool, notify=nativeChromeChanged)
    def nativeChrome(self) -> bool:
        return self._native_chrome

    @Slot(bool)
    def setNativeChrome(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled != self._native_chrome:
            self._native_chrome = enabled
            self.nativeChromeChanged.emit()

    @Slot()
    def toggleNativeChrome(self) -> None:
        self.setNativeChrome(not self._native_chrome)

    @Slot(QObject, result=bool)
    def isFlushWindow(self, window: QObject | None) -> bool:
        """Return True when outer corners should be square/flush (maximized, tiled, native)."""
        if self._native_chrome or window is None or not isinstance(window, QWindow):
            return True
        states = window.windowStates()
        if bool(states & (Qt.WindowState.WindowMaximized | Qt.WindowState.WindowFullScreen)):
            return True
        platform = QGuiApplication.platformName().casefold()
        if platform == "offscreen":
            return False
        screen = window.screen() or QGuiApplication.primaryScreen()
        if screen is None:
            return False
        avail = screen.availableGeometry()
        if avail.width() <= 0 or avail.height() <= 0:
            return False
        w, h = window.width(), window.height()
        if "wayland" in platform:
            full_both = w >= avail.width() - 4 and h >= avail.height() - 4
            half_horiz = abs(w - (avail.width() // 2)) <= 8 and h >= avail.height() - 96
            half_vert = abs(h - (avail.height() // 2)) <= 8 and w >= avail.width() - 96
            return full_both or half_horiz or half_vert
        geom = window.frameGeometry()
        at_left = abs(geom.left() - avail.left()) <= 4
        at_right = abs(geom.right() - avail.right()) <= 4
        at_top = abs(geom.top() - avail.top()) <= 4
        at_bottom = abs(geom.bottom() - avail.bottom()) <= 4
        return (at_left and at_right) or (at_top and at_bottom) or ((at_left or at_right) and (at_top or at_bottom))
