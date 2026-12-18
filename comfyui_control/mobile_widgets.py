"""Desktop connection settings and a locally generated, secret-free QR code."""
from dataclasses import replace
import asyncio
import json
from pathlib import Path

from PySide6.QtCore import Qt, QTimer, QUrl, QObject, QRunnable, QThreadPool, Signal, Slot
from PySide6.QtGui import QDesktopServices, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QFrame, QGridLayout,
    QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox, QVBoxLayout,
    QFileDialog, QScrollArea, QWidget, QComboBox,
)

from .mdr_theme import (
    apply_mdr_theme, heading_font, make_card, make_dialog_header, make_divider,
    mono_font, style_dialog_buttons,
)

from .mobile.server import qr_svg
from .mobile.settings import MobileSettings, password_hash, lan_address
from .mobile.settings import data_dir, save_json
from .mobile.workflows import Presets, suggested_mappings, graph_from
from .mobile.client import ComfyClient
from .mobile.workflow_sources import queued_workflow, import_graph, saved_workflows, saved_workflow_graph, local_workflow_files


class WorkflowSignals(QObject):
    finished = Signal(object, str)


class WorkflowCombo(QComboBox):
    opened = Signal()

    def showPopup(self):
        self.opened.emit()
        super().showPopup()


class WorkflowScan(QRunnable):
    def __init__(self, root):
        super().__init__()
        self.root = root
        self.signals = WorkflowSignals()

    def run(self):
        try:
            files = local_workflow_files(self.root)
        except OSError:
            self.signals.finished.emit([], "Could not read the local workflows folder.")
        else:
            self.signals.finished.emit(files, "")


class WorkflowFetch(QRunnable):
    def __init__(self, url, editor=None, catalog=False, saved=None, local=None):
        super().__init__()
        self.url, self.editor = url, editor
        self.catalog, self.saved = catalog, saved
        self.local = local
        self.signals = WorkflowSignals()

    def run(self):
        async def fetch():
            import aiohttp
            value = self.editor
            if self.local:
                path = Path(self.local)
                if path.stat().st_size > 4 * 1024 * 1024:
                    raise ValueError("Workflow import is limited to 4 MB.")
                value = json.loads(path.read_text(encoding="utf-8"))
                if not isinstance(value, dict) or not isinstance(value.get("nodes"), list):
                    return graph_from(value)
            async with aiohttp.ClientSession() as session:
                client = ComfyClient(session, self.url)
                operation = saved_workflows(client) if self.catalog else saved_workflow_graph(client, self.saved) if self.saved else import_graph(client, value) if value is not None else queued_workflow(client)
                return await asyncio.wait_for(operation, 10)
        try:
            graph = asyncio.run(fetch())
        except Exception as exc:
            self.signals.finished.emit(None, str(exc) or "ComfyUI did not respond. Start it and check its API URL.")
        else:
            self.signals.finished.emit(graph, "")


class MobileDialog(QDialog):
    def __init__(self, runtime, config, parent=None):
        super().__init__(parent)
        apply_mdr_theme(self)
        self.runtime, self.config = runtime, config
        self.worker = None
        self.import_name = ""
        self.import_source = None
        self.loading_catalog = False
        self.scan_worker = None
        self.local_files = []
        self.local_root = self.config.directory / "user" / "default" / "workflows"
        self.apply_after_import = False
        self.setWindowTitle("Mobile WebUI")
        self.resize(860, 660)
        try:
            self.settings = MobileSettings.load()
        except (ValueError, OSError):
            self.settings = MobileSettings()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 14, 16, 14)
        outer.setSpacing(12)
        outer.addWidget(make_dialog_header("Mobile WebUI", "Configure browser access, pairing QR code, and default workflows.", self))

        contents = QWidget()
        layout = QVBoxLayout(contents)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setSpacing(12)
        area = QScrollArea()
        area.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll_area = area
        self._initial_size_set = False
        area.setWidgetResizable(True)
        area.setWidget(contents)
        outer.addWidget(area, 1)

        top_cards = QHBoxLayout()
        top_cards.setContentsMargins(0, 0, 0, 0)
        top_cards.setSpacing(12)

        # --- Card 1: Connection & Access ---
        conn_card, conn_layout = make_card(contents, margins=(16, 12, 16, 12), spacing=10)
        conn_title = QLabel("Connection & Access", conn_card)
        conn_title.setProperty("role", "section-title")
        conn_title.setFont(heading_font(12))
        conn_layout.addWidget(conn_title)
        conn_layout.addWidget(make_divider(conn_card))

        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setHorizontalSpacing(14)
        form.setVerticalSpacing(8)
        self.enabled = QCheckBox("Enable the integrated Mobile WebUI")
        self.enabled.setChecked(self.settings.enabled)
        form.addRow(self.enabled)
        self.bind = QLineEdit(self.settings.bind)
        self.bind.setPlaceholderText("127.0.0.1 (this computer), 0.0.0.0 (LAN/VPN), or interface IP")
        network_row = QHBoxLayout()
        network_row.setSpacing(8)
        network_row.addWidget(self.bind, 1)
        self.detect = QPushButton("Use LAN / VPN")
        self.detect.clicked.connect(self._detect)
        network_row.addWidget(self.detect)
        form.addRow("Listen on IP", network_row)
        self.detected = QLabel("Detected address: " + lan_address())
        self.detected.setProperty("role", "mono-muted")
        self.detected.setFont(mono_font(10))
        self.detected.setTextFormat(Qt.TextFormat.PlainText)
        form.addRow(self.detected)
        self.port = QSpinBox()
        self.port.setRange(1024, 65535)
        self.port.setValue(self.settings.port)
        form.addRow("Listen on port", self.port)
        self.comfy_url = QLineEdit(self.settings.comfy_url)
        form.addRow("ComfyUI API URL", self.comfy_url)
        self.auth = QCheckBox("Use a password (optional)")
        self.auth.setChecked(self.settings.require_auth)
        form.addRow(self.auth)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("New password, at least 10 characters; blank keeps existing password")
        form.addRow("Mobile password", self.password)
        self.password.setEnabled(self.auth.isChecked())
        self.auth.toggled.connect(self.password.setEnabled)
        self.share_images = QCheckBox("Share image prompts and settings between browsers")
        self.share_images.setChecked(self.settings.share_image_settings)
        self.share_images.setToolTip("Allow every browser connected to this Mobile WebUI to view and reuse image settings. Enable only for trusted devices. Live jobs, cancellation and prompt history stay separate.")
        form.addRow(self.share_images)
        conn_layout.addLayout(form)
        conn_layout.addStretch(1)
        top_cards.addWidget(conn_card, 3)

        # --- Card 2: Connect from Phone ---
        phone_card, phone_layout = make_card(contents, margins=(16, 12, 16, 12), spacing=10)
        phone_title = QLabel("Connect from Phone", phone_card)
        phone_title.setProperty("role", "section-title")
        phone_title.setFont(heading_font(12))
        phone_layout.addWidget(phone_title)
        phone_layout.addWidget(make_divider(phone_card))

        self.status = QLabel()
        self.status.setProperty("role", "secondary")
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        phone_layout.addWidget(self.status)
        self.url = QLabel()
        self.url.setProperty("role", "mono")
        self.url.setFont(mono_font(10))
        self.url.setWordWrap(True)
        self.url.setTextFormat(Qt.TextFormat.PlainText)
        self.url.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        phone_layout.addWidget(self.url)

        qr_well, qr_well_layout = make_card(phone_card, panel="tile", margins=(10, 10, 10, 10), spacing=0)
        self.qr = QLabel(qr_well)
        self.qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        qr_well_layout.addWidget(self.qr, 1, Qt.AlignmentFlag.AlignCenter)
        phone_layout.addWidget(qr_well, 1)

        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.open = QPushButton("Open in browser")
        self.open.setProperty("variant", "accent-outline")
        self.copy = QPushButton("Copy URL")
        self.open.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self.current_url)))
        self.copy.clicked.connect(lambda: QApplication.clipboard().setText(self.current_url))
        actions.addWidget(self.open)
        actions.addWidget(self.copy)
        phone_layout.addLayout(actions)
        top_cards.addWidget(phone_card, 2)
        layout.addLayout(top_cards)

        # --- Card 3: Workflows ---
        wf_card, wf_layout = make_card(contents, margins=(16, 12, 16, 12), spacing=10)
        wf_title = QLabel("Workflows", wf_card)
        wf_title.setProperty("role", "section-title")
        wf_title.setFont(heading_font(12))
        wf_layout.addWidget(wf_title)
        wf_layout.addWidget(make_divider(wf_card))

        wf_form = QFormLayout()
        wf_form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        wf_form.setHorizontalSpacing(14)
        wf_form.setVerticalSpacing(8)
        self.default_preset = WorkflowCombo()
        self.default_preset.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.default_preset.setMinimumContentsLength(14)
        self._refresh_presets(self.settings.default_preset)
        self.default_preset.opened.connect(self._scan_workflows)
        self.default_preset.activated.connect(self._local_selected)
        self.default_preset.setToolTip(str(self.local_root))
        wf_form.addRow("Default workflow", self.default_preset)
        wf_layout.addLayout(wf_form)

        wf_buttons = QGridLayout()
        wf_buttons.setContentsMargins(0, 0, 0, 0)
        wf_buttons.setHorizontalSpacing(8)
        wf_buttons.setVerticalSpacing(8)
        self.import_button = QPushButton("Choose workflow file from this computer")
        self.import_button.clicked.connect(self._import)
        self.queued_button = QPushButton("Use latest queued workflow from ComfyUI")
        self.queued_button.clicked.connect(lambda: self._fetch_workflow("ComfyUI — latest queued workflow"))
        self.catalog_button = QPushButton("Browse workflows saved in ComfyUI")
        self.catalog_button.clicked.connect(lambda: self._fetch_workflow("", catalog=True))
        wf_buttons.addWidget(self.import_button, 0, 0)
        wf_buttons.addWidget(self.queued_button, 0, 1)
        wf_buttons.addWidget(self.catalog_button, 1, 0, 1, 2)
        wf_layout.addLayout(wf_buttons)

        self.workflow_status = QLabel()
        self.workflow_status.setProperty("role", "muted")
        self.workflow_status.setWordWrap(True)
        self.workflow_status.setTextFormat(Qt.TextFormat.PlainText)
        self.workflow_status.hide()
        wf_layout.addWidget(self.workflow_status)
        layout.addWidget(wf_card)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Apply | QDialogButtonBox.StandardButton.Close)
        self.apply_button = buttons.button(QDialogButtonBox.StandardButton.Apply)
        style_dialog_buttons(buttons, primary=self.apply_button)
        self.apply_button.clicked.connect(self._apply)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self._preview)
        self.bind.textChanged.connect(lambda: self.timer.start())
        self.port.valueChanged.connect(lambda: self.timer.start())
        runtime.changed.connect(self._status)
        self._preview()
        self._status(runtime.status, runtime.url)
        self._scan_workflows()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._initial_size_set:
            self._initial_size_set = True
            QTimer.singleShot(0, self._fit_initial_size)

    def _fit_initial_size(self):
        area = self._scroll_area
        required = area.widget().minimumSizeHint().height() + self.height() - area.viewport().height()
        available = self.screen().availableGeometry().height() - (self.frameGeometry().height() - self.height())
        self.resize(self.width(), min(max(self.height(), required), available))

    def _refresh_presets(self, selected):
        self.default_preset.clear()
        self.default_preset.addItem("Choose a default…", "")
        for item in Presets(data_dir() / "presets").list():
            self.default_preset.addItem(item["name"], item["id"])
        if self.local_files:
            self.default_preset.insertSeparator(self.default_preset.count())
            for name in self.local_files:
                self.default_preset.addItem(name, "local:" + name)
        index = self.default_preset.findData(selected)
        self.default_preset.setCurrentIndex(max(index, 0))

    def _scan_workflows(self):
        if self.scan_worker:
            return
        self.scan_worker = WorkflowScan(self.local_root)
        self.scan_worker.signals.finished.connect(self._scanned)
        QThreadPool.globalInstance().start(self.scan_worker)

    @Slot(object, str)
    def _scanned(self, names, error):
        self.scan_worker = None
        if names != self.local_files:
            self.local_files = names
            self._refresh_presets(self.default_preset.currentData())
        if error and not self.worker:
            self._workflow_message(error)

    def _local_selected(self):
        value = self.default_preset.currentData() or ""
        if value.startswith("local:"):
            name = value.removeprefix("local:")
            if name in self.local_files:
                self._fetch_workflow(Path(name).stem[:100], local=self.local_root / name, source=name)

    def _detect(self):
        self.bind.setText("0.0.0.0")
        self.settings = replace(self.settings, advertised="")
        self.detected.setText("Detected address: " + lan_address())
        self._preview()

    def _import(self):
        folder = self.config.directory / "user" / "default" / "workflows"
        path, _ = QFileDialog.getOpenFileName(self, "Choose ComfyUI workflow", str(folder if folder.is_dir() else self.config.directory), "JSON files (*.json)")
        if not path:
            return
        try:
            source = Path(path)
            if source.stat().st_size > 4 * 1024 * 1024:
                raise ValueError("Workflow import is limited to 4 MB.")
            value = json.loads(source.read_text())
            if isinstance(value, dict) and isinstance(value.get("nodes"), list):
                self._fetch_workflow(source.stem[:100], value)
                return
            self._save_workflow(source.stem[:100], value)
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Cannot import workflow", str(exc))
            return

    def _save_workflow(self, name, graph, source=None):
        store = Presets(data_dir() / "presets")
        graph = graph_from(graph)
        preset = None
        if source:
            for item in store.list():
                existing = store.get(item["id"])
                if existing.get("comfy_source") == source and existing["graph"] == graph:
                    preset = existing
                    break
        if preset is None:
            preset = store.create(name, graph)
            preset = store.map(preset["id"], suggested_mappings(preset["graph"]), automatic=True)
            if source:
                preset["comfy_source"] = source
                save_json(store.path(preset["id"]), preset)
        self._refresh_presets(preset["id"])
        self._workflow_message("Workflow ready. Click Apply to use it as the default.")

    def _fetch_workflow(self, name, editor=None, catalog=False, saved=None, local=None, source=None):
        if self.worker:
            return
        try:
            replace(self.settings, comfy_url=self.comfy_url.text().strip()).validate(require_password=False)
        except ValueError as exc:
            self._workflow_message(str(exc))
            return
        self.import_name = name
        self.import_source = saved or source
        self.loading_catalog = catalog
        self.import_button.setEnabled(False)
        self.queued_button.setEnabled(False)
        self.catalog_button.setEnabled(False)
        self.default_preset.setEnabled(False)
        self.apply_button.setEnabled(False)
        self._workflow_message("Reading saved ComfyUI workflows…" if catalog else "Reading workflow from ComfyUI…")
        self.worker = WorkflowFetch(self.comfy_url.text().strip(), editor, catalog, saved, local)
        self.worker.signals.finished.connect(self._workflow_loaded)
        QThreadPool.globalInstance().start(self.worker)

    @Slot(object, str)
    def _workflow_loaded(self, graph, error):
        self.worker = None
        self.import_button.setEnabled(True)
        self.queued_button.setEnabled(True)
        self.catalog_button.setEnabled(True)
        self.default_preset.setEnabled(True)
        self.apply_button.setEnabled(True)
        if error:
            self.apply_after_import = False
            self._workflow_message(error)
            return
        if self.loading_catalog:
            from PySide6.QtWidgets import QInputDialog
            if not graph:
                self._workflow_message("No saved JSON workflows found. Save one in ComfyUI's Workflows menu first.")
                return
            name, accepted = QInputDialog.getItem(self, "Saved ComfyUI workflows", "Workflow", graph, 0, False)
            if accepted:
                self._fetch_workflow(Path(name).stem[:100], saved=name)
            return
        try:
            self._save_workflow(self.import_name, graph, self.import_source)
        except (ValueError, OSError) as exc:
            self._workflow_message(str(exc))
            self.apply_after_import = False
            return
        if self.apply_after_import:
            self.apply_after_import = False
            self._apply()

    def _workflow_message(self, text):
        self.workflow_status.setText(text)
        self.workflow_status.setVisible(bool(text))

    def _preview(self):
        try:
            settings = replace(self.settings, bind=self.bind.text().strip(), port=self.port.value())
            self.current_url = settings.url()
            self.url.setText(self.current_url)
            renderer = QSvgRenderer(qr_svg(self.current_url))
            pixmap = QPixmap(240, 240)
            pixmap.fill(Qt.GlobalColor.white)
            painter = QPainter(pixmap)
            renderer.render(painter)
            painter.end()
            self.qr.setPixmap(pixmap)
            self.copy.setEnabled(True)
            self.open.setEnabled(self.runtime.status == "Listening" and self.runtime.url == self.current_url)
        except ValueError as exc:
            self.current_url = ""
            self.url.setText(str(exc))
            self.qr.clear()
            self.open.setEnabled(False)
            self.copy.setEnabled(False)

    def _status(self, status, url):
        self.status.setText("Server: " + status)
        self._preview()

    def _apply(self):
        selected = self.default_preset.currentData() or ""
        if selected.startswith("local:"):
            self.apply_after_import = True
            self._local_selected()
            return
        try:
            settings = MobileSettings(
                enabled=self.enabled.isChecked(), bind=self.bind.text().strip(), port=self.port.value(),
                advertised=self.settings.advertised, comfy_url=self.comfy_url.text().strip(),
                require_auth=self.auth.isChecked(),
                share_image_settings=self.share_images.isChecked(),
                password=password_hash(self.password.text()) if self.password.text() else self.settings.password,
                default_preset=self.default_preset.currentData() or "",
            )
            settings.save()
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Check mobile settings", str(exc))
            return
        self.settings = settings
        self.password.clear()
        self.runtime.configure(settings, self.config, getattr(self.parent().controller, "state", "stopped") if self.parent() else "stopped")
