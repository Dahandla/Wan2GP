"""
System utilities: wgp setup, temp file cleanup, dependency checks.
"""
import atexit
import logging
import os
import shutil
import sys

logger = logging.getLogger(__name__)

# Registry of temp task files for cleanup on exit
_temp_task_paths_registry = set()


def get_temp_task_paths_registry():
    """Return the set of registered temp task paths (for add/discard)."""
    return _temp_task_paths_registry


def cleanup_temp_task_files():
    """Remove registered temp task files (call on exit or close)."""
    for path in list(_temp_task_paths_registry):
        try:
            if os.path.isfile(path):
                os.unlink(path)
        except Exception as e:
            logger.warning("Could not remove temp task file %s: %s", path, e)
        _temp_task_paths_registry.discard(path)


def ensure_wgp():
    """Set up path/cwd and stub Gradio so wgp can be imported."""
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if root not in sys.path:
        sys.path.insert(0, root)
    if os.getcwd() != root:
        os.chdir(root)
    if "gradio" not in sys.modules:
        import gradio_stub  # noqa: F401
        sys.modules["gradio"] = gradio_stub
    if "gradio_rangeslider" not in sys.modules:
        m = type(sys)("gradio_rangeslider")
        m.RangeSlider = type("RangeSlider", (), {})
        sys.modules["gradio_rangeslider"] = m


def check_external_dependencies():
    """Return list of missing optional dependencies (ffmpeg, uv, ollama) for startup warning."""
    missing = []
    for name, cmd in [("ffmpeg", "ffmpeg"), ("uv", "uv"), ("ollama", "ollama")]:
        if shutil.which(cmd) is None:
            missing.append(name)
    return missing


# Register atexit so temp files are cleaned even on hard exit
atexit.register(cleanup_temp_task_files)
