"""Render isolated offscreen fixture screenshots of the MDR Render Qt prototype and dialogs."""
import argparse
import os
from pathlib import Path
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QScrollArea, QStyleFactory

from comfyui_control.app import MainWindow, SettingsDialog
from comfyui_control.config import Config
from comfyui_control.diagnostics import CrashHistory
from comfyui_control.flag_widgets import LaunchScriptDialog
from comfyui_control.mdr_theme import apply_mdr_theme
from comfyui_control.mobile.settings import MobileSettings
from comfyui_control.mobile_widgets import MobileDialog
from comfyui_control.monitor_widgets import _set_tone
from comfyui_control.recovery_widgets import CrashDialog
from comfyui_control.setup import InstallDialog, WelcomeDialog
from comfyui_control.update_widgets import UpdateDialog
from comfyui_control.workflow_widgets import WorkflowInstallDialog


class _FixtureHardwareReader:
    mode = "idle"

    def reset(self):
        pass

    def sample(self, pid=0):
        if self.mode == "generating":
            return dict(
                cpu=31.0,
                ram_used=24.6 * 1024**3,
                ram_total=64.0 * 1024**3,
                process_memory=7.8 * 1024**3,
                gpus=[
                    dict(
                        id="amd-0",
                        name="AMD Radeon RX 7900 XTX",
                        utilization=86.0,
                        vram_used=16.4 * 1024**3,
                        vram_total=24.0 * 1024**3,
                        temperature=66.0,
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
                        name="AMD Radeon RX 7900 XTX",
                        utilization=0.0,
                        vram_used=0.9 * 1024**3,
                        vram_total=24.0 * 1024**3,
                        temperature=41.0,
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
                    name="AMD Radeon RX 7900 XTX",
                    utilization=2.0,
                    vram_used=1.1 * 1024**3,
                    vram_total=24.0 * 1024**3,
                    temperature=38.0,
                )
            ],
        )


def _configure_state(window: MainWindow, reader: _FixtureHardwareReader, state: str, tools_open: bool = False) -> None:
    window.tools_toggle.setChecked(tools_open)
    if state == "stopped":
        reader.mode = "idle"
        window._crash_message = ""
        window.crash_summary.setText("")
        window.crash_notice.hide()
        window.cancel_recovery.hide()
        window.console_error_badge.hide()
        window.set_console_expanded(False)
        window._mobile_status_changed("Disabled", "")
        window.controller.state = "stopped"
        window._state_changed("stopped")
        window.monitor.performance.reset()
        window.monitor.metrics = reader.sample()
        window.monitor.render()
    elif state == "generating":
        reader.mode = "generating"
        window._crash_message = ""
        window.crash_summary.setText("")
        window.crash_notice.hide()
        window.cancel_recovery.hide()
        window.console_error_badge.hide()
        window.set_console_expanded(False)
        window.controller.state = "running"
        window._state_changed("running")
        window.set_webui_ready(True)
        window._mobile_status_changed("Listening", "http://192.168.1.42:8189/")
        perf = window.monitor.performance
        perf.clock = lambda: 118.0
        perf.event("execution_start", {"prompt_id": "fixture-job"}, 100.0)
        perf.event("progress", {"prompt_id": "fixture-job", "value": 8, "max": 20, "node": "3"}, 110.0)
        perf.event("progress", {"prompt_id": "fixture-job", "value": 12, "max": 20, "node": "3"}, 115.0)
        perf.event("progress", {"prompt_id": "fixture-job", "value": 14, "max": 20, "node": "3"}, 118.0)
        window.monitor.metrics = reader.sample(pid=1234)
        window.monitor.render()
        window.monitor.runtime_badge.setText("Live · 1s")
        _set_tone(window.monitor.runtime_badge, "accent")
    elif state == "error":
        reader.mode = "error"
        window.log.append_output(
            "\n[ComfyUI Control] $ /opt/comfy-env/bin/python -u main.py --listen\n"
            "Traceback (most recent call last):\n"
            '  File "/opt/ComfyUI/execution.py", line 324, in execute\n'
            "RuntimeError: HIP out of memory. Tried to allocate 2.40 GiB\n"
            "[ComfyUI Control] Server exited (code 1).\n"
        )
        window._update_console_summary()
        window._crashed({"summary": "ComfyUI exited with code 1 (HIP out of memory)."})
        window.controller.state = "crashed"
        window._state_changed("crashed")
        window.monitor.performance.finish("failed", 120.0)
        window.monitor.metrics = reader.sample()
        window.monitor.render()


def _save_composited_backdrop(window_pixmap, target: Path) -> None:
    """Composite floating window over a contrasting backdrop to verify transparent corners."""
    pad = 28
    img = QImage(window_pixmap.width() + pad * 2, window_pixmap.height() + pad * 2, QImage.Format.Format_ARGB32)
    img.fill(QColor("#3E4C5E"))
    painter = QPainter(img)
    painter.drawPixmap(pad, pad, window_pixmap)
    painter.end()
    img.save(str(target))


def _capture_dialog(dialog, app: QApplication, target: Path) -> Path:
    dialog.show()
    app.processEvents()
    QTest.qWait(40)
    dialog.grab().save(str(target))
    dialog.close()
    dialog.deleteLater()
    app.processEvents()
    return target


def render_screenshots(output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])

    with tempfile.TemporaryDirectory(prefix="mdr-render-shots-") as tmp:
        root = Path(tmp)
        os.environ["XDG_CONFIG_HOME"] = str(root / "xdg")
        install = root / "ComfyUI"
        install.mkdir(parents=True)
        (install / "main.py").touch()
        (install / "comfyui_version.py").write_text('__version__ = "0.3.28"\n')
        MobileSettings(enabled=False, comfy_url="http://127.0.0.1:1").save()
        history = CrashHistory()
        history.append(
            "Starting ComfyUI server...\n"
            "Traceback (most recent call last):\n"
            '  File "/opt/ComfyUI/execution.py", line 324, in execute\n'
            "RuntimeError: HIP out of memory. Tried to allocate 2.40 GiB\n"
        )
        history.record(1, "NormalExit", "python -u main.py --listen", install)

        reader = _FixtureHardwareReader()
        config = Config(
            comfy_dir=str(install),
            monitoring_enabled=True,
            monitor_expanded=False,
        )
        window = MainWindow(config)
        window.monitor.reader = reader
        window.monitor.timer.stop()
        window.show()
        QTest.qWait(30)

        saved: list[Path] = []
        cases = [
            (920, 740, "stopped", False, "920x740_stopped.png"),
            (920, 740, "generating", False, "920x740_generating.png"),
            (920, 740, "stopped", True, "920x740_tools_expanded.png"),
            (620, 740, "generating", False, "620x740_generating.png"),
            (920, 740, "error", False, "920x740_error.png"),
        ]
        for width, height, state, tools_open, filename in cases:
            window.resize(width, height)
            _configure_state(window, reader, state, tools_open=tools_open)
            app.processEvents()
            QTest.qWait(30)
            target = output_dir / filename
            window.grab().save(str(target))
            saved.append(target)

        # Floating 14px rounded corners + composited backdrop check
        window.resize(920, 740)
        _configure_state(window, reader, "generating", tools_open=False)
        app.processEvents()
        QTest.qWait(30)
        floating_pix = window.grab()
        floating_target = output_dir / "floating_rounded.png"
        floating_pix.save(str(floating_target))
        saved.append(floating_target)
        comp_target = output_dir / "floating_composited.png"
        _save_composited_backdrop(floating_pix, comp_target)
        saved.append(comp_target)

        # Expanded console with long log at normal (920x740), minimum (580x400), and maximized sizes
        window.log.append_output("\n".join(f"Log line {i:03d}: model load & sampler step telemetry output -------------------------" for i in range(120)) + "\n")
        window.set_console_expanded(True)
        app.processEvents()
        QTest.qWait(260)
        comp_console_920 = output_dir / "console_expanded_920x740_composited.png"
        _save_composited_backdrop(window.grab(), comp_console_920)
        saved.append(comp_console_920)

        window.resize(580, 400)
        app.processEvents()
        QTest.qWait(40)
        comp_console_min = output_dir / "console_expanded_580x400_composited.png"
        _save_composited_backdrop(window.grab(), comp_console_min)
        saved.append(comp_console_min)

        window.resize(920, 740)
        window.set_console_expanded(False)
        app.processEvents()
        QTest.qWait(260)

        # Motion captures: Bayer dither-wave toast mid-sweep, settled toast, updating status, and mid-expand foldout
        toast = window.show_toast("Render queued", subtitle="Step scan active · Bayer dither entry wave", tone="info", duration_ms=5000)
        QTest.qWait(220)
        toast.set_wave_progress_for_preview(0.45)
        app.processEvents()
        QTest.qWait(20)
        motion_wave = output_dir / "motion_toast_wave.png"
        _save_composited_backdrop(window.grab(), motion_wave)
        saved.append(motion_wave)

        toast.set_wave_progress_for_preview(1.0)
        app.processEvents()
        QTest.qWait(20)
        motion_settled = output_dir / "motion_toast_settled.png"
        _save_composited_backdrop(window.grab(), motion_settled)
        saved.append(motion_settled)
        toast.dismiss(animate=False)
        app.processEvents()

        window.controller.state = "updating"
        window._state_changed("updating")
        app.processEvents()
        QTest.qWait(40)
        motion_updating = output_dir / "motion_status_updating.png"
        _save_composited_backdrop(window.grab(), motion_updating)
        saved.append(motion_updating)
        window.controller.state = "stopped"
        window._state_changed("stopped")

        window.tools_toggle.setChecked(True)
        app.processEvents()
        QTest.qWait(90)
        motion_foldout = output_dir / "motion_foldout_mid.png"
        _save_composited_backdrop(window.grab(), motion_foldout)
        saved.append(motion_foldout)
        window.tools_toggle.setChecked(False)
        app.processEvents()
        QTest.qWait(260)

        # Maximized flush corners (with expanded console)
        window.set_console_expanded(True)
        window.showMaximized()
        app.processEvents()
        QTest.qWait(260)
        max_target = output_dir / "maximized_flush.png"
        window.grab().save(str(max_target))
        saved.append(max_target)
        window.set_console_expanded(False)
        window.showNormal()
        app.processEvents()
        QTest.qWait(30)

        # Native titlebar fallback
        window.window_chrome.set_native_fallback(True)
        app.processEvents()
        QTest.qWait(30)
        native_target = output_dir / "native_fallback.png"
        window.grab().save(str(native_target))
        saved.append(native_target)
        window.window_chrome.set_native_fallback(False)
        app.processEvents()
        QTest.qWait(30)

        # Restyled dialogs
        settings_dlg = SettingsDialog(config, window)
        settings_dlg.show()
        app.processEvents()
        QTest.qWait(40)
        settings_pix = settings_dlg.grab()
        settings_raw = output_dir / "dialog_settings.png"
        settings_pix.save(str(settings_raw))
        saved.append(settings_raw)
        settings_comp = output_dir / "dialog_settings_composited.png"
        _save_composited_backdrop(settings_pix, settings_comp)
        saved.append(settings_comp)
        settings_dlg.close()
        settings_dlg.deleteLater()
        app.processEvents()

        settings_flags = SettingsDialog(config, window)
        settings_flags.flags_toggle.setChecked(True)
        saved.append(_capture_dialog(settings_flags, app, output_dir / "dialog_settings_flags.png"))

        # Scrolled-mid Settings screenshot under Breeze (showing amber warning, both viewport edges, and surface-matched gutter)
        orig_style = app.style().objectName()
        if "Breeze" in QStyleFactory.keys():
            app.setStyle(QStyleFactory.create("Breeze"))
        try:
            settings_mid = SettingsDialog(config, window, launch_locked=True)
            settings_mid.show()
            app.processEvents()
            sb = settings_mid.settings_scroll.verticalScrollBar()
            sb.setValue(sb.maximum() // 2)
            app.processEvents()
            QTest.qWait(40)
            mid_comp = output_dir / "settings_scrolled_mid_breeze.png"
            _save_composited_backdrop(settings_mid.grab(), mid_comp)
            saved.append(mid_comp)
            settings_mid.close()
            settings_mid.deleteLater()
            app.processEvents()
        finally:
            app.setStyle(QStyleFactory.create(orig_style))

        # Dedicated Console dock open/close TWICE at the SAME viewport & scroll position with Ready + Generation visible
        from PIL import Image as PilImage
        dock_dir = output_dir / "console_toggle_frames"
        dock_dir.mkdir(parents=True, exist_ok=True)
        dock_images = []

        window.resize(920, 740)
        window.controller.state = "running"
        window._state_changed("running")
        window.set_webui_ready(True)
        reader.mode = "generating"
        window.monitor.metrics = reader.sample()
        window.monitor.performance.event("execution_start", {"prompt_id": "dock-seq"}, 1.0)
        window.monitor.performance.event("progress", {"prompt_id": "dock-seq", "value": 14, "max": 20, "node": "3"}, 2.0)
        window.monitor.render()
        window.set_console_expanded(False)
        window.main_scroll.verticalScrollBar().setValue(0)
        app.processEvents()
        QTest.qWait(260)

        def _snap_dock(name: str):
            out = dock_dir / f"{name}.png"
            _save_composited_backdrop(window.grab(), out)
            saved.append(out)
            dock_images.append(PilImage.open(out).convert("RGB"))

        _snap_dock("01_closed_1")
        window.set_console_expanded(True)
        QTest.qWait(70)
        _snap_dock("02_opening_mid_1")
        QTest.qWait(160)
        _snap_dock("03_open_1")
        window.set_console_expanded(False)
        QTest.qWait(230)
        _snap_dock("04_closed_2")
        window.set_console_expanded(True)
        QTest.qWait(230)
        _snap_dock("05_open_2")

        window.resize(580, 400)
        app.processEvents()
        QTest.qWait(60)
        _snap_dock("06_min_580x400_panel")
        window.set_console_expanded(False)
        window.resize(920, 740)
        app.processEvents()
        QTest.qWait(220)

        if dock_images:
            dw, dh = 460, 370
            dock_sheet = PilImage.new("RGB", (dw * 3, dh * 2), (18, 18, 18))
            dock_gif = []
            for idx, im in enumerate(dock_images[:6]):
                dock_sheet.paste(im.resize((dw, dh), PilImage.Resampling.LANCZOS), ((idx % 3) * dw, (idx // 3) * dh))
                dock_gif.append(im.resize((690, 555), PilImage.Resampling.LANCZOS))
            dock_sheet_path = output_dir / "console_toggle_twice_contact_sheet.png"
            dock_sheet.save(dock_sheet_path)
            saved.append(dock_sheet_path)
            dock_gif_path = output_dir / "console_toggle_twice_sequence.gif"
            dock_gif[0].save(dock_gif_path, save_all=True, append_images=dock_gif[1:], duration=650, loop=0)
            saved.append(dock_gif_path)

        # Motion & polish frame sequence + contact sheet + animated GIF (animated controls, live smooth bars, foldouts)
        from PIL import Image as PilImage
        frames_dir = output_dir / "frames"
        frames_dir.mkdir(parents=True, exist_ok=True)
        frame_images = []

        def _snap_frame(name: str):
            out = frames_dir / f"{name}.png"
            _save_composited_backdrop(window.grab(), out)
            saved.append(out)
            frame_images.append(PilImage.open(out).convert("RGB"))

        window.resize(920, 740)
        window.set_console_expanded(False)
        window.tools_toggle.setChecked(False)
        app.processEvents()
        QTest.qWait(240)

        # Frames 1-2: Queued + Checking WebUI button pulse
        window._webui_opener_busy(True)
        window.open_comfy_button.setEnabled(True)
        window.open_comfy_button._phase = 0.45
        window.monitor.performance.event("execution_start", {"prompt_id": "seq"}, 1.0)
        window.monitor.render()
        app.processEvents()
        QTest.qWait(40)
        _snap_frame("01_queued_and_button_pulse")
        window._webui_opener_busy(False)

        # Frame 3: Updating state pill + Update button scan
        window.controller.state = "updating"
        window._state_changed("updating")
        window.tools_toggle.setChecked(True)
        QTest.qWait(240)
        app.processEvents()
        _snap_frame("02_updating_pill_and_tools")
        window.controller.state = "running"
        window._state_changed("running")
        window.set_webui_ready(True)
        window.tools_toggle.setChecked(False)
        QTest.qWait(240)

        # Frames 4-6: Live smooth bar easing & generating step progress
        window.monitor.metrics = dict(
            cpu=22.0,
            ram_used=18.0 * 1024**3,
            ram_total=64.0 * 1024**3,
            process_memory=4.2 * 1024**3,
            gpus=[dict(id="amd-0", name="AMD Radeon RX 7900 XTX", utilization=24.0, vram_used=6.0 * 1024**3, vram_total=24.0 * 1024**3, temperature=48.0)],
        )
        window.monitor.performance.event("progress", {"prompt_id": "seq", "value": 4, "max": 20, "node": "3"}, 2.0)
        window.monitor.render()
        QTest.qWait(320)
        _snap_frame("03_bars_low_step_4")

        window.monitor.metrics = dict(
            cpu=68.0,
            ram_used=42.0 * 1024**3,
            ram_total=64.0 * 1024**3,
            process_memory=8.4 * 1024**3,
            gpus=[dict(id="amd-0", name="AMD Radeon RX 7900 XTX", utilization=92.0, vram_used=19.2 * 1024**3, vram_total=24.0 * 1024**3, temperature=69.0)],
        )
        window.monitor.performance.event("progress", {"prompt_id": "seq", "value": 16, "max": 20, "node": "3"}, 3.0)
        window.monitor.render()
        QTest.qWait(140)
        _snap_frame("04_bars_easing_mid")
        QTest.qWait(220)
        _snap_frame("05_bars_settled_high")

        # Frame 6: Bayer toast + in-flow console expand
        seq_toast = window.show_toast("Render complete", subtitle="Saved output · Bayer dither wave", tone="success", duration_ms=5000)
        QTest.qWait(220)
        seq_toast.set_wave_progress_for_preview(0.45)
        window.set_console_expanded(True)
        QTest.qWait(240)
        app.processEvents()
        _snap_frame("06_toast_wave_and_console_reflow")
        seq_toast.dismiss(animate=False)
        window.set_console_expanded(False)
        QTest.qWait(240)

        # Build 3x2 contact sheet PNG + animated GIF
        if frame_images:
            tw, th = 460, 370
            sheet = PilImage.new("RGB", (tw * 3, th * 2), (18, 18, 18))
            gif_frames = []
            for idx, im in enumerate(frame_images[:6]):
                thumb = im.resize((tw, th), PilImage.Resampling.LANCZOS)
                sheet.paste(thumb, ((idx % 3) * tw, (idx // 3) * th))
                gif_frames.append(im.resize((690, 555), PilImage.Resampling.LANCZOS))
            sheet_path = output_dir / "motion_contact_sheet.png"
            sheet.save(sheet_path)
            saved.append(sheet_path)
            gif_path = output_dir / "motion_sequence.gif"
            gif_frames[0].save(gif_path, save_all=True, append_images=gif_frames[1:], duration=650, loop=0)
            saved.append(gif_path)

        saved.append(_capture_dialog(LaunchScriptDialog(config, window), app, output_dir / "dialog_launch_script.png"))
        saved.append(_capture_dialog(WelcomeDialog(window), app, output_dir / "dialog_welcome.png"))
        saved.append(_capture_dialog(InstallDialog(window), app, output_dir / "dialog_install.png"))
        saved.append(_capture_dialog(UpdateDialog(config, running=False, parent=window), app, output_dir / "dialog_update.png"))
        saved.append(_capture_dialog(CrashDialog(history, window), app, output_dir / "dialog_crash.png"))
        saved.append(_capture_dialog(MobileDialog(window.mobile, config, window), app, output_dir / "dialog_mobile.png"))

        wf_dlg = WorkflowInstallDialog(install, "http://127.0.0.1:1", window)
        wf_dlg.show()
        for _ in range(25):
            app.processEvents()
            if wf_dlg.job is None:
                break
            QTest.qWait(20)
        QTest.qWait(30)
        wf_target = output_dir / "dialog_workflows.png"
        wf_dlg.grab().save(str(wf_target))
        saved.append(wf_target)
        wf_dlg.close()
        wf_dlg.deleteLater()
        app.processEvents()

        msg_box = QMessageBox(window)
        apply_mdr_theme(msg_box)
        msg_box.setIcon(QMessageBox.Icon.Question)
        msg_box.setWindowTitle("Start ComfyUI server?")
        msg_box.setText("ComfyUI is not responding yet. Start the selected ComfyUI server, wait until its WebUI is ready, and open it?")
        msg_box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel)
        msg_box.setDefaultButton(QMessageBox.StandardButton.Cancel)
        saved.append(_capture_dialog(msg_box, app, output_dir / "dialog_messagebox.png"))

        window._closing = True
        window.monitor.stop()
        window.mobile.stop()
        window.close()
        app.processEvents()
        return saved


def main(argv=None):
    parser = argparse.ArgumentParser(description="Capture MDR Render prototype screenshots.")
    parser.add_argument("--output", default="/tmp/mdr-render-screenshots")
    args = parser.parse_args(argv)
    files = render_screenshots(Path(args.output))
    for path in files:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
