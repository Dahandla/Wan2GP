"""
ModelManager singleton — centralized GPU model lifecycle and VRAM control.
Load/unload SD3, Qwen TTS, and TTS clone models from one place to avoid duplication and fragmentation.
"""
import gc
import logging

import torch

logger = logging.getLogger(__name__)


class ModelManager:
    """Singleton: holds loaded models and provides load/unload API."""

    _sd3_pipeline = None
    _sd3_dtype = None

    _tts_model = None
    _tts_device = None
    _tts_model_id = None

    _tts_clone_model = None
    _tts_clone_device = None

    @classmethod
    def load_sd3(cls, model_id: str, inference_dtype):
        """Load or return cached SD3 pipeline. Caller must use the returned pipeline."""
        if (
            cls._sd3_pipeline is not None
            and cls._sd3_dtype is not None
            and cls._sd3_dtype == inference_dtype
        ):
            return cls._sd3_pipeline

        from diffusers import StableDiffusion3Pipeline, SD3Transformer2DModel
        from transformers import BitsAndBytesConfig, T5EncoderModel

        try:
            nf4_config = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=inference_dtype,
            )
            model_nf4 = SD3Transformer2DModel.from_pretrained(
                model_id,
                subfolder="transformer",
                quantization_config=nf4_config,
                torch_dtype=inference_dtype,
            )
            t5_nf4 = T5EncoderModel.from_pretrained(
                "diffusers/t5-nf4",
                torch_dtype=inference_dtype,
            )
            pipeline = StableDiffusion3Pipeline.from_pretrained(
                model_id,
                transformer=model_nf4,
                text_encoder_3=t5_nf4,
                torch_dtype=inference_dtype,
            )
        except Exception:
            pipeline = StableDiffusion3Pipeline.from_pretrained(
                model_id,
                torch_dtype=inference_dtype,
            )

        pipeline.enable_model_cpu_offload()
        cls._sd3_pipeline = pipeline
        cls._sd3_dtype = inference_dtype
        return pipeline

    @classmethod
    def load_tts(cls, model_id: str, device: str):
        """Load or return cached Qwen TTS model (CustomVoice or VoiceDesign)."""
        if (
            cls._tts_model is not None
            and cls._tts_device == device
            and cls._tts_model_id == model_id
        ):
            return cls._tts_model

        from qwen_tts import Qwen3TTSModel

        if device.startswith("cuda"):
            model = Qwen3TTSModel.from_pretrained(model_id, device_map=device)
        else:
            model = Qwen3TTSModel.from_pretrained(model_id, device_map="cpu")

        cls._tts_model = model
        cls._tts_device = device
        cls._tts_model_id = model_id
        return model

    @classmethod
    def load_tts_clone(cls, device: str):
        """Load or return cached Qwen TTS Base model (voice clone)."""
        if cls._tts_clone_model is not None and cls._tts_clone_device == device:
            return cls._tts_clone_model

        from qwen_tts import Qwen3TTSModel

        model_id = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
        if device.startswith("cuda"):
            model = Qwen3TTSModel.from_pretrained(model_id, device_map=device)
        else:
            model = Qwen3TTSModel.from_pretrained(model_id, device_map="cpu")

        cls._tts_clone_model = model
        cls._tts_clone_device = device
        return model

    @classmethod
    def unload_all(cls):
        """Unload all models and free CUDA cache."""
        cls._sd3_pipeline = None
        cls._sd3_dtype = None
        cls._tts_model = None
        cls._tts_device = None
        cls._tts_model_id = None
        cls._tts_clone_model = None
        cls._tts_clone_device = None
        gc.collect()
        if torch.cuda.is_available():
            try:
                torch.cuda.empty_cache()
                torch.cuda.ipc_collect()
            except Exception as e:
                logger.warning("torch.cuda cache cleanup failed: %s", e)
