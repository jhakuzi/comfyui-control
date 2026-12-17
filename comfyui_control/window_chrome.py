"""Integrated MDR Render title bar, 14px rounded frame, and Wayland-safe chrome."""
import os

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QApplication, QDialog, QHBoxLayout, QLabel, QSizePolicy, QToolButton, QVBoxLayout, QWidget,
)

from .mdr_theme import (
    BORDER, DIVIDER, PANEL_RADIUS, TEXT_MUTED, TEXT_PRIMARY, TITLEBAR_BG, WINDOW_BG,
    heading_font, render_mdr_mark,
)

EDGE_MARGIN = 6
CORNER_MARGIN = 14


def should_use_custom_frame() -> bool:
    """Return True unless native OS title bar fallback is explicitly requested."""
    env = os.environ.get("COMFYUI_CONTROL_NATIVE_TITLEBAR", "").strip().lower()
    return env not in {"1", "true", "yes"}


class MdrWindowFrame(QWidget):
    """Root central widget that paints crisp 14px transparent rounded corners when floating."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("MdrCentralRoot")
        self._title_bar = None
        self._corner_radius = PANEL_RADIUS
        self._rounded = True
        self._root_layout = QVBoxLayout(self)
        self._root_layout.setContentsMargins(1, 1, 1, 1)
        self._root_layout.setSpacing(0)

    def root_layout(self) -> QVBoxLayout:
        return self._root_layout

    def set_title_bar(self, title_bar) -> None:
        self._title_bar = title_bar
        self.update()

    @property
    def active_corner_radius(self) -> int:
        return self._corner_radius if self._rounded else 0

    def set_rounded(self, rounded: bool) -> None:
        rounded = bool(rounded)
        if rounded == self._rounded:
            return
        self._rounded = rounded
        margin = 1 if rounded else 0
        self._root_layout.setContentsMargins(margin, margin, margin, margin)
        self.update()

    def paintEvent(self, event) -> None:
        w = self.width()
        h = self.height()
        if w <= 0 or h <= 0:
            return
        r = float(self.active_corner_radius)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, r > 0)

        fill_path = QPainterPath()
        if r > 0:
            fill_path.addRoundedRect(QRectF(0.0, 0.0, float(w), float(h)), r, r)
        else:
            fill_path.addRect(QRectF(0.0, 0.0, float(w), float(h)))

        painter.save()
        painter.setClipPath(fill_path)
        painter.fillRect(QRectF(0.0, 0.0, float(w), float(h)), QColor(WINDOW_BG))

        if self._title_bar is not None and self._title_bar.isVisible():
            tb_bottom = float(self._title_bar.y() + self._title_bar.height())
            painter.fillRect(QRectF(0.0, 0.0, float(w), tb_bottom), QColor(TITLEBAR_BG))
            painter.fillRect(QRectF(0.0, tb_bottom - 1.0, float(w), 1.0), QColor(DIVIDER))
        painter.restore()

        if r > 0:
            pen = QPen(QColor(BORDER), 1.0)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(
                QRectF(0.5, 0.5, max(0.0, w - 1.0), max(0.0, h - 1.0)),
                max(0.0, r - 0.5),
                max(0.0, r - 0.5),
            )
        painter.end()


class TitleBarButton(QToolButton):
    """Vector-painted window control button with clear tooltips and accessible names."""

    def __init__(self, kind: str, tooltip: str, accessible_name: str, parent=None):
        super().__init__(parent)
        self._kind = kind
        self.setFixedSize(36, 28)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setAutoRaise(False)
        self.setProperty("variant", "titlebar-close" if kind == "close" else "titlebar")
        self.setToolTip(tooltip)
        self.setAccessibleName(accessible_name)

    def set_kind(self, kind: str, tooltip: str, accessible_name: str) -> None:
        self._kind = kind
        self.setToolTip(tooltip)
        self.setAccessibleName(accessible_name)
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        color = QColor(TEXT_PRIMARY if (self.underMouse() or self.hasFocus()) else TEXT_MUTED)
        if not self.isEnabled():
            color.setAlpha(90)
        pen = QPen(color, 1.5)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)

        cx = self.width() / 2.0
        cy = self.height() / 2.0
        if self._kind == "minimize":
            painter.drawLine(QPoint(int(cx - 5), int(cy + 2)), QPoint(int(cx + 5), int(cy + 2)))
        elif self._kind == "maximize":
            painter.drawRoundedRect(QRectF(cx - 4.5, cy - 4.5, 9.0, 9.0), 1.5, 1.5)
        elif self._kind == "restore":
            painter.drawRoundedRect(QRectF(cx - 5.0, cy - 2.5, 7.5, 7.5), 1.2, 1.2)
            painter.drawLine(QPoint(int(cx - 2), int(cy - 5)), QPoint(int(cx + 5), int(cy - 5)))
            painter.drawLine(QPoint(int(cx + 5), int(cy - 5)), QPoint(int(cx + 5), int(cy + 2)))
        elif self._kind == "close":
            painter.drawLine(QPoint(int(cx - 4), int(cy - 4)), QPoint(int(cx + 4), int(cy + 4)))
            painter.drawLine(QPoint(int(cx + 4), int(cy - 4)), QPoint(int(cx - 4), int(cy + 4)))
        painter.end()


class MdrTitleBar(QWidget):
    """Shallow integrated title bar with MDR Render branding and compositor-native drag."""

    fallback_requested = Signal()

    def __init__(
        self,
        target_window,
        version: str = "",
        parent=None,
        *,
        title: str = "MDR Render",
        subtitle: str | None = None,
        show_mark: bool = True,
        show_minimize: bool = True,
        show_maximize: bool = True,
        show_close: bool = True,
    ):
        super().__init__(parent)
        self._window = target_window
        self._controls_visible = True
        self._show_minimize = bool(show_minimize)
        self._show_maximize = bool(show_maximize)
        self._show_close = bool(show_close)
        self._drag_origin: QPoint | None = None
        self.setObjectName("MdrTitleBar")
        self.setFixedHeight(38)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 5, 10, 5)
        layout.setSpacing(8)

        self.mark_label = QLabel(self)
        self.mark_label.setPixmap(render_mdr_mark(20))
        self.mark_label.setFixedSize(20, 20)
        self.mark_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.mark_label.setVisible(bool(show_mark))
        layout.addWidget(self.mark_label)

        self.title_label = QLabel(title, self)
        self.title_label.setObjectName("MdrTitleName")
        self.title_label.setFont(heading_font(12, heading_font().weight()))
        self.title_label.setTextFormat(Qt.TextFormat.PlainText)
        self.title_label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.title_label)

        if subtitle is None:
            pill_text = f"ComfyUI Control {version}".strip() if version else "ComfyUI Control"
        else:
            pill_text = subtitle
        self.subtitle_pill = QLabel(pill_text, self)
        self.subtitle_pill.setObjectName("MdrTitleSubtlePill")
        self.subtitle_pill.setTextFormat(Qt.TextFormat.PlainText)
        self.subtitle_pill.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.subtitle_pill.setVisible(bool(pill_text))
        layout.addWidget(self.subtitle_pill)

        # Generous open drag region
        self.drag_spacer = QWidget(self)
        self.drag_spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.drag_spacer.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        layout.addWidget(self.drag_spacer, 1)

        self.minimize_button = TitleBarButton("minimize", "Minimize window", "Minimize", self)
        self.minimize_button.clicked.connect(self._window.showMinimized)
        layout.addWidget(self.minimize_button)

        self.maximize_button = TitleBarButton("maximize", "Maximize window", "Maximize", self)
        self.maximize_button.clicked.connect(self.toggle_maximize)
        layout.addWidget(self.maximize_button)

        self.close_button = TitleBarButton("close", "Close window", "Close", self)
        self.close_button.clicked.connect(self._window.close)
        layout.addWidget(self.close_button)
        self.set_controls_visible(True)

    def set_controls_visible(self, visible: bool) -> None:
        self._controls_visible = visible
        self.minimize_button.setVisible(visible and self._show_minimize)
        self.maximize_button.setVisible(visible and self._show_maximize)
        self.close_button.setVisible(visible and self._show_close)

    def controls_visible(self) -> bool:
        return self._controls_visible

    def toggle_maximize(self) -> None:
        if self._window.isMaximized():
            self._window.showNormal()
        else:
            self._window.showMaximized()
        self.sync_window_state(self._window.isMaximized())

    def sync_window_state(self, maximized: bool) -> None:
        if maximized:
            self.maximize_button.set_kind("restore", "Restore window", "Restore")
        else:
            self.maximize_button.set_kind("maximize", "Maximize window", "Maximize")

    def _is_drag_region(self, pos: QPoint) -> bool:
        child = self.childAt(pos)
        return not isinstance(child, QToolButton)

    def _in_resize_border(self, local_pos: QPoint) -> bool:
        chrome = getattr(self._window, "window_chrome", None)
        if chrome is None:
            return False
        win_pos = self.mapTo(self._window, local_pos)
        return bool(chrome.resize_edges_at(win_pos))

    def mousePressEvent(self, event) -> None:
        local = event.position().toPoint()
        if (
            event.button() == Qt.MouseButton.LeftButton
            and self._controls_visible
            and self._is_drag_region(local)
        ):
            if not self._in_resize_border(local):
                self._drag_origin = local
                event.accept()
                return
        self._drag_origin = None
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if (
            self._drag_origin is not None
            and (event.buttons() & Qt.MouseButton.LeftButton)
            and self._controls_visible
        ):
            if (event.position().toPoint() - self._drag_origin).manhattanLength() >= 4:
                self._drag_origin = None
                handle = self._window.windowHandle()
                if handle is not None:
                    started = handle.startSystemMove()
                    if not started and QApplication.platformName() != "offscreen":
                        self.fallback_requested.emit()
                event.accept()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_origin = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        self._drag_origin = None
        if (
            self._show_maximize
            and event.button() == Qt.MouseButton.LeftButton
            and self._controls_visible
            and self._is_drag_region(event.position().toPoint())
        ):
            self.toggle_maximize()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)


class FramelessWindowChrome(QObject):
    """Applies a frameless compositor-friendly window frame with native fallback."""

    def __init__(
        self,
        window,
        title_bar: MdrTitleBar,
        enable_custom: bool | None = None,
        frame_widget: MdrWindowFrame | None = None,
    ):
        super().__init__(window)
        self._window = window
        self._title_bar = title_bar
        self._frame_widget = frame_widget
        self._custom_active = False
        self._fallback_triggered = False

        if enable_custom is None:
            enable_custom = should_use_custom_frame()

        self._title_bar.fallback_requested.connect(lambda: self.set_native_fallback(True))
        self._window.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self._window.setMouseTracking(True)
        self._apply_frame(enable_custom)
        self._window.installEventFilter(self)
        self._title_bar.installEventFilter(self)
        if self._frame_widget is not None:
            self._frame_widget.installEventFilter(self)

    @property
    def custom_frame_active(self) -> bool:
        return self._custom_active

    @property
    def native_fallback_active(self) -> bool:
        return not self._custom_active

    def is_flush_state(self) -> bool:
        """Return True when outer window corners should be square/flush instead of 14px rounded."""
        if not self._custom_active or self._window.isMaximized() or self._window.isFullScreen():
            return True
        platform = QApplication.platformName().casefold()
        if platform == "offscreen":
            return False
        screen = self._window.screen() or QApplication.primaryScreen()
        if screen is None:
            return False
        avail = screen.availableGeometry()
        if avail.width() <= 0 or avail.height() <= 0:
            return False
        if "wayland" in platform:
            # PySide6 6.12 does not expose xdg_toplevel tiled states directly;
            # treat full-width/full-height or half-screen snapped geometries as flush.
            w, h = self._window.width(), self._window.height()
            if w >= avail.width() - 4 or h >= avail.height() - 4:
                return True
            if abs(w - (avail.width() // 2)) <= 4 and h >= avail.height() - 96:
                return True
            return False
        geom = self._window.frameGeometry()
        at_left = abs(geom.left() - avail.left()) <= 4
        at_right = abs(geom.right() - avail.right()) <= 4
        at_top = abs(geom.top() - avail.top()) <= 4
        at_bottom = abs(geom.bottom() - avail.bottom()) <= 4
        return (at_left and at_right) or (at_top and at_bottom) or ((at_left or at_right) and (at_top or at_bottom))

    def sync_frame_state(self) -> None:
        if self._frame_widget is not None:
            self._frame_widget.set_rounded(not self.is_flush_state())

    def _apply_frame(self, custom: bool) -> None:
        was_visible = self._window.isVisible()
        self._custom_active = bool(custom)
        self._window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, bool(custom))
        is_dialog = isinstance(self._window, QDialog)
        if is_dialog:
            if custom:
                flags = (
                    Qt.WindowType.Dialog
                    | Qt.WindowType.FramelessWindowHint
                    | Qt.WindowType.WindowCloseButtonHint
                )
            else:
                flags = Qt.WindowType.Dialog | Qt.WindowType.WindowCloseButtonHint
        elif custom:
            flags = (
                Qt.WindowType.Window
                | Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowSystemMenuHint
                | Qt.WindowType.WindowMinimizeButtonHint
                | Qt.WindowType.WindowMaximizeButtonHint
                | Qt.WindowType.WindowCloseButtonHint
            )
        else:
            flags = Qt.WindowType.Window
        self._window.setWindowFlags(flags)
        self._title_bar.set_controls_visible(custom)
        self.sync_frame_state()
        if was_visible:
            self._window.show()

    def set_native_fallback(self, enabled: bool) -> None:
        if enabled and not self._fallback_triggered:
            self._fallback_triggered = True
            self._apply_frame(False)
        elif not enabled and self._fallback_triggered:
            self._fallback_triggered = False
            self._apply_frame(True)

    def resize_edges_at(self, pos: QPoint) -> Qt.Edges:
        """Return Qt.Edges bitmask when pointer is inside the outer resize border or corner."""
        if not self._custom_active or self._window.isMaximized() or self._window.isFullScreen():
            return Qt.Edges(0)
        w = self._window.width()
        h = self._window.height()
        if w <= 0 or h <= 0:
            return Qt.Edges(0)
        x, y = pos.x(), pos.y()
        if x < 0 or y < 0 or x >= w or y >= h:
            return Qt.Edges(0)
        if self._title_bar.controls_visible() and self._title_bar.close_button.isVisible():
            close_rect = self._title_bar.close_button.geometry()
            close_top_left = self._title_bar.mapTo(self._window, close_rect.topLeft())
            if QRect(close_top_left, close_rect.size()).contains(pos):
                return Qt.Edges(0)

        left = x <= EDGE_MARGIN
        right = x >= w - EDGE_MARGIN
        top = y <= EDGE_MARGIN
        bottom = y >= h - EDGE_MARGIN

        if left or right:
            if y <= CORNER_MARGIN:
                top = True
            elif y >= h - CORNER_MARGIN:
                bottom = True
        if top or bottom:
            if x <= CORNER_MARGIN:
                left = True
            elif x >= w - CORNER_MARGIN:
                right = True

        if x <= 12 and y <= 12:
            left = top = True
        elif x <= 12 and y >= h - 12:
            left = bottom = True
        elif x >= w - 12 and y >= h - 12:
            right = bottom = True

        edges = Qt.Edges(0)
        if left:
            edges |= Qt.Edge.LeftEdge
        elif right:
            edges |= Qt.Edge.RightEdge
        if top:
            edges |= Qt.Edge.TopEdge
        elif bottom:
            edges |= Qt.Edge.BottomEdge
        return edges

    def _cursor_for_edges(self, edges: Qt.Edges):
        left = bool(edges & Qt.Edge.LeftEdge)
        right = bool(edges & Qt.Edge.RightEdge)
        top = bool(edges & Qt.Edge.TopEdge)
        bottom = bool(edges & Qt.Edge.BottomEdge)
        if (left and top) or (right and bottom):
            return Qt.CursorShape.SizeFDiagCursor
        if (right and top) or (left and bottom):
            return Qt.CursorShape.SizeBDiagCursor
        if left or right:
            return Qt.CursorShape.SizeHorCursor
        if top or bottom:
            return Qt.CursorShape.SizeVerCursor
        return None

    def _window_pos_for(self, watched, pos: QPoint) -> QPoint:
        if watched is self._window:
            return pos
        return watched.mapTo(self._window, pos)

    def _update_cursor_for(self, win_pos: QPoint) -> None:
        edges = self.resize_edges_at(win_pos)
        cursor = self._cursor_for_edges(edges)
        if cursor is not None:
            self._window.setCursor(cursor)
        elif self._window.cursor().shape() != Qt.CursorShape.ArrowCursor:
            self._window.unsetCursor()

    def eventFilter(self, watched, event) -> bool:
        if watched is self._window and event.type() in (QEvent.Type.Resize, QEvent.Type.WindowStateChange):
            self.sync_frame_state()
        if not self._custom_active:
            return super().eventFilter(watched, event)
        if watched not in (self._window, self._title_bar, self._frame_widget):
            return super().eventFilter(watched, event)

        etype = event.type()
        if etype in (QEvent.Type.HoverMove, QEvent.Type.MouseMove):
            self._update_cursor_for(self._window_pos_for(watched, event.position().toPoint()))
        elif etype in (QEvent.Type.HoverLeave, QEvent.Type.Leave) and watched is self._window:
            self._window.unsetCursor()
        elif etype == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            win_pos = self._window_pos_for(watched, event.position().toPoint())
            edges = self.resize_edges_at(win_pos)
            if edges:
                handle = self._window.windowHandle()
                if handle is not None:
                    handle.startSystemResize(edges)
                return True
        return super().eventFilter(watched, event)
