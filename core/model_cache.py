"""
Central model cache and VRAM cleanup. Delegates to ModelManager singleton.
"""
from core.model_manager import ModelManager

# Backward compatibility: clear_model_caches_and_vram used by main window
def clear_model_caches_and_vram():
    """Unload UI-side models (SD3, Qwen-TTS) and free CUDA cache to reduce OOM risk."""
    ModelManager.unload_all()
