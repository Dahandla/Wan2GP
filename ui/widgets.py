"""
Reusable UI widgets: preview, thumbnail hover, log signal.
"""
import os

from PySide6.QtWidgets import QLabel
from PySide6.QtCore import QObject, Signal, QTimer, QEvent, QPoint, Qt

from ui.styles import DARK_ENTRY, DARK_LABEL_FG
from utils import video_utils

try:
    import cv2
except Exception:
    cv2 = None

try:
    from PIL import Image as PILImage
    import numpy as np
except Exception:
    PILImage = None
    np = None


class ThumbnailHoverFilter(QObject):
    """Event filter: show thumbnail popup when hovering over a widget that has an associated path."""

    def __init__(self, get_path_callback, parent_widget):
        super().__init__(parent_widget)
        self.get_path = get_path_callback
        self.parent_widget = parent_widget
        self.popup = None
        self.timer = QTimer()
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._show_popup)

    def _show_popup(self):
        path = self.get_path() if self.get_path else None
        path = (path or "").strip()
        if not path or not os.path.isfile(path):
            return
        pix = video_utils.load_thumbnail(path, max_size=(400, 240))
        if pix is None or pix.isNull():
            return
        if self.popup is None:
            self.popup = QLabel()
            self.popup.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint)
            self.popup.setStyleSheet(f"background: {DARK_ENTRY}; border: 1px solid #334155;")
            self.popup.setScaledContents(False)
        self.popup.setPixmap(pix)
        self.popup.resize(pix.size())
        pos = self.parent_widget.mapToGlobal(QPoint(0, self.parent_widget.height() + 2))
        self.popup.move(pos)
        self.popup.show()

    def _hide_popup(self):
        self.timer.stop()
        if self.popup:
            self.popup.hide()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Enter:
            self.timer.start(400)
            return False
        if event.type() == QEvent.Leave:
            self._hide_popup()
            return False
        return super().eventFilter(obj, event)


class PreviewWidget(QLabel):
    """Preview area for generated video first frame or playback."""

    def __init__(self):
        super().__init__()
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet(f"background-color: black; color: {DARK_LABEL_FG};")
        self.setMinimumSize(320, 180)
        self.setText("Preview will appear here when a run starts.")

    def set_image_from_path(self, path):
        if not path or not os.path.isfile(path):
            return
        if cv2 is None or PILImage is None or np is None:
            self.setText("Preview needs opencv-python + pillow.")
            return
        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            self.setText("Could not open video.")
            return
        ok, frame = cap.read()
        cap.release()
        if not ok or frame is None:
            self.setText("Could not read frame.")
            return
        self.set_frame_bgr(frame)

    def set_frame_bgr(self, bgr_frame):
        """Display an OpenCV BGR frame (e.g. during playback)."""
        if bgr_frame is None or (cv2 is None or np is None):
            return
        pix = video_utils.frame_to_pixmap(bgr_frame, max_size=None)
        if pix is None or pix.isNull():
            return
        self.setPixmap(
            pix.scaled(
                self.size(),
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
        )

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.pixmap() and not self.pixmap().isNull():
            self.setPixmap(
                self.pixmap().scaled(
                    self.size(),
                    Qt.KeepAspectRatio,
                    Qt.SmoothTransformation,
                )
            )


class LogSignal(QObject):
    """Central signal object for log/progress/finished from workers."""
    append = Signal(str)
    progress = Signal(object, object, str)
    finished = Signal(int)
