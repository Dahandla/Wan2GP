#!/usr/bin/env python3
"""
Wan2GP Standalone — video processing without Gradio or web UI.

Use this entry point for:
  - CLI-only queue/settings processing (no browser, no Gradio dependency)
  - Same LTX Video, LTX 2, LoRAs, and pipeline as wgp.py

Examples:
  python wgp_standalone.py --process queue.zip
  python wgp_standalone.py --process settings.json --output-dir ./out
  python wgp_standalone.py --process queue.zip --dry-run
  python wgp_standalone.py --tui   # terminal UI (pip install textual)
  python wgp_standalone.py --gui   # simple desktop GUI (tkinter, built-in)

Gradio is not required when using this script; a stub replaces it for CLI/TUI.
Same models (LTX Video, LTX 2, LoRAs) and pipeline as wgp.py.
"""

import os
import sys

# Project root on path (same as wgp.py)
_wgp_root = os.path.dirname(os.path.abspath(__file__))
if _wgp_root not in sys.path:
    sys.path.insert(0, _wgp_root)
os.chdir(_wgp_root)

# Stub Gradio before any wgp import so we never load the real Gradio
import gradio_stub  # noqa: E402
sys.modules["gradio"] = gradio_stub

# Optional: stub gradio_rangeslider if present (wgp uses it optionally)
class _RangeSliderStub:
    pass
if "gradio_rangeslider" not in sys.modules:
    sys.modules["gradio_rangeslider"] = type(sys)("gradio_rangeslider")
    sys.modules["gradio_rangeslider"].RangeSlider = _RangeSliderStub


def main():
    import wgp

    result = wgp.run_cli_process()
    if result is not None:
        sys.exit(0 if result else 1)

    if getattr(wgp.args, "tui", False):
        try:
            from wgp_standalone_tui import run_tui
            run_tui()
        except ImportError as e:
            print("TUI requires: pip install textual")
            print(f"Import error: {e}")
            sys.exit(1)
        return

    if getattr(wgp.args, "gui", False):
        try:
            from wgp_standalone_gui import run_gui
            run_gui()
        except ImportError as e:
            print(f"GUI import error: {e}")
            sys.exit(1)
        return

    print("Wan2GP Standalone — no web, no Gradio.")
    print()
    print("Usage:")
    print("  python wgp_standalone.py --process <queue.zip|settings.json> [--output-dir DIR] [--dry-run]")
    print("  python wgp_standalone.py --tui   # terminal UI (requires: pip install textual)")
    print("  python wgp_standalone.py --gui   # simple desktop GUI (tkinter)")
    print()
    print("Options (same as wgp.py):")
    print("  --process FILE     Process queue (ZIP) or settings (JSON); no server.")
    print("  --output-dir DIR   Override output directory.")
    print("  --dry-run          Validate tasks only, no generation.")
    print("  --loras DIR        LoRA root (default: loras).")
    print("  --lora-dir-ltxv DIR  LTX Video LoRAs (default: loras/ltxv).")
    sys.exit(0)


if __name__ == "__main__":
    main()
