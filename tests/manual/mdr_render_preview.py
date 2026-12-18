"""Isolated interactive fixture preview for the MDR Render Qt prototype."""
import argparse
import math
import os
from pathlib import Path
import sys
import tempfile
import time

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from comfyui_control.app import MainWindow, SettingsDialog
from comfyui_control.config import Config
from comfyui_control.diagnostics import CrashHistory
from comfyui_control.flag_widgets import LaunchScriptDialog
from comfyui_control.mdr_motion import is_reduced_motion, set_reduced_motion
from comfyui_control.mdr_theme import apply_mdr_theme
from comfyui_control.mobile.settings import MobileSettings
from comfyui_control.mobile_widgets import MobileDialog
from comfyui_control.monitor_widgets import _set_tone
from comfyui_control.recovery_widgets import CrashDialog
from comfyui_control.setup import InstallDialog, WelcomeDialog
from comfyui_control.update_widgets import UpdateDialog
from comfyui_control.workflow_widgets import WorkflowInstallDialog


class _PreviewHardwareReader:
    """Deterministic hardware telemetry fixture; never touches GPU/proc."""

    def __init__(self):
        self.mode = "generating"
        self.tick_count = 0

    def reset(self):
        pass

    def sample(self, pid=0):
        self.tick_count += 1
        wave = math.sin(self.tick_count * 0.85)
        delta = round(wave * 11.0)
        if self.mode == "generating":
            return dict(
                cpu=min(96.0, max(12.0, 34.0 + delta * 1.1)),
                ram_used=(26.0 + wave * 4.5) * 1024**3,
                ram_total=64.0 * 1024**3,
                process_memory=7.8 * 1024**3,
                gpus=[
                    dict(
                        id="amd-0",
                        name="AMD Radeon RX 7900 XTX (Fixture)",
                        utilization=min(99.0, max(38.0, 74.0 + delta * 1.8)),
                        vram_used=(16.4 + wave * 2.2) * 1024**3,
                        vram_total=24.0 * 1024**3,
                        temperature=65.0 + max(0, round(wave * 4.0)),
                    )
                ],
            )
        if self.mode == "running":
            return dict(
                cpu=12.0 + max(0, delta),
                ram_used=18.2 * 1024**3,
                ram_total=64.0 * 1024**3,
                process_memory=4.2 * 1024**3,
                gpus=[
                    dict(
                        id="amd-0",
                        name="AMD Radeon RX 7900 XTX (Fixture)",
                        utilization=4.0,
                        vram_used=4.6 * 1024**3,
                        vram_total=24.0 * 1024**3,
                        temperature=44.0,
                    )
                ],
            )
        if self.mode == "error":
            return dict(
                cpu=6.0,
                ram_used=14.8 * 1024**3,
                ram_total=64.0 * 1024**3,
                process_memory=None,
                gpus=[
                    dict(
                        id="amd-0",
                        name="AMD Radeon RX 7900 XTX (Fixture)",
                        utilization=None,
                        vram_used=None,
                        vram_total=None,
                        temperature=None,
                    )
                ],
            )
        return dict(
            cpu=4.0,
            ram_used=14.2 * 1024**3,
            ram_total=64.0 * 1024**3,
            process_memory=None,
            gpus=[
                dict(
                    id="amd-0",
                    name="AMD Radeon RX 7900 XTX (Fixture)",
                    utilization=2.0,
                    vram_used=1.1 * 1024**3,
                    vram_total=24.0 * 1024**3,
                    temperature=38.0,
                )
            ],
        )


class _PreviewSession:
    """Manages fixture states and inert controller stubs on a throwaway profile."""

    def __init__(self, window: MainWindow, reader: _PreviewHardwareReader):
        self.window = window
        self.reader = reader
        self.step = 14
        self.total = 20
        self._toast_index = 0
        self.step_timer = QTimer(window)
        self.step_timer.setInterval(1000)
        self.step_timer.timeout.connect(self._advance_generation)

        self.startup_timer = QTimer(window)
        self.startup_timer.setSingleShot(True)
        self.startup_timer.timeout.connect(lambda: self.apply_state("generating"))

        # Stub controller/WebUI actions so no real process or port is ever touched.
        window.controller.start = self._fake_start
        window.controller.stop = self._fake_stop
        window.controller.restart = self._fake_restart
        window.controller.update = self._fake_update
        window._open_comfy_webui = self._fake_open_webui

    def _fake_start(self):
        self.apply_state("starting")
        self.startup_timer.start(900)

    def _fake_stop(self, after=None):
        self.startup_timer.stop()
        self.step_timer.stop()
        self.window.log.append_output("[Preview] Stop requested (fixture — live ComfyUI untouched).\n")
        self.window._update_console_summary()
        self.apply_state("stopped")
        if after == "restart":
            self._fake_start()

    def _fake_restart(self):
        self._fake_stop(after="restart")

    def _fake_update(self):
        self.window.log.append_output("[Preview] Update disabled in isolated preview fixture.\n")
        self.window._update_console_summary()

    def _fake_open_webui(self):
        state = self.window.controller.state
        if state == "running" and self.window._webui_ready:
            self.window.set_webui_ready(
                True,
                "Preview fixture: Open ComfyUI verified ready (live ComfyUI untouched)",
            )
        else:
            self.window.set_webui_ready(
                False,
                "Preview fixture: WebUI not ready yet — press F3 or Start to simulate ready",
            )
        self.window.log.append_output("[Preview] Open ComfyUI triggered (fixture — browser/live server untouched).\n")
        self.window._update_console_summary()

    def _advance_generation(self):
        if self.window.controller.state != "running" or not self.window._webui_ready:
            self.step_timer.stop()
            return
        self.step = 1 if self.step >= self.total else self.step + 1
        now = time.monotonic()
        perf = self.window.monitor.performance
        if self.step == 1:
            perf.event("execution_start", {"prompt_id": "preview-job"}, now)
        perf.event("progress", {"prompt_id": "preview-job", "value": self.step, "max": self.total, "node": "3"}, now)
        self.window.monitor.metrics = self.reader.sample(pid=0)
        self.window.monitor.render()
        self.window.monitor.runtime_badge.setText("Live · 1s")
        _set_tone(self.window.monitor.runtime_badge, "accent")

    def apply_state(self, state: str):
        w = self.window
        self.startup_timer.stop()
        self.step_timer.stop()

        if state == "stopped":
            self.reader.mode = "stopped"
            w._crash_message = ""
            w.crash_summary.setText("")
            w.crash_notice.hide()
            w.cancel_recovery.hide()
            w.console_error_badge.hide()
            w.set_console_expanded(False)
            w._mobile_status_changed("Disabled", "")
            w.controller.state = "stopped"
            w._state_changed("stopped")
            w.monitor.performance.reset()
            w.monitor.metrics = self.reader.sample()
            w.monitor.render()
        elif state == "starting":
            self.reader.mode = "running"
            w._crash_message = ""
            w.crash_summary.setText("")
            w.crash_notice.hide()
            w.cancel_recovery.hide()
            w.console_error_badge.hide()
            w.set_console_expanded(False)
            w.controller.state = "starting"
            w._state_changed("starting")
            w.set_webui_ready(False)
            w.monitor.performance.reset()
            w.monitor.metrics = self.reader.sample()
            w.monitor.render()
            w.monitor.runtime_badge.setText("Starting")
            _set_tone(w.monitor.runtime_badge, "warning")
        elif state == "updating":
            self.reader.mode = "running"
            w._crash_message = ""
            w.crash_summary.setText("")
            w.crash_notice.hide()
            w.cancel_recovery.hide()
            w.console_error_badge.hide()
            w.set_console_expanded(False)
            w.controller.state = "updating"
            w._state_changed("updating")
            w.set_webui_ready(False)
            w.monitor.performance.reset()
            w.monitor.metrics = self.reader.sample()
            w.monitor.render()
            w.monitor.runtime_badge.setText("Updating")
            _set_tone(w.monitor.runtime_badge, "accent")
        elif state == "running":
            self.reader.mode = "running"
            w._crash_message = ""
            w.crash_summary.setText("")
            w.crash_notice.hide()
            w.cancel_recovery.hide()
            w.console_error_badge.hide()
            w.set_console_expanded(False)
            w.controller.state = "running"
            w._state_changed("running")
            w.set_webui_ready(False)
            w.monitor.performance.reset()
            w.monitor.metrics = self.reader.sample()
            w.monitor.render()
            w.monitor.runtime_badge.setText("Live · 1s")
            _set_tone(w.monitor.runtime_badge, "accent")
        elif state == "queued":
            self.reader.mode = "running"
            w._crash_message = ""
            w.crash_summary.setText("")
            w.crash_notice.hide()
            w.cancel_recovery.hide()
            w.console_error_badge.hide()
            w.controller.state = "running"
            w._state_changed("running")
            w.set_webui_ready(True)
            w._mobile_status_changed("Listening", "http://127.0.0.1:8189/ (fixture)")
            perf = w.monitor.performance
            perf.event("execution_start", {"prompt_id": "preview-queued"}, time.monotonic())
            w.monitor.metrics = self.reader.sample()
            w.monitor.render()
            w.monitor.runtime_badge.setText("Live · 1s")
            _set_tone(w.monitor.runtime_badge, "accent")
        elif state == "generating":
            self.reader.mode = "generating"
            w._crash_message = ""
            w.crash_summary.setText("")
            w.crash_notice.hide()
            w.cancel_recovery.hide()
            w.console_error_badge.hide()
            w.set_console_expanded(False)
            w.controller.state = "running"
            w._state_changed("running")
            w.set_webui_ready(True)
            w._mobile_status_changed("Listening", "http://127.0.0.1:8189/ (fixture)")
            perf = w.monitor.performance
            now = time.monotonic()
            perf.clock = time.monotonic
            perf.event("execution_start", {"prompt_id": "preview-job"}, now - 18.0)
            perf.event("progress", {"prompt_id": "preview-job", "value": 8, "max": self.total, "node": "3"}, now - 8.0)
            perf.event("progress", {"prompt_id": "preview-job", "value": 12, "max": self.total, "node": "3"}, now - 3.0)
            perf.event("progress", {"prompt_id": "preview-job", "value": 14, "max": self.total, "node": "3"}, now)
            self.step = 14
            w.monitor.metrics = self.reader.sample()
            w.monitor.render()
            w.monitor.runtime_badge.setText("Live · 1s")
            _set_tone(w.monitor.runtime_badge, "accent")
            self.step_timer.start()
        elif state == "error":
            self.reader.mode = "error"
            w.log.append_output(
                "\n[Preview] $ /opt/comfy-env/bin/python -u main.py --listen\n"
                "Traceback (most recent call last):\n"
                '  File "/tmp/preview-fixture/ComfyUI/execution.py", line 324, in execute\n'
                "RuntimeError: HIP out of memory. Tried to allocate 2.40 GiB\n"
                "[ComfyUI Control] Server exited (code 1).\n"
            )
            w._update_console_summary()
            w._crashed({"summary": "ComfyUI exited with code 1 (HIP out of memory — fixture)."})
            w.controller.state = "crashed"
            w._state_changed("crashed")
            w.monitor.performance.finish("failed", time.monotonic())
            w.monitor.metrics = self.reader.sample()
            w.monitor.render()

    def toggle_titlebar_mode(self):
        native = self.window.window_chrome.native_fallback_active
        self.window.window_chrome.set_native_fallback(not native)
        mode = "custom MDR frameless" if native else "native OS titlebar fallback"
        self.window.log.append_output(f"[Preview] Switched window chrome to: {mode}\n")
        self.window._update_console_summary()

    def trigger_demo_toast(self):
        samples = (
            ("Render queued", "Step scan active · Bayer dither entry wave", "info"),
            ("Image ready", "Saved output 00142.png cleanly", "success"),
            ("Checkpoint cache warm", "VRAM utilization above 78%", "warning"),
            ("Worker disconnected", "Fixture error toast (press Esc to dismiss)", "error"),
        )
        title, subtitle, tone = samples[self._toast_index % len(samples)]
        self._toast_index += 1
        return self.window.show_toast(title, subtitle=subtitle, tone=tone, duration_ms=4200)

    def toggle_reduced_motion(self):
        next_state = not is_reduced_motion()
        set_reduced_motion(next_state)
        self.window.show_toast(
            "Reduced motion enabled" if next_state else "Full motion enabled",
            subtitle="Activity lights and dither waves follow reduced-motion setting",
            tone="info" if next_state else "success",
            duration_ms=3200,
        )


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run an isolated MDR Render Qt prototype preview.")
    parser.add_argument(
        "--state",
        choices=("stopped", "starting", "updating", "running", "queued", "generating", "error"),
        default="generating",
        help="Initial preview state (default: generating).",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Start an interactive motion showcase with an initial dither-wave toast and motion shortcuts.",
    )
    parser.add_argument(
        "--reduced-motion",
        action="store_true",
        help="Enable the reduced-motion fallback for this preview session.",
    )
    parser.add_argument(
        "--native-titlebar",
        action="store_true",
        help="Start with native OS titlebar fallback enabled.",
    )
    parser.add_argument(
        "--smoke-test",
        action="store_true",
        help="Verify preview startup and state transitions without entering an interactive loop.",
    )
    parser.add_argument(
        "--dialog",
        choices=("settings", "launch-script", "welcome", "install", "update", "crash", "mobile", "workflows"),
        default="",
        help="Open an isolated restyled dialog immediately on startup.",
    )
    options = parser.parse_args(argv)

    if options.native_titlebar:
        os.environ["COMFYUI_CONTROL_NATIVE_TITLEBAR"] = "1"
    if options.reduced_motion:
        set_reduced_motion(True)

    with tempfile.TemporaryDirectory(prefix="mdr-render-preview-profile-") as tmp:
        profile_root = Path(tmp)
        xdg_dir = profile_root / "xdg"
        install_dir = profile_root / "ComfyUI"
        (install_dir / "output").mkdir(parents=True)
        (install_dir / "models").mkdir(parents=True)
        (install_dir / "main.py").write_text("# isolated preview placeholder\n")
        (install_dir / "comfyui_version.py").write_text('__version__ = "0.3.28"\n')
        os.environ["XDG_CONFIG_HOME"] = str(xdg_dir)

        # Save inert mobile settings so port 8188/8189 and real ComfyUI are never touched.
        MobileSettings(enabled=False, comfy_url="http://127.0.0.1:1").save()
        history = CrashHistory()
        history.append(
            "Starting ComfyUI server...\n"
            "Loading checkpoint: sdxl_base_1.0.safetensors\n"
            "Traceback (most recent call last):\n"
            '  File "/tmp/preview-fixture/ComfyUI/execution.py", line 324, in execute\n'
            "RuntimeError: HIP out of memory. Tried to allocate 2.40 GiB\n"
        )
        history.record(1, "NormalExit", "python -u main.py --listen", install_dir, detail="Fixture crash report")

        app = QApplication.instance() or QApplication(sys.argv)
        app.setQuitOnLastWindowClosed(True)
        app.setApplicationName("MDR Render Preview")

        # Keep preview close immediate (skip tray prompt).
        QSystemTrayIcon.isSystemTrayAvailable = staticmethod(lambda: False)

        config = Config(
            comfy_dir=str(install_dir),
            monitoring_enabled=True,
            monitor_expanded=False,
            close_behavior="quit",
        )
        config.save()

        window = MainWindow(config)
        # Re-apply MDR theme cleanly on the window and ensure no hardware background polling runs.
        apply_mdr_theme(window)
        reader = _PreviewHardwareReader()
        window.monitor.reader = reader
        window.monitor.timer.stop()
        window.monitor.tick = lambda: None
        window._start_mobile = lambda: None
        window._probe_readiness = lambda: None

        session = _PreviewSession(window, reader)

        QShortcut(QKeySequence("F1"), window).activated.connect(lambda: session.apply_state("stopped"))
        QShortcut(QKeySequence("F2"), window).activated.connect(lambda: session.apply_state("starting"))
        QShortcut(QKeySequence("F3"), window).activated.connect(lambda: session.apply_state("generating"))
        QShortcut(QKeySequence("F4"), window).activated.connect(lambda: session.apply_state("error"))
        QShortcut(QKeySequence("F5"), window).activated.connect(session.toggle_titlebar_mode)
        QShortcut(QKeySequence("F6"), window).activated.connect(session.trigger_demo_toast)
        QShortcut(QKeySequence("F7"), window).activated.connect(lambda: session.apply_state("updating"))
        QShortcut(QKeySequence("F8"), window).activated.connect(session.toggle_reduced_motion)
        QShortcut(QKeySequence("F9"), window).activated.connect(lambda: session.apply_state("queued"))

        window.resize(920, 740)
        window.show()
        session.apply_state(options.state)
        app.processEvents()

        def _open_requested_dialog():
            if not options.dialog or window._closing:
                return
            if options.dialog == "settings":
                SettingsDialog(window.controller.config, window).exec()
            elif options.dialog == "launch-script":
                LaunchScriptDialog(window.controller.config, window).exec()
            elif options.dialog == "welcome":
                WelcomeDialog(window).exec()
            elif options.dialog == "install":
                InstallDialog(window).exec()
            elif options.dialog == "update":
                UpdateDialog(window.controller.config, running=False, parent=window).exec()
            elif options.dialog == "crash":
                CrashDialog(window.controller.history, window).exec()
            elif options.dialog == "mobile":
                MobileDialog(window.mobile, window.controller.config, window).exec()
            elif options.dialog == "workflows":
                WorkflowInstallDialog(window.controller.config.directory, window.mobile.settings.comfy_url, window).exec()

        if options.dialog and not options.smoke_test:
            QTimer.singleShot(80, window, _open_requested_dialog)
        elif options.demo and not options.smoke_test:
            QTimer.singleShot(
                220,
                window,
                lambda: window.show_toast(
                    "MDR Motion Demo",
                    subtitle="F6 Toast · F2 Starting · F7 Updating · F3 Rendering · F8 Reduced Motion · Ctrl+L Console",
                    tone="info",
                    duration_ms=5200,
                ) if not window._closing else None,
            )

        print(f"MDR Render Preview (throwaway profile: {xdg_dir})", flush=True)
        print(
            "Shortcuts: F1=Stopped  F2=Starting  F3=Ready+Rendering  F4=Error  F5=Titlebar  F6=Toast  F7=Updating  F8=ReducedMotion  F9=Queued  Ctrl+L=Console",
            flush=True,
        )

        if options.smoke_test:
            for state in ("stopped", "starting", "updating", "running", "queued", "generating", "error", "stopped"):
                session.apply_state(state)
                app.processEvents()
            window.tools_toggle.setChecked(True)
            window.set_console_expanded(True)
            app.processEvents()
            window.tools_toggle.setChecked(False)
            window.set_console_expanded(False)
            toast = session.trigger_demo_toast()
            assert toast is not None
            app.processEvents()
            set_reduced_motion(None)
            assert os.environ["XDG_CONFIG_HOME"] == str(xdg_dir)
            assert window.controller.process is None
            assert window.mobile.running is False
            session.step_timer.stop()
            session.startup_timer.stop()
            window._closing = True
            window.close()
            app.processEvents()
            return 0

        result = app.exec()
        session.step_timer.stop()
        session.startup_timer.stop()
        window._closing = True
        window.close()
        app.processEvents()
        return result


if __name__ == "__main__":
    raise SystemExit(main())
