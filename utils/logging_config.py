"""
Step 7: File logging for Wan2GP Pro UI.
Writes to logs/session_YYYYMMDD.log with RotatingFileHandler so debugging is traceable.
"""
from __future__ import annotations

import logging
import os
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path


def setup_logging(
    log_dir: str | Path | None = None,
    base_name: str = "session",
    max_bytes: int = 5 * 1024 * 1024,
    backup_count: int = 3,
    level: int = logging.DEBUG,
) -> None:
    """
    Add a RotatingFileHandler to the root logger.
    Log file: log_dir/session_YYYYMMDD.log (one file per day; rotates when it exceeds max_bytes).
    """
    if log_dir is None:
        root = Path(__file__).resolve().parent.parent
        log_dir = root / "logs"
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)

    date_suffix = datetime.now().strftime("%Y%m%d")
    log_file = log_dir / f"{base_name}_{date_suffix}.log"

    root_logger = logging.getLogger()
    root_logger.setLevel(min(level, root_logger.level))

    try:
        handler = RotatingFileHandler(
            str(log_file),
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
    except OSError:
        # e.g. read-only filesystem
        return

    handler.setLevel(level)
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)
    root_logger.addHandler(handler)
