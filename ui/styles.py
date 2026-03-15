"""
Theme and stylesheet for Wan2GP Pro UI.
"""
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

# Dark theme (aligned with original)
DARK_BG = "#0d1321"
DARK_FRAME = "#151d2e"
DARK_ENTRY = "#1e2a3d"
DARK_ACCENT = "#3b82f6"
DARK_FG = "#e2e8f0"
DARK_LABEL_FG = "#94a3b8"

STYLESHEET = f"""
QMainWindow, QWidget {{
    background-color: {DARK_BG};
}}
QGroupBox {{
    font-weight: bold;
    color: {DARK_LABEL_FG};
    border: 1px solid #334155;
    border-radius: 6px;
    margin-top: 8px;
    padding-top: 8px;
}}
QGroupBox::title {{
    subcontrol-origin: margin;
    left: 10px;
    padding: 0 4px;
}}
QComboBox, QLineEdit, QSpinBox, QTextEdit, QListWidget {{
    background-color: {DARK_ENTRY};
    color: {DARK_FG};
    border: 1px solid #334155;
    border-radius: 4px;
    padding: 4px;
    min-height: 20px;
}}
QPushButton {{
    background-color: {DARK_ENTRY};
    color: {DARK_FG};
    border: 1px solid #334155;
    border-radius: 4px;
    padding: 6px 12px;
}}
QPushButton:hover {{
    background-color: {DARK_ACCENT};
}}
QPushButton:pressed {{
    background-color: #1d4ed8;
}}
QPushButton:disabled {{
    background-color: #1a2332;
    color: #64748b;
}}
QLabel {{
    color: {DARK_LABEL_FG};
}}
QProgressBar {{
    background-color: {DARK_ENTRY};
    border: none;
    border-radius: 4px;
    text-align: center;
}}
QProgressBar::chunk {{
    background-color: {DARK_ACCENT};
    border-radius: 4px;
}}
QScrollArea {{
    border: none;
    background-color: transparent;
}}
QTabWidget::pane {{
    border: 1px solid #334155;
    border-radius: 4px;
    top: -1px;
}}
QTabBar::tab {{
    background-color: {DARK_FRAME};
    color: {DARK_LABEL_FG};
    padding: 8px 16px;
}}
QTabBar::tab:selected {{
    background-color: {DARK_ENTRY};
    color: {DARK_FG};
}}
QDockWidget {{
    font-weight: bold;
    color: {DARK_LABEL_FG};
}}
QDockWidget::title {{
    background-color: {DARK_FRAME};
    padding: 6px;
}}
"""


def load_stylesheet():
    """Load stylesheet from theme.qss next to project root if present, else use built-in."""
    root = Path(__file__).resolve().parent.parent
    qss_path = root / "theme.qss"
    if qss_path.is_file():
        try:
            return qss_path.read_text(encoding="utf-8")
        except Exception as e:
            logger.warning("Could not read theme.qss: %s", e)
    return STYLESHEET
