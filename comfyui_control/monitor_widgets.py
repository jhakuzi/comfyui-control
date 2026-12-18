"""MDR Render Runtime and Generation telemetry cards, with bounded background sampling."""
from PySide6.QtCore import QEvent, QThreadPool, QTimer, Qt, Signal
from PySide6.QtWidgets import (
    QFrame, QGridLayout, QHBoxLayout, QLabel, QLayout, QProgressBar,
    QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from .hardware import HardwareReader
from .hardware_worker import Sample
from .mdr_motion import ActivityProgressBar, CollapsibleContainer, SmoothProgressBar, StatusPill
from .mdr_theme import heading_font, mono_font
from .performance import GenerationPerformance


def scalar(value, suffix='', digits=1):
    return 'Unavailable' if value is None else f'{value:.{digits}f}{suffix}'


def memory(used, total=None):
    if used is None:
        return 'Unavailable'
    text = f'{used / 1024**3:.1f}'
    return text + (f' / {total / 1024**3:.1f} GiB' if total else ' GiB')


def format_duration(seconds):
    if seconds is None:
        return 'Unavailable'
    total = max(0, round(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f'{hours}:{minutes:02d}:{secs:02d}'
    return f'{minutes}:{secs:02d}'


def _divider(parent=None) -> QFrame:
    line = QFrame(parent)
    line.setProperty('divider', 'true')
    line.setFixedHeight(1)
    return line


def _set_tone(widget: QWidget, tone: str) -> None:
    if widget.property('tone') != tone:
        widget.setProperty('tone', tone)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


class _MetricTile(QFrame):
    """Recessed MDR metric tile with label, monospace reading, slim bar, and caption."""

    def __init__(self, title: str, show_bar: bool = True, parent=None):
        super().__init__(parent)
        self.setProperty('panel', 'tile')
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(11, 9, 11, 9)
        layout.setSpacing(4)

        self.label = QLabel(title, self)
        self.label.setProperty('role', 'tile-label')
        self.label.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.label)

        self.value = QLabel('Unavailable', self)
        self.value.setProperty('role', 'tile-value')
        self.value.setFont(mono_font(13))
        self.value.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.value)

        self.bar = SmoothProgressBar(self)
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(4)
        self.bar.setVisible(show_bar)
        layout.addWidget(self.bar)

        self.caption = QLabel('', self)
        self.caption.setProperty('role', 'muted')
        self.caption.setTextFormat(Qt.TextFormat.PlainText)
        self.caption.setWordWrap(True)
        layout.addWidget(self.caption)

    def set_data(self, value_text: str, caption_text: str = '', ratio: float | None = None, tone: str = 'accent') -> None:
        self.value.setText(value_text)
        self.caption.setText(caption_text)
        self.caption.setVisible(bool(caption_text))
        if self.bar.isVisible():
            _set_tone(self.bar, tone if ratio is not None else 'accent')
            self.bar.set_measured_ratio(ratio)


class MonitorPanel(QWidget):
    expanded_changed = Signal(bool)
    observation_changed = Signal(bool)
    hardware_sampled = Signal(object)

    def __init__(self, controller, config, parent=None, reader=None):
        super().__init__(parent)
        self.controller, self.config = controller, config
        self.reader = reader or HardwareReader()
        self.performance = GenerationPerformance()
        self.worker = None
        self.enabled = config.monitoring_enabled
        self.last_observing = False
        self.mobile_demand = False
        self._compact_columns = False
        self.metrics = dict(cpu=None, ram_used=None, ram_total=None, process_memory=None, gpus=[])

        root = QVBoxLayout(self)
        root.setSizeConstraint(QLayout.SizeConstraint.SetMinimumSize)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(10)

        # --- Runtime Card ---
        self.runtime_card = QFrame(self)
        self.runtime_card.setProperty('panel', 'card')
        self.runtime_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        runtime_layout = QVBoxLayout(self.runtime_card)
        runtime_layout.setContentsMargins(16, 12, 16, 12)
        runtime_layout.setSpacing(9)

        runtime_header = QHBoxLayout()
        runtime_header.setSpacing(8)
        runtime_titles = QVBoxLayout()
        runtime_titles.setContentsMargins(0, 0, 0, 0)
        runtime_titles.setSpacing(2)
        self.runtime_heading = QLabel('Runtime', self.runtime_card)
        self.runtime_heading.setProperty('role', 'heading')
        self.runtime_heading.setFont(heading_font(13))
        self.runtime_subtitle = QLabel('GPU telemetry unavailable', self.runtime_card)
        self.runtime_subtitle.setProperty('role', 'muted')
        self.runtime_subtitle.setTextFormat(Qt.TextFormat.PlainText)
        self.runtime_subtitle.setWordWrap(True)
        runtime_titles.addWidget(self.runtime_heading)
        runtime_titles.addWidget(self.runtime_subtitle)
        runtime_header.addLayout(runtime_titles, 1)

        self.runtime_badge = StatusPill('Idle', self.runtime_card)
        self.runtime_badge.setProperty('pill', 'status')
        _set_tone(self.runtime_badge, 'muted')
        runtime_header.addWidget(self.runtime_badge, 0, Qt.AlignmentFlag.AlignVCenter)

        self.toggle = QPushButton('Details', self.runtime_card)
        self.toggle.setCheckable(True)
        self.toggle.setChecked(config.monitor_expanded)
        self.toggle.setProperty('variant', 'ghost')
        self.toggle.setAccessibleName('Toggle telemetry details')
        self.toggle.setToolTip('Show or hide detailed per-device hardware and timing readouts.')
        runtime_header.addWidget(self.toggle)
        runtime_layout.addLayout(runtime_header)

        self.runtime_grid_widget = QWidget(self.runtime_card)
        self.runtime_grid = QGridLayout(self.runtime_grid_widget)
        self.runtime_grid.setContentsMargins(0, 0, 0, 0)
        self.runtime_grid.setSpacing(10)
        self.gpu_tile = _MetricTile('GPU LOAD', show_bar=True, parent=self.runtime_grid_widget)
        self.vram_tile = _MetricTile('VRAM', show_bar=True, parent=self.runtime_grid_widget)
        self.cpu_tile = _MetricTile('CPU', show_bar=True, parent=self.runtime_grid_widget)
        self.ram_tile = _MetricTile('SYSTEM RAM', show_bar=True, parent=self.runtime_grid_widget)
        self._runtime_tiles = (self.gpu_tile, self.vram_tile, self.cpu_tile, self.ram_tile)
        runtime_layout.addWidget(self.runtime_grid_widget)

        runtime_layout.addWidget(_divider(self.runtime_card))

        footer_row = QHBoxLayout()
        footer_row.setContentsMargins(0, 0, 0, 0)
        footer_row.setSpacing(12)
        self.process_rss_label = QLabel('ComfyUI process RSS: Unavailable', self.runtime_card)
        self.process_rss_label.setProperty('role', 'mono-muted')
        self.process_rss_label.setFont(mono_font(10))
        self.process_rss_label.setTextFormat(Qt.TextFormat.PlainText)
        self.process_rss_label.setToolTip('Process-group RSS includes owned children; shared pages can be counted more than once.')
        footer_row.addWidget(self.process_rss_label, 1)

        self.extra_gpu_label = QLabel('', self.runtime_card)
        self.extra_gpu_label.setProperty('role', 'muted')
        self.extra_gpu_label.setTextFormat(Qt.TextFormat.PlainText)
        self.extra_gpu_label.hide()
        footer_row.addWidget(self.extra_gpu_label)
        runtime_layout.addLayout(footer_row)

        # Collapsible detailed breakdown (preserves existing self.details/hardware/utilization/timing contract)
        self.details = QWidget(self.runtime_card)
        self.details.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        form = QGridLayout(self.details)
        form.setContentsMargins(0, 6, 0, 0)
        form.setColumnStretch(1, 1)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(6)
        self.hardware = QLabel()
        self.hardware.setProperty('role', 'mono-muted')
        self.hardware.setFont(mono_font(10))
        self.hardware.setTextFormat(Qt.TextFormat.PlainText)
        self.hardware.setWordWrap(True)
        self.utilization = SmoothProgressBar()
        self.utilization.setRange(0, 100)
        self.utilization.setFixedHeight(4)
        self.utilization.setTextVisible(False)
        self.timing = QLabel()
        self.timing.setProperty('role', 'mono-muted')
        self.timing.setFont(mono_font(10))
        self.timing.setTextFormat(Qt.TextFormat.PlainText)
        self.timing.setWordWrap(True)
        for label in (self.hardware, self.timing):
            label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            label.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
            label.installEventFilter(self)
        alignment = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop
        hw_key = QLabel('Devices')
        hw_key.setProperty('role', 'tile-label')
        gen_key = QLabel('Timing')
        gen_key.setProperty('role', 'tile-label')
        form.addWidget(hw_key, 0, 0, alignment)
        form.addWidget(self.hardware, 0, 1)
        form.addWidget(self.utilization, 1, 1)
        form.addWidget(gen_key, 2, 0, alignment)
        form.addWidget(self.timing, 2, 1)
        self.details_collapsible = CollapsibleContainer(
            self.details,
            self.runtime_card,
            expanded=bool(config.monitor_expanded),
        )
        runtime_layout.addWidget(self.details_collapsible)
        root.addWidget(self.runtime_card)

        # --- Generation Card ---
        self.generation_card = QFrame(self)
        self.generation_card.setProperty('panel', 'card')
        self.generation_card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        gen_layout = QVBoxLayout(self.generation_card)
        gen_layout.setContentsMargins(16, 12, 16, 12)
        gen_layout.setSpacing(9)

        gen_header = QHBoxLayout()
        gen_header.setSpacing(8)
        gen_titles = QVBoxLayout()
        gen_titles.setContentsMargins(0, 0, 0, 0)
        gen_titles.setSpacing(2)
        self.generation_heading = QLabel('Generation', self.generation_card)
        self.generation_heading.setProperty('role', 'heading')
        self.generation_heading.setFont(heading_font(13))
        self.generation_source_label = QLabel('Waiting for generation run', self.generation_card)
        self.generation_source_label.setProperty('role', 'muted')
        self.generation_source_label.setTextFormat(Qt.TextFormat.PlainText)
        gen_titles.addWidget(self.generation_heading)
        gen_titles.addWidget(self.generation_source_label)
        gen_header.addLayout(gen_titles, 1)

        self.generation_badge = StatusPill('Idle', self.generation_card)
        self.generation_badge.setProperty('pill', 'status')
        _set_tone(self.generation_badge, 'muted')
        gen_header.addWidget(self.generation_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        gen_layout.addLayout(gen_header)

        progress_row = QHBoxLayout()
        progress_row.setSpacing(10)
        self.step_label = QLabel('No active generation', self.generation_card)
        self.step_label.setProperty('role', 'mono')
        self.step_label.setFont(mono_font(11))
        self.step_label.setTextFormat(Qt.TextFormat.PlainText)
        self.step_percent_label = QLabel('', self.generation_card)
        self.step_percent_label.setProperty('role', 'mono-muted')
        self.step_percent_label.setFont(mono_font(11))
        self.step_percent_label.setTextFormat(Qt.TextFormat.PlainText)
        progress_row.addWidget(self.step_label, 1)
        progress_row.addWidget(self.step_percent_label)
        gen_layout.addLayout(progress_row)

        self.generation_progress = ActivityProgressBar(self.generation_card)
        self.generation_progress.setRange(0, 100)
        self.generation_progress.setValue(0)
        self.generation_progress.setTextVisible(False)
        self.generation_progress.setFixedHeight(4)
        gen_layout.addWidget(self.generation_progress)

        self.generation_grid_widget = QWidget(self.generation_card)
        self.generation_grid = QGridLayout(self.generation_grid_widget)
        self.generation_grid.setContentsMargins(0, 0, 0, 0)
        self.generation_grid.setSpacing(10)
        self.speed_current_tile = _MetricTile('CURRENT SPEED', show_bar=False, parent=self.generation_grid_widget)
        self.speed_avg_tile = _MetricTile('AVERAGE SPEED', show_bar=False, parent=self.generation_grid_widget)
        self.elapsed_tile = _MetricTile('ELAPSED', show_bar=False, parent=self.generation_grid_widget)
        self.remaining_tile = _MetricTile('REMAINING', show_bar=False, parent=self.generation_grid_widget)
        self._generation_tiles = (self.speed_current_tile, self.speed_avg_tile, self.elapsed_tile, self.remaining_tile)
        gen_layout.addWidget(self.generation_grid_widget)
        root.addWidget(self.generation_card)

        self._relayout_tile_grids()

        self.toggle.toggled.connect(self._expanded)
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self.tick)
        controller.changed.connect(self.state_changed)
        controller.output.connect(self.performance.output)
        self._expanded(config.monitor_expanded, save=False, animate=False)
        self.setVisible(self.enabled)

    def set_compact_columns(self, narrow: bool) -> None:
        narrow = bool(narrow)
        if narrow == self._compact_columns:
            return
        self._compact_columns = narrow
        self._relayout_tile_grids()

    def _relayout_tile_grids(self) -> None:
        cols = 2 if self._compact_columns else 4
        for grid, tiles in ((self.runtime_grid, self._runtime_tiles), (self.generation_grid, self._generation_tiles)):
            while grid.count():
                grid.takeAt(0)
            for idx, tile in enumerate(tiles):
                grid.addWidget(tile, idx // cols, idx % cols)
            for c in range(4):
                grid.setColumnStretch(c, 1 if c < cols else 0)

    def configure(self, config):
        self.config, self.enabled = config, config.monitoring_enabled
        self.setVisible(self.enabled)
        self._activity()
        self.render()

    def eventFilter(self, watched, event):
        if event.type() in {QEvent.Type.Resize, QEvent.Type.FontChange, QEvent.Type.StyleChange}:
            watched.setMinimumHeight(max(0, watched.heightForWidth(watched.width())))
        return super().eventFilter(watched, event)

    def _expanded(self, expanded, save=True, animate=True):
        self.details_collapsible.set_expanded(expanded, animate=animate)
        self.toggle.setText('Details ▾' if expanded else 'Details ▸')
        if save:
            self.expanded_changed.emit(expanded)
        self._activity()
        self.render()

    def state_changed(self, state):
        if state in {'stopped', 'crashed', 'restarting'} and self.performance.status == 'running':
            self.performance.finish('interrupted')
        self._activity()
        self.render()

    def showEvent(self, event):
        super().showEvent(event)
        self._activity()

    def hideEvent(self, event):
        super().hideEvent(event)
        self._stop_smooth_bars()
        self._activity()

    def _stop_smooth_bars(self, snap: bool = False):
        for tile in self._runtime_tiles:
            tile.bar.stop_easing(snap=snap)
        self.utilization.stop_easing(snap=snap)
        self.generation_progress.stop_easing(snap=snap)

    def _activity(self):
        desktop_active = (
            self.enabled
            and self.isVisible()
            and not self.window().isMinimized()
            and (self.toggle.isChecked() or self.controller.state in {'starting', 'running'})
        )
        active = desktop_active or self.mobile_demand
        observing = desktop_active and self.controller.state in {'starting', 'running'}
        if observing != self.last_observing:
            if not observing:
                self.performance.disconnect()
            self.last_observing = observing
            self.observation_changed.emit(observing)
        if active and not self.timer.isActive():
            self.reader.reset()
            self.timer.start()
            self.tick()
        elif not active:
            self.timer.stop()
            self._stop_smooth_bars()

    def tick(self):
        self.render()
        if self.worker or not self.timer.isActive():
            return
        pid = self.controller._pid if getattr(self.controller, '_kind', '') == 'server' else 0
        self.worker = Sample(self.reader, pid)
        self.worker.signals.finished.connect(self._sampled)
        QThreadPool.globalInstance().start(self.worker)

    def _sampled(self, value):
        self.worker = None
        self.metrics = value
        self.render()
        self.hardware_sampled.emit(value)

    def set_mobile_demand(self, enabled):
        self.mobile_demand = enabled
        self._activity()

    def execution(self, kind, data, when):
        if kind == 'disconnected':
            self.performance.disconnect()
            self.generation_progress.stop_easing(snap=False)
        else:
            self.performance.event(kind, data, when)
        self.render()

    def render(self):
        stats = self.performance.snapshot()
        gpus = self.metrics.get('gpus', [])
        primary = max(
            gpus,
            key=lambda g: (g['utilization'] if g.get('utilization') is not None else -1, g.get('vram_used') or 0),
        ) if gpus else None

        # Sampling badge
        if self.timer.isActive():
            self.runtime_badge.setText('Live · 1s')
            _set_tone(self.runtime_badge, 'accent')
        else:
            self.runtime_badge.setText('Idle')
            _set_tone(self.runtime_badge, 'muted')

        # GPU & VRAM tiles
        if primary:
            self.runtime_subtitle.setText(primary.get('name') or 'GPU detected')
            gpu_util = primary.get('utilization')
            gpu_temp = primary.get('temperature')
            temp_text = f"Temp {scalar(gpu_temp, ' °C')}" if gpu_temp is not None else 'Temp unavailable'
            gpu_ratio = (gpu_util / 100.0) if gpu_util is not None else None
            gpu_tone = 'warning' if (gpu_util is not None and gpu_util >= 95) else 'accent'
            self.gpu_tile.set_data(scalar(gpu_util, '%', 0), temp_text, gpu_ratio, gpu_tone)

            vram_used = primary.get('vram_used')
            vram_total = primary.get('vram_total')
            vram_ratio = (vram_used / vram_total) if (vram_used is not None and vram_total) else None
            vram_pct = f'{round(vram_ratio * 100)}% allocated' if vram_ratio is not None else 'Capacity unavailable'
            vram_tone = 'error' if (vram_ratio is not None and vram_ratio >= 0.95) else 'warning' if (vram_ratio is not None and vram_ratio >= 0.85) else 'accent'
            self.vram_tile.set_data(memory(vram_used, vram_total), vram_pct, vram_ratio, vram_tone)
        else:
            self.runtime_subtitle.setText('GPU telemetry unavailable')
            self.gpu_tile.set_data('Unavailable', 'No GPU reported', None)
            self.vram_tile.set_data('Unavailable', 'No VRAM telemetry', None)

        if len(gpus) > 1:
            self.extra_gpu_label.setText(f'+{len(gpus) - 1} additional GPU')
            self.extra_gpu_label.show()
        else:
            self.extra_gpu_label.hide()

        # CPU & RAM tiles
        cpu_val = self.metrics.get('cpu')
        cpu_ratio = (cpu_val / 100.0) if cpu_val is not None else None
        cpu_tone = 'warning' if (cpu_val is not None and cpu_val >= 90) else 'accent'
        self.cpu_tile.set_data(
            scalar(cpu_val, '%', 0),
            'System utilization' if cpu_val is not None else 'Sampling idle or unavailable',
            cpu_ratio,
            cpu_tone,
        )

        ram_used = self.metrics.get('ram_used')
        ram_total = self.metrics.get('ram_total')
        ram_ratio = (ram_used / ram_total) if (ram_used is not None and ram_total) else None
        ram_pct = f'{round(ram_ratio * 100)}% used' if ram_ratio is not None else 'Memory telemetry unavailable'
        ram_tone = 'warning' if (ram_ratio is not None and ram_ratio >= 0.90) else 'accent'
        self.ram_tile.set_data(memory(ram_used, ram_total), ram_pct, ram_ratio, ram_tone)

        self.process_rss_label.setText(f"ComfyUI process RSS: {memory(self.metrics.get('process_memory'))}")

        # Detailed breakdown labels (inside collapsible self.details)
        lines = []
        for gpu in gpus:
            lines.append(
                f"{gpu['name']}: {scalar(gpu['utilization'], '%', 0)} · "
                f"VRAM {memory(gpu['vram_used'], gpu['vram_total'])} · {scalar(gpu['temperature'], ' °C')}"
            )
        lines.extend([
            f"CPU {scalar(cpu_val, '%', 0)} · RAM {memory(ram_used, ram_total)}",
            f"ComfyUI process-group RSS {memory(self.metrics.get('process_memory'))}",
        ])
        self.hardware.setText('\n'.join(lines))
        self.hardware.setToolTip('Process-group RSS includes owned children; shared pages can be counted more than once.')
        uses = [g['utilization'] for g in gpus if g.get('utilization') is not None]
        self.utilization.setVisible(bool(uses) and self.toggle.isChecked())
        if uses and self.toggle.isChecked():
            self.utilization.set_measured_ratio(max(uses) / 100.0)
        else:
            self.utilization.stop_easing(snap=True)
        self.timing.setText(f"Current {scalar(stats['current'], ' s/it')} · Average {scalar(stats['average'], ' s/it')}")
        if hasattr(self, 'details_collapsible') and self.toggle.isChecked():
            self.details_collapsible.sync_expanded_height()

        # Generation Card
        gen_status = stats['status']
        val, total = stats.get('value'), stats.get('total')
        has_steps = val is not None and bool(total)
        progress_frac = max(0.0, min(1.0, val / total)) if has_steps else None

        badge_map = {
            'idle': ('Idle', 'muted'),
            'running': ('Generating' if has_steps else 'Queued', 'accent'),
            'complete': ('Complete', 'ready'),
            'failed': ('Failed', 'error'),
            'cancelled': ('Cancelled', 'warning'),
            'interrupted': ('Interrupted', 'warning'),
        }
        badge_text, badge_tone = badge_map.get(gen_status, (gen_status.title(), 'muted'))
        self.generation_badge.setText(badge_text)
        _set_tone(self.generation_badge, badge_tone)

        if gen_status == 'running' and has_steps:
            self.generation_badge.set_activity_mode('scan', progress=progress_frac)
            self.generation_progress.set_activity_mode('progress_scan')
        elif gen_status == 'running':
            self.generation_badge.set_activity_mode('pulse')
            self.generation_progress.set_activity_mode('indeterminate_scan')
        else:
            self.generation_badge.set_activity_mode('solid')
            self.generation_progress.set_activity_mode('solid')

        source = stats.get('source')
        if source == 'events':
            self.generation_source_label.setText('Source: Live WebSocket events')
        elif source == 'process output':
            self.generation_source_label.setText('Source: Process output fallback')
        elif gen_status == 'running':
            self.generation_source_label.setText('Source: Queued — waiting for step telemetry')
        else:
            self.generation_source_label.setText('Waiting for generation run')

        if has_steps:
            pct = max(0, min(100, round(100 * val / total)))
            stage = stats.get('stage') or 1
            stage_prefix = f'Stage {stage} · ' if stage > 1 else ''
            self.step_label.setText(f'{stage_prefix}Step {int(val)} / {int(total)}')
            self.step_percent_label.setText(f'{pct}%')
            prog_tone = 'ready' if gen_status == 'complete' else 'error' if gen_status == 'failed' else 'warning' if gen_status in {'cancelled', 'interrupted'} else 'accent'
            _set_tone(self.generation_progress, prog_tone)
            self.generation_progress.set_measured_ratio(progress_frac)
        elif gen_status == 'running':
            self.step_label.setText('Queued — waiting for first step')
            self.step_percent_label.setText('Queued')
            _set_tone(self.generation_progress, 'accent')
            self.generation_progress.set_measured_ratio(None, animate=False)
        elif gen_status == 'complete':
            self.step_label.setText('Last generation completed')
            self.step_percent_label.setText('100%')
            _set_tone(self.generation_progress, 'ready')
            self.generation_progress.set_measured_ratio(1.0)
        elif gen_status == 'failed':
            self.step_label.setText('Last generation failed')
            self.step_percent_label.setText('Failed')
            _set_tone(self.generation_progress, 'error')
            self.generation_progress.set_measured_ratio(0.0, animate=False)
        elif gen_status in {'cancelled', 'interrupted'}:
            self.step_label.setText(f'Generation {gen_status}')
            self.step_percent_label.setText(gen_status.title())
            _set_tone(self.generation_progress, 'warning')
            self.generation_progress.set_measured_ratio(0.0, animate=False)
        else:
            self.step_label.setText('No active generation')
            self.step_percent_label.setText('Idle')
            _set_tone(self.generation_progress, 'accent')
            self.generation_progress.set_measured_ratio(0.0, animate=False)

        self.speed_current_tile.set_data(
            scalar(stats.get('current'), ' s/it', 2),
            'Observed step pace' if stats.get('current') is not None else 'Waiting for steps',
        )

        avg = stats.get('average')
        last_avg = stats.get('last_average')
        if avg is not None:
            self.speed_avg_tile.set_data(scalar(avg, ' s/it', 2), 'Current run average')
        elif last_avg is not None:
            self.speed_avg_tile.set_data(scalar(last_avg, ' s/it', 2), 'Last completed run')
        else:
            self.speed_avg_tile.set_data('Unavailable', 'No completed samples')

        elapsed = stats.get('elapsed')
        self.elapsed_tile.set_data(
            format_duration(elapsed),
            'Run duration' if elapsed is not None else 'Start time unknown',
        )

        remaining = stats.get('remaining')
        self.remaining_tile.set_data(
            format_duration(remaining),
            'Estimated stage ETA' if remaining is not None else ('Completed' if gen_status == 'complete' else 'ETA unavailable'),
        )

        for label in (self.hardware, self.timing):
            label.setMinimumHeight(max(0, label.heightForWidth(label.width())))

    def stop(self):
        self.enabled = False
        self.mobile_demand = False
        self._activity()
