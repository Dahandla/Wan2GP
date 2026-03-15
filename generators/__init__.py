"""
Generator registry: plugin-style list of image, voice, and music backends (Step 6).

To add a new generator:
  1. Implement the thread class in core/ (e.g. core.flux_generator.FluxGenerationThread).
  2. Append to GENERATOR_REGISTRY["image"] (or "voice" / "music") with id, name, thread_class.
  3. UI dropdowns are built from this registry; run handlers use get_*_generator_by_id() to get the class.
"""
from __future__ import annotations

from typing import Any, Dict, List

# Import thread classes from core so registry is the single place that ties "id" -> implementation
from core.image_generator import ImageGenerationThread, RunPodImageGenerationThread
from core.voice_generator import VoiceGenerationThread
from core.voice_clone_generator import VoiceCloneGenerationThread
from core.music_generator import MusicGenerationThread

# Each entry: id (key for code), name (display in UI), thread_class, and optional extra (e.g. modes)
GENERATOR_REGISTRY: Dict[str, List[Dict[str, Any]]] = {
    "image": [
        {
            "id": "sd3",
            "name": "SD 3.5 Turbo",
            "thread_class": ImageGenerationThread,
        },
        {
            "id": "runpod",
            "name": "RunPod (Qwen T2I)",
            "thread_class": RunPodImageGenerationThread,
        },
    ],
    "voice": [
        {
            "id": "qwen",
            "name": "Qwen3-TTS",
            "thread_class": VoiceGenerationThread,
            "modes": [
                {"id": "custom", "name": "Custom voice (1.7B)"},
                {"id": "design", "name": "Voice design (1.7B)"},
            ],
        },
    ],
    "voice_clone": [
        {
            "id": "qwen_clone",
            "name": "Qwen3-TTS Voice Clone",
            "thread_class": VoiceCloneGenerationThread,
        },
    ],
    "music": [
        {
            "id": "acestep",
            "name": "ACE-Step",
            "thread_class": MusicGenerationThread,
        },
    ],
}


def get_image_generators() -> List[Dict[str, Any]]:
    """Return list of registered image generators for UI dropdown."""
    return list(GENERATOR_REGISTRY.get("image", []))


def get_voice_generators() -> List[Dict[str, Any]]:
    """Return list of registered voice generators (each may have modes)."""
    return list(GENERATOR_REGISTRY.get("voice", []))


def get_music_generators() -> List[Dict[str, Any]]:
    """Return list of registered music generators for UI dropdown."""
    return list(GENERATOR_REGISTRY.get("music", []))


def get_voice_clone_generators() -> List[Dict[str, Any]]:
    """Return list of registered voice-clone generators."""
    return list(GENERATOR_REGISTRY.get("voice_clone", []))


def get_image_generator_by_id(gen_id: str) -> Dict[str, Any] | None:
    """Return the image generator entry for the given id, or None."""
    for g in get_image_generators():
        if g.get("id") == gen_id:
            return g
    return None


def get_voice_generator_by_id(gen_id: str) -> Dict[str, Any] | None:
    for g in get_voice_generators():
        if g.get("id") == gen_id:
            return g
    return None


def get_music_generator_by_id(gen_id: str) -> Dict[str, Any] | None:
    for g in get_music_generators():
        if g.get("id") == gen_id:
            return g
    return None
