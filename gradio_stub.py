"""
Stub for Gradio when running in standalone/CLI mode without the web UI.
Allows wgp core (validate_settings, generate_video, etc.) to run without importing gradio.
"""


def _noop(*args, **kwargs):
    pass


def _info(msg):
    if msg:
        print(f"[Info] {msg}")


def _warning(msg):
    if msg:
        print(f"[Warning] {msg}")


def _update(**kwargs):
    """Gradio component update - return a dict so UI code doesn't break."""
    return kwargs if kwargs else {}


class Error(Exception):
    """Stub for gr.Error so 'raise gr.Error(msg)' works in CLI."""
    pass


class EventData:
    """Stub for gr.EventData."""
    def __init__(self, target=None):
        self.target = target


class _Component:
    """Dummy component - accepts any args/kwargs for UI components we never render."""
    def __init__(self, *args, **kwargs):
        pass

    @staticmethod
    def update(**kwargs):
        return kwargs if kwargs else {}


class components:
    """Namespace shim for gr.components.Component type hints."""

    Component = _Component


# Components used by shared.gradio and wgp - must be present for imports to succeed
State = _Component
Tab = _Component
Tabs = _Component
Accordion = _Component
HTML = _Component
Gallery = _Component
Button = _Component
Row = _Component
Column = _Component
UploadButton = _Component
Files = _Component
Progress = _Component


class SelectData:
    """Stub for gr.SelectData (e.g. in type hints)."""
    def __init__(self, index=None, value=None, selected=None):
        self.index = index
        self.value = value
        self.selected = selected


class Blocks:
    """Stub for gr.Blocks - context manager that does nothing."""
    def __init__(self, *args, **kwargs):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def launch(self, *args, **kwargs):
        pass


# API used by validate_settings and other core paths
Info = _info
Warning = _warning
update = _update
