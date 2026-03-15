"""
Ollama agent worker — runs in background thread.
"""
import logging

from PySide6.QtCore import QThread, Signal

logger = logging.getLogger(__name__)

try:
    import requests
except Exception:
    requests = None


class OllamaAgentThread(QThread):
    """Background thread to call Ollama /api/chat. Supports vision via optional images (base64 list)."""

    response = Signal(str)
    error = Signal(str)

    def __init__(self, base_url: str, model: str, messages: list, images: list = None, parent=None):
        super().__init__(parent)
        self.base_url = (base_url or "http://localhost:11434").rstrip("/")
        self.model = model or "qwen3.5:2b"
        self.messages = list(messages) if messages else []
        self.images = list(images) if images else []

    def run(self):
        if requests is None:
            self.error.emit("The 'requests' package is required for the Agent (pip install requests).")
            return
        url = f"{self.base_url}/api/chat"
        payload = {"model": self.model, "messages": self.messages, "stream": False}
        if self.images and self.messages:
            last = self.messages[-1]
            if last.get("role") == "user":
                payload["messages"] = self.messages[:-1] + [{**last, "images": self.images}]
        try:
            r = requests.post(url, json=payload, timeout=120)
            r.raise_for_status()
            data = r.json()
            msg = data.get("message") or {}
            content = msg.get("content") or ""
            self.response.emit(content)
        except requests.exceptions.ConnectionError:
            self.error.emit("Cannot connect to Ollama. Is it running? (e.g. ollama serve)")
        except requests.exceptions.Timeout:
            self.error.emit("Ollama request timed out.")
        except Exception:
            logger.exception("Ollama agent request failed")
            self.error.emit("Agent request failed. See log for details.")
