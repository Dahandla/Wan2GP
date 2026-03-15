"""
Wan2GP Pro UI — Modern PySide6 desktop GUI.
Run: python wan2gp_pro_gui.py

Requires: PySide6, opencv-python, Pillow (for preview).
"""

import atexit
import base64
import contextlib
import gc
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from io import BytesIO
from pathlib import Path

# Reduce FFmpeg/libav C-level log spam (e.g. "moov atom not found") before any lib loads it
os.environ.setdefault("AV_LOG_LEVEL", "-8")  # quiet

# Suppress third-party DEBUG and tracebacks before heavy imports
logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
for _name in (
    "bitsandbytes",
    "torio",
    "torio._extension",
    "matplotlib",
    "matplotlib.pyplot",
    "urllib3",
    "urllib3.connectionpool",
    "PIL",
    "git",
    "torch",
):
    logging.getLogger(_name).setLevel(logging.WARNING)

import torch

# Re-apply WARNING so libraries that tweak logging (e.g. bitsandbytes) don't re-enable DEBUG
_root = logging.getLogger()
_root.setLevel(logging.WARNING)
for _h in _root.handlers:
    _h.setLevel(logging.WARNING)

logger = logging.getLogger(__name__)

try:
    import cv2
except Exception:
    cv2 = None

try:
    from PIL import Image
    import numpy as np
except Exception:
    Image = None
    np = None

try:
    import soundfile as sf
except Exception:
    sf = None

try:
    import requests
except Exception:
    requests = None

from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QFormLayout,
    QGroupBox,
    QToolBar,
    QDockWidget,
    QTabWidget,
    QTextEdit,
    QComboBox,
    QSpinBox,
    QDoubleSpinBox,
    QLineEdit,
    QPushButton,
    QLabel,
    QProgressBar,
    QListWidget,
    QScrollArea,
    QSlider,
    QSplitter,
    QFileDialog,
    QMessageBox,
    QSizePolicy,
    QFrame,
    QCheckBox,
    QToolBox,
)
from PySide6.QtCore import Qt, QTimer, Signal, QObject, QPoint, QEvent, QThread, QRunnable, QThreadPool, QFileSystemWatcher, QByteArray
from PySide6.QtGui import QAction, QPixmap, QImage, QFont, QCursor, QTextCursor, QIcon

from ui_tooltips import UI_TOOLTIPS

# Engine and utils (architecture step 1)
from utils.system_utils import (
    ensure_wgp,
    check_external_dependencies,
    get_temp_task_paths_registry,
    cleanup_temp_task_files,
)
from utils.logging_config import setup_logging
from utils.config_manager import ConfigManager
from utils import video_utils
from utils import audio_utils
from core.model_cache import clear_model_caches_and_vram
from core.preview_decoder import PreviewDecoderWorker
from core.image_generator import ImageGenerationThread, RunPodImageEditThread
from core.voice_generator import VoiceGenerationThread
from core.voice_clone_generator import VoiceCloneGenerationThread
from core.music_generator import MusicGenerationThread, terminate_acestep_api
from core.agent import OllamaAgentThread
from generators import (
    get_image_generators,
    get_voice_generators,
    get_music_generators,
    get_image_generator_by_id,
    get_music_generator_by_id,
)
from ui.styles import load_stylesheet
from ui.widgets import ThumbnailHoverFilter, PreviewWidget, LogSignal


class _LoRAScanEmitter(QObject):
    """Emits LoRA scan result from worker thread; slot runs in main thread."""
    result = Signal(str, list)  # ldir, list of full paths


class _LoRAScanRunnable(QRunnable):
    """Run LoRA directory scan in thread pool to keep UI responsive."""
    def __init__(self, wgp, model_type: str, emitter: _LoRAScanEmitter):
        super().__init__()
        self.wgp = wgp
        self.model_type = model_type
        self.emitter = emitter

    def run(self):
        ldir = ""
        paths = []
        try:
            ldir = self.wgp.get_lora_dir(self.model_type)
        except Exception as e:
            logger.warning("get_lora_dir(%s): %s", self.model_type, e)
        if ldir and os.path.isdir(ldir):
            exts = (".safetensors", ".pt", ".ckpt", ".bin")
            try:
                files = [n for n in os.listdir(ldir) if n.lower().endswith(exts)]
                files.sort(key=lambda s: s.lower())
                paths = [os.path.join(ldir, n) for n in files]
            except Exception as e:
                logger.warning("Listing LoRA dir %s: %s", ldir, e)
        self.emitter.result.emit(ldir or "", paths)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("C:\code>_AI_Video_Pro_UI")
        self.setMinimumSize(1100, 650)
        self.resize(1500, 900)
        self.setStyleSheet(load_stylesheet())

        # Set application/window icon if available
        try:
            _root = Path(__file__).resolve().parent
            _icon_path = _root / "resources" / "JustMeManIconBoc_.png"
            if _icon_path.is_file():
                self.setWindowIcon(QIcon(str(_icon_path)))
        except Exception as e:
            logger.debug("Could not set window icon: %s", e)

        # Step 5: single config system backed by config.yaml
        self._config_mgr = ConfigManager()

        ensure_wgp()
        # Suppress third-party startup noise during wgp import (torio, FFmpeg, GGUF, etc.)
        with open(os.devnull, "w", encoding="utf-8") as _devnull:
            with contextlib.redirect_stdout(_devnull), contextlib.redirect_stderr(_devnull):
                import wgp
        self.wgp = wgp

        self.model_type_list = []
        self.model_display_list = []
        self._all_res_pairs = []
        self.control_process_choices = []
        self.lora_paths_cache = []
        self.preview_state = {
            "current_video": None,
            "last_mtime": 0.0,
            "running": False,
            "output_dir": None,
            "video_list": [],   # sorted list of video paths in output dir (newest first)
            "video_index": -1,
        }
        self._proc = None
        self._temp_task_path = None
        self._preview_cap = None
        self._preview_video_path = None
        self._preview_play_timer = QTimer(self)
        # Worker must have no parent so it can be moved to another thread (Qt rule)
        self._preview_decoder_worker = PreviewDecoderWorker(parent=None)
        self._preview_decoder_thread = QThread(self)
        self._preview_decoder_worker.moveToThread(self._preview_decoder_thread)
        self._preview_decoder_thread.start()
        self._preview_decoder_worker.frame_ready.connect(self._on_preview_frame_ready, Qt.QueuedConnection)
        self._preview_play_timer.timeout.connect(self._request_next_preview_frame)

        self.log_signal = LogSignal(self)
        self._image_thread = None
        self._voice_thread = None
        self._clone_thread = None
        # Last generated audio paths for Agent (voice, music, voice clone)
        self._last_voice_path = ""
        self._last_music_path = ""
        self._last_clone_path = ""
        self._last_video_audio_path = ""
        self._last_video_audio_source = ""
        self._agent_thread = None
        self._agent_chat_history = []  # list of {"role": "user"|"assistant", "content": "..."}

        self._build_models()
        # Step 3: LoRA scan runs in thread pool
        self._lora_scan_emitter = _LoRAScanEmitter(self)
        self._lora_scan_emitter.result.connect(self._on_lora_scan_done)
        self._build_toolbar()
        self._build_controls_dock()
        self._build_center()
        self._connect_signals()
        self._refresh_resolution_dropdowns()
        self._refresh_lora_list()
        self._refresh_control_process_choices()
        self._refresh_audio_options()
        # Step 4: Use QFileSystemWatcher for instant preview update; fallback timer every 5s
        self._preview_watcher = QFileSystemWatcher(self)
        self._preview_watcher.directoryChanged.connect(self._on_preview_dir_changed)
        self._preview_timer = QTimer(self)
        self._preview_timer.timeout.connect(self._refresh_preview)
        self._preview_timer.setInterval(5000)
        self.log_signal.append.connect(self._on_log_append)
        self.log_signal.progress.connect(self._on_progress)
        self.log_signal.finished.connect(self._on_run_finished)

        self._restore_settings()
        _missing = check_external_dependencies()
        if _missing:
            self.statusBar().showMessage(
                "Optional tools not in PATH: " + ", ".join(_missing) + ". Some features may be limited.",
                8000,
            )

    def _on_lora_scan_done(self, ldir: str, paths: list):
        """Apply LoRA scan result from worker (main thread)."""
        self.lora_dir_label.setText(ldir or "(no lora dir)")
        self.lora_list.clear()
        self.lora_paths_cache = []
        for p in paths:
            self.lora_list.addItem(os.path.basename(p))
            self.lora_paths_cache.append(p)

    def _build_models(self):
        wgp = self.wgp
        _raw = list(getattr(wgp, "displayed_model_types", None) or [])
        if not _raw:
            _raw = list(getattr(wgp, "models_def", {}).keys())
        if not _raw:
            _raw = ["ltxv_13B", "ltx2_19B", "ltx2_22B", "ltx2_22B_distilled"]

        def _model_order(name):
            if name.startswith("ltx2_22B"):
                return (0, name)
            if name.startswith("ltx2_19B"):
                return (1, name)
            if name.startswith("ltxv"):
                return (2, name)
            return (3, name)

        _raw = sorted(_raw, key=_model_order)

        def _display_name(mt):
            md = getattr(wgp, "models_def", {}).get(mt) or {}
            name = (md.get("model") or {}).get("name") if isinstance(md.get("model"), dict) else None
            if not name:
                name = md.get("name") or mt
            return str(name).strip() or mt

        self.model_type_list = _raw
        self.model_display_list = [_display_name(m) for m in _raw]
        resolution_choices, _ = wgp.get_resolution_choices(None, None)
        self._all_res_pairs = list(resolution_choices or [])

        last_model = (getattr(wgp, "server_config", None) or {}).get("last_model_type", "")
        default_model = (
            last_model
            if last_model in self.model_type_list
            else (self.model_type_list[0] if self.model_type_list else "")
        )
        if default_model not in self.model_type_list and "ltx2_22B_distilled" in self.model_type_list:
            default_model = "ltx2_22B_distilled"
        self._default_model_index = (
            self.model_type_list.index(default_model) if default_model in self.model_type_list else 0
        )

    def _model_def_for(self, mt):
        return self.wgp.models_def.get(mt, {}) if isinstance(self.wgp.models_def.get(mt), dict) else {}

    def _get_model_fps(self, mt):
        try:
            return int(self._model_def_for(mt).get("fps", 24) or 24)
        except Exception:
            return 24

    def _ratio_from_label(self, lbl):
        m = re.search(r"\(([^)]+)\)\s*$", str(lbl or ""))
        return m.group(1) if m else ""

    def get_selected_model_type(self):
        i = self.model_combo.currentIndex()
        if 0 <= i < len(self.model_type_list):
            return self.model_type_list[i]
        return self.model_type_list[0] if self.model_type_list else ""

    def _group_res_pairs_for_model(self, mt, selected_res):
        """
        Group resolutions into simple categories using the global resolution table.
        This avoids models that don't declare per-model resolutions ending up "Locked".
        """
        base_pairs = list(self._all_res_pairs or [])
        if not base_pairs:
            return [], [], None, selected_res

        grouped = {}
        for lab, res in base_pairs:
            g = self.wgp.categorize_resolution(res)
            grouped.setdefault(g, []).append((lab, res))

        groups = sorted(grouped.keys())
        if not groups:
            return [], base_pairs, None, selected_res

        sel_group = None
        for g, pairs in grouped.items():
            if any(r == selected_res for _, r in pairs):
                sel_group = g
                break
        if sel_group is None:
            sel_group = groups[0]

        group_pairs = grouped.get(sel_group, base_pairs)
        return groups, group_pairs, sel_group, selected_res

    def _refresh_resolution_dropdowns(self):
        mt = self.get_selected_model_type()
        caller = None
        try:
            caller = self.sender()
        except Exception:
            caller = None
        try:
            defaults = self.wgp.get_default_settings(mt)
            selected_res = defaults.get("resolution") or self.resolution_combo.currentText() or "832x480"
            if isinstance(selected_res, str) and "x" in selected_res:
                pass  # use as-is for lookup
        except Exception:
            selected_res = self.resolution_combo.currentText() or "832x480"

        groups, group_pairs, sel_group, selected_res = self._group_res_pairs_for_model(mt, selected_res)

        self.category_combo.blockSignals(True)
        self.resolution_combo.blockSignals(True)
        if groups:
            # If the user just changed the category, keep their choice
            keep_current = caller is self.category_combo and self.category_combo.count() > 0
            current_text = self.category_combo.currentText() if keep_current else None
            self.category_combo.clear()
            self.category_combo.addItems(groups)
            if keep_current and current_text in groups:
                idx = self.category_combo.findText(current_text)
            else:
                idx = self.category_combo.findText(sel_group or (groups[0] if groups else ""))
            if idx >= 0:
                self.category_combo.setCurrentIndex(idx)
            elif groups:
                self.category_combo.setCurrentIndex(0)
        else:
            self.category_combo.clear()
            self.category_combo.addItem("Locked")
            self.category_combo.setCurrentIndex(0)

        chosen_group = self.category_combo.currentText()
        if chosen_group and chosen_group != "Locked":
            # Re-filter from the global resolution list based on the chosen group
            base_pairs = list(self._all_res_pairs or [])
            grouped = {}
            for lab, res in base_pairs:
                g = self.wgp.categorize_resolution(res)
                grouped.setdefault(g, []).append((lab, res))
            group_pairs = grouped.get(chosen_group, group_pairs)

        labels = [lab for lab, _ in group_pairs] if group_pairs else [lab for lab, _ in self._all_res_pairs]
        self.resolution_combo.clear()
        self.resolution_combo.addItems(labels)
        current_label = None
        for lab, res in group_pairs or self._all_res_pairs:
            if res == selected_res:
                current_label = lab
                break
        if current_label is None and labels:
            current_label = labels[0]
        if current_label:
            idx = self.resolution_combo.findText(current_label)
            if idx >= 0:
                self.resolution_combo.setCurrentIndex(idx)
            self.ratio_label.setText(f"Aspect ratio: {self._ratio_from_label(current_label) or '-'}")
        self.category_combo.blockSignals(False)
        self.resolution_combo.blockSignals(False)
        self._update_duration_label()

    def _update_duration_label(self):
        mt = self.get_selected_model_type()
        fps = self._get_model_fps(mt)
        try:
            n = self.frames_spin.value()
        except Exception:
            n = 241
        dur = float(n) / float(max(1, fps))
        self.duration_label.setText(f"Duration: {dur:.2f}s @ {fps} fps")

    def _selected_resolution_value(self):
        current_label = self.resolution_combo.currentText()
        # Look up in the global resolution list
        for lab, res in self._all_res_pairs or []:
            if lab == current_label:
                return res
        if "x" in current_label:
            return current_label
        # Fallback: first known resolution or a safe default
        if self._all_res_pairs:
            return self._all_res_pairs[0][1]
        return "832x480"

    def get_control_process_value(self):
        i = self.control_process_combo.currentIndex()
        if 0 <= i < len(self.control_process_choices):
            return self.control_process_choices[i][1]
        return ""

    def _refresh_control_process_choices(self):
        mt = self.get_selected_model_type()
        md = self._model_def_for(mt)
        gp = md.get("guide_preprocessing")
        fallback = {
            "PVG": "Transfer Human Motion",
            "DVG": "Transfer Depth",
            "EVG": "Transfer Canny Edges",
            "VG": "Use raw format",
        }
        if gp and isinstance(gp, dict) and gp.get("selection"):
            sel = gp["selection"]
            labels = gp.get("labels") or {}
            self.control_process_choices = [("No Control Video", "")]
            for v in sel:
                if v == "":
                    continue
                self.control_process_choices.append((labels.get(v) or fallback.get(v) or v, v))
        else:
            self.control_process_choices = [
                ("No Control Video", ""),
                ("Transfer Human Motion", "PVG"),
                ("Transfer Depth", "DVG"),
                ("Transfer Canny Edges", "EVG"),
                ("Use LTX-2 raw format", "VG"),
            ]
        self.control_process_combo.blockSignals(True)
        self.control_process_combo.clear()
        self.control_process_combo.addItems([c[0] for c in self.control_process_choices])
        self.control_process_combo.setCurrentIndex(0)
        self.control_process_combo.blockSignals(False)

    def _refresh_lora_list(self):
        """Run LoRA directory scan in thread pool to keep UI responsive (Step 3)."""
        mt = self.get_selected_model_type()
        runnable = _LoRAScanRunnable(self.wgp, mt, self._lora_scan_emitter)
        QThreadPool.globalInstance().start(runnable)

    def _build_toolbar(self):
        toolbar = QToolBar("Main")
        toolbar.setObjectName("Main")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        self.run_btn = QAction("Generate", self)
        self.run_btn.triggered.connect(self._run_generation)
        toolbar.addAction(self.run_btn)

        self.stop_btn = QAction("Stop", self)
        self.stop_btn.triggered.connect(self._stop_generation)
        self.stop_btn.setEnabled(False)
        toolbar.addAction(self.stop_btn)

        toolbar.addSeparator()
        clear_vram_act = QAction("Clear VRAM", self)
        clear_vram_act.setToolTip("Unload SD3 / Qwen-TTS models and free GPU memory to reduce OOM risk.")
        clear_vram_act.triggered.connect(self._on_clear_vram)
        toolbar.addAction(clear_vram_act)

        toolbar.addSeparator()

        load_act = QAction("Load Config", self)
        load_act.triggered.connect(self._load_config)
        toolbar.addAction(load_act)

        save_act = QAction("Save Config", self)
        save_act.triggered.connect(self._save_config)
        toolbar.addAction(save_act)

        self.statusBar().showMessage("Ready")

    def _set_global_generation_state(self, is_running):
        """When any generation runs, disable all run buttons to avoid concurrent VRAM load (OOM)."""
        self.run_btn.setEnabled(not is_running)
        self.flux_run_btn.setEnabled(not is_running)
        self.voice_run_btn.setEnabled(not is_running)
        self.clone_run_btn.setEnabled(not is_running)
        self.music_run_btn.setEnabled(not is_running)
        if not is_running:
            self.stop_btn.setEnabled(False)

    def _restore_settings(self):
        """Step 5: Restore persisted UI preferences and window position/layout from config.yaml."""
        try:
            cfg = self._config_mgr.load()
            ui = cfg.get("ui") or {}
            out_dir = ui.get("output_dir") or "outputs"
            if out_dir and self.output_entry:
                self.output_entry.setText(str(out_dir))
            if getattr(self, "runpod_api_key_edit", None):
                self.runpod_api_key_edit.setText(ui.get("runpod_api_key") or "")
            # Restore window position, size, and dock layout
            geom = ui.get("window_geometry")
            if geom and isinstance(geom, str) and len(geom) > 20:
                try:
                    self.restoreGeometry(QByteArray.fromHex(geom.encode("ascii")))
                except Exception as e:
                    logger.debug("Restore geometry: %s", e)
            state = ui.get("window_state")
            if state and isinstance(state, str) and len(state) > 20:
                try:
                    self.restoreState(QByteArray.fromHex(state.encode("ascii")))
                except Exception as e:
                    logger.debug("Restore state: %s", e)
        except Exception as e:
            logger.debug("Restore settings: %s", e)

    def _save_settings(self):
        """Step 5: Persist UI preferences and window position/layout to config.yaml."""
        try:
            cfg = self._config_mgr.get() or {}
            ui = dict(cfg.get("ui") or {})
            if self.output_entry:
                ui["output_dir"] = self.output_entry.text().strip() or "outputs"
            if getattr(self, "runpod_api_key_edit", None):
                ui["runpod_api_key"] = self.runpod_api_key_edit.text().strip() or ""
            # Save window position, size, and dock layout so the app reopens in the same place
            try:
                geom = self.saveGeometry()
                if geom and not geom.isEmpty():
                    ui["window_geometry"] = geom.toHex().data().decode("ascii")
                state = self.saveState()
                if state and not state.isEmpty():
                    ui["window_state"] = state.toHex().data().decode("ascii")
            except Exception as e:
                logger.debug("Save geometry/state: %s", e)
            self._config_mgr.update_from_dict({"ui": ui})
            self._config_mgr.save()
        except Exception as e:
            logger.warning("Save settings: %s", e)

    def closeEvent(self, event):
        """Gracefully terminate child processes and threads, save settings, cleanup temp files."""
        self._preview_play_timer.stop()
        if getattr(self, "_preview_decoder_worker", None) is not None:
            self._preview_decoder_worker.release_requested.emit()
        if getattr(self, "_preview_decoder_thread", None) is not None and self._preview_decoder_thread.isRunning():
            self._preview_decoder_thread.quit()
            self._preview_decoder_thread.wait(1000)
        if getattr(self, "_preview_cap", None) is not None:
            try:
                self._preview_cap.release()
            except Exception:
                pass
            self._preview_cap = None
        if self._proc is not None and self._proc.poll() is None:
            try:
                self._proc.terminate()
                self._proc.wait(timeout=2)
            except Exception as e:
                logger.warning("Terminating generation process: %s", e)
            self._proc = None
        for name, th in [
            ("_image_thread", self._image_thread),
            ("_voice_thread", self._voice_thread),
            ("_clone_thread", self._clone_thread),
            ("_agent_thread", self._agent_thread),
        ]:
            if th is not None and th.isRunning():
                th.requestInterruption()
                if not th.wait(2000):
                    logger.warning("Thread %s did not stop in time", name)
        terminate_acestep_api()
        self._save_settings()
        cleanup_temp_task_files()
        event.accept()

    def _build_controls_dock(self):
        dock = QDockWidget("Controls", self)
        dock.setObjectName("Controls")
        dock.setMinimumWidth(280)
        dock.setAllowedAreas(Qt.LeftDockWidgetArea | Qt.RightDockWidgetArea)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setSpacing(8)

        toolbox = QToolBox()

        # Model
        model_group = QGroupBox("Model")
        model_layout = QVBoxLayout()
        self.model_combo = QComboBox()
        self.model_combo.addItems(self.model_display_list)
        self.model_combo.setCurrentIndex(self._default_model_index)
        self.model_combo.setToolTip(UI_TOOLTIPS.get("model_combo", ""))
        model_layout.addWidget(self.model_combo)
        model_group.setLayout(model_layout)
        model_page = QWidget()
        model_page_layout = QVBoxLayout(model_page)
        model_page_layout.addWidget(model_group)
        model_page_layout.addStretch()
        toolbox.addItem(model_page, "Model")

        # Generation
        gen_group = QGroupBox("Generation settings")
        gen_layout = QFormLayout()

        cat_row = QHBoxLayout()
        cat_row.addWidget(QLabel("Category:"))
        self.category_combo = QComboBox()
        self.category_combo.setMinimumWidth(80)
        self.category_combo.setToolTip(UI_TOOLTIPS.get("category_combo", ""))
        cat_row.addWidget(self.category_combo)
        cat_row.addWidget(QLabel("Resolution:"))
        self.resolution_combo = QComboBox()
        self.resolution_combo.setMinimumWidth(120)
        self.resolution_combo.setToolTip(UI_TOOLTIPS.get("resolution_combo", ""))
        cat_row.addWidget(self.resolution_combo, 1)
        gen_layout.addRow(cat_row)
        self.ratio_label = QLabel("Aspect ratio: -")
        gen_layout.addRow(self.ratio_label)

        self.frames_spin = QSpinBox()
        self.frames_spin.setRange(17, 3000)
        self.frames_spin.setValue(241)
        self.frames_spin.setToolTip(UI_TOOLTIPS.get("frames_spin", ""))
        frames_row = QHBoxLayout()
        frames_row.addWidget(QLabel("Frames:"))
        frames_row.addWidget(self.frames_spin)
        self.duration_label = QLabel("Duration: -")
        frames_row.addWidget(self.duration_label)
        gen_layout.addRow(frames_row)

        self.frames_slider = QSlider(Qt.Horizontal)
        self.frames_slider.setRange(17, 737)
        self.frames_slider.setValue(241)
        gen_layout.addRow(self.frames_slider)

        self.output_entry = QLineEdit()
        self.output_entry.setPlaceholderText("Output directory")
        self.output_entry.setText("outputs")
        self.output_entry.setToolTip(UI_TOOLTIPS.get("output_entry", ""))
        out_row = QHBoxLayout()
        out_row.addWidget(self.output_entry)
        browse_out = QPushButton("Browse…")
        browse_out.clicked.connect(self._browse_output)
        out_row.addWidget(browse_out)
        gen_layout.addRow("Output dir:", out_row)

        self.steps_spin = QSpinBox()
        self.steps_spin.setRange(1, 200)
        self.steps_spin.setValue(30)
        self.steps_spin.setToolTip(UI_TOOLTIPS.get("steps_spin", ""))
        self.seed_entry = QLineEdit()
        self.seed_entry.setPlaceholderText("-1 = random")
        self.seed_entry.setText("-1")
        self.seed_entry.setToolTip(UI_TOOLTIPS.get("seed_entry", ""))
        gen_layout.addRow("Steps", self.steps_spin)
        gen_layout.addRow("Seed", self.seed_entry)

        # --- Generate from audio options ---
        self.gen_mode_combo = QComboBox()
        self.gen_mode_combo.setToolTip(UI_TOOLTIPS.get("gen_mode_combo", ""))
        gen_layout.addRow("Generation mode:", self.gen_mode_combo)

        soundtrack_row = QHBoxLayout()
        self.soundtrack_edit = QLineEdit()
        self.soundtrack_edit.setPlaceholderText("Soundtrack (when using Soundtrack + Text)")
        self.soundtrack_edit.setToolTip(UI_TOOLTIPS.get("soundtrack_edit", ""))
        soundtrack_row.addWidget(self.soundtrack_edit)
        btn_audio = QPushButton("…")
        btn_audio.setFixedWidth(32)
        btn_audio.clicked.connect(
            lambda: self._browse_file(
                self.soundtrack_edit, "Audio", "*.wav *.mp3 *.flac *.ogg *.m4a *.aac"
            )
        )
        soundtrack_row.addWidget(btn_audio)
        gen_layout.addRow("Soundtrack (optional):", soundtrack_row)

        self.audio_strength_slider = QSlider(Qt.Horizontal)
        self.audio_strength_slider.setRange(0, 100)
        self.audio_strength_slider.setValue(100)
        self.audio_strength_spin = QSpinBox()
        self.audio_strength_spin.setRange(0, 100)
        self.audio_strength_spin.setValue(100)
        self.audio_strength_spin.setSuffix("%")
        audio_str_row = QHBoxLayout()
        audio_str_row.addWidget(self.audio_strength_slider, 1)
        audio_str_row.addWidget(self.audio_strength_spin)
        gen_layout.addRow("Prompt Audio Strength:", audio_str_row)
        self.audio_strength_slider.setToolTip(UI_TOOLTIPS.get("audio_strength", ""))
        self.audio_strength_spin.setToolTip(UI_TOOLTIPS.get("audio_strength", ""))

        self.repeat_gen_spin = QSpinBox()
        self.repeat_gen_spin.setRange(1, 25)
        self.repeat_gen_spin.setValue(1)
        self.repeat_gen_spin.setToolTip(UI_TOOLTIPS.get("repeat_gen_spin", ""))
        gen_layout.addRow("Num. of Generated Videos per Prompt:", self.repeat_gen_spin)

        self.prompt_lines_combo = QComboBox()
        self.prompt_lines_combo.addItems([
            "Each New Line Will Add a new Video Request to the Generation Queue",
            "Each Line Will be used for a new Sliding Window of the same Video Generation",
            "All the Lines are Part of the Same Prompt",
        ])
        self.prompt_lines_combo.setCurrentIndex(0)
        gen_layout.addRow("How to Process each Line of the Text Prompt:", self.prompt_lines_combo)
        self.prompt_lines_combo.setToolTip(UI_TOOLTIPS.get("prompt_lines_combo", ""))

        self.audio_strength_slider.valueChanged.connect(
            lambda v: self.audio_strength_spin.setValue(v)
        )
        self.audio_strength_spin.valueChanged.connect(
            lambda v: self.audio_strength_slider.setValue(min(100, max(0, v)))
        )

        gen_group.setLayout(gen_layout)
        gen_page = QWidget()
        gen_page_layout = QVBoxLayout(gen_page)
        gen_page_layout.addWidget(gen_group)
        gen_page_layout.addStretch()
        toolbox.addItem(gen_page, "Generation")

        # Input media (with hover thumbnail)
        media_group = QGroupBox("Input media (optional)")
        media_layout = QFormLayout()

        def _media_row(line_edit, placeholder, browse_filter_name, browse_pattern, label):
            wrap = QWidget()
            row = QHBoxLayout(wrap)
            row.setContentsMargins(0, 0, 0, 0)
            line_edit.setPlaceholderText(placeholder)
            row.addWidget(line_edit)
            btn = QPushButton("…")
            btn.setFixedWidth(32)
            btn.clicked.connect(lambda: self._browse_file(line_edit, browse_filter_name, browse_pattern))
            row.addWidget(btn)
            media_layout.addRow(label + ":", wrap)
            wrap.installEventFilter(ThumbnailHoverFilter(lambda: line_edit.text(), wrap))

        # Start image row with thumbnail
        self.start_image_thumbnail_label = QLabel()
        self.start_image_thumbnail_label.setFixedSize(120, 68)
        self.start_image_thumbnail_label.setAlignment(Qt.AlignCenter)
        self.start_image_thumbnail_label.setStyleSheet("background-color: #2d2d2d; border: 1px solid #444; border-radius: 4px;")
        self.start_image_thumbnail_label.setText("No image")
        self.start_image_edit = QLineEdit()
        self.start_image_edit.setPlaceholderText("Start image")
        start_image_wrap = QWidget()
        start_image_row = QHBoxLayout(start_image_wrap)
        start_image_row.setContentsMargins(0, 0, 0, 0)
        start_image_row.addWidget(self.start_image_thumbnail_label)
        start_image_row.addWidget(self.start_image_edit)
        start_browse_btn = QPushButton("…")
        start_browse_btn.setFixedWidth(32)
        start_browse_btn.clicked.connect(
            lambda: self._browse_file(self.start_image_edit, "Images", "*.png *.jpg *.jpeg *.webp *.bmp")
        )
        start_image_row.addWidget(start_browse_btn)
        media_layout.addRow("Start image:", start_image_wrap)
        start_image_wrap.installEventFilter(ThumbnailHoverFilter(lambda: self.start_image_edit.text(), start_image_wrap))
        self.start_image_edit.setToolTip(UI_TOOLTIPS.get("start_image_edit", ""))
        self.start_image_edit.textChanged.connect(self._update_start_image_thumbnail)

        self.end_image_edit = QLineEdit()
        _media_row(self.end_image_edit, "End image", "Images", "*.png *.jpg *.jpeg *.webp *.bmp", "End image")
        self.end_image_edit.setToolTip(UI_TOOLTIPS.get("end_image_edit", ""))

        self.source_video_edit = QLineEdit()
        _media_row(self.source_video_edit, "Source video", "Videos", "*.mp4 *.mkv *.webm *.mov *.avi *.m4v", "Source video")
        self.source_video_edit.setToolTip(UI_TOOLTIPS.get("source_video_edit", ""))

        self.control_video_edit = QLineEdit()
        _media_row(self.control_video_edit, "Control video", "Videos", "*.mp4 *.mkv *.webm *.mov *.avi *.m4v", "Control video")
        self.control_video_edit.setToolTip(UI_TOOLTIPS.get("control_video_edit", ""))

        media_group.setLayout(media_layout)
        media_page = QWidget()
        media_page_layout = QVBoxLayout(media_page)
        media_page_layout.addWidget(media_group)
        media_page_layout.addStretch()
        toolbox.addItem(media_page, "Input media")

        # Control process
        control_group = QGroupBox("Control video (ControlNet-style)")
        control_layout = QFormLayout()
        self.control_process_combo = QComboBox()
        self.control_process_combo.setToolTip(UI_TOOLTIPS.get("control_process_combo", ""))
        control_layout.addRow("Control process:", self.control_process_combo)
        control_group.setLayout(control_layout)
        control_page = QWidget()
        control_page_layout = QVBoxLayout(control_page)
        control_page_layout.addWidget(control_group)
        control_page_layout.addStretch()
        toolbox.addItem(control_page, "Control video")

        # LoRAs
        lora_group = QGroupBox("LoRAs")
        lora_layout = QVBoxLayout()
        self.lora_dir_label = QLabel("")
        self.lora_dir_label.setWordWrap(True)
        lora_layout.addWidget(self.lora_dir_label)
        self.lora_list = QListWidget()
        self.lora_list.setSelectionMode(QListWidget.MultiSelection)
        self.lora_list.setMinimumHeight(100)
        lora_layout.addWidget(self.lora_list)
        lora_layout.addWidget(QLabel("LoRA multipliers (space or newline, default 1.0):"))
        self.lora_mult_text = QTextEdit()
        self.lora_mult_text.setMaximumHeight(50)
        self.lora_mult_text.setPlaceholderText("1.0 1.0 …")
        lora_layout.addWidget(self.lora_mult_text)
        self.lora_list.setToolTip(UI_TOOLTIPS.get("lora_list", ""))
        self.lora_mult_text.setToolTip(UI_TOOLTIPS.get("lora_mult_text", ""))
        lora_btns = QHBoxLayout()
        refresh_lora = QPushButton("Refresh LoRAs")
        refresh_lora.clicked.connect(self._refresh_lora_list)
        clear_lora = QPushButton("Clear selection")
        clear_lora.clicked.connect(self.lora_list.clearSelection)
        lora_btns.addWidget(refresh_lora)
        lora_btns.addWidget(clear_lora)
        lora_layout.addLayout(lora_btns)
        lora_group.setLayout(lora_layout)
        lora_page = QWidget()
        lora_page_layout = QVBoxLayout(lora_page)
        lora_page_layout.addWidget(lora_group)
        lora_page_layout.addStretch()
        toolbox.addItem(lora_page, "LoRAs")

        layout.addWidget(toolbox)
        layout.addStretch()
        scroll.setWidget(content)
        dock.setWidget(scroll)
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)

        # Sync frames slider and spin
        self.frames_spin.valueChanged.connect(lambda v: self.frames_slider.setValue(min(737, max(17, v))))
        self.frames_slider.valueChanged.connect(lambda v: self.frames_spin.setValue(v))
        self.frames_spin.valueChanged.connect(lambda: self._update_duration_label())
        self.frames_slider.valueChanged.connect(lambda: self._update_duration_label())

    def _browse_output(self):
        d = QFileDialog.getExistingDirectory(self, "Output directory", self.output_entry.text() or ".")
        if d:
            self.output_entry.setText(d)

    def _browse_file(self, line_edit, filter_name, pattern):
        path, _ = QFileDialog.getOpenFileName(self, f"Select {filter_name}", "", f"{filter_name} ({pattern})")
        if path:
            line_edit.setText(path)

    def _update_start_image_thumbnail(self):
        """Update the Start image thumbnail from the current path."""
        label = getattr(self, "start_image_thumbnail_label", None)
        if label is None:
            return
        path = (self.start_image_edit.text() or "").strip()
        if not path:
            label.clear()
            label.setText("No image")
            return
        pix = video_utils.load_thumbnail(path, max_size=(120, 68))
        if pix is not None:
            label.setPixmap(pix.scaled(120, 68, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            label.setText("")
        else:
            label.clear()
            label.setText("(invalid)")

    def _update_runpod_edit_input_thumbnail(self):
        """Update the RunPod Image Edit input thumbnail from the current path."""
        label = getattr(self, "runpod_edit_input_thumbnail_label", None)
        if label is None:
            return
        path = (self.runpod_edit_input_image_edit.text() or "").strip()
        if not path:
            label.clear()
            label.setText("No image")
            return
        pix = video_utils.load_thumbnail(path, max_size=(120, 68))
        if pix is not None:
            label.setPixmap(pix.scaled(120, 68, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            label.setText("")
        else:
            label.clear()
            label.setText("(invalid)")

    def _build_center(self):
        central = QWidget()
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)

        splitter = QSplitter(Qt.Vertical)

        # Top: Preview
        preview_section = QWidget()
        preview_layout = QVBoxLayout(preview_section)
        self.preview_path_label = QLabel("No video yet")
        self.preview_path_label.setWordWrap(True)
        preview_layout.addWidget(self.preview_path_label)
        self.preview_widget = PreviewWidget()
        preview_layout.addWidget(self.preview_widget, 1)
        preview_btn_row = QHBoxLayout()
        open_btn = QPushButton("Open latest video")
        open_btn.clicked.connect(self._open_latest_video)
        preview_btn_row.addWidget(open_btn)
        self.preview_play_btn = QPushButton("Play")
        self.preview_play_btn.clicked.connect(self._preview_play)
        preview_btn_row.addWidget(self.preview_play_btn)
        self.preview_pause_btn = QPushButton("Pause")
        self.preview_pause_btn.clicked.connect(self._preview_pause)
        preview_btn_row.addWidget(self.preview_pause_btn)
        self.preview_stop_btn = QPushButton("Stop")
        self.preview_stop_btn.clicked.connect(self._preview_stop)
        preview_btn_row.addWidget(self.preview_stop_btn)
        self.preview_prev_btn = QPushButton("◀ Prev")
        self.preview_prev_btn.setToolTip("Load previous video in output folder list")
        self.preview_prev_btn.clicked.connect(self._preview_prev_video)
        preview_btn_row.addWidget(self.preview_prev_btn)
        self.preview_next_btn = QPushButton("Next ▶")
        self.preview_next_btn.setToolTip("Load next video in output folder list")
        self.preview_next_btn.clicked.connect(self._preview_next_video)
        preview_btn_row.addWidget(self.preview_next_btn)
        self.preview_frame_label = QLabel("—")
        preview_btn_row.addWidget(self.preview_frame_label)
        preview_btn_row.addStretch()
        preview_layout.addLayout(preview_btn_row)
        splitter.addWidget(preview_section)

        # Bottom: Prompt / Logs / Progress / Image / Audio tabs
        tabs = QTabWidget()

        # --- Prompt tab ---
        prompt_tab = QWidget()
        prompt_layout = QVBoxLayout(prompt_tab)
        self.prompt_edit = QTextEdit()
        self.prompt_edit.setFont(QFont("Segoe UI", 11))
        self.prompt_edit.setPlaceholderText(
            "Rules for your output:\n"
            "• Use professional cinematography terms (Dolly, Orbit, Jib, Anamorphic, Chiaroscuro).\n"
            "• Prioritize 'Photorealism' and 'High-end rendering'.\n"
            "• Always include subtle background movement (wind, flickering light, dust) to avoid static frames.\n"
            "• If no style is specified, default to 'Cinematic, 35mm film, realistic skin textures'.\n"
            "\n"
            "User Input: [Describe what you want to see]\n"
            "\n"
            "Example:\n"
            "The mysterious woman in an intricate black gothic lace dress and ornate headpiece, standing in a dim,\n"
            "candlelit classical chamber. She holds a flickering candle, looking into the lens with a seductive smile,\n"
            "and says 'LTX 2.3 is finally here. Brothers, are we ready to have some real fun with this?', slow cinematic\n"
            "push-in, candlelight casting realistic moving shadows on her face."
        )
        self.prompt_edit.setToolTip(UI_TOOLTIPS.get("prompt_edit", ""))
        prompt_layout.addWidget(self.prompt_edit)
        tabs.addTab(prompt_tab, "Prompt")

        # --- Logs tab ---
        log_tab = QWidget()
        log_layout = QVBoxLayout(log_tab)
        self.log_output = QTextEdit()
        self.log_output.setReadOnly(True)
        self.log_output.setFont(QFont("Consolas", 9))
        log_layout.addWidget(self.log_output)
        tabs.addTab(log_tab, "Logs")

        # --- Progress tab ---
        progress_widget = QWidget()
        progress_layout = QVBoxLayout(progress_widget)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        progress_layout.addWidget(self.progress_bar)
        progress_layout.addStretch()
        self.progress_label = QLabel("Idle")
        progress_layout.addWidget(self.progress_label)
        self.cancel_btn = QPushButton("Stop / Cancel Generation")
        self.cancel_btn.clicked.connect(self._stop_generation)
        progress_layout.addWidget(self.cancel_btn)
        tabs.addTab(progress_widget, "Progress")

        # --- Image generation tab (SD 3.5) ---
        image_tab = QWidget()
        image_layout = QVBoxLayout(image_tab)

        flux_form = QFormLayout()

        # Prompt for image (can be copied from main prompt) — fixed size, scrollable
        self.flux_prompt_edit = QTextEdit()
        self.flux_prompt_edit.setFont(QFont("Segoe UI", 11))
        self.flux_prompt_edit.setMinimumSize(400, 140)
        self.flux_prompt_edit.setFixedHeight(160)
        self.flux_prompt_edit.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.flux_prompt_edit.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.flux_prompt_edit.setPlaceholderText(
            "Prompt for Stable Diffusion 3.5 Turbo image generation.\n"
            "Tip: Use the same style as the video prompt for consistency.\n"
        )
        self.flux_prompt_edit.setToolTip(UI_TOOLTIPS.get("flux_prompt_edit", ""))
        copy_prompt_btn = QPushButton("Copy from main Prompt tab")
        copy_prompt_btn.clicked.connect(
            lambda: self.flux_prompt_edit.setPlainText(self.prompt_edit.toPlainText())
        )
        prompt_wrap = QVBoxLayout()
        prompt_wrap_widget = QWidget()
        prompt_wrap.addWidget(self.flux_prompt_edit)
        prompt_wrap.addWidget(copy_prompt_btn)
        prompt_wrap_widget.setLayout(prompt_wrap)
        flux_form.addRow("Image prompt:", prompt_wrap_widget)

        # Basic sampler settings
        settings_row = QHBoxLayout()
        self.flux_steps_spin = QSpinBox()
        self.flux_steps_spin.setRange(1, 64)
        self.flux_steps_spin.setValue(4)
        self.flux_cfg_spin = QDoubleSpinBox()
        self.flux_cfg_spin.setRange(0.1, 10.0)
        self.flux_cfg_spin.setSingleStep(0.1)
        self.flux_cfg_spin.setValue(1.0)
        settings_row.addWidget(QLabel("Steps:"))
        settings_row.addWidget(self.flux_steps_spin)
        settings_row.addSpacing(12)
        settings_row.addWidget(QLabel("CFG scale:"))
        settings_row.addWidget(self.flux_cfg_spin)
        settings_row.addStretch()
        flux_form.addRow("Sampling:", settings_row)

        # Output size
        size_row = QHBoxLayout()
        self.flux_width_spin = QSpinBox()
        self.flux_width_spin.setRange(256, 1536)
        self.flux_width_spin.setSingleStep(64)
        self.flux_width_spin.setValue(1024)
        self.flux_height_spin = QSpinBox()
        self.flux_height_spin.setRange(256, 1536)
        self.flux_height_spin.setSingleStep(64)
        self.flux_height_spin.setValue(1024)
        size_row.addWidget(QLabel("Width:"))
        size_row.addWidget(self.flux_width_spin)
        size_row.addSpacing(12)
        size_row.addWidget(QLabel("Height:"))
        size_row.addWidget(self.flux_height_spin)
        size_row.addStretch()
        flux_form.addRow("Resolution:", size_row)

        # Output directory for images
        self.flux_output_edit = QLineEdit()
        self.flux_output_edit.setPlaceholderText("Image output directory (default: outputs/sd3_images)")
        out_wrap = QWidget()
        out_row = QHBoxLayout(out_wrap)
        out_row.setContentsMargins(0, 0, 0, 0)
        out_row.addWidget(self.flux_output_edit)
        out_btn = QPushButton("Browse…")

        def _browse_flux_out():
            d = QFileDialog.getExistingDirectory(
                self,
                "Image output directory",
                self.flux_output_edit.text() or self.output_entry.text() or ".",
            )
            if d:
                self.flux_output_edit.setText(d)

        out_btn.clicked.connect(_browse_flux_out)
        out_row.addWidget(out_btn)
        flux_form.addRow("Image output dir:", out_wrap)

        image_layout.addLayout(flux_form)

        # Step 6: Image generator dropdown from registry
        self.image_generator_combo = QComboBox()
        for g in get_image_generators():
            self.image_generator_combo.addItem(g["name"], g["id"])
        self.image_generator_combo.setToolTip("Image model backend (from generator registry).")
        flux_form.addRow("Image model:", self.image_generator_combo)

        # RunPod API key — required when Image model is RunPod (Qwen T2I)
        self.runpod_api_key_edit = QLineEdit()
        self.runpod_api_key_edit.setPlaceholderText("Paste RunPod API key here (required for RunPod image model)")
        self.runpod_api_key_edit.setEchoMode(QLineEdit.Password)
        self.runpod_api_key_edit.setToolTip("Required when Image model is RunPod. Get key at runpod.io → Settings → API Keys.")
        flux_form.addRow("RunPod API key:", self.runpod_api_key_edit)

        # Run button + hint
        btn_row = QHBoxLayout()
        self.flux_run_btn = QPushButton("Generate image")
        self.flux_run_btn.clicked.connect(self._run_flux_image)
        btn_row.addWidget(self.flux_run_btn)
        btn_row.addStretch()
        image_layout.addLayout(btn_row)

        hint = QLabel(
            "Generated image will automatically be assigned to the video generator's\n"
            "Start image field so you can immediately use it for Wan2."
        )
        hint.setWordWrap(True)
        image_layout.addWidget(hint)

        # --- RunPod Image Edit (qwen-image-edit-2511) ---
        edit_group = QGroupBox("RunPod Image Edit (Qwen)")
        edit_form = QFormLayout()
        self.runpod_edit_input_thumbnail_label = QLabel()
        self.runpod_edit_input_thumbnail_label.setFixedSize(120, 68)
        self.runpod_edit_input_thumbnail_label.setAlignment(Qt.AlignCenter)
        self.runpod_edit_input_thumbnail_label.setStyleSheet("background-color: #2d2d2d; border: 1px solid #444; border-radius: 4px;")
        self.runpod_edit_input_thumbnail_label.setText("No image")
        self.runpod_edit_input_image_edit = QLineEdit()
        self.runpod_edit_input_image_edit.setPlaceholderText("Image to edit — or use Start image")
        edit_input_wrap = QWidget()
        edit_input_row = QHBoxLayout(edit_input_wrap)
        edit_input_row.setContentsMargins(0, 0, 0, 0)
        edit_input_row.addWidget(self.runpod_edit_input_thumbnail_label)
        edit_input_row.addWidget(self.runpod_edit_input_image_edit)
        edit_browse_btn = QPushButton("Browse…")
        edit_browse_btn.clicked.connect(
            lambda: self._browse_file(
                self.runpod_edit_input_image_edit, "Image", "*.png *.jpg *.jpeg *.webp *.bmp"
            )
        )
        edit_input_row.addWidget(edit_browse_btn)
        use_start_btn = QPushButton("Use Start image")
        use_start_btn.setToolTip("Use the Start image field as input for editing.")
        use_start_btn.clicked.connect(
            lambda: self.runpod_edit_input_image_edit.setText((self.start_image_edit.text() or "").strip())
        )
        edit_input_row.addWidget(use_start_btn)
        edit_form.addRow("Input image:", edit_input_wrap)
        edit_input_wrap.installEventFilter(ThumbnailHoverFilter(lambda: self.runpod_edit_input_image_edit.text(), edit_input_wrap))
        self.runpod_edit_input_image_edit.textChanged.connect(self._update_runpod_edit_input_thumbnail)
        self.runpod_edit_prompt_edit = QTextEdit()
        self.runpod_edit_prompt_edit.setMaximumHeight(80)
        self.runpod_edit_prompt_edit.setPlaceholderText("Describe how to edit the image…")
        edit_form.addRow("Edit prompt:", self.runpod_edit_prompt_edit)
        self.runpod_edit_run_btn = QPushButton("Edit image (RunPod)")
        self.runpod_edit_run_btn.clicked.connect(self._run_runpod_edit)
        edit_form.addRow(self.runpod_edit_run_btn)
        edit_group.setLayout(edit_form)
        image_layout.addWidget(edit_group)

        image_layout.addStretch()
        image_scroll = QScrollArea()
        image_scroll.setWidgetResizable(True)
        image_scroll.setFrameShape(QFrame.NoFrame)
        image_scroll.setWidget(image_tab)
        tabs.addTab(image_scroll, "Image")

        # --- Audio generation tab (voice + music), wrapped in scroll area ---
        audio_inner = QWidget()
        audio_layout = QVBoxLayout(audio_inner)

        # Voice section — Step 6: modes from generator registry
        voice_group = QGroupBox("Voice")
        voice_form = QFormLayout()

        self.voice_model_combo = QComboBox()
        for g in get_voice_generators():
            for m in g.get("modes", []):
                self.voice_model_combo.addItem(m["name"], m["id"])
        if self.voice_model_combo.count() == 0:
            self.voice_model_combo.addItem("Custom voice (1.7B)", "custom")
            self.voice_model_combo.addItem("Voice design (1.7B)", "design")
        self.voice_model_combo.setToolTip(UI_TOOLTIPS.get("voice_mode", ""))
        voice_form.addRow("Mode:", self.voice_model_combo)

        self.voice_text_edit = QTextEdit()
        self.voice_text_edit.setFont(QFont("Segoe UI", 11))
        self.voice_text_edit.setPlaceholderText("Enter text to synthesize with Qwen3-TTS…")
        self.voice_text_edit.setToolTip(UI_TOOLTIPS.get("voice_text", ""))
        voice_form.addRow("Voice text:", self.voice_text_edit)

        self.voice_language_combo = QComboBox()
        self.voice_language_combo.addItems(["Auto", "Chinese", "English"])
        self.voice_language_combo.setToolTip(UI_TOOLTIPS.get("voice_language", ""))
        voice_form.addRow("Language:", self.voice_language_combo)

        self.voice_speaker_combo = QComboBox()
        self.voice_speaker_combo.addItems([
            "",
            "Vivian",
            "Serena",
            "Uncle_Fu",
            "Dylan",
            "Eric",
            "Ryan",
            "Aiden",
            "Ono_Anna",
            "Sohee",
        ])

        self.voice_speaker_edit = QLineEdit()
        self.voice_speaker_edit.setPlaceholderText("Speaker name (e.g. Vivian)")
        self.voice_speaker_edit.setText("Vivian")
        speaker_row = QHBoxLayout()
        speaker_row.addWidget(self.voice_speaker_edit)
        speaker_row.addWidget(self.voice_speaker_combo)
        voice_form.addRow("Speaker:", speaker_row)
        self.voice_speaker_edit.setToolTip(UI_TOOLTIPS.get("voice_speaker", ""))
        self.voice_speaker_combo.setToolTip(UI_TOOLTIPS.get("voice_speaker", ""))

        self.voice_instruct_edit = QLineEdit()
        self.voice_instruct_edit.setPlaceholderText("Style / instruction (optional, e.g. 'Very happy')")
        self.voice_instruct_edit.setToolTip(UI_TOOLTIPS.get("voice_instruct", ""))
        voice_form.addRow("Instruction:", self.voice_instruct_edit)

        self.voice_output_edit = QLineEdit()
        self.voice_output_edit.setPlaceholderText("Voice output directory (default: outputs/audio_voice)")
        voice_out_row = QHBoxLayout()
        voice_out_row.addWidget(self.voice_output_edit)
        voice_out_btn = QPushButton("Browse…")

        def _browse_voice_out():
            d = QFileDialog.getExistingDirectory(
                self,
                "Voice output directory",
                self.voice_output_edit.text() or self.output_entry.text() or ".",
            )
            if d:
                self.voice_output_edit.setText(d)

        voice_out_btn.clicked.connect(_browse_voice_out)
        voice_out_row.addWidget(voice_out_btn)
        voice_form.addRow("Voice output dir:", voice_out_row)
        self.voice_output_edit.setToolTip(UI_TOOLTIPS.get("voice_output_dir", ""))

        voice_btn_row = QHBoxLayout()
        self.voice_run_btn = QPushButton("Generate voice (Qwen3-TTS)")
        self.voice_run_btn.clicked.connect(self._run_voice_audio)
        voice_btn_row.addWidget(self.voice_run_btn)
        voice_btn_row.addStretch()
        voice_form.addRow(voice_btn_row)

        # Keep speaker line edit and dropdown in sync for convenience
        self.voice_speaker_combo.currentTextChanged.connect(
            lambda t: self.voice_speaker_edit.setText(t) if t else None
        )

        voice_hint = QLabel(
            "Generated voice will be saved as WAV and automatically assigned\n"
            "to the Soundtrack field so you can use it as audio input for video generation."
        )
        voice_hint.setWordWrap(True)
        voice_form.addRow(voice_hint)

        voice_group.setLayout(voice_form)
        audio_layout.addWidget(voice_group)

        # Voice Clone section (Qwen3-TTS-Base)
        clone_group = QGroupBox("Voice Clone (Qwen3-TTS-Base)")
        clone_form = QFormLayout()

        self.clone_ref_audio_edit = QLineEdit()
        self.clone_ref_audio_edit.setPlaceholderText("Reference audio (WAV/MP3/URL) — what the clone should sound like")
        clone_ref_row = QHBoxLayout()
        clone_ref_row.addWidget(self.clone_ref_audio_edit)
        clone_ref_btn = QPushButton("…")
        clone_ref_btn.setFixedWidth(32)
        clone_ref_btn.clicked.connect(
            lambda: self._browse_file(
                self.clone_ref_audio_edit, "Audio", "*.wav *.mp3 *.flac *.ogg *.m4a"
            )
        )
        clone_ref_row.addWidget(clone_ref_btn)
        clone_form.addRow("Reference audio:", clone_ref_row)
        self.clone_ref_audio_edit.setToolTip(UI_TOOLTIPS.get("clone_ref_audio", ""))

        self.clone_ref_text_edit = QTextEdit()
        self.clone_ref_text_edit.setMaximumHeight(60)
        self.clone_ref_text_edit.setPlaceholderText("Transcript of the reference audio (required for best quality)")
        clone_form.addRow("Reference transcript:", self.clone_ref_text_edit)
        self.clone_ref_text_edit.setToolTip(UI_TOOLTIPS.get("clone_ref_text", ""))

        self.clone_x_vector_only_cb = QCheckBox("X-vector only (no transcript needed; quality may be lower)")
        self.clone_x_vector_only_cb.setChecked(False)
        clone_form.addRow(self.clone_x_vector_only_cb)
        self.clone_x_vector_only_cb.setToolTip(UI_TOOLTIPS.get("clone_x_vector_only", ""))

        self.clone_text_edit = QTextEdit()
        self.clone_text_edit.setFont(QFont("Segoe UI", 11))
        self.clone_text_edit.setPlaceholderText("Text to speak with the cloned voice…")
        clone_form.addRow("Text to synthesize:", self.clone_text_edit)
        self.clone_text_edit.setToolTip(UI_TOOLTIPS.get("clone_text", ""))

        self.clone_language_combo = QComboBox()
        self.clone_language_combo.addItems(["Auto", "Chinese", "English", "Japanese", "Korean"])
        clone_form.addRow("Language:", self.clone_language_combo)
        self.clone_language_combo.setToolTip(UI_TOOLTIPS.get("clone_language", ""))

        self.clone_output_edit = QLineEdit()
        self.clone_output_edit.setPlaceholderText("Output directory (default: outputs/audio_voice_clone)")
        clone_out_row = QHBoxLayout()
        clone_out_row.addWidget(self.clone_output_edit)
        clone_out_btn = QPushButton("Browse…")

        def _browse_clone_out():
            d = QFileDialog.getExistingDirectory(
                self,
                "Voice clone output directory",
                self.clone_output_edit.text() or self.output_entry.text() or ".",
            )
            if d:
                self.clone_output_edit.setText(d)

        clone_out_btn.clicked.connect(_browse_clone_out)
        clone_out_row.addWidget(clone_out_btn)
        clone_form.addRow("Output dir:", clone_out_row)
        self.clone_output_edit.setToolTip(UI_TOOLTIPS.get("clone_output_dir", ""))

        clone_btn_row = QHBoxLayout()
        self.clone_run_btn = QPushButton("Generate voice clone")
        self.clone_run_btn.clicked.connect(self._run_voice_clone_audio)
        clone_btn_row.addWidget(self.clone_run_btn)
        clone_btn_row.addStretch()
        clone_form.addRow(clone_btn_row)

        clone_hint = QLabel(
            "Uses Qwen3-TTS-12Hz-1.7B-Base. Provide a short reference clip and its transcript;\n"
            "output WAV is assigned to the Soundtrack field for video generation."
        )
        clone_hint.setWordWrap(True)
        clone_form.addRow(clone_hint)

        clone_group.setLayout(clone_form)
        audio_layout.addWidget(clone_group)

        # Music section — Step 6: model from generator registry
        music_group = QGroupBox("Music")
        music_form = QFormLayout()

        self.music_generator_combo = QComboBox()
        for g in get_music_generators():
            self.music_generator_combo.addItem(g["name"], g["id"])
        if self.music_generator_combo.count() == 0:
            self.music_generator_combo.addItem("ACE-Step", "acestep")
        music_form.addRow("Model:", self.music_generator_combo)

        self.music_desc_edit = QLineEdit()
        self.music_desc_edit.setPlaceholderText("Short description for the music file name (e.g. calm_theme)")
        music_form.addRow("Description:", self.music_desc_edit)
        self.music_desc_edit.setToolTip(UI_TOOLTIPS.get("music_desc", ""))

        self.music_duration_spin = QSpinBox()
        self.music_duration_spin.setRange(5, 300)
        self.music_duration_spin.setValue(30)
        music_form.addRow("Duration (seconds):", self.music_duration_spin)
        self.music_duration_spin.setToolTip(UI_TOOLTIPS.get("music_duration", ""))

        self.music_output_edit = QLineEdit()
        self.music_output_edit.setPlaceholderText("Music output directory (default: outputs/music)")
        music_out_row = QHBoxLayout()
        music_out_row.addWidget(self.music_output_edit)
        music_out_btn = QPushButton("Browse…")

        def _browse_music_out():
            d = QFileDialog.getExistingDirectory(
                self,
                "Music output directory",
                self.music_output_edit.text() or self.output_entry.text() or ".",
            )
            if d:
                self.music_output_edit.setText(d)

        music_out_btn.clicked.connect(_browse_music_out)
        music_out_row.addWidget(music_out_btn)
        music_form.addRow("Music output dir:", music_out_row)
        self.music_output_edit.setToolTip(UI_TOOLTIPS.get("music_output_dir", ""))

        music_btn_row = QHBoxLayout()
        self.music_run_btn = QPushButton("Generate music track")
        self.music_run_btn.clicked.connect(self._run_music_audio)
        music_btn_row.addWidget(self.music_run_btn)
        music_btn_row.addStretch()
        music_form.addRow(music_btn_row)

        music_hint = QLabel(
            "This uses a lightweight procedural synthesizer (sine-wave based) to create a simple music bed.\n"
            "The generated track will be assigned to the Soundtrack field for audio-to-video generation."
        )
        music_hint.setWordWrap(True)
        music_form.addRow(music_hint)

        music_group.setLayout(music_form)
        audio_layout.addWidget(music_group)

        audio_layout.addStretch()

        audio_scroll = QScrollArea()
        audio_scroll.setWidgetResizable(True)
        audio_scroll.setFrameShape(QFrame.NoFrame)
        audio_scroll.setWidget(audio_inner)
        tabs.addTab(audio_scroll, "Audio (Voice & Music)")

        # --- Agent Assistant tab (Ollama LLM) ---
        agent_tab = QWidget()
        agent_layout = QVBoxLayout(agent_tab)
        agent_layout.addWidget(QLabel("Agent Assistant (Ollama)"))
        agent_model_row = QHBoxLayout()
        agent_model_row.addWidget(QLabel("Model:"))
        self.agent_model_combo = QComboBox()
        self.agent_model_combo.setEditable(True)
        self.agent_model_combo.addItems([
            "qwen3.5:2b", "gpt-oss:20b", "llama3.2:latest",
            "moondream:latest", "qwen2.5vl:latest", "llava:latest",
        ])
        self.agent_model_combo.setCurrentIndex(0)
        self.agent_model_combo.setToolTip(
            "Ollama model. Text: qwen3.5:2b, gpt-oss:20b. Vision: moondream, qwen2.5vl, llava."
        )
        agent_model_row.addWidget(self.agent_model_combo)
        agent_model_row.addStretch()
        agent_layout.addLayout(agent_model_row)
        self.agent_attach_images_cb = QCheckBox("Attach Start/End Images (Vision)")
        self.agent_attach_images_cb.setChecked(True)
        self.agent_attach_images_cb.setToolTip(
            "When checked, Start Image and End Image are sent to the model as vision input. "
            "Uncheck for text-only models (e.g. qwen3.5:2b) to save processing."
        )
        agent_layout.addWidget(self.agent_attach_images_cb)
        self.agent_chat_display = QTextEdit()
        self.agent_chat_display.setReadOnly(True)
        self.agent_chat_display.setFont(QFont("Consolas", 10))
        self.agent_chat_display.setPlaceholderText(
            "Chat with the agent. It sees your prompt, settings, and recent audio paths. "
            "With a vision model (moondream, qwen2.5vl, llava) and 'Attach Start/End Images' checked, "
            "it can see your Start/End images and SD 3.5 output. Ask it to improve your prompt or mix audio."
        )
        agent_layout.addWidget(self.agent_chat_display)
        agent_input_row = QHBoxLayout()
        self.agent_input_edit = QLineEdit()
        self.agent_input_edit.setPlaceholderText("Ask the agent (e.g. 'Improve my prompt' or 'Mix my last voice and music')…")
        self.agent_input_edit.returnPressed.connect(self._send_agent_message)
        agent_input_row.addWidget(self.agent_input_edit)
        self.agent_send_btn = QPushButton("Send")
        self.agent_send_btn.clicked.connect(self._send_agent_message)
        agent_input_row.addWidget(self.agent_send_btn)
        agent_layout.addLayout(agent_input_row)
        tabs.addTab(agent_tab, "Agent Assistant")

        splitter.addWidget(tabs)
        # Preview on top ~45%, tabs below ~55%
        splitter.setSizes([400, 500])
        main_layout.addWidget(splitter)
        self.setCentralWidget(central)

    def _connect_signals(self):
        self.model_combo.currentIndexChanged.connect(lambda: self._on_model_changed())
        self.category_combo.currentIndexChanged.connect(self._refresh_resolution_dropdowns)
        self.resolution_combo.currentIndexChanged.connect(self._refresh_resolution_dropdowns)

    def _on_model_changed(self):
        self._refresh_lora_list()
        self._refresh_resolution_dropdowns()
        self._refresh_control_process_choices()
        self._refresh_audio_options()

    def _refresh_audio_options(self):
        """Populate generation mode (audio) dropdown from model."""
        mt = self.get_selected_model_type()
        md = self._model_def_for(mt)
        sources = md.get("audio_prompt_type_sources")
        if isinstance(sources, dict):
            selection = sources.get("selection", ["", "A", "K"])
            labels = sources.get("labels", {})
            pairs = [(labels.get(v, v) or v, v) for v in selection]
        else:
            pairs = [
                ("Generate Video & Soundtrack based on Text Prompt", ""),
                ("Generate Video based on Soundtrack and Text Prompt", "A"),
                ("Generate Video based on Control Video + its Audio Track and Text Prompt", "K"),
            ]
        self.gen_mode_combo.blockSignals(True)
        self.gen_mode_combo.clear()
        for label, val in pairs:
            self.gen_mode_combo.addItem(label, val)
        try:
            defaults = self.wgp.get_default_settings(mt)
            at = (defaults.get("audio_prompt_type") or "").strip()
            if "V" in at:
                at = at.replace("V", "")
            idx = next((i for i in range(self.gen_mode_combo.count()) if self.gen_mode_combo.itemData(i) == at), 0)
            self.gen_mode_combo.setCurrentIndex(idx)
        except Exception as e:
            logger.debug("Refresh audio options get_default_settings: %s", e)
            self.gen_mode_combo.setCurrentIndex(0)
        self.gen_mode_combo.blockSignals(False)

    def _find_latest_video(self, out_dir):
        if not out_dir or not os.path.isdir(out_dir):
            return None, 0.0
        exts = (".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v")
        best = None
        best_mtime = 0.0
        try:
            for name in os.listdir(out_dir):
                if not name.lower().endswith(exts):
                    continue
                p = os.path.join(out_dir, name)
                try:
                    m = os.path.getmtime(p)
                except Exception as e:
                    logger.debug("getmtime %s: %s", p, e)
                    continue
                if m >= best_mtime:
                    best_mtime = m
                    best = p
        except Exception as e:
            logger.warning("_find_latest_video listing %s: %s", out_dir, e)
        return best, best_mtime

    def _list_output_videos(self, out_dir):
        """Return list of video file paths in out_dir, sorted by mtime descending (newest first)."""
        if not out_dir or not os.path.isdir(out_dir):
            return []
        exts = (".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v")
        candidates = []
        try:
            for name in os.listdir(out_dir):
                if not name.lower().endswith(exts):
                    continue
                p = os.path.join(out_dir, name)
                try:
                    m = os.path.getmtime(p)
                    candidates.append((p, m))
                except Exception as e:
                    logger.debug("getmtime %s: %s", p, e)
            candidates.sort(key=lambda x: -x[1])
            return [p for p, _ in candidates]
        except Exception as e:
            logger.warning("_list_output_videos listing %s: %s", out_dir, e)
        return []

    def _on_preview_dir_changed(self, path):
        """Step 4: React to filesystem change in output dir (instant preview update)."""
        if self.preview_state.get("output_dir") == path:
            self._refresh_preview()

    def _refresh_preview(self):
        if not self.preview_state["running"]:
            return
        out_dir = self.preview_state["output_dir"]
        latest, mtime = self._find_latest_video(out_dir)
        if latest and (
            latest != self.preview_state["current_video"]
            or mtime > self.preview_state["last_mtime"]
        ):
            self.preview_state["current_video"] = latest
            self.preview_state["last_mtime"] = mtime
            self._preview_video_path = latest
            self.preview_path_label.setText(os.path.basename(latest))
            self.preview_widget.set_image_from_path(latest)

    def _open_latest_video(self):
        # Open the video currently selected in the viewer (Prev/Next selection or latest)
        path = self._preview_current_video_path()
        if not path:
            QMessageBox.information(
                self,
                "No video found",
                "No output video found in the output directory yet.",
            )
            return
        try:
            if sys.platform == "win32":
                os.startfile(path)
            elif sys.platform == "darwin":
                subprocess.run(["open", path], check=False)
            else:
                subprocess.run(["xdg-open", path], check=False)
        except Exception as e:
            QMessageBox.critical(self, "Open failed", str(e))

    def _load_video_into_preview(self, path):
        """Load a video file into the preview viewer (first frame) and set as current."""
        if not path or not os.path.isfile(path):
            return
        self._preview_play_timer.stop()
        self._preview_decoder_worker.release_requested.emit()
        self._preview_video_path = path
        self.preview_state["current_video"] = path
        self.preview_path_label.setText(os.path.basename(path))
        self.preview_widget.set_image_from_path(path)
        total = 0
        if cv2:
            try:
                cap = cv2.VideoCapture(path)
                if cap.isOpened():
                    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                cap.release()
            except Exception:
                pass
        self.preview_frame_label.setText("0 / %d" % total if total else "—")

    def _preview_prev_video(self):
        """Load previous (newer) video in the output folder list."""
        out_dir = (self.output_entry.text() or "").strip() or "outputs"
        video_list = self._list_output_videos(out_dir)
        if not video_list:
            QMessageBox.information(
                self, "Preview",
                "No video files found in the output directory.",
            )
            return
        current = self._preview_video_path or self.preview_state.get("current_video")
        try:
            idx = video_list.index(current) if current else -1
        except ValueError:
            idx = -1
        if idx <= 0:
            idx = 0
        else:
            idx = idx - 1
        self.preview_state["video_list"] = video_list
        self.preview_state["video_index"] = idx
        self._load_video_into_preview(video_list[idx])

    def _preview_next_video(self):
        """Load next (older) video in the output folder list."""
        out_dir = (self.output_entry.text() or "").strip() or "outputs"
        video_list = self._list_output_videos(out_dir)
        if not video_list:
            QMessageBox.information(
                self, "Preview",
                "No video files found in the output directory.",
            )
            return
        current = self._preview_video_path or self.preview_state.get("current_video")
        try:
            idx = video_list.index(current) if current else -1
        except ValueError:
            idx = -1
        if idx < 0:
            idx = 0
        elif idx >= len(video_list) - 1:
            idx = len(video_list) - 1
        else:
            idx = idx + 1
        self.preview_state["video_list"] = video_list
        self.preview_state["video_index"] = idx
        self._load_video_into_preview(video_list[idx])

    def _preview_current_video_path(self):
        """Path for preview playback: current loaded video or latest in output dir."""
        if self._preview_video_path and os.path.isfile(self._preview_video_path):
            return self._preview_video_path
        if self.preview_state.get("current_video") and os.path.isfile(self.preview_state["current_video"]):
            return self.preview_state["current_video"]
        out_dir = (self.output_entry.text() or "").strip()
        latest, _ = self._find_latest_video(out_dir)
        return latest

    def _request_next_preview_frame(self):
        """Ask decoder worker for next frame (runs in worker thread)."""
        self._preview_decoder_worker.request_decode.emit()

    def _on_preview_frame_ready(self, qimg: QImage, frame_idx: int, total: int):
        """Update preview widget and frame label from decoder thread."""
        if qimg.isNull():
            return
        pix = QPixmap.fromImage(qimg)
        if not pix.isNull():
            self.preview_widget.setPixmap(
                pix.scaled(
                    self.preview_widget.size(),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
            )
        self.preview_frame_label.setText("%d / %d" % (frame_idx, total) if total else str(frame_idx))

    def _preview_play(self):
        path = self._preview_current_video_path()
        if not path:
            QMessageBox.information(self, "Preview", "No video to play. Run a generation or set output dir.")
            return
        if cv2 is None:
            QMessageBox.warning(self, "Preview", "opencv-python required for playback.")
            return
        self._preview_video_path = path
        self._preview_decoder_worker.path_requested.emit(path)
        # Start timer; interval will be updated when we have fps (use 24 as default)
        try:
            cap = cv2.VideoCapture(path)
            fps = cap.get(cv2.CAP_PROP_FPS) or 24
            cap.release()
        except Exception:
            fps = 24
        self._preview_play_timer.start(max(1, int(1000 / fps)))

    def _preview_pause(self):
        self._preview_play_timer.stop()

    def _preview_stop(self):
        self._preview_play_timer.stop()
        self._preview_decoder_worker.release_requested.emit()
        path = self._preview_current_video_path()
        self._preview_video_path = path
        if path:
            self.preview_widget.set_image_from_path(path)
        total = 0
        if path and cv2:
            cap = cv2.VideoCapture(path)
            if cap.isOpened():
                total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
                cap.release()
        self.preview_frame_label.setText("0 / %d" % total if total else "—")

    def _on_log_append(self, text):
        self.log_output.moveCursor(QTextCursor.End)
        self.log_output.insertPlainText(text)
        self.log_output.verticalScrollBar().setValue(self.log_output.verticalScrollBar().maximum())

    def _on_progress(self, step, total, text):
        if total and total > 0:
            self.progress_bar.setRange(0, 100)  # switch from indeterminate
            self.progress_bar.setValue(int(100.0 * step / total))
        if text:
            self.progress_label.setText(str(text)[:80])

    def _on_run_finished(self, exit_code):
        self._preview_timer.stop()
        watched = self._preview_watcher.directories()
        if watched:
            self._preview_watcher.removePaths(watched)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(100 if exit_code == 0 else self.progress_bar.value())
        self.progress_label.setText("Done" if exit_code == 0 else "Error")
        self._set_global_generation_state(False)
        self.preview_state["running"] = False
        if self._temp_task_path:
            try:
                os.unlink(self._temp_task_path)
            except Exception as e:
                logger.warning("Could not remove temp task file %s: %s", self._temp_task_path, e)
            get_temp_task_paths_registry().discard(self._temp_task_path)
            self._temp_task_path = None
        # Avoid intrusive popups; reflect status via progress bar / logs only.

    def _run_generation(self):
        model_type = self.get_selected_model_type()
        prompt = self.prompt_edit.toPlainText().strip()
        if not prompt:
            QMessageBox.warning(self, "Prompt missing", "Enter a prompt.")
            return
        if not model_type:
            QMessageBox.warning(self, "Model missing", "Select a model.")
            return
        try:
            defaults = self.wgp.get_default_settings(model_type)
        except Exception as e:
            QMessageBox.critical(self, "Settings error", str(e))
            return

        params = {**defaults, "model_type": model_type, "prompt": prompt}
        params["resolution"] = self._selected_resolution_value()
        params["video_length"] = self.frames_spin.value()
        try:
            params["num_inference_steps"] = int(self.steps_spin.value())
        except ValueError:
            pass
        try:
            s = self.seed_entry.text().strip()
            if s:
                params["seed"] = int(s)
        except ValueError:
            pass

        image_prompt_type = params.get("image_prompt_type") or ""
        video_prompt_type = params.get("video_prompt_type") or ""
        start_path = (self.start_image_edit.text() or "").strip()
        end_path = (self.end_image_edit.text() or "").strip()
        source_path = (self.source_video_edit.text() or "").strip()
        control_path = (self.control_video_edit.text() or "").strip()
        if start_path and os.path.isfile(start_path):
            params["image_start"] = [start_path]
            if "S" not in image_prompt_type:
                image_prompt_type += "S"
        if end_path and os.path.isfile(end_path):
            params["image_end"] = [end_path]
            if "E" not in image_prompt_type:
                image_prompt_type += "E"
        if source_path and os.path.isfile(source_path):
            params["video_source"] = source_path
            if "V" not in image_prompt_type:
                image_prompt_type += "V"
        control_process = self.get_control_process_value()
        if control_path and os.path.isfile(control_path) and control_process:
            params["video_guide"] = control_path
            if "V" not in video_prompt_type:
                video_prompt_type += "V"
            video_prompt_type += control_process
        params["image_prompt_type"] = image_prompt_type
        params["video_prompt_type"] = video_prompt_type

        # Generate from audio options
        audio_mode = self.gen_mode_combo.currentData()
        if audio_mode is not None:
            params["audio_prompt_type"] = str(audio_mode)
        else:
            params["audio_prompt_type"] = ""
        if self._model_def_for(model_type).get("audio_scale_name"):
            params["audio_scale"] = self.audio_strength_slider.value() / 100.0
        params["repeat_generation"] = self.repeat_gen_spin.value()
        params["multi_prompts_gen_type"] = self.prompt_lines_combo.currentIndex()
        soundtrack_path = (self.soundtrack_edit.text() or "").strip()
        if soundtrack_path and os.path.isfile(soundtrack_path) and params.get("audio_prompt_type") == "A":
            params["audio_guide"] = soundtrack_path
        elif "audio_guide" not in params:
            params["audio_guide"] = None

        selected_rows = self.lora_list.selectedItems()
        if selected_rows:
            indices = [self.lora_list.row(item) for item in selected_rows]
            params["activated_loras"] = [
                self.lora_paths_cache[i] for i in indices if 0 <= i < len(self.lora_paths_cache)
            ]
        else:
            params["activated_loras"] = []
        params["loras_multipliers"] = (self.lora_mult_text.toPlainText() or "").strip()

        task = {"id": 1, "params": params, "prompt": prompt, "plugin_data": {}}
        fd, path = tempfile.mkstemp(suffix=".json", prefix="wgp_gui_")
        get_temp_task_paths_registry().add(path)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump([task], f, indent=2)
        except Exception as e:
            get_temp_task_paths_registry().discard(path)
            QMessageBox.critical(self, "Error", f"Failed to write temp file: {e}")
            return

        self._temp_task_path = path
        # Free VRAM from UI-side models before subprocess to reduce OOM risk
        clear_model_caches_and_vram()
        out_dir = (self.output_entry.text() or "").strip() or "outputs"
        script = Path(__file__).resolve().parent / "wgp_standalone.py"
        # -u: unbuffered stdout/stderr so log lines appear as they're printed
        cmd = [sys.executable, "-u", str(script), "--process", path, "--output-dir", out_dir]

        self.preview_state["running"] = True
        self.preview_state["output_dir"] = out_dir
        self.preview_state["current_video"] = None
        self.preview_state["last_mtime"] = 0.0
        # Step 4: watch output dir for new files (instant preview)
        watched = self._preview_watcher.directories()
        if watched:
            self._preview_watcher.removePaths(watched)
        if out_dir and os.path.isdir(out_dir):
            self._preview_watcher.addPath(out_dir)
        self.progress_bar.setRange(0, 0)  # indeterminate
        self.progress_label.setText("Starting…")
        self._set_global_generation_state(True)
        self.stop_btn.setEnabled(True)
        self._preview_timer.start()

        self.log_signal.append.emit("Running: " + " ".join(cmd) + "\n")
        self.log_signal.append.emit("Processing… (this may take a long time)\n")

        progress_re = re.compile(r"\[(\d+)\s*/\s*(\d+)\]")

        def run():
            proc = None
            try:
                env = os.environ.copy()
                env["PYTHONUNBUFFERED"] = "1"
                proc = subprocess.Popen(
                    cmd,
                    cwd=str(Path(__file__).resolve().parent),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    env=env,
                )
                self._proc = proc
                for line in proc.stdout:
                    m = progress_re.search(line)
                    if m:
                        try:
                            step = int(m.group(1))
                            total = int(m.group(2))
                            msg = line[m.end() :].strip() or f"{step}/{total}"
                            self.log_signal.progress.emit(step, total, msg)
                        except Exception as e:
                            logger.debug("Progress parse: %s", e)
                    self.log_signal.append.emit(line)
                proc.wait()
                self.log_signal.append.emit(f"\nExit code: {proc.returncode}\n")
                self.log_signal.finished.emit(proc.returncode)
            except Exception as e:
                self.log_signal.append.emit(f"Error: {e}\n")
                self.log_signal.finished.emit(-1)
                QMessageBox.critical(self, "Error", str(e))
            finally:
                self._proc = None

        threading.Thread(target=run, daemon=True).start()

    def _stop_generation(self):
        if self._proc and self._proc.poll() is None:
            try:
                self._proc.terminate()
            except Exception as e:
                logger.warning("Failed to terminate generation process: %s", e)
        self._set_global_generation_state(False)
        self.preview_state["running"] = False
        self._preview_timer.stop()
        watched = self._preview_watcher.directories()
        if watched:
            self._preview_watcher.removePaths(watched)
        self.progress_bar.setRange(0, 100)
        self.progress_label.setText("Cancelled")

    def _on_clear_vram(self):
        """Unload UI-side models and free CUDA cache to avoid OOM when running video generation."""
        clear_model_caches_and_vram()
        self.statusBar().showMessage("VRAM cleared. SD3 and Qwen-TTS caches unloaded.", 5000)

    def _run_flux_image(self):
        """Kick off image generation using the selected generator from the registry (Step 6)."""
        # Resolve prompt: prefer dedicated image prompt, fall back to main prompt tab
        prompt = (self.flux_prompt_edit.toPlainText() or "").strip()
        if not prompt:
            prompt = (self.prompt_edit.toPlainText() or "").strip()
        if not prompt:
            QMessageBox.warning(
                self,
                "Image prompt missing",
                "Enter an image prompt (or copy from the main Prompt tab).",
            )
            return

        gen_id = self.image_generator_combo.currentData() or "sd3"
        entry = get_image_generator_by_id(gen_id)
        if not entry:
            QMessageBox.warning(self, "Image generator", f"Unknown generator: {gen_id}")
            return

        # Decide output directory and filename
        base_out_dir = (self.flux_output_edit.text() or "").strip()
        if not base_out_dir:
            base_from_video = (self.output_entry.text() or "").strip() or "outputs"
            base_out_dir = os.path.join(base_from_video, "sd3_images")
        try:
            os.makedirs(base_out_dir, exist_ok=True)
        except Exception as e:
            QMessageBox.critical(self, "Output directory error", str(e))
            return

        timestamp = time.strftime("%Y%m%d_%H%M%S")
        out_path = os.path.join(base_out_dir, f"sd3_{timestamp}.png")

        self._set_global_generation_state(True)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_label.setText("Preparing image generation…")

        thread_class = entry.get("thread_class", ImageGenerationThread)
        if gen_id == "runpod":
            api_key = (getattr(self, "runpod_api_key_edit", None) and self.runpod_api_key_edit.text() or "").strip() or os.environ.get("RUNPOD_API_KEY", "")
            worker = thread_class(prompt, api_key=api_key, parent=self)
        else:
            worker = thread_class(prompt, parent=self)
        self._image_thread = worker

        def on_progress(msg: str, pct: int):
            self.progress_label.setText(str(msg)[:80])
            self.progress_bar.setValue(max(0, min(100, int(pct))))

        def on_finished(pil_image):
            try:
                pil_image.save(out_path)
                self.log_signal.append.emit(f"Image saved to: {out_path}\n")
                self.start_image_edit.setText(out_path)
                if getattr(self, "runpod_edit_input_image_edit", None):
                    self.runpod_edit_input_image_edit.setText(out_path)
                QMessageBox.information(
                    self,
                    "Image ready for video",
                    "Image generation finished.\n"
                    "The image path has been placed into the Start image field\n"
                    "so you can immediately use it for Wan2 video generation or RunPod Image Edit.",
                )
            except Exception as e:
                QMessageBox.critical(self, "Save failed", str(e))
            finally:
                self._set_global_generation_state(False)

        backend_label = "RunPod (Qwen)" if gen_id == "runpod" else "SD 3.5"

        def on_error(msg: str):
            self.log_signal.append.emit(f"Image error ({backend_label}): {msg}\n")
            QMessageBox.critical(self, f"{backend_label} image error", msg)
            self._set_global_generation_state(False)

        worker.progress.connect(on_progress)
        worker.finished.connect(on_finished)
        worker.error.connect(on_error)
        worker.start()

    def _run_runpod_edit(self):
        """Run RunPod image edit (qwen-image-edit-2511): input image + edit prompt."""
        input_path = (self.runpod_edit_input_image_edit.text() or "").strip()
        if not input_path:
            QMessageBox.warning(self, "Input image missing", "Select an image to edit (Browse or Use Start image).")
            return
        if not os.path.isfile(input_path):
            QMessageBox.warning(self, "Input image not found", f"File not found:\n{input_path}")
            return
        prompt = (self.runpod_edit_prompt_edit.toPlainText() or "").strip()
        if not prompt:
            QMessageBox.warning(self, "Edit prompt missing", "Enter a prompt describing how to edit the image.")
            return
        api_key = (getattr(self, "runpod_api_key_edit", None) and self.runpod_api_key_edit.text() or "").strip() or os.environ.get("RUNPOD_API_KEY", "")
        if not api_key:
            QMessageBox.warning(self, "RunPod API key missing", "Set RunPod API key in the Image tab.")
            return
        base_out_dir = (self.flux_output_edit.text() or "").strip()
        if not base_out_dir:
            base_from_video = (self.output_entry.text() or "").strip() or "outputs"
            base_out_dir = os.path.join(base_from_video, "sd3_images")
        try:
            os.makedirs(base_out_dir, exist_ok=True)
        except Exception as e:
            QMessageBox.critical(self, "Output directory error", str(e))
            return
        timestamp = time.strftime("%Y%m%d_%H%M%S")
        out_path = os.path.join(base_out_dir, f"runpod_edit_{timestamp}.png")
        self._set_global_generation_state(True)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_label.setText("Preparing RunPod image edit…")
        worker = RunPodImageEditThread(prompt=prompt, image_path=input_path, api_key=api_key, parent=self)
        self._runpod_edit_thread = worker

        def on_progress(msg: str, pct: int):
            self.progress_label.setText(str(msg)[:80])
            self.progress_bar.setValue(max(0, min(100, int(pct))))

        def on_finished(pil_image):
            try:
                pil_image.save(out_path)
                self.log_signal.append.emit(f"RunPod edit saved to: {out_path}\n")
                self.start_image_edit.setText(out_path)
                if getattr(self, "runpod_edit_input_image_edit", None):
                    self.runpod_edit_input_image_edit.setText(out_path)
                QMessageBox.information(self, "Image edit ready", "Edit finished. Result is in Start image and in the edit input for chaining or video.")
            except Exception as e:
                QMessageBox.critical(self, "Save failed", str(e))
            finally:
                self._set_global_generation_state(False)

        def on_error(msg: str):
            self.log_signal.append.emit(f"RunPod edit error: {msg}\n")
            QMessageBox.critical(self, "RunPod image edit error", msg)
            self._set_global_generation_state(False)

        worker.progress.connect(on_progress)
        worker.finished.connect(on_finished)
        worker.error.connect(on_error)
        worker.start()

    def _run_voice_audio(self):
        """Kick off Qwen3-TTS voice generation and wire result to Soundtrack field."""
        text = (self.voice_text_edit.toPlainText() or "").strip()
        if not text:
            QMessageBox.warning(self, "Voice text missing", "Enter text to synthesize.")
            return

        language = self.voice_language_combo.currentText() or "Auto"
        speaker = (self.voice_speaker_edit.text() or "").strip() or "Vivian"
        instruct = (self.voice_instruct_edit.text() or "").strip()
        out_dir = (self.voice_output_edit.text() or "").strip() or os.path.join(
            (self.output_entry.text() or "").strip() or "outputs", "audio_voice"
        )
        mode = self.voice_model_combo.currentData() or "custom"

        self._set_global_generation_state(True)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_label.setText("Preparing Qwen3-TTS voice generation…")

        worker = VoiceGenerationThread(
            text=text,
            language=language,
            speaker=speaker,
            instruct=instruct,
            out_dir=out_dir,
            mode=mode,
            parent=self,
        )
        self._voice_thread = worker

        def on_progress(msg: str, pct: int):
            self.progress_label.setText(str(msg)[:80])
            self.progress_bar.setValue(max(0, min(100, int(pct))))

        def on_finished(path: str):
            try:
                self._last_voice_path = path or ""
                self.log_signal.append.emit(f"Voice audio saved to: {path}\n")
                self.soundtrack_edit.setText(path)
                QMessageBox.information(
                    self,
                    "Voice ready for video",
                    "Voice audio generation finished.\n"
                    "The WAV path has been placed into the Soundtrack field\n"
                    "so you can immediately use it for audio-to-video generation.",
                )
            finally:
                self._set_global_generation_state(False)

        def on_error(msg: str):
            self.log_signal.append.emit(f"Voice generation error: {msg}\n")
            QMessageBox.critical(self, "Voice generation error", msg)
            self._set_global_generation_state(False)

        worker.progress.connect(on_progress)
        worker.finished.connect(on_finished)
        worker.error.connect(on_error)
        worker.start()

    def _run_voice_clone_audio(self):
        """Kick off Qwen3-TTS voice clone and set result path to Soundtrack."""
        ref_audio = (self.clone_ref_audio_edit.text() or "").strip()
        ref_text = (self.clone_ref_text_edit.toPlainText() or "").strip()
        text = (self.clone_text_edit.toPlainText() or "").strip()
        x_vector_only = self.clone_x_vector_only_cb.isChecked()
        language = self.clone_language_combo.currentText() or "English"
        out_dir = (self.clone_output_edit.text() or "").strip() or os.path.join(
            (self.output_entry.text() or "").strip() or "outputs", "audio_voice_clone"
        )

        if not ref_audio:
            QMessageBox.warning(self, "Voice clone", "Select a reference audio file.")
            return
        if not x_vector_only and not ref_text:
            QMessageBox.warning(
                self,
                "Voice clone",
                "Enter the transcript of the reference audio, or check X-vector only.",
            )
            return
        if not text:
            QMessageBox.warning(self, "Voice clone", "Enter text to synthesize with the cloned voice.")
            return

        self._set_global_generation_state(True)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_label.setText("Preparing voice clone…")

        worker = VoiceCloneGenerationThread(
            ref_audio=ref_audio,
            ref_text=ref_text,
            text=text,
            language=language,
            x_vector_only=x_vector_only,
            out_dir=out_dir,
            parent=self,
        )
        self._clone_thread = worker

        def on_progress(msg: str, pct: int):
            self.progress_label.setText(str(msg)[:80])
            self.progress_bar.setValue(max(0, min(100, int(pct))))

        def on_finished(path: str):
            try:
                self._last_clone_path = path or ""
                self.log_signal.append.emit(f"Voice clone saved to: {path}\n")
                self.soundtrack_edit.setText(path)
                QMessageBox.information(
                    self,
                    "Voice clone ready",
                    "Voice clone generation finished.\nThe WAV path has been set in the Soundtrack field.",
                )
            finally:
                self._set_global_generation_state(False)

        def on_error(msg: str):
            self.log_signal.append.emit(f"Voice clone error: {msg}\n")
            QMessageBox.critical(self, "Voice clone error", msg)
            self._set_global_generation_state(False)

        worker.progress.connect(on_progress)
        worker.finished.connect(on_finished)
        worker.error.connect(on_error)
        worker.start()

    def _run_music_audio(self):
        """Kick off music generation using the selected generator from the registry (Step 6)."""
        desc = (self.music_desc_edit.text() or "").strip()
        duration = int(self.music_duration_spin.value() or 30)
        out_dir = (self.music_output_edit.text() or "").strip() or os.path.join(
            (self.output_entry.text() or "").strip() or "outputs", "music"
        )

        gen_id = self.music_generator_combo.currentData() or "acestep"
        entry = get_music_generator_by_id(gen_id)
        thread_class = (entry.get("thread_class") if entry else None) or MusicGenerationThread

        self._set_global_generation_state(True)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_label.setText("Preparing music generation…")

        worker = thread_class(
            description=desc,
            duration_sec=duration,
            out_dir=out_dir,
            parent=self,
        )
        self._music_thread = worker

        def on_progress(msg: str, pct: int):
            self.progress_label.setText(str(msg)[:80])
            self.progress_bar.setValue(max(0, min(100, int(pct))))

        def on_finished(path: str):
            try:
                self._last_music_path = path or ""
                self.log_signal.append.emit(f"Music track saved to: {path}\n")
                self.soundtrack_edit.setText(path)
                QMessageBox.information(
                    self,
                    "Music ready for video",
                    "Music track generation finished.\n"
                    "The WAV path has been placed into the Soundtrack field\n"
                    "so you can immediately use it for audio-to-video generation.",
                )
            finally:
                self._set_global_generation_state(False)

        def on_error(msg: str):
            self.log_signal.append.emit(f"Music generation error: {msg}\n")
            QMessageBox.critical(self, "Music generation error", msg)
            self._set_global_generation_state(False)

        worker.progress.connect(on_progress)
        worker.finished.connect(on_finished)
        worker.error.connect(on_error)
        worker.start()

    def _build_agent_context(self):
        """Build a short context string for the Agent (current prompt, paths, key settings, images)."""
        out_dir = (self.output_entry.text() or "").strip() or "outputs"
        latest_video, _ = self._find_latest_video(out_dir)
        last_video_audio = ""
        if latest_video:
            if latest_video == self._last_video_audio_source and self._last_video_audio_path and os.path.isfile(self._last_video_audio_path):
                last_video_audio = self._last_video_audio_path
            else:
                out_wav = os.path.join(
                    out_dir,
                    "agent_last_video_audio_%s.wav" % time.strftime("%Y%m%d_%H%M%S"),
                )
                extracted = video_utils.extract_audio_from_video(latest_video, out_wav)
                if extracted:
                    self._last_video_audio_path = extracted
                    self._last_video_audio_source = latest_video
                    last_video_audio = extracted
                else:
                    self._last_video_audio_path = ""
                    self._last_video_audio_source = ""
        else:
            self._last_video_audio_path = ""
            self._last_video_audio_source = ""

        lines = [
            "Current main prompt (Prompt tab):",
            (self.prompt_edit.toPlainText() or "(empty)").strip() or "(empty)",
            "",
            "Current image prompt (SD 3.5 tab):",
            (self.flux_prompt_edit.toPlainText() or "(empty)").strip() or "(empty)",
            "",
            "Input media (if attached, you will receive these as IMAGES - do NOT use in MIX_AUDIO):",
            "Start image:", (self.start_image_edit.text() or "").strip() or "(none)",
            "End image:", (self.end_image_edit.text() or "").strip() or "(none)",
            "",
            "Output directory:", out_dir or "(not set)",
            "Soundtrack field:", (self.soundtrack_edit.text() or "").strip() or "(empty)",
            "",
            "AUDIO paths for MIX_AUDIO (use ONLY these - never use Start/End image paths; those are images):",
            "Last voice (Qwen3-TTS):", self._last_voice_path or "(none)",
            "Last voice clone:", self._last_clone_path or "(none)",
            "Last music (ACE-Step):", self._last_music_path or "(none)",
            "Last video audio (extracted from latest output video; use when user says 'audio from video' or 'video results'):",
            last_video_audio or "(none; need ffmpeg and at least one output video)",
            "",
            "Generation: steps=%s, seed=%s, frames=%s, gen_mode=%s."
            % (
                self.steps_spin.value(),
                self.seed_entry.text().strip(),
                self.frames_spin.value(),
                self.gen_mode_combo.currentText() or "",
            ),
        ]
        return "\n".join(lines)

    def _parse_agent_response(self, text):
        """Parse [SET_PROMPT]...[/SET_PROMPT] and [MIX_AUDIO]f1|f2|out[/MIX_AUDIO]; apply and return display text without tags.
        Regex allows optional spaces inside brackets and strips markdown code blocks.
        """
        normalized = (text or "").replace("\\_", "_")
        # Strip markdown code blocks that might wrap the tags (e.g. ```\n[SET_PROMPT]...```)
        normalized = re.sub(r"```\s*", "", normalized)
        display = normalized
        # [SET_PROMPT] or [ SET_PROMPT ] etc.
        set_prompt = re.search(r"\[\s*SET_PROMPT\s*\](.*?)\[\s*/SET_PROMPT\s*\]", normalized, re.DOTALL | re.IGNORECASE)
        if set_prompt:
            new_prompt = set_prompt.group(1).strip()
            self.prompt_edit.setPlainText(new_prompt)
            self.log_signal.append.emit(f"Agent set main prompt ({len(new_prompt)} chars).\n")
            display = re.sub(r"\[\s*SET_PROMPT\s*\].*?\[\s*/SET_PROMPT\s*\]", "", display, flags=re.DOTALL | re.IGNORECASE).strip()
        # [MIX_AUDIO] or [ MIX_AUDIO ] file1|file2|...|out [/MIX_AUDIO]
        mix_match = re.search(r"\[\s*MIX_AUDIO\s*\](.*?)\[\s*/MIX_AUDIO\s*\]", normalized, re.DOTALL | re.IGNORECASE)
        if mix_match:
            raw_parts = [p.strip() for p in mix_match.group(1).split("|") if p.strip()]
            audio_exts = (".wav", ".mp3", ".flac", ".ogg", ".m4a", ".aac")
            # Paths suggested by the agent (audio only)
            agent_audio_parts = [p for p in raw_parts if os.path.splitext(p)[1].lower() in audio_exts]

            # Infer intent from the last user message, if available
            last_q = getattr(self, "_last_agent_user_text", "") or ""
            q = last_q.lower()
            want_voice_and_music = ("voice" in q or "speech" in q) and ("music" in q or "soundtrack" in q)
            want_video_audio = any(
                kw in q
                for kw in [
                    "audio from the video",
                    "video results",
                    "video audio",
                    "from the video",
                    "from video",
                ]
            )

            in_paths = []
            out_path = None

            # Case 1: explicit voice+music intent from the user
            if want_voice_and_music and (self._last_voice_path or self._last_music_path):
                if self._last_voice_path:
                    in_paths.append(self._last_voice_path)
                if self._last_music_path:
                    in_paths.append(self._last_music_path)
                # Output path: agent suggestion if valid audio, else auto-generate
                candidate_out = agent_audio_parts[-1] if agent_audio_parts else ""
                if os.path.splitext(candidate_out)[1].lower() in audio_exts:
                    out_path = candidate_out
                else:
                    base_dir = (self.output_entry.text() or "").strip() or "outputs"
                    os.makedirs(base_dir, exist_ok=True)
                    out_path = os.path.join(
                        base_dir,
                        f"agent_mix_voice_music_{time.strftime('%Y%m%d_%H%M%S')}.wav",
                    )

            # Case 2: explicit video-audio intent from the user
            elif want_video_audio and getattr(self, "_last_video_audio_path", ""):
                in_paths = [self._last_video_audio_path]
                # If there's a current soundtrack or last music, prefer mixing with that too
                current_soundtrack = (self.soundtrack_edit.text() or "").strip()
                if current_soundtrack and os.path.splitext(current_soundtrack)[1].lower() in audio_exts:
                    in_paths.append(current_soundtrack)
                elif self._last_music_path:
                    in_paths.append(self._last_music_path)

                candidate_out = agent_audio_parts[-1] if agent_audio_parts else ""
                if os.path.splitext(candidate_out)[1].lower() in audio_exts:
                    out_path = candidate_out
                else:
                    base_dir = (self.output_entry.text() or "").strip() or "outputs"
                    os.makedirs(base_dir, exist_ok=True)
                    out_path = os.path.join(
                        base_dir,
                        f"agent_mix_video_audio_{time.strftime('%Y%m%d_%H%M%S')}.wav",
                    )

            # Case 3: generic MIX_AUDIO from the agent (only audio files)
            elif len(agent_audio_parts) >= 2:
                out_path = agent_audio_parts[-1]
                in_paths = agent_audio_parts[:-1]

            if in_paths and out_path:
                mixed = audio_utils.mix_audio_files(in_paths, out_path)
                if mixed:
                    self.soundtrack_edit.setText(mixed)
                    self.log_signal.append.emit(
                        f"Agent mixed {len(in_paths)} audio source(s) -> {mixed}\n"
                    )
                else:
                    self.log_signal.append.emit("Agent MIX_AUDIO failed (check paths and soundfile).\n")
            elif len(raw_parts) != len(agent_audio_parts):
                self.log_signal.append.emit(
                    "Agent MIX_AUDIO ignored: only audio paths (.wav, .mp3, etc.) are allowed; image paths were skipped.\n"
                )
            display = re.sub(r"\[\s*MIX_AUDIO\s*\].*?\[\s*/MIX_AUDIO\s*\]", "", display, flags=re.DOTALL | re.IGNORECASE).strip()
        return display.strip()

    def _send_agent_message(self):
        """Send user message to Ollama with current context; on reply parse commands and append to chat."""
        user_text = (self.agent_input_edit.text() or "").strip()
        if not user_text:
            return
        # Remember last user text so _parse_agent_response can infer intent (voice+music vs video audio)
        self._last_agent_user_text = user_text
        self.agent_input_edit.clear()
        self.agent_send_btn.setEnabled(False)
        context = self._build_agent_context()
        system_content = (
            "You are an assistant for an AI video generation app. The user can ask you to improve their prompt or mix audio. "
            "Do NOT explain the [SET_PROMPT] or [MIX_AUDIO] tags to the user; output them silently when acting. "
            "When rewriting the main video prompt, output it inside [SET_PROMPT]...[/SET_PROMPT]. "
            "When mixing audio, output exactly: [MIX_AUDIO]path1|path2|...|output.wav[/MIX_AUDIO]. "
            "MIX_AUDIO may only contain AUDIO file paths from the context: .wav, .mp3, .flac, etc. Never put Start image, End image, or any .png/.jpg path in MIX_AUDIO (those are images). "
            "When the user says 'audio from the video', 'video results', or 'mix with video audio', use the 'Last video audio' path from the context. "
            "You have access to: main prompt, image prompt, Start/End images (if attached), output dir, soundtrack, last voice, last voice clone, last music, and last video audio paths. "
            "If you receive images, you can describe them or suggest prompts. Be concise and only use the tags when the user asks for those actions.\n\n"
            "Example: User says 'Make my prompt more dramatic.' You reply with a short confirmation and the new prompt in tags, e.g.: "
            "'Done.' [SET_PROMPT]A highly dramatic cinematic shot of...[/SET_PROMPT]"
        )
        messages = [
            {"role": "system", "content": system_content + "\n\nCurrent app state:\n" + context},
        ]
        max_history = 20
        for entry in self._agent_chat_history[-max_history:]:
            messages.append({"role": entry["role"], "content": entry["content"]})
        messages.append({"role": "user", "content": user_text})
        self._agent_chat_history.append({"role": "user", "content": user_text})
        self._append_agent_chat("User", user_text)
        images = []
        if self.agent_attach_images_cb.isChecked():
            for path in [
                (self.start_image_edit.text() or "").strip(),
                (self.end_image_edit.text() or "").strip(),
            ]:
                b64 = audio_utils.image_path_to_base64(path)
                if b64:
                    images.append(b64)
        model = (self.agent_model_combo.currentText() or "").strip() or "qwen3.5:2b"
        worker = OllamaAgentThread(
            base_url="http://localhost:11434",
            model=model,
            messages=messages,
            images=images if images else None,
            parent=self,
        )
        self._agent_thread = worker

        def on_response(raw: str):
            display = self._parse_agent_response(raw)
            self._agent_chat_history.append({"role": "assistant", "content": raw})
            self._append_agent_chat("Agent", display or "(no text)")
            self.agent_send_btn.setEnabled(True)

        def on_error(msg: str):
            self._append_agent_chat("Agent", f"[Error] {msg}")
            self.agent_send_btn.setEnabled(True)

        worker.response.connect(on_response)
        worker.error.connect(on_error)
        worker.start()

    def _append_agent_chat(self, who: str, text: str):
        safe = (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        self.agent_chat_display.append(f"<b>{who}:</b> {safe.replace(chr(10), '<br>')}<br>")

    def _load_config(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Config", "", "YAML (*.yaml *.yml);;JSON (*.json);;All (*.*)"
        )
        if not path:
            return
        try:
            if str(path).lower().endswith((".yaml", ".yml")):
                data = ConfigManager(path).load(path)
            else:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
            if isinstance(data, dict):
                prompt_txt = (data.get("prompt") or {}).get("text") if isinstance(data.get("prompt"), dict) else data.get("prompt", "")
                gen = data.get("generation") if isinstance(data.get("generation"), dict) else data
                ui = data.get("ui") if isinstance(data.get("ui"), dict) else data

                self.prompt_edit.setPlainText(prompt_txt or "")
                self.output_entry.setText((ui.get("output_dir") if isinstance(ui, dict) else data.get("output_dir")) or "outputs")
                if "steps" in gen:
                    self.steps_spin.setValue(int(gen["steps"]))
                if "seed" in gen:
                    self.seed_entry.setText(str(gen["seed"]))
                if "frames" in gen:
                    self.frames_spin.setValue(int(gen["frames"]))
                if "audio_prompt_type" in gen:
                    idx = next(
                        (i for i in range(self.gen_mode_combo.count())
                         if self.gen_mode_combo.itemData(i) == gen["audio_prompt_type"]),
                        -1,
                    )
                    if idx >= 0:
                        self.gen_mode_combo.setCurrentIndex(idx)
                if "soundtrack" in gen:
                    self.soundtrack_edit.setText(gen.get("soundtrack", ""))
                if "audio_scale" in gen:
                    v = int(float(gen["audio_scale"]) * 100)
                    self.audio_strength_slider.setValue(v)
                    self.audio_strength_spin.setValue(v)
                if "repeat_generation" in gen:
                    self.repeat_gen_spin.setValue(max(1, min(25, int(gen["repeat_generation"]))))
                if "multi_prompts_gen_type" in gen:
                    self.prompt_lines_combo.setCurrentIndex(max(0, min(2, int(gen["multi_prompts_gen_type"]))))
            self.statusBar().showMessage("Config loaded.")
        except Exception as e:
            QMessageBox.critical(self, "Load failed", str(e))

    def _save_config(self):
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Config", "", "YAML (*.yaml *.yml);;JSON (*.json);;All (*.*)"
        )
        if not path:
            return
        try:
            data = {
                "version": 1,
                "ui": {"output_dir": self.output_entry.text().strip() or "outputs"},
                "prompt": {"text": self.prompt_edit.toPlainText()},
                "generation": {
                    "steps": self.steps_spin.value(),
                    "seed": self.seed_entry.text(),
                    "frames": self.frames_spin.value(),
                    "audio_prompt_type": self.gen_mode_combo.currentData() or "",
                    "soundtrack": self.soundtrack_edit.text().strip(),
                    "audio_scale": self.audio_strength_slider.value() / 100.0,
                    "repeat_generation": self.repeat_gen_spin.value(),
                    "multi_prompts_gen_type": self.prompt_lines_combo.currentIndex(),
                },
            }
            if str(path).lower().endswith((".yaml", ".yml")):
                mgr = ConfigManager(path)
                mgr.update_from_dict(data)
                mgr.save(path)
            else:
                # Legacy JSON export
                flat = {
                    "prompt": data["prompt"]["text"],
                    "output_dir": data["ui"]["output_dir"],
                    **data["generation"],
                }
                with open(path, "w", encoding="utf-8") as f:
                    json.dump(flat, f, indent=2)
            self.statusBar().showMessage("Config saved.")
        except Exception as e:
            QMessageBox.critical(self, "Save failed", str(e))


def main():
    setup_logging()  # Step 7: add file handler for logs/session_YYYYMMDD.log (DEBUG there)
    ensure_wgp()
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
