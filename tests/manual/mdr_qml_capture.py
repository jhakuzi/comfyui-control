"""Offscreen visual capture suite for polished MDR Render QML preview."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")

from PIL import Image, ImageDraw
from PySide6.QtCore import QEventLoop, QObject, QTimer
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickItem
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from comfyui_control.config import Config
from comfyui_control.diagnostics import CrashHistory
from comfyui_control.mdr_motion import set_reduced_motion
from comfyui_control.mobile.settings import MobileSettings
from comfyui_control.qml_ui.app_qml import create_qml_desktop_session

OUT_DIR = Path("/tmp/mdr-qml-full-preview-frames")


def _pump(app: QApplication, ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()
    app.processEvents()


def _qimg_to_rgba(qimg: QImage) -> Image.Image:
    rgba = qimg.convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = rgba.width(), rgba.height()
    return Image.frombytes("RGBA", (w, h), bytes(rgba.constBits()))


def _composite_over_contrast(qimg: QImage, margin: int = 24) -> Image.Image:
    fg = _qimg_to_rgba(qimg)
    bg = Image.new("RGBA", (fg.width + margin * 2, fg.height + margin * 2), (64, 84, 108, 255))
    bg.alpha_composite(fg, (margin, margin))
    return bg.convert("RGB")


def _find(root: QObject, name: str) -> QObject:
    obj = root.findChild(QQuickItem, name) or root.findChild(QObject, name)
    assert obj is not None, f"Missing {name}"
    return obj


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    set_reduced_motion(False)

    with tempfile.TemporaryDirectory(prefix="mdr-qml-capture-") as tmp:
        root_tmp = Path(tmp)
        os.environ["XDG_CONFIG_HOME"] = str(root_tmp / "xdg")
        comfy_dir = root_tmp / "ComfyUI"
        (comfy_dir / "output").mkdir(parents=True)
        (comfy_dir / "models").mkdir(parents=True)
        (comfy_dir / "main.py").write_text("# placeholder\n", encoding="utf-8")
        (comfy_dir / "comfyui_version.py").write_text('__version__ = "0.3.28"\n', encoding="utf-8")

        MobileSettings(enabled=True, bind="127.0.0.1", port=8189, comfy_url="http://127.0.0.1:1").save()
        history = CrashHistory()
        history.append("Traceback:\nRuntimeError: HIP out of memory.\n")
        history.record(1, "NormalExit", "python -u main.py", comfy_dir, detail="Fixture crash")

        app = QApplication.instance() or QApplication([])
        QSystemTrayIcon.isSystemTrayAvailable = staticmethod(lambda: False)

        cfg = Config(comfy_dir=str(comfy_dir), monitoring_enabled=True, close_behavior="quit")
        cfg.save()

        engine, main_win, tokens, main_vm, settings_vm, dialogs_vm = create_qml_desktop_session(
            cfg,
            first_run=False,
            enable_tray=False,
            enable_mobile_autostart=False,
        )
        main_vm.monitor_timer.stop()
        main_vm.tick_hardware = lambda: None
        main_vm._probe_readiness = lambda: None

        gib = 1024 ** 3

        def telemetry(gpu: float, vram: float, cpu: float, ram: float, temp: float) -> dict:
            return dict(
                cpu=cpu,
                ram_used=ram * gib,
                ram_total=64.0 * gib,
                process_memory=8.4 * gib,
                gpus=[dict(id="amd-0", name="AMD Radeon RX 7900 XTX (Fixture)", utilization=gpu, vram_used=vram * gib, vram_total=24.0 * gib, temperature=temp)],
            )

        mixed_entries = [
            ("[00:00:00] $ /opt/comfy-env/bin/python -u main.py --listen 127.0.0.1 --port 8188", "info"),
            ("[00:00:01] [INFO] Device: AMD Radeon RX 7900 XTX (Fixture) · 24.0 GiB VRAM", "info"),
            ("[00:01:47] #107 Sampling Euler Ancestral · cfg=5.5 · step 14/20", "neutral"),
            ("[00:01:48] [WARNING] VRAM usage crossed 85% watermark; enabling tiled VAE fallback", "warning"),
            ("[00:01:49] stderr: UserWarning from torch compile skipped unused graph branch", "neutral"),
            ("[00:01:50] Traceback (most recent call last):", "error"),
            ('  File "/opt/ComfyUI/execution.py", line 324, in execute', "error"),
            ("RuntimeError: HIP out of memory during high-res pass", "error"),
            ("[00:01:52] [WARNING] Retrying pass with tiled VAE enabled", "warning"),
            ("[00:01:54] [OK] VAE tiled decode pass completed cleanly in 1.42s", "success"),
            ("[00:01:56] [INFO] Prompt executed · queued job output saved cleanly", "info"),
            ("[00:01:58] [SUCCESS] Generation batch ready on http://127.0.0.1:8188", "success"),
        ]
        main_vm.set_log_lines([t for t, _ in mixed_entries], [s for _, s in mixed_entries])
        main_vm.controller.state = "running"
        main_vm._on_state_changed("running")
        main_vm.set_webui_ready(True)
        main_vm._on_mobile_status_changed("Listening", "http://127.0.0.1:8189/")
        main_vm.performance.event("execution_start", {"prompt_id": "cap"}, 100.0)
        main_vm.performance.event("progress", {"prompt_id": "cap", "value": 14, "max": 20, "node": "3"}, 110.0)
        main_vm.apply_fixture_metrics(telemetry(68.0, 14.8, 48.0, 29.6, 57.0))

        # Exact fitted launch size (emulate display room cleanly)
        scroll = _find(main_win, "mainDashboardScroll")
        _pump(app, 60)  # let initialFitTimer complete first
        main_win.setProperty("_initialFitDone", True)
        main_win.setProperty("width", 1040)
        _pump(app, 60)
        needed_h = 40 + 38 + int(float(scroll.property("contentHeight"))) + 240 + 8
        main_win.setProperty("height", max(820, needed_h))
        _pump(app, 380)

        dock = _find(main_win, "consoleDock")
        dock.focusConsole()
        _pump(app, 50)
        f_fit = _composite_over_contrast(main_win.grabWindow())
        f_fit.save(OUT_DIR / "main_first_launch_fitted.png")

        # Details expanding smoothly -> mid -> open (window size stays constant, upper scrolls)
        main_vm.setMonitorExpanded(True)
        _pump(app, 85)
        f_details_mid = _composite_over_contrast(main_win.grabWindow())
        _pump(app, 200)
        f_details_open = _composite_over_contrast(main_win.grabWindow())
        f_details_open.save(OUT_DIR / "main_details_open.png")

        # Small 680x540 fallback (upper scrolls, Console remains visible & usable)
        main_vm.setMonitorExpanded(False)
        _pump(app, 220)
        main_win.setProperty("width", 680)
        main_win.setProperty("height", 540)
        _pump(app, 80)
        f_small = _composite_over_contrast(main_win.grabWindow())
        f_small.save(OUT_DIR / "small_window_680x540.png")

        # Tour GIF combining fitted launch -> details transition -> small fallback
        frames = [
            (f_fit, 700, "Fresh Launch Fit (Zero Outer Scroll · Coloured Console)"),
            (f_details_mid, 280, "Details Expanding Smoothly (~85 ms)"),
            (f_details_open, 650, "Details Open (OS Window Unchanged · Upper Scrolls)"),
            (f_small, 700, "Small Display Fallback (680x540 · Permanent Console)"),
        ]
        tw, th = 960, round(f_fit.height * 960 / f_fit.width)
        gif_imgs = []
        durs = []
        for im, dur, label in frames:
            canvas = Image.new("RGB", (tw, th + 32), (12, 12, 14))
            d = ImageDraw.Draw(canvas)
            d.text((12, 8), f"MDR Render QML  |  {label}", fill=(107, 182, 255))
            thumb = im.copy()
            thumb.thumbnail((tw, th), Image.Resampling.LANCZOS)
            canvas.paste(thumb, ((tw - thumb.width) // 2, 32 + (th - thumb.height) // 2))
            gif_imgs.append(canvas)
            durs.append(dur)
        gif_imgs[0].save(OUT_DIR / "mdr_qml_polish_tour.gif", save_all=True, append_images=gif_imgs[1:], duration=durs, loop=0)

        main_vm._closing = True
        main_win.close()
        _pump(app, 20)
        engine.deleteLater()

    print(f"Captured polished frames in {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
