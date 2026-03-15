"""
Music generation worker (ACE-Step API) — runs in background thread.
"""
import json
import os
import re
import time
import logging

from PySide6.QtCore import QThread, Signal

logger = logging.getLogger(__name__)

try:
    import requests
except Exception:
    requests = None

ACESTEP_API_URL = os.environ.get("ACESTEP_API_URL", "http://127.0.0.1:8001")
_acestep_proc = None


def ensure_acestep_api_started():
    """Start ACE-Step API server via uv if not already running. Returns True if running or started."""
    global _acestep_proc
    try:
        if _acestep_proc is not None and _acestep_proc.poll() is None:
            return True
    except Exception as e:
        logger.debug("Checking acestep process: %s", e)

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    acestep_dir = os.path.join(root, "ACE-Step-1.5")
    if not os.path.isdir(acestep_dir):
        return False

    try:
        import subprocess
        _acestep_proc = subprocess.Popen(
            ["uv", "run", "acestep-api"],
            cwd=acestep_dir,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except Exception as e:
        logger.warning("Could not start ACE-Step API: %s", e)
        _acestep_proc = None
        return False


def terminate_acestep_api():
    """Terminate the ACE-Step API subprocess if running (e.g. on app exit)."""
    global _acestep_proc
    if _acestep_proc is not None and _acestep_proc.poll() is None:
        try:
            _acestep_proc.terminate()
            _acestep_proc.wait(timeout=2)
        except Exception as e:
            logger.warning("Terminating ACE-Step process: %s", e)
        _acestep_proc = None


class MusicGenerationThread(QThread):
    """Music generator using local ACE-Step API (no Gradio)."""

    finished = Signal(str)
    progress = Signal(str, int)
    error = Signal(str)

    def __init__(self, description: str, duration_sec: int, out_dir: str, parent=None):
        super().__init__(parent)
        self.description = description or ""
        self.duration_sec = max(1, int(duration_sec or 10))
        self.out_dir = out_dir or "outputs/music"

    def run(self):
        try:
            if requests is None:
                self.error.emit(
                    "Generating music via ACE-Step requires the 'requests' package (pip install requests)."
                )
                return

            base_url = (ACESTEP_API_URL or "").rstrip("/")
            if not base_url:
                self.error.emit("ACESTEP_API_URL is not configured.")
                return

            prompt = self.description.strip() or "cinematic instrumental background music"
            self.progress.emit("Submitting ACE-Step music task…", 20)

            payload = {
                "prompt": prompt,
                "audio_duration": float(self.duration_sec),
                "audio_format": "wav",
                "thinking": True,
                "sample_mode": False,
                "use_format": True,
                "task_type": "text2music",
                "use_random_seed": True,
            }

            def _submit_task():
                return requests.post(
                    f"{base_url}/release_task",
                    json=payload,
                    timeout=60,
                )

            try:
                resp = _submit_task()
            except Exception:
                self.progress.emit("Starting ACE-Step music server…", 30)
                if not ensure_acestep_api_started():
                    self.error.emit(
                        "Could not start ACE-Step API automatically. "
                        "Ensure 'uv' is installed and ACE-Step-1.5 is next to Wan2GP."
                    )
                    return

                resp = None
                last_error = None
                for _ in range(120):
                    if self.isInterruptionRequested():
                        return
                    time.sleep(5.0)
                    try:
                        resp = _submit_task()
                        break
                    except Exception as e2:
                        last_error = e2
                        continue

                if resp is None:
                    self.error.emit(
                        f"ACE-Step API did not become ready in time: {last_error}"
                    )
                    return

            if resp.status_code != 200:
                self.error.emit(f"ACE-Step /release_task failed: HTTP {resp.status_code}")
                return

            try:
                data = resp.json()
            except Exception as e:
                self.error.emit(f"Invalid JSON from ACE-Step /release_task: {e}")
                return

            if data.get("code") != 200:
                self.error.emit(f"ACE-Step error: {data.get('error') or data}")
                return

            task_info = data.get("data") or {}
            task_id = task_info.get("task_id")
            if not task_id:
                self.error.emit(f"ACE-Step did not return task_id: {task_info}")
                return

            self.progress.emit("Waiting for ACE-Step music result…", 50)
            audio_url = None

            for _ in range(300):
                if self.isInterruptionRequested():
                    try:
                        requests.post(
                            f"{base_url}/cancel_task",
                            json={"task_id": task_id},
                            timeout=5,
                        )
                    except Exception:
                        pass
                    return
                time.sleep(2.0)
                try:
                    q_resp = requests.post(
                        f"{base_url}/query_result",
                        json={"task_id_list": [task_id]},
                        timeout=30,
                    )
                except Exception as e:
                    self.error.emit(f"ACE-Step /query_result failed: {e}")
                    return

                if q_resp.status_code != 200:
                    continue
                try:
                    q_data = q_resp.json()
                except Exception:
                    continue
                if q_data.get("code") != 200:
                    continue
                items = q_data.get("data") or []
                if not items:
                    continue
                item = items[0]
                status = item.get("status", 0)
                if status == 0:
                    continue
                if status == 2:
                    self.error.emit("ACE-Step reported task failure.")
                    return
                result_str = item.get("result") or ""
                try:
                    parsed = json.loads(result_str)
                    if isinstance(parsed, list) and parsed:
                        file_path = parsed[0].get("file")
                        if file_path:
                            if file_path.startswith("http"):
                                audio_url = file_path
                            else:
                                audio_url = f"{base_url}{file_path}"
                except Exception:
                    pass
                break

            if not audio_url:
                self.error.emit("ACE-Step task completed but no audio URL was found.")
                return

            self.progress.emit("Downloading ACE-Step audio…", 80)
            try:
                audio_resp = requests.get(audio_url, timeout=120)
            except Exception as e:
                self.error.emit(f"Failed to download audio from ACE-Step: {e}")
                return

            if audio_resp.status_code != 200:
                self.error.emit(f"Downloading audio failed: HTTP {audio_resp.status_code}")
                return

            os.makedirs(self.out_dir, exist_ok=True)
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            safe_desc = re.sub(r"[^a-zA-Z0-9]+", "_", self.description.strip())[:32] or "music"
            out_path = os.path.join(self.out_dir, f"{safe_desc}_{timestamp}.wav")

            try:
                with open(out_path, "wb") as f:
                    f.write(audio_resp.content)
            except Exception:
                logger.exception("Failed to save ACE-Step audio")
                self.error.emit("Failed to save music file. See log for details.")
                return

            if not self.isInterruptionRequested():
                self.progress.emit("Music track saved.", 100)
                self.finished.emit(out_path)

        except Exception:
            if not self.isInterruptionRequested():
                logger.exception("Music generation failed")
                self.error.emit("Music generation failed. See log for details.")
