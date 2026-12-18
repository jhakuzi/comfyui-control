"""Shared MDR motion primitives, Forever Vistas dither-wave toast, and activity lights."""

from __future__ import annotations

import math
import os
from pathlib import Path
import weakref

from shiboken6 import isValid

from PySide6.QtCore import (
    QAbstractAnimation, QEasingCurve, QEvent, QObject, QPoint, QPropertyAnimation,
    QRect, QRectF, QSize, Qt, QTimer, QVariantAnimation, Signal,
)
from PySide6.QtGui import (
    QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap,
)
from PySide6.QtWidgets import (
    QComboBox, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel,
    QProgressBar, QPushButton, QSizePolicy, QStyle, QStyleOptionButton,
    QStylePainter, QToolButton, QVBoxLayout, QWidget,
)

from .mdr_theme import (
    ACCENT_BLUE, BORDER, CONTROL_BG, CONTROL_RADIUS, PANEL_BG, STATUS_ERROR,
    STATUS_READY, STATUS_WARNING, TEXT_MUTED, TEXT_PRIMARY, TEXT_SECONDARY,
)


# Shared motion timings & curves
MENU_IN_MS = 150
MENU_OUT_MS = 100
MENU_TRAVEL_PX = 6
COLLAPSE_MS = 200
CONSOLE_REVEAL_MS = 180
BAR_EASE_MS = 300
TOAST_IN_MS = 180
TOAST_OUT_MS = 120
TOAST_WAVE_MS = 520
TOAST_AUTO_DISMISS_MS = 3800
STATUS_PULSE_MS = 2200
REDUCED_FADE_MS = 90
MOTION_TICK_MS = 33

EASE_IN = QEasingCurve.Type.OutCubic
EASE_OUT = QEasingCurve.Type.InCubic
EASE_COLLAPSE = QEasingCurve.Type.OutCubic
EASE_BAR = QEasingCurve.Type.OutCubic


# 4x4 Bayer ordered dither matrix normalized to [0, 1)
BAYER_4X4: tuple[tuple[float, ...], ...] = (
    (0.0 / 16.0, 8.0 / 16.0, 2.0 / 16.0, 10.0 / 16.0),
    (12.0 / 16.0, 4.0 / 16.0, 14.0 / 16.0, 6.0 / 16.0),
    (3.0 / 16.0, 11.0 / 16.0, 1.0 / 16.0, 9.0 / 16.0),
    (15.0 / 16.0, 7.0 / 16.0, 13.0 / 16.0, 5.0 / 16.0),
)


class _MotionBus(QObject):
    reduced_motion_changed = Signal(bool)


_MOTION_BUS: _MotionBus | None = None
_REDUCED_MOTION_OVERRIDE: bool | None = None
_MOTION_WIDGETS: weakref.WeakSet = weakref.WeakSet()
_BAR_WIDGETS: weakref.WeakSet = weakref.WeakSet()


def motion_bus() -> _MotionBus:
    global _MOTION_BUS
    if _MOTION_BUS is None:
        _MOTION_BUS = _MotionBus()
    return _MOTION_BUS


def _read_kde_reduced_motion() -> bool:
    config_home = os.environ.get("XDG_CONFIG_HOME")
    kdeglobals = Path(config_home) / "kdeglobals" if config_home else Path.home() / ".config" / "kdeglobals"
    try:
        text = kdeglobals.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = (part.strip() for part in line.split("=", 1))
        if key == "AnimationDurationFactor":
            try:
                return float(val) <= 0.0
            except ValueError:
                return False
    return False


def is_reduced_motion() -> bool:
    if _REDUCED_MOTION_OVERRIDE is not None:
        return bool(_REDUCED_MOTION_OVERRIDE)
    env = os.environ.get("COMFYUI_CONTROL_REDUCED_MOTION")
    if env is not None:
        lowered = env.strip().lower()
        if lowered in {"1", "true", "yes", "on"}:
            return True
        if lowered in {"0", "false", "no", "off"}:
            return False
    return _read_kde_reduced_motion()


def set_reduced_motion(enabled: bool | None) -> None:
    global _REDUCED_MOTION_OVERRIDE
    prev = is_reduced_motion()
    _REDUCED_MOTION_OVERRIDE = None if enabled is None else bool(enabled)
    curr = is_reduced_motion()
    for widget in list(_MOTION_WIDGETS):
        if isValid(widget):
            widget._sync_timer()
    if curr:
        for bar in list(_BAR_WIDGETS):
            if isValid(bar):
                bar.stop_easing(snap=True)
    if curr != prev and _MOTION_BUS is not None and isValid(_MOTION_BUS):
        _MOTION_BUS.reduced_motion_changed.emit(curr)


def sync_window_motion_widgets(window: QWidget) -> None:
    """Synchronize all activity widgets and smooth bars inside window."""
    if not isValid(window):
        return
    for widget in list(_MOTION_WIDGETS):
        if isValid(widget) and widget.window() is window:
            widget._sync_timer()
    minimized = window.isMinimized() or not window.isVisible()
    if minimized:
        for bar in list(_BAR_WIDGETS):
            if isValid(bar) and bar.window() is window:
                bar.stop_easing(snap=True)


def _tone_color(tone: str) -> QColor:
    return QColor(
        {
            "ready": STATUS_READY,
            "success": STATUS_READY,
            "warning": STATUS_WARNING,
            "error": STATUS_ERROR,
            "accent": ACCENT_BLUE,
            "info": ACCENT_BLUE,
        }.get(tone, ACCENT_BLUE)
    )


def _pill_palette(tone: str, disabled: bool = False) -> tuple[QColor, QColor, QColor]:
    """Return (background, border, accent) colors aligned with MDR pill styles."""
    if disabled:
        return QColor("#161618"), QColor("#222226"), QColor(TEXT_MUTED)
    bg_hex, border_hex, accent_hex = {
        "ready": ("#14281B", "#235334", STATUS_READY),
        "warning": ("#292012", "#5C4218", STATUS_WARNING),
        "error": ("#2A1617", "#632422", STATUS_ERROR),
        "accent": ("#122236", "#1E477A", "#6BB6FF"),
    }.get(tone, (CONTROL_BG, BORDER, TEXT_MUTED))
    return QColor(bg_hex), QColor(border_hex), QColor(accent_hex)


def _button_accent_color(variant: str) -> QColor:
    if variant == "primary":
        return QColor("#99CEFF")
    if variant == "danger":
        return QColor(STATUS_ERROR)
    if variant == "accent-outline":
        return QColor(ACCENT_BLUE)
    return QColor(ACCENT_BLUE)


def _window_is_active_visible(widget: QWidget) -> bool:
    if not isValid(widget) or not widget.isVisible():
        return False
    win = widget.window()
    if win is None or not isValid(win):
        return True
    if not win.isVisible() or win.isMinimized():
        return False
    return True


def paint_rounded_activity_layer(
    painter: QPainter,
    clip_rect: QRectF,
    radius: float,
    *,
    accent_color: QColor,
    mode: str,
    phase: float,
    progress: float | None = None,
) -> None:
    """Paint an animated pulse or scan overlay strictly inside a rounded shape."""
    if mode not in {"pulse", "scan"} or clip_rect.width() <= 2.0 or clip_rect.height() <= 2.0:
        return

    path = QPainterPath()
    r = max(0.0, min(radius, min(clip_rect.width(), clip_rect.height()) / 2.0))
    path.addRoundedRect(clip_rect, r, r)

    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setClipPath(path)

    if mode == "pulse":
        wave = 0.5 - 0.5 * math.cos(phase * 2.0 * math.pi)
        glow = QColor(accent_color)
        glow.setAlpha(int(round(10 + 22 * wave)))
        painter.fillPath(path, glow)
    else:
        center_norm = (
            progress
            if progress is not None and 0.0 < progress < 1.0
            else (0.14 + 0.72 * (0.5 - 0.5 * math.cos(phase * 2.0 * math.pi)))
        )
        if progress is not None and 0.0 < progress < 1.0:
            jitter = 0.07 * math.sin(phase * 2.0 * math.pi)
            center_norm = max(0.08, min(0.92, progress + jitter))
        span = max(18.0, clip_rect.width() * 0.34)
        cx = clip_rect.left() + center_norm * clip_rect.width()
        grad = QLinearGradient(cx - span, 0.0, cx + span, 0.0)
        edge = QColor(accent_color)
        edge.setAlpha(0)
        peak = QColor(accent_color)
        peak.setAlpha(44)
        grad.setColorAt(0.0, edge)
        grad.setColorAt(0.5, peak)
        grad.setColorAt(1.0, edge)
        painter.fillRect(clip_rect, grad)

    painter.restore()


def _ensure_opacity_effect(widget: QWidget) -> QGraphicsOpacityEffect:
    effect = widget.graphicsEffect()
    if isinstance(effect, QGraphicsOpacityEffect):
        return effect
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(1.0)
    widget.setGraphicsEffect(effect)
    return effect


class _PopupExitGhost(QWidget):
    """Non-blocking snapshot overlay for the 100ms menu/popover fade-and-travel out."""

    def __init__(self, parent: QWidget, pixmap: QPixmap, start_pos: QPoint, reduced: bool) -> None:
        super().__init__(parent)
        self._pixmap = pixmap
        self._opacity = 1.0
        self._start_pos = QPoint(start_pos)
        self._travel = 0 if reduced else MENU_TRAVEL_PX
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setGeometry(QRect(start_pos, pixmap.size()))
        self.show()
        self.raise_()

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(REDUCED_FADE_MS if reduced else MENU_OUT_MS)
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.setEasingCurve(EASE_OUT)
        self._anim.valueChanged.connect(self._on_step)
        self._anim.finished.connect(self.close)
        self._anim.start(QAbstractAnimation.DeletionPolicy.KeepWhenStopped)

    def _on_step(self, progress: float) -> None:
        if not isValid(self):
            return
        t = max(0.0, min(1.0, float(progress)))
        self._opacity = max(0.0, 1.0 - t)
        if self._travel:
            self.move(self._start_pos.x(), self._start_pos.y() + int(round(self._travel * t)))
        self.update()

    def paintEvent(self, _event) -> None:
        if self._pixmap.isNull() or self._opacity <= 0.0:
            return
        painter = QPainter(self)
        painter.setOpacity(self._opacity)
        painter.drawPixmap(0, 0, self._pixmap)


class PopupMotionFilter(QObject):
    """Fades and subtly travels menus/popovers on show without blocking keyboard or hide."""

    def __init__(self, popup: QWidget, owner: QWidget | None = None) -> None:
        self._popup = popup
        self._owner = owner
        self._in_anim: QVariantAnimation | None = None
        self._base_margins: tuple[int, int, int, int] | None = None
        self._last_pixmap: QPixmap | None = None
        self._last_global_pos: QPoint | None = None
        self.last_ghost: _PopupExitGhost | None = None
        super().__init__(popup)
        popup._mdr_popup_motion = self
        popup.installEventFilter(self)

    def _capture_snapshot(self) -> None:
        if not isValid(self._popup):
            return
        size = self._popup.size()
        if size.width() <= 0 or size.height() <= 0:
            return
        pixmap = QPixmap(size)
        pixmap.fill(Qt.GlobalColor.transparent)
        self._popup.render(pixmap)
        self._last_pixmap = pixmap
        self._last_global_pos = self._popup.mapToGlobal(QPoint(0, 0))

    def _stop_in_anim(self) -> None:
        if self._in_anim is not None and isValid(self._in_anim):
            if self._in_anim.state() == QAbstractAnimation.State.Running:
                self._in_anim.stop()
        if isValid(self._popup) and self._base_margins is not None:
            self._popup.setContentsMargins(*self._base_margins)

    def _start_show_motion(self) -> None:
        if not isValid(self._popup):
            return
        self._stop_in_anim()
        reduced = is_reduced_motion()
        margins = self._popup.contentsMargins()
        self._base_margins = (margins.left(), margins.top(), margins.right(), margins.bottom())
        travel = 0 if reduced else min(MENU_TRAVEL_PX, self._base_margins[3] + 4)

        effect = _ensure_opacity_effect(self._popup)
        effect.setOpacity(0.0)

        anim = QVariantAnimation(self)
        anim.setDuration(REDUCED_FADE_MS if reduced else MENU_IN_MS)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(EASE_IN)

        def _apply(val: float) -> None:
            if not isValid(self._popup) or not isValid(effect):
                return
            t = max(0.0, min(1.0, float(val)))
            effect.setOpacity(t)
            if travel and self._base_margins is not None:
                l, top, r, bottom = self._base_margins
                offset = int(round(travel * (1.0 - t)))
                new_top = max(0, top - offset)
                applied = top - new_top
                self._popup.setContentsMargins(l, new_top, r, bottom + applied)

        def _finish() -> None:
            if not isValid(self._popup):
                return
            if isValid(effect):
                effect.setOpacity(1.0)
            if self._base_margins is not None:
                self._popup.setContentsMargins(*self._base_margins)
            self._capture_snapshot()

        anim.valueChanged.connect(_apply)
        anim.finished.connect(_finish)
        self._in_anim = anim
        _apply(0.0)
        anim.start(QAbstractAnimation.DeletionPolicy.KeepWhenStopped)

    def _start_hide_ghost(self) -> None:
        if not isValid(self._popup):
            return
        self._stop_in_anim()
        effect = self._popup.graphicsEffect()
        if isinstance(effect, QGraphicsOpacityEffect) and isValid(effect):
            effect.setOpacity(1.0)

        host = None
        if self._owner is not None and isValid(self._owner):
            host = self._owner.window()
        elif self._popup.parentWidget() is not None and isValid(self._popup.parentWidget()):
            host = self._popup.parentWidget().window()
        if host is None or not isValid(host) or not host.isVisible():
            return
        if self._last_pixmap is None or self._last_global_pos is None:
            self._capture_snapshot()
        if self._last_pixmap is None or self._last_pixmap.isNull() or self._last_global_pos is None:
            return
        local_pos = host.mapFromGlobal(self._last_global_pos)
        if not QRect(local_pos, self._last_pixmap.size()).intersects(host.rect()):
            return
        if self.last_ghost is not None and isValid(self.last_ghost):
            self.last_ghost.close()
        self.last_ghost = _PopupExitGhost(host, self._last_pixmap, local_pos, is_reduced_motion())

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        popup = getattr(self, "_popup", None)
        if popup is None or not isValid(popup):
            return False
        if watched is popup:
            etype = event.type()
            if etype == QEvent.Type.Show:
                self._start_show_motion()
            elif etype == QEvent.Type.Paint and (
                self._in_anim is None
                or not isValid(self._in_anim)
                or self._in_anim.state() != QAbstractAnimation.State.Running
            ):
                self._last_global_pos = popup.mapToGlobal(QPoint(0, 0))
            elif etype == QEvent.Type.Hide:
                self._start_hide_ghost()
        return False


def install_popup_motion(popup: QWidget, owner: QWidget | None = None) -> PopupMotionFilter:
    existing = getattr(popup, "_mdr_popup_motion", None)
    if existing is not None and isValid(existing):
        return existing
    return PopupMotionFilter(popup, owner=owner)


def install_combo_motion(root: QWidget) -> None:
    """Attach popup motion to all QComboBox popups currently inside root."""
    for combo in root.findChildren(QComboBox):
        view = combo.view()
        if view is None:
            continue
        popup = view.window()
        if (
            popup is not None
            and popup is not root
            and popup is not combo.window()
            and bool(popup.windowFlags() & Qt.WindowType.Popup)
        ):
            install_popup_motion(popup, owner=combo)


class CollapsibleContainer(QWidget):
    """Smooth ~200ms height-easing container with child clipping and clean reversal."""

    def __init__(
        self,
        content: QWidget,
        parent: QWidget | None = None,
        *,
        expanded: bool = False,
        target_height_fn=None,
    ) -> None:
        super().__init__(parent)
        self.content = content
        self._target_height_fn = target_height_fn
        self._expanded = bool(expanded)
        self._animating = False
        self._anim_height = 0
        self._snapshot: QPixmap | None = None

        self.content.setParent(self)
        self.content.setVisible(self._expanded)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(COLLAPSE_MS)
        self._anim.setEasingCurve(EASE_COLLAPSE)
        self._anim.valueChanged.connect(self._on_anim_value)
        self._anim.finished.connect(self._on_anim_finished)

        if self._expanded:
            self.setVisible(True)
            self.setMinimumHeight(0)
            self.setMaximumHeight(self._target_height() if self._target_height_fn else 16777215)
        else:
            self.setMinimumHeight(0)
            self.setMaximumHeight(0)
            self.setVisible(False)

    def _target_height(self) -> int:
        if self._target_height_fn is not None:
            return max(0, int(self._target_height_fn()))
        if not isValid(self.content):
            return 0
        sh = self.content.sizeHint()
        msh = self.content.minimumSizeHint()
        return max(1, sh.height(), msh.height())

    def _sync_content_geometry(self) -> None:
        if not isValid(self.content) or not self.content.isVisible():
            return
        w = max(0, self.width())
        target_h = self._target_height() if self._animating else max(self.height(), self._target_height())
        if self._target_height_fn is not None and not self._animating:
            target_h = max(0, self.height())
        self.content.setGeometry(0, 0, w, max(0, target_h))

    def sizeHint(self) -> QSize:
        sh = self.content.sizeHint() if isValid(self.content) else QSize(0, 0)
        if self._animating:
            return QSize(sh.width(), self._anim_height)
        if not self._expanded:
            return QSize(sh.width(), 0)
        return QSize(sh.width(), self._target_height())

    def minimumSizeHint(self) -> QSize:
        msh = self.content.minimumSizeHint() if isValid(self.content) else QSize(0, 0)
        if self._animating:
            return QSize(msh.width(), self._anim_height)
        if not self._expanded:
            return QSize(msh.width(), 0)
        return QSize(msh.width(), min(msh.height(), self._target_height()))

    def _can_animate(self) -> bool:
        if is_reduced_motion() or not isValid(self):
            return False
        parent = self.parentWidget()
        if parent is None or not isValid(parent):
            return False
        win = parent.window()
        return win is not None and isValid(win) and win.isVisible() and not win.isMinimized()

    def _grab_collapse_snapshot(self) -> QPixmap | None:
        if not isValid(self.content) or not self.content.isVisible():
            return None
        w = max(self.width(), self.content.width())
        h = max(self.height(), self.content.height(), self._target_height())
        if w <= 0 or h <= 0:
            return None
        self.content.setGeometry(0, 0, w, h)
        pixmap = QPixmap(w, h)
        pixmap.fill(Qt.GlobalColor.transparent)
        self.content.render(pixmap)
        return None if pixmap.isNull() else pixmap

    def set_expanded(self, expanded: bool, *, animate: bool = True) -> None:
        if not isValid(self) or not isValid(self.content):
            return
        expanded = bool(expanded)
        was_running = self._anim.state() == QAbstractAnimation.State.Running
        start_h = self._anim_height if was_running else (self.height() if self.isVisible() else 0)

        self._expanded = expanded
        if was_running:
            self._anim.stop()

        if expanded:
            self._snapshot = None
            self.content.setVisible(True)
            self.setVisible(True)
            target_h = self._target_height()
            if not animate or not self._can_animate() or target_h <= 0:
                self._apply_settled_state()
                return
            duration = max(40, int(round(COLLAPSE_MS * abs(target_h - start_h) / max(1, target_h))))
            duration = min(COLLAPSE_MS, duration)
            self._animating = True
            self._anim_height = max(0, start_h)
            self.setFixedHeight(self._anim_height)
            self._sync_content_geometry()
            self._anim.setDuration(duration)
            self._anim.setStartValue(float(start_h))
            self._anim.setEndValue(float(target_h))
            self._anim.start(QAbstractAnimation.DeletionPolicy.KeepWhenStopped)
        else:
            if not animate or not self._can_animate() or start_h <= 0:
                self._snapshot = None
                self.content.setVisible(False)
                self._apply_settled_state()
                return
            self._snapshot = self._grab_collapse_snapshot()
            self.content.setVisible(False)
            self.setVisible(True)
            full_h = max(start_h, self._target_height(), 1)
            duration = max(40, int(round(COLLAPSE_MS * start_h / full_h)))
            duration = min(COLLAPSE_MS, duration)
            self._animating = True
            self._anim_height = start_h
            self.setFixedHeight(self._anim_height)
            self._anim.setDuration(duration)
            self._anim.setStartValue(float(start_h))
            self._anim.setEndValue(0.0)
            self._anim.start(QAbstractAnimation.DeletionPolicy.KeepWhenStopped)

    def sync_expanded_height(self) -> None:
        if not isValid(self) or not isValid(self.content):
            return
        if self._animating:
            if self._expanded:
                target_h = self._target_height()
                self._anim.setEndValue(float(target_h))
                self._sync_content_geometry()
            return
        self._apply_settled_state()

    def _apply_settled_state(self) -> None:
        if not isValid(self) or not isValid(self.content):
            return
        self._animating = False
        self._snapshot = None
        if self._expanded:
            self.content.setVisible(True)
            self.setVisible(True)
            if self._target_height_fn is not None:
                self.setFixedHeight(self._target_height())
            else:
                self.setMinimumHeight(0)
                self.setMaximumHeight(16777215)
            self._sync_content_geometry()
        else:
            self.content.setVisible(False)
            self.setMinimumHeight(0)
            self.setMaximumHeight(0)
            self.setVisible(False)
        self.updateGeometry()

    def _on_anim_value(self, value: float) -> None:
        if not isValid(self):
            return
        h = max(0, int(round(float(value))))
        self._anim_height = h
        self.setFixedHeight(h)
        if self._expanded:
            self._sync_content_geometry()
        self.updateGeometry()
        self.update()

    def _on_anim_finished(self) -> None:
        self._apply_settled_state()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._sync_content_geometry()

    def event(self, event: QEvent) -> bool:
        result = super().event(event)
        if event.type() == QEvent.Type.LayoutRequest and not self._animating:
            self._sync_content_geometry()
            self.updateGeometry()
        return result

    def paintEvent(self, _event) -> None:
        if self._snapshot is not None and isValid(self.content) and not self.content.isVisible():
            painter = QPainter(self)
            painter.setClipRect(self.rect())
            painter.drawPixmap(0, 0, self._snapshot)


class _DockFadeOutOverlay(QWidget):
    """Non-interactive fade-out overlay inside a stationary console dock stage."""

    def __init__(self, parent: QWidget, pixmap: QPixmap, duration_ms: int) -> None:
        super().__init__(parent)
        self._pixmap = pixmap
        self._opacity = 1.0
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setGeometry(parent.rect())
        self.show()
        self.raise_()

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(max(40, int(duration_ms)))
        self._anim.setStartValue(1.0)
        self._anim.setEndValue(0.0)
        self._anim.setEasingCurve(EASE_OUT)
        self._anim.valueChanged.connect(self._on_step)
        self._anim.finished.connect(self.close)
        self._anim.start(QAbstractAnimation.DeletionPolicy.KeepWhenStopped)

    def _on_step(self, value: float) -> None:
        if not isValid(self):
            return
        self._opacity = max(0.0, min(1.0, float(value)))
        self.update()

    def paintEvent(self, _event) -> None:
        if self._pixmap.isNull() or self._opacity <= 0.0:
            return
        painter = QPainter(self)
        painter.setOpacity(self._opacity)
        painter.drawPixmap(0, 0, self._pixmap)


class DockRevealHelper(QObject):
    """Reveals/hides log content inside a fixed-size dock stage (~180ms fade, no layout change)."""

    def __init__(self, stage: QWidget, content: QWidget, hint_widget: QWidget | None = None) -> None:
        super().__init__(stage)
        self._stage = stage
        self._content = content
        self._hint = hint_widget
        self._revealed = False
        self._effect = _ensure_opacity_effect(content)
        self._effect.setOpacity(1.0)
        self._fade_in = QPropertyAnimation(self._effect, b"opacity", self)
        self._fade_in.setDuration(CONSOLE_REVEAL_MS)
        self._fade_in.setEasingCurve(EASE_IN)
        self._fade_out_overlay: _DockFadeOutOverlay | None = None
        stage.installEventFilter(self)
        self._sync_geometries()

    def is_revealed(self) -> bool:
        return self._revealed

    def is_animating(self) -> bool:
        if self._fade_in.state() == QAbstractAnimation.State.Running:
            return True
        return self._fade_out_overlay is not None and isValid(self._fade_out_overlay) and self._fade_out_overlay.isVisible()

    def _sync_geometries(self) -> None:
        if not isValid(self._stage):
            return
        rect = self._stage.rect()
        if isValid(self._hint) and self._hint.parentWidget() is self._stage:
            self._hint.setGeometry(rect)
        if isValid(self._content) and self._content.parentWidget() is self._stage:
            self._content.setGeometry(rect)
        if self._fade_out_overlay is not None and isValid(self._fade_out_overlay):
            self._fade_out_overlay.setGeometry(rect)

    def _stop_overlays(self) -> None:
        if self._fade_in.state() == QAbstractAnimation.State.Running:
            self._fade_in.stop()
        if self._fade_out_overlay is not None and isValid(self._fade_out_overlay):
            self._fade_out_overlay.close()
            self._fade_out_overlay = None

    def set_revealed(self, revealed: bool, *, animate: bool = True) -> None:
        if not isValid(self._stage) or not isValid(self._content):
            return
        revealed = bool(revealed)
        self._revealed = revealed
        docked = self._content.parentWidget() is self._stage
        can_animate = (
            animate
            and docked
            and not is_reduced_motion()
            and _window_is_active_visible(self._stage)
            and self._stage.height() > 4
        )

        self._stop_overlays()
        self._sync_geometries()

        if revealed:
            if not docked:
                self._content.setVisible(True)
                self._effect.setOpacity(1.0)
                return
            if self._hint is not None and isValid(self._hint):
                self._hint.setVisible(False)
            self._content.setVisible(True)
            self._content.raise_()
            if not can_animate:
                self._effect.setOpacity(1.0)
                return
            self._effect.setOpacity(0.0)
            self._fade_in.setDuration(CONSOLE_REVEAL_MS)
            self._fade_in.setStartValue(0.0)
            self._fade_in.setEndValue(1.0)
            self._fade_in.start()
        else:
            if not docked:
                self._content.setVisible(False)
                self._effect.setOpacity(1.0)
                return
            pixmap = None
            if can_animate and self._content.isVisible() and self._stage.width() > 4:
                self._effect.setOpacity(1.0)
                self._content.setGeometry(self._stage.rect())
                pixmap = QPixmap(self._stage.size())
                pixmap.fill(Qt.GlobalColor.transparent)
                self._content.render(pixmap)
            self._content.setVisible(False)
            self._effect.setOpacity(1.0)
            if self._hint is not None and isValid(self._hint):
                self._hint.setVisible(True)
            if pixmap is not None and not pixmap.isNull():
                self._fade_out_overlay = _DockFadeOutOverlay(self._stage, pixmap, CONSOLE_REVEAL_MS)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        stage = getattr(self, "_stage", None)
        if stage is not None and isValid(stage) and watched is stage and event.type() == QEvent.Type.Resize:
            self._sync_geometries()
        return False


class MdrToast(QFrame):
    """Floating notification styled after Forever Vistas with a Bayer dither entry wave."""

    dismissed = Signal()

    def __init__(
        self,
        title: str,
        *,
        subtitle: str = "",
        tone: str = "info",
        duration_ms: int = TOAST_AUTO_DISMISS_MS,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._tone = tone
        self._duration_ms = max(0, int(duration_ms))
        self._wave_progress = 1.0 if is_reduced_motion() else 0.0
        self._hovered = False
        self._closing = False

        self.setObjectName("MdrToast")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 10, 10)
        layout.setSpacing(10)

        self.dot = QFrame(self)
        self.dot.setFixedSize(8, 8)
        dot_color = _tone_color(tone).name()
        self.dot.setStyleSheet(f"background-color: {dot_color}; border-radius: 4px;")
        layout.addWidget(self.dot, 0, Qt.AlignmentFlag.AlignVCenter)

        text_col = QVBoxLayout()
        text_col.setContentsMargins(0, 0, 0, 0)
        text_col.setSpacing(1)
        self.title_label = QLabel(title, self)
        self.title_label.setTextFormat(Qt.TextFormat.PlainText)
        self.title_label.setStyleSheet(f"color: {TEXT_PRIMARY}; font-weight: 600; background: transparent;")
        text_col.addWidget(self.title_label)
        self.subtitle_label = QLabel(subtitle, self)
        self.subtitle_label.setTextFormat(Qt.TextFormat.PlainText)
        self.subtitle_label.setStyleSheet(f"color: {TEXT_MUTED}; font-size: 11px; background: transparent;")
        self.subtitle_label.setVisible(bool(subtitle))
        text_col.addWidget(self.subtitle_label)
        layout.addLayout(text_col, 1)

        self.close_button = QToolButton(self)
        self.close_button.setText("×")
        self.close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_button.setFixedSize(22, 22)
        self.close_button.setStyleSheet(
            f"QToolButton {{ color: {TEXT_SECONDARY}; background: transparent; border: none; border-radius: 6px; font-size: 15px; font-weight: 600; }}"
            f"QToolButton:hover {{ background-color: rgba(255, 255, 255, 0.08); color: {TEXT_PRIMARY}; }}"
        )
        self.close_button.clicked.connect(lambda: self.dismiss(animate=True))
        layout.addWidget(self.close_button, 0, Qt.AlignmentFlag.AlignVCenter)

        self._effect = _ensure_opacity_effect(self)
        self._fade_anim = QPropertyAnimation(self._effect, b"opacity", self)
        self._fade_anim.finished.connect(self._on_fade_finished)

        self._wave_anim = QVariantAnimation(self)
        self._wave_anim.setDuration(TOAST_WAVE_MS)
        self._wave_anim.setStartValue(0.0)
        self._wave_anim.setEndValue(1.0)
        self._wave_anim.setEasingCurve(EASE_IN)
        self._wave_anim.valueChanged.connect(self._on_wave_step)
        self._wave_anim.finished.connect(self._on_wave_finished)

        self._dismiss_timer = QTimer(self)
        self._dismiss_timer.setSingleShot(True)
        self._dismiss_timer.timeout.connect(lambda: self.dismiss(animate=True))

        self.adjustSize()

    def wave_progress(self) -> float:
        return self._wave_progress

    def is_wave_active(self) -> bool:
        return self._wave_anim.state() == QAbstractAnimation.State.Running

    def set_wave_progress_for_preview(self, progress: float) -> None:
        self._wave_anim.stop()
        self._wave_progress = max(0.0, min(1.0, float(progress)))
        self.update()

    def present(self) -> None:
        reduced = is_reduced_motion()
        self._closing = False
        self.show()
        self.raise_()

        self._fade_anim.stop()
        self._effect.setOpacity(0.0)
        self._fade_anim.setDuration(REDUCED_FADE_MS if reduced else TOAST_IN_MS)
        self._fade_anim.setStartValue(0.0)
        self._fade_anim.setEndValue(1.0)
        self._fade_anim.setEasingCurve(EASE_IN)
        self._fade_anim.start()

        self._wave_anim.stop()
        if reduced:
            self._wave_progress = 1.0
            self.update()
        else:
            self._wave_progress = 0.0
            self._wave_anim.start()

        self._restart_dismiss_timer()

    def _restart_dismiss_timer(self) -> None:
        if self._duration_ms > 0 and not self._hovered and not self.hasFocus() and not self._closing:
            self._dismiss_timer.start(self._duration_ms)
        else:
            self._dismiss_timer.stop()

    def _on_wave_step(self, value: float) -> None:
        self._wave_progress = max(0.0, min(1.0, float(value)))
        self.update()

    def _on_wave_finished(self) -> None:
        self._wave_progress = 1.0
        self.update()

    def dismiss(self, *, animate: bool = True) -> None:
        if self._closing or not isValid(self):
            return
        self._closing = True
        self._dismiss_timer.stop()
        self._wave_anim.stop()
        if not animate or not self.isVisible():
            self.hide()
            self.dismissed.emit()
            self.deleteLater()
            return
        self._fade_anim.stop()
        self._fade_anim.setDuration(REDUCED_FADE_MS if is_reduced_motion() else TOAST_OUT_MS)
        self._fade_anim.setStartValue(self._effect.opacity())
        self._fade_anim.setEndValue(0.0)
        self._fade_anim.setEasingCurve(EASE_OUT)
        self._fade_anim.start()

    def _on_fade_finished(self) -> None:
        if self._closing and isValid(self):
            self.hide()
            self.dismissed.emit()
            self.deleteLater()

    def enterEvent(self, event) -> None:
        self._hovered = True
        self._dismiss_timer.stop()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hovered = False
        self._restart_dismiss_timer()
        super().leaveEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.dismiss(animate=True)
            event.accept()
            return
        super().keyPressEvent(event)

    def paintEvent(self, _event) -> None:
        w = self.width()
        h = self.height()
        if w <= 2 or h <= 2:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = self.rect().adjusted(1, 1, -1, -1)
        path = QPainterPath()
        path.addRoundedRect(rect.x(), rect.y(), rect.width(), rect.height(), 14, 14)

        tone_color = _tone_color(self._tone)
        bg = QColor(PANEL_BG)
        bg.setAlpha(242)
        painter.fillPath(path, bg)

        border_color = QColor(tone_color)
        border_color.setAlpha(115)
        painter.setPen(border_color)
        painter.drawPath(path)

        # Stippled Bayer dither wave active only during entry sweep.
        if 0.0 < self._wave_progress < 1.0:
            painter.save()
            painter.setClipPath(path)
            band_w = max(56.0, w * 0.36)
            front_x = self._wave_progress * (w + band_w) - band_w * 0.5
            cell = 2
            x0 = max(0, int(front_x - band_w * 0.65) // cell * cell)
            x1 = min(w, int(front_x + band_w * 0.65) + cell)
            stipple = QColor(tone_color)
            crest = QColor(TEXT_PRIMARY)

            for y in range(0, h, cell):
                by = (y // cell) & 3
                for x in range(x0, x1, cell):
                    dist = abs((x + cell * 0.5) - front_x) / (band_w * 0.55)
                    if dist >= 1.0:
                        continue
                    envelope = math.cos(dist * math.pi * 0.5) ** 1.35
                    threshold = BAYER_4X4[by][(x // cell) & 3]
                    if envelope > threshold:
                        if dist < 0.25:
                            crest.setAlpha(int(round(62 * envelope)))
                            painter.fillRect(x, y, cell, cell, crest)
                        else:
                            stipple.setAlpha(int(round(88 * envelope)))
                            painter.fillRect(x, y, cell, cell, stipple)
            painter.restore()


class MdrToastHost(QObject):
    """Positions and replaces floating MdrToast instances inside a host window/frame."""

    def __init__(self, host_widget: QWidget, *, top_offset_fn=None) -> None:
        self._host = host_widget
        self._top_offset_fn = top_offset_fn
        self.current_toast: MdrToast | None = None
        super().__init__(host_widget)
        host_widget.installEventFilter(self)

    def show_toast(
        self,
        title: str,
        *,
        subtitle: str = "",
        tone: str = "info",
        duration_ms: int = TOAST_AUTO_DISMISS_MS,
    ) -> MdrToast:
        if self.current_toast is not None and isValid(self.current_toast):
            old = self.current_toast
            self.current_toast = None
            old.dismiss(animate=False)

        toast = MdrToast(title, subtitle=subtitle, tone=tone, duration_ms=duration_ms, parent=self._host)
        self.current_toast = toast
        toast.dismissed.connect(lambda t=toast: self._clear_toast(t))
        self._reposition()
        toast.present()
        return toast

    def _clear_toast(self, toast: MdrToast) -> None:
        if self.current_toast is toast:
            self.current_toast = None

    def _reposition(self) -> None:
        toast = self.current_toast
        host = getattr(self, "_host", None)
        if toast is None or not isValid(toast) or host is None or not isValid(host):
            return
        max_w = max(240, min(460, host.width() - 32))
        toast.setMaximumWidth(max_w)
        hint = toast.sizeHint()
        w = max(min(max_w, hint.width()), min(max_w, 260))
        h = max(38, hint.height())
        top_offset = int(self._top_offset_fn()) if self._top_offset_fn is not None else 14
        x = max(12, (host.width() - w) // 2)
        y = max(8, top_offset)
        toast.setGeometry(x, y, w, h)
        toast.raise_()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        host = getattr(self, "_host", None)
        if host is not None and isValid(host) and watched is host and event.type() == QEvent.Type.Resize:
            self._reposition()
        return False


class StatusPill(QLabel):
    """Status pill with rounded-clipped pulse/scan layer underneath border and crisp text."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self._mode = "solid"
        self._progress: float | None = None
        self._phase = 0.0
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setMinimumHeight(26)

        self._timer = QTimer(self)
        self._timer.setInterval(MOTION_TICK_MS)
        self._timer.setTimerType(Qt.TimerType.CoarseTimer)
        self._timer.timeout.connect(self._tick)

        _MOTION_WIDGETS.add(self)

    def activity_mode(self) -> str:
        return self._mode

    def is_animating(self) -> bool:
        return self._timer.isActive()

    def set_activity_mode(self, mode: str, *, progress: float | None = None) -> None:
        normalized = mode if mode in {"solid", "pulse", "scan"} else "solid"
        self._mode = normalized
        if progress is not None:
            self._progress = max(0.0, min(1.0, float(progress)))
        elif normalized != "scan":
            self._progress = None
        if normalized == "solid":
            self._phase = 0.0
        self._sync_timer()
        self.update()

    def set_progress(self, progress: float | None) -> None:
        self._progress = None if progress is None else max(0.0, min(1.0, float(progress)))
        self.update()

    def _should_run_timer(self) -> bool:
        if self._mode == "solid" or not self.isEnabled() or is_reduced_motion():
            return False
        return _window_is_active_visible(self)

    def _sync_timer(self) -> None:
        if not isValid(self):
            return
        if self._should_run_timer():
            if not self._timer.isActive():
                self._timer.start()
        else:
            if self._timer.isActive():
                self._timer.stop()

    def _tick(self) -> None:
        if not self._should_run_timer():
            self._timer.stop()
            if isValid(self):
                self.update()
            return
        step = MOTION_TICK_MS / float(STATUS_PULSE_MS)
        self._phase = (self._phase + step) % 1.0
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._sync_timer()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange:
            self._sync_timer()

    def paintEvent(self, event) -> None:
        w = self.width()
        h = self.height()
        if w > 4 and h > 4:
            tone = str(self.property("tone") or "muted")
            bg_color, border_color, accent_color = _pill_palette(tone, not self.isEnabled())
            outer = QRectF(0.5, 0.5, float(w) - 1.0, float(h) - 1.0)
            radius = min(float(CONTROL_RADIUS), min(outer.width(), outer.height()) / 2.0)

            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            bg_path = QPainterPath()
            bg_path.addRoundedRect(outer, radius, radius)
            painter.fillPath(bg_path, bg_color)

            if self._mode in {"pulse", "scan"} and self.isEnabled() and not is_reduced_motion() and _window_is_active_visible(self):
                inner = QRectF(1.0, 1.0, max(0.0, float(w) - 2.0), max(0.0, float(h) - 2.0))
                paint_rounded_activity_layer(
                    painter,
                    inner,
                    max(0.0, radius - 0.5),
                    accent_color=accent_color,
                    mode=self._mode,
                    phase=self._phase,
                    progress=self._progress,
                )

            painter.setPen(QPen(border_color, 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(outer, radius, radius)
            painter.end()

        # Paint label text cleanly over background/activity/border layers.
        super().paintEvent(event)


class ActivityButton(QPushButton):
    """PushButton with shared rounded-clipped activity glow/scan under icon and text."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._mode = "solid"
        self._phase = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(MOTION_TICK_MS)
        self._timer.setTimerType(Qt.TimerType.CoarseTimer)
        self._timer.timeout.connect(self._tick)

        _MOTION_WIDGETS.add(self)

    def activity_mode(self) -> str:
        return self._mode

    def is_animating(self) -> bool:
        return self._timer.isActive()

    def set_activity_mode(self, mode: str) -> None:
        normalized = mode if mode in {"solid", "pulse", "scan"} else "solid"
        self._mode = normalized
        if normalized == "solid":
            self._phase = 0.0
        self._sync_timer()
        self.update()

    def _should_run_timer(self) -> bool:
        if self._mode == "solid" or not self.isEnabled() or is_reduced_motion():
            return False
        return _window_is_active_visible(self)

    def _sync_timer(self) -> None:
        if not isValid(self):
            return
        if self._should_run_timer():
            if not self._timer.isActive():
                self._timer.start()
        else:
            if self._timer.isActive():
                self._timer.stop()

    def _tick(self) -> None:
        if not self._should_run_timer():
            self._timer.stop()
            if isValid(self):
                self.update()
            return
        step = MOTION_TICK_MS / float(STATUS_PULSE_MS)
        self._phase = (self._phase + step) % 1.0
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._sync_timer()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.EnabledChange:
            self._sync_timer()

    def paintEvent(self, _event) -> None:
        sp = QStylePainter(self)
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        sp.drawControl(QStyle.ControlElement.CE_PushButtonBevel, opt)
        if (
            self._mode in {"pulse", "scan"}
            and self.isEnabled()
            and not is_reduced_motion()
            and _window_is_active_visible(self)
        ):
            variant = str(self.property("variant") or "")
            accent = _button_accent_color(variant)
            inner = QRectF(1.5, 1.5, max(0.0, self.width() - 3.0), max(0.0, self.height() - 3.0))
            paint_rounded_activity_layer(
                sp,
                inner,
                max(0.0, float(CONTROL_RADIUS) - 1.0),
                accent_color=accent,
                mode=self._mode,
                phase=self._phase,
            )
        sp.drawControl(QStyle.ControlElement.CE_PushButtonLabel, opt)


class SmoothProgressBar(QProgressBar):
    """ProgressBar that eases displayed fill smoothly to each newly measured reading."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._display_ratio = 0.0
        self._target_ratio = 0.0
        self._ease_anim = QVariantAnimation(self)
        self._ease_anim.setDuration(BAR_EASE_MS)
        self._ease_anim.setEasingCurve(EASE_BAR)
        self._ease_anim.valueChanged.connect(self._on_ease_step)
        self._ease_anim.finished.connect(self._on_ease_finished)
        _BAR_WIDGETS.add(self)

    def displayed_ratio(self) -> float:
        return self._display_ratio

    def target_ratio(self) -> float:
        return self._target_ratio

    def is_easing(self) -> bool:
        return self._ease_anim.state() == QAbstractAnimation.State.Running

    def set_measured_ratio(self, ratio: float | None, *, animate: bool = True) -> None:
        target = 0.0 if ratio is None else max(0.0, min(1.0, float(ratio)))
        super().setValue(int(round(target * 100)))
        self._target_ratio = target

        if (
            ratio is None
            or not animate
            or is_reduced_motion()
            or not _window_is_active_visible(self)
            or abs(target - self._display_ratio) < 0.002
        ):
            self._ease_anim.stop()
            self._display_ratio = target
            self.update()
            return

        if self._ease_anim.state() == QAbstractAnimation.State.Running:
            self._ease_anim.stop()
        self._ease_anim.setDuration(BAR_EASE_MS)
        self._ease_anim.setStartValue(float(self._display_ratio))
        self._ease_anim.setEndValue(float(target))
        self._ease_anim.start(QAbstractAnimation.DeletionPolicy.KeepWhenStopped)

    def stop_easing(self, *, snap: bool = False) -> None:
        if self._ease_anim.state() == QAbstractAnimation.State.Running:
            self._ease_anim.stop()
        if snap:
            self._display_ratio = self._target_ratio
            self.update()

    def _on_ease_step(self, value: float) -> None:
        if not isValid(self):
            return
        self._display_ratio = max(0.0, min(1.0, float(value)))
        self.update()

    def _on_ease_finished(self) -> None:
        if not isValid(self):
            return
        self._display_ratio = self._target_ratio
        self.update()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self.stop_easing(snap=True)

    def _paint_track_and_chunk(self, painter: QPainter, active_w: float) -> None:
        w = float(self.width())
        h = float(self.height())
        if w <= 1.0 or h <= 1.0:
            return
        r = min(2.0, h / 2.0)
        track_rect = QRectF(0.0, 0.0, w, h)
        track_path = QPainterPath()
        track_path.addRoundedRect(track_rect, r, r)

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillPath(track_path, QColor("#232328"))

        if active_w > 0.5:
            painter.save()
            painter.setClipPath(track_path)
            chunk_rect = QRectF(0.0, 0.0, active_w, h)
            chunk_path = QPainterPath()
            chunk_path.addRoundedRect(chunk_rect, r, r)
            tone = str(self.property("tone") or "accent")
            painter.fillPath(chunk_path, _tone_color(tone))
            painter.restore()

    def paintEvent(self, _event) -> None:
        w = float(self.width())
        h = float(self.height())
        if w <= 1.0 or h <= 1.0:
            return
        painter = QPainter(self)
        self._paint_track_and_chunk(painter, w * max(0.0, min(1.0, self._display_ratio)))


class ActivityProgressBar(SmoothProgressBar):
    """Smooth progress bar with a rounded-clipped scanning highlight while active."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._mode = "solid"
        self._phase = 0.0

        self._timer = QTimer(self)
        self._timer.setInterval(MOTION_TICK_MS)
        self._timer.setTimerType(Qt.TimerType.CoarseTimer)
        self._timer.timeout.connect(self._tick)

        _MOTION_WIDGETS.add(self)

    def activity_mode(self) -> str:
        return self._mode

    def is_animating(self) -> bool:
        return self._timer.isActive()

    def set_activity_mode(self, mode: str) -> None:
        normalized = mode if mode in {"solid", "progress_scan", "indeterminate_scan"} else "solid"
        self._mode = normalized
        if normalized == "solid":
            self._phase = 0.0
        self._sync_timer()
        self.update()

    def _should_run_timer(self) -> bool:
        if self._mode == "solid" or not self.isEnabled() or is_reduced_motion():
            return False
        return _window_is_active_visible(self)

    def _sync_timer(self) -> None:
        if not isValid(self):
            return
        if self._should_run_timer():
            if not self._timer.isActive():
                self._timer.start()
        else:
            if self._timer.isActive():
                self._timer.stop()

    def _tick(self) -> None:
        if not self._should_run_timer():
            self._timer.stop()
            if isValid(self):
                self.update()
            return
        self._phase = (self._phase + MOTION_TICK_MS / 1600.0) % 1.0
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event) -> None:
        super().hideEvent(event)
        self._sync_timer()

    def paintEvent(self, _event) -> None:
        w = float(self.width())
        h = float(self.height())
        if w <= 1.0 or h <= 1.0:
            return
        painter = QPainter(self)
        active_w = w * max(0.0, min(1.0, self._display_ratio))
        self._paint_track_and_chunk(painter, active_w)

        if self._mode == "solid" or not self.isEnabled() or is_reduced_motion() or not _window_is_active_visible(self):
            return
        if w <= 8.0:
            return

        r = min(2.0, h / 2.0)
        clip_path = QPainterPath()
        if self._mode == "progress_scan":
            if active_w <= 6.0:
                return
            clip_path.addRoundedRect(QRectF(0.0, 0.0, active_w, h), r, r)
            span = max(20.0, active_w * 0.35)
            cx = -span + self._phase * (active_w + 2.0 * span)
        else:
            clip_path.addRoundedRect(QRectF(0.0, 0.0, w, h), r, r)
            span = max(32.0, w * 0.28)
            cx = (0.5 - 0.5 * math.cos(self._phase * 2.0 * math.pi)) * w

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setClipPath(clip_path)
        grad = QLinearGradient(cx - span, 0.0, cx + span, 0.0)
        edge = QColor(TEXT_PRIMARY)
        edge.setAlpha(0)
        peak = QColor(TEXT_PRIMARY)
        peak.setAlpha(82)
        grad.setColorAt(0.0, edge)
        grad.setColorAt(0.5, peak)
        grad.setColorAt(1.0, edge)
        painter.fillRect(QRectF(0.0, 0.0, w, h), grad)
        painter.restore()
