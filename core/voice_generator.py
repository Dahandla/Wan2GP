"""
Voice generation worker (Qwen3-TTS) — runs in background thread.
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


class VoiceGenerationThread(QThread):
    """Background worker for text-to-speech using Qwen3-TTS."""

    finished = Signal(str)
    progress = Signal(str, int)
    error = Signal(str)

    def __init__(
        self,
        text: str,
        language: str,
        speaker: str,
        instruct: str,
        out_dir: str,
        mode: str = "custom",
        parent=None,
    ):
        super().__init__(parent)
        self.text = text or ""
        self.language = language or "Auto"
        self.speaker = speaker or "Vivian"
        self.instruct = instruct or ""
        self.out_dir = out_dir or "outputs/audio_voice"
        self.mode = mode or "custom"

    def run(self):
        try:
            if not self.text.strip():
                self.error.emit("Text for voice generation is empty.")
                return
            if sf is None:
                self.error.emit(
                    "The 'soundfile' package is required for saving audio (pip install soundfile)."
                )
                return

            try:
                import qwen_tts  # noqa: F401 — ensure lib available before ModelManager.load_tts
            except Exception as e:
                self.error.emit(f"Failed to import Qwen3-TTS library: {e}")
                return

            if self.isInterruptionRequested():
                return

            device = "cuda:0" if torch.cuda.is_available() else "cpu"
            if self.mode == "design":
                model_id = "Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign"
            else:
                model_id = "Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice"

            self.progress.emit("Loading Qwen3-TTS model…", 20)
            if self.isInterruptionRequested():
                return
            model = ModelManager.load_tts(model_id, device)

            if self.isInterruptionRequested():
                return

            self.progress.emit("Generating voice audio…", 60)
            if self.mode == "design":
                wavs, sr = model.generate_voice_design(
                    text=self.text,
                    language=self.language,
                    instruct=self.instruct,
                )
            else:
                wavs, sr = model.generate_custom_voice(
                    text=self.text,
                    language=self.language,
                    speaker=self.speaker,
                    instruct=self.instruct,
                )

            if self.isInterruptionRequested():
                return

            os.makedirs(self.out_dir, exist_ok=True)
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            out_path = os.path.join(self.out_dir, f"voice_{timestamp}.wav")
            sf.write(out_path, wavs[0], sr)

            if not self.isInterruptionRequested():
                self.progress.emit("Voice audio saved.", 100)
                self.finished.emit(out_path)

        except torch.cuda.OutOfMemoryError:
            if not self.isInterruptionRequested():
                self.error.emit("GPU out of memory during Qwen3-TTS inference.")
        except Exception:
            if not self.isInterruptionRequested():
                logger.exception("Voice generation failed")
                self.error.emit("Voice generation failed. See log for details.")
