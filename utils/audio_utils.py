"""
Audio utilities: mix WAV files, image-to-base64 for LLM vision.
"""
import base64
import logging
import os
from io import BytesIO

logger = logging.getLogger(__name__)

try:
    from PIL import Image
except Exception:
    Image = None

try:
    import soundfile as sf
    import numpy as np
except Exception:
    sf = None
    np = None


def mix_audio_files(file_paths, out_path, normalize=True):
    """Mix multiple WAV files into one. Pads shorter tracks to max length; resamples to first file's sample rate."""
    if not file_paths or not out_path:
        return None
    if sf is None or np is None:
        return None
    datas = []
    sr_ref = None
    for p in file_paths:
        p = (p or "").strip()
        if not p or not os.path.isfile(p):
            continue
        try:
            d, s = sf.read(p)
            if d.ndim > 1:
                d = d.mean(axis=1)
            datas.append((d, s))
            sr_ref = sr_ref or s
        except Exception:
            continue
    if not datas or sr_ref is None:
        return None
    max_len = max(int(round(len(d) * sr_ref / s)) for d, s in datas)
    mixed = np.zeros(max_len, dtype=np.float64)
    for d, s in datas:
        target_len = int(round(len(d) * sr_ref / s))
        target_len = min(target_len, max_len)
        if target_len <= 0:
            continue
        if len(d) == target_len:
            mixed[:target_len] += d.astype(np.float64)
        else:
            mixed[:target_len] += np.interp(
                np.linspace(0, len(d) - 1, target_len), np.arange(len(d)), d.astype(np.float64)
            )
    if normalize and np.max(np.abs(mixed)) > 1e-8:
        mixed = mixed / np.max(np.abs(mixed)) * 0.95
    try:
        out_dir = os.path.dirname(out_path)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        sf.write(out_path, mixed.astype(np.float32), sr_ref)
        return out_path
    except Exception:
        return None


def image_path_to_base64(path, max_size=512, quality=80):
    """Load image, resize/compress for LLM vision, return base64 string for Ollama /api/chat images array."""
    path = (path or "").strip()
    if not path or not os.path.isfile(path):
        return None
    try:
        if Image is not None:
            with Image.open(path) as img:
                img = img.convert("RGB")
                thumb_resample = getattr(Image, "Resampling", None)
                resample = thumb_resample.LANCZOS if thumb_resample else getattr(Image, "LANCZOS", 1)
                img.thumbnail((max_size, max_size), resample)
                buffer = BytesIO()
                img.save(buffer, format="JPEG", quality=quality)
                raw = buffer.getvalue()
        else:
            with open(path, "rb") as f:
                raw = f.read()
        return base64.b64encode(raw).decode("ascii")
    except Exception as e:
        logger.warning("Failed to encode image to base64 %s: %s", path, e)
        return None
