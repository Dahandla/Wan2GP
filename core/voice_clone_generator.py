"""
Voice clone generation worker (Qwen3-TTS Base) — runs in background thread.
"""
import os
import time
import logging

import torch
from PySide6.QtCore import QThread, Signal

from core.model_manager import ModelManager

logger = logging.getLogger(__name__)

try:
    import soundfile as sf
except Exception:
    sf = None


class VoiceCloneGenerationThread(QThread):
    """Background worker for voice cloning using Qwen3-TTS-12Hz-1.7B-Base."""

    finished = Signal(str)
    progress = Signal(str, int)
    error = Signal(str)

    def __init__(
        self,
        ref_audio: str,
        ref_text: str,
        text: str,
        language: str,
        x_vector_only: bool,
        out_dir: str,
        parent=None,
    ):
        super().__init__(parent)
        self.ref_audio = (ref_audio or "").strip()
        self.ref_text = (ref_text or "").strip()
        self.text = (text or "").strip()
        self.language = language or "English"
        self.x_vector_only = bool(x_vector_only)
        self.out_dir = out_dir or "outputs/audio_voice_clone"

    def run(self):
        try:
            if not self.ref_audio:
                self.error.emit("Reference audio path is required for voice cloning.")
                return
            if not self.x_vector_only and not self.ref_text.strip():
                self.error.emit(
                    "Reference transcript (ref_text) is required unless X-vector only mode is checked."
                )
                return
            if not self.text.strip():
                self.error.emit("Text to synthesize is empty.")
                return
            if sf is None:
                self.error.emit("The 'soundfile' package is required (pip install soundfile).")
                return

            try:
                from qwen_tts import Qwen3TTSModel
            except Exception as e:
                self.error.emit(f"Failed to import Qwen3-TTS library: {e}")
                return

            if self.isInterruptionRequested():
                return

            device = "cuda:0" if torch.cuda.is_available() else "cpu"

            self.progress.emit("Loading Qwen3-TTS Base (voice clone) model…", 15)
            if self.isInterruptionRequested():
                return
            model = ModelManager.load_tts_clone(device)

            if self.isInterruptionRequested():
                return

            self.progress.emit("Building voice clone prompt from reference…", 40)
            prompt_items = model.create_voice_clone_prompt(
                ref_audio=self.ref_audio,
                ref_text=self.ref_text if not self.x_vector_only else "",
                x_vector_only_mode=self.x_vector_only,
            )

            if self.isInterruptionRequested():
                return

            self.progress.emit("Generating speech with cloned voice…", 70)
            wavs, sr = model.generate_voice_clone(
                text=self.text,
                language=self.language,
                voice_clone_prompt=prompt_items,
            )

            if self.isInterruptionRequested():
                return

            os.makedirs(self.out_dir, exist_ok=True)
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            out_path = os.path.join(self.out_dir, f"voice_clone_{timestamp}.wav")
            sf.write(out_path, wavs[0], sr)

            if not self.isInterruptionRequested():
                self.progress.emit("Voice clone audio saved.", 100)
                self.finished.emit(out_path)

        except torch.cuda.OutOfMemoryError:
            if not self.isInterruptionRequested():
                self.error.emit("GPU out of memory during Qwen3-TTS voice clone.")
        except Exception:
            if not self.isInterruptionRequested():
                logger.exception("Voice clone generation failed")
                self.error.emit("Voice clone failed. See log for details.")
