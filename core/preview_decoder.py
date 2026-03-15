"""
Background video frame decoder for preview playback.
"""
import os

from PySide6.QtCore import QObject, Signal, Qt
from PySide6.QtGui import QImage

try:
    import cv2
except Exception:
    cv2 = None


class PreviewDecoderWorker(QObject):
    """Decodes video frames in a background thread and emits QImage to avoid UI stutter."""

    path_requested = Signal(str)
    release_requested = Signal()
    request_decode = Signal()
    frame_ready = Signal(QImage, int, int)  # image, frame_index, total_frames

    def __init__(self, parent=None):
        super().__init__(parent)
        self._cap = None
        self._path = None
        self.path_requested.connect(self.open_path, Qt.QueuedConnection)
        self.release_requested.connect(self.release, Qt.QueuedConnection)
        self.request_decode.connect(self.decode_next, Qt.QueuedConnection)

    def open_path(self, path: str):
        """Called in worker thread: open video at path (release previous if any)."""
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None
        self._path = path or ""
        if not self._path or not os.path.isfile(self._path) or cv2 is None:
            return
        self._cap = cv2.VideoCapture(self._path)
        if not self._cap.isOpened():
            self._cap = None

    def decode_next(self):
        """Called in worker thread: read one frame and emit frame_ready."""
        if self._cap is None or not self._cap.isOpened():
            return
        ok, frame = self._cap.read()
        if not ok or frame is None:
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = self._cap.read()
            if not ok or frame is None:
                return
        idx = int(self._cap.get(cv2.CAP_PROP_POS_FRAMES))
        total = int(self._cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w = rgb.shape[:2]
        bytes_per_line = w * 3
        qimg = QImage(rgb.data, w, h, bytes_per_line, QImage.Format_RGB888)
        self.frame_ready.emit(qimg.copy(), idx, total)

    def release(self):
        """Called in worker thread: release VideoCapture."""
        if self._cap is not None:
            try:
                self._cap.release()
            except Exception:
                pass
            self._cap = None
        self._path = None
