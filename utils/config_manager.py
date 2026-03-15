"""
ConfigManager: single source of truth for app configuration.

Backed by YAML via OmegaConf (already in requirements.txt).
Default file is `config.yaml` in the project root.
"""

from __future__ import annotations

import logging
import os
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, Optional

from omegaconf import OmegaConf

logger = logging.getLogger(__name__)

SCHEMA_VERSION = 1

DEFAULT_CONFIG: Dict[str, Any] = {
    "version": SCHEMA_VERSION,
    "ui": {
        "output_dir": "outputs",
        "window_geometry": "",
        "window_state": "",
    },
    "generation": {
        "steps": 30,
        "seed": "",
        "frames": 241,
        "audio_prompt_type": "",
        "soundtrack": "",
        "audio_scale": 1.0,
        "repeat_generation": 1,
        "multi_prompts_gen_type": 0,
    },
    "prompt": {
        "text": "",
    },
}


class ConfigManager:
    def __init__(self, path: Optional[str] = None):
        root = Path(__file__).resolve().parent.parent
        self.path = Path(path) if path else (root / "config.yaml")
        self._cfg: Dict[str, Any] = deepcopy(DEFAULT_CONFIG)

    def load(self, path: Optional[str] = None) -> Dict[str, Any]:
        p = Path(path) if path else self.path
        if not p.is_file():
            self._cfg = deepcopy(DEFAULT_CONFIG)
            return self._cfg
        try:
            loaded = OmegaConf.load(str(p))
            data = OmegaConf.to_container(loaded, resolve=True) or {}
            if not isinstance(data, dict):
                raise ValueError("Config root must be a mapping")
            merged = OmegaConf.merge(OmegaConf.create(deepcopy(DEFAULT_CONFIG)), OmegaConf.create(data))
            self._cfg = OmegaConf.to_container(merged, resolve=True)
            if isinstance(self._cfg, dict):
                self._cfg.setdefault("version", SCHEMA_VERSION)
            return self._cfg
        except Exception as e:
            logger.warning("Failed to load config %s: %s", p, e)
            self._cfg = deepcopy(DEFAULT_CONFIG)
            return self._cfg

    def save(self, path: Optional[str] = None) -> None:
        p = Path(path) if path else self.path
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            cfg = deepcopy(self._cfg)
            if isinstance(cfg, dict):
                cfg["version"] = int(cfg.get("version") or SCHEMA_VERSION)
            OmegaConf.save(config=OmegaConf.create(cfg), f=str(p))
        except Exception as e:
            logger.warning("Failed to save config %s: %s", p, e)
            raise

    def get(self) -> Dict[str, Any]:
        return self._cfg

    def update_from_dict(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        merged = OmegaConf.merge(OmegaConf.create(deepcopy(DEFAULT_CONFIG)), OmegaConf.create(self._cfg))
        merged = OmegaConf.merge(merged, OmegaConf.create(updates or {}))
        self._cfg = OmegaConf.to_container(merged, resolve=True)
        return self._cfg

