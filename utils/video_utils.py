"""
Video utilities: extract audio, frame/thumbnail conversion for preview.
"""
import os
import subprocess

try:
    import cv2
    import numpy as np
except Exception:
    cv2 = None
    np = None

try:
    from PySide6.QtGui import QImage, QPixmap
except Exception:
    QImage = None
    QPixmap = None


def frame_to_pixmap(bgr_frame, max_size=(640, 360)):
    """Convert OpenCV BGR frame to QPixmap, optionally scaled."""
    if bgr_frame is None or (cv2 is None or np is None) or (QImage is None or QPixmap is None):
        return None
    frame = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
    h, w = frame.shape[:2]
    if max_size and (w > max_size[0] or h > max_size[1]):
        scale = min(max_size[0] / w, max_size[1] / h)
        nw, nh = int(w * scale), int(h * scale)
        frame = cv2.resize(frame, (nw, nh), interpolation=cv2.INTER_AREA)
        h, w = nh, nw
    bytes_per_line = w * 3
    qimg = QImage(frame.data, w, h, bytes_per_line, QImage.Format_RGB888)
    return QPixmap.fromImage(qimg).copy()


def load_thumbnail(path, max_size=(320, 180)):
    """Load thumbnail from image or first frame of video. Returns QPixmap or None."""
    if not path or not os.path.isfile(path):
        return None
    path_lower = path.lower()
    if path_lower.endswith((".png", ".jpg", ".jpeg", ".webp", ".bmp")):
        if cv2 is None or np is None:
            return None
        img = cv2.imread(path)
        if img is None:
            return None
        return frame_to_pixmap(img, max_size)
    if path_lower.endswith((".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v")):
        if cv2 is None or np is None:
            return None
        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            return None
        ok, frame = cap.read()
        cap.release()
        if not ok or frame is None:
            return None
        return frame_to_pixmap(frame, max_size)
    return None


def extract_audio_from_video(video_path, out_wav_path, timeout=60):
    """Extract audio track from video to WAV using ffmpeg. Returns out_wav_path on success, None otherwise."""
    if not video_path or not os.path.isfile(video_path):
        return None
    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", video_path,
                "-vn", "-acodec", "pcm_s16le", "-ar", "44100", "-ac", "1",
                out_wav_path,
            ],
            check=True,
            capture_output=True,
            timeout=timeout,
        )
        return out_wav_path if os.path.isfile(out_wav_path) else None
    except (subprocess.CalledProcessError, FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None
