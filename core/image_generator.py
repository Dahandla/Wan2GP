"""
Image generation worker (SD 3.5 Turbo) — runs in background thread.
Uses ModelManager for centralized VRAM control.

Also provides RunPodImageGenerationThread for online image generation via RunPod
(qwen-image-t2i-lora endpoint).
"""
import base64
import io
import logging
import time
from urllib.parse import urlencode

import torch
from PySide6.QtCore import QThread, Signal

from core.model_manager import ModelManager

logger = logging.getLogger(__name__)

try:
    from PIL import Image as PILImage
except Exception:
    PILImage = None

try:
    import requests
except Exception:
    requests = None

# RunPod endpoints from runpodimage.txt
RUNPOD_T2I_ENDPOINT = "qwen-image-t2i-lora"
RUNPOD_EDIT_ENDPOINT = "qwen-image-edit-2511"
RUNPOD_BASE = "https://api.runpod.ai/v2"


def _default_comfyui_flux_workflow(prompt: str, seed: int = -1, width: int = 512, height: int = 512):
    """Default FLUX-style ComfyUI workflow for RunPod Serverless (worker-comfyui). Injects prompt and seed."""
    import random
    if seed < 0:
        seed = random.randint(0, 2**32 - 1)
    return {
        "6": {
            "inputs": {"text": str(prompt), "clip": ["30", 1]},
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "CLIP Text Encode (Positive Prompt)"},
        },
        "8": {
            "inputs": {"samples": ["31", 0], "vae": ["30", 2]},
            "class_type": "VAEDecode",
            "_meta": {"title": "VAE Decode"},
        },
        "9": {
            "inputs": {"filename_prefix": "ComfyUI", "images": ["8", 0]},
            "class_type": "SaveImage",
            "_meta": {"title": "Save Image"},
        },
        "27": {
            "inputs": {"width": width, "height": height, "batch_size": 1},
            "class_type": "EmptySD3LatentImage",
            "_meta": {"title": "EmptySD3LatentImage"},
        },
        "30": {
            "inputs": {"ckpt_name": "flux1-dev-fp8.safetensors"},
            "class_type": "CheckpointLoaderSimple",
            "_meta": {"title": "Load Checkpoint"},
        },
        "31": {
            "inputs": {
                "seed": seed,
                "steps": 10,
                "cfg": 1,
                "sampler_name": "euler",
                "scheduler": "simple",
                "denoise": 1,
                "model": ["30", 0],
                "positive": ["35", 0],
                "negative": ["33", 0],
                "latent_image": ["27", 0],
            },
            "class_type": "KSampler",
            "_meta": {"title": "KSampler"},
        },
        "33": {
            "inputs": {"text": "", "clip": ["30", 1]},
            "class_type": "CLIPTextEncode",
            "_meta": {"title": "CLIP Text Encode (Negative Prompt)"},
        },
        "35": {
            "inputs": {"guidance": 3.5, "conditioning": ["6", 0]},
            "class_type": "FluxGuidance",
            "_meta": {"title": "FluxGuidance"},
        },
    }


class ImageGenerationThread(QThread):
    """Thread for handling text-to-image generation using SD 3.5 Turbo."""

    finished = Signal(object)  # PIL Image
    progress = Signal(str, int)
    error = Signal(str)

    def __init__(self, prompt: str, parent=None):
        super().__init__(parent)
        self.prompt = prompt or ""

    def run(self):
        try:
            if self.isInterruptionRequested():
                return

            model_id = "stabilityai/stable-diffusion-3.5-large-turbo"

            if torch.cuda.is_available():
                inference_dtype = torch.float16
            else:
                inference_dtype = torch.float32

            self.progress.emit("Loading SD 3.5 models…", 20)
            if self.isInterruptionRequested():
                return
            pipeline = ModelManager.load_sd3(model_id, inference_dtype)

            if self.isInterruptionRequested():
                return

            self.progress.emit("Generating image…", 90)

            def step_callback(pipe, step_index, timestep, callback_kwargs):
                if self.isInterruptionRequested():
                    setattr(pipe, "_interrupt", True)
                return callback_kwargs

            try:
                image = pipeline(
                    prompt=self.prompt + ", 3D style, best quality",
                    num_inference_steps=4,
                    guidance_scale=0.0,
                    max_sequence_length=512,
                    callback_on_step_end=step_callback,
                ).images[0]
            except Exception as e:
                if self.isInterruptionRequested():
                    return
                raise

            if not self.isInterruptionRequested():
                self.finished.emit(image)

        except torch.cuda.OutOfMemoryError:
            if not self.isInterruptionRequested():
                self.error.emit("GPU out of memory. Try closing other applications.")
        except Exception as e:
            if not self.isInterruptionRequested():
                logger.exception("Image generation failed")
                if "CUDA" in str(e):
                    self.error.emit("CUDA error. Check GPU drivers, CUDA installation, or try reducing load.")
                else:
                    self.error.emit("Image generation failed. See log for details.")


class RunPodImageGenerationThread(QThread):
    """
    Thread for text-to-image via RunPod API (qwen-image-t2i-lora).
    Uses the same signals as ImageGenerationThread: progress(str, int), finished(PIL Image), error(str).
    """

    finished = Signal(object)  # PIL Image
    progress = Signal(str, int)
    error = Signal(str)

    def __init__(
        self,
        prompt: str,
        api_key: str = "",
        endpoint_id: str = None,
        size: str = "1024*1024",
        seed: int = -1,
        enable_safety_checker: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self.prompt = prompt or ""
        self.api_key = (api_key or "").strip()
        self.endpoint_id = endpoint_id or RUNPOD_T2I_ENDPOINT
        self.size = size
        self.seed = seed
        self.enable_safety_checker = enable_safety_checker

    def run(self):
        if not requests:
            if not self.isInterruptionRequested():
                self.error.emit("RunPod image generation requires the 'requests' library.")
            return
        if not self.api_key:
            if not self.isInterruptionRequested():
                self.error.emit("RunPod API key is required. Set it in the Image tab or RUNPOD_API_KEY env.")
            return
        if not PILImage:
            if not self.isInterruptionRequested():
                self.error.emit("PIL is required to decode RunPod image output.")
            return

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        payload = {
            "input": {
                "prompt": self.prompt,
                "size": self.size,
                "seed": self.seed,
                "enable_safety_checker": self.enable_safety_checker,
            }
        }

        try:
            self.progress.emit("Generating image on RunPod…", 20)
            if self.isInterruptionRequested():
                return
            url_sync = f"{RUNPOD_BASE}/{self.endpoint_id}/runsync?wait=120000"
            r = requests.post(url_sync, headers=headers, json=payload, timeout=150)
            # If runsync not supported (404/405), fall back to async run + poll
            if r.status_code in (404, 405):
                output = self._run_async_and_poll(headers, payload)
            else:
                r.raise_for_status()
                data = r.json()
                status = data.get("status")
                if status == "FAILED":
                    err = data.get("error", "Unknown error")
                    if not self.isInterruptionRequested():
                        self.error.emit(f"RunPod job failed: {err}")
                    return
                output = data.get("output")

            img = self._output_to_pil(output)
            if img is not None and not self.isInterruptionRequested():
                self.progress.emit("Done", 100)
                self.finished.emit(img)
            elif not self.isInterruptionRequested():
                if isinstance(output, dict):
                    logger.warning("RunPod output keys: %s", list(output.keys()))
                elif isinstance(output, list):
                    logger.warning("RunPod output list len=%s", len(output))
                self.error.emit(
                    "RunPod returned no image data. Restart the app and try again; "
                    "if it persists, check the console for 'RunPod output keys'."
                )
        except requests.RequestException as e:
            if not self.isInterruptionRequested():
                msg = str(e)
                if hasattr(e, "response") and e.response is not None:
                    try:
                        body = e.response.json()
                        msg = body.get("error", body.get("message", msg))
                    except Exception:
                        pass
                self.error.emit(f"RunPod request failed: {msg}")
        except Exception as e:
            if not self.isInterruptionRequested():
                logger.exception("RunPod image generation failed")
                self.error.emit(f"RunPod image failed: {e}")

    def _run_async_and_poll(self, headers, payload):
        """Fallback when runsync is not available: /run then poll /status. Returns output or None."""
        url_run = f"{RUNPOD_BASE}/{self.endpoint_id}/run"
        r = requests.post(url_run, headers=headers, json=payload, timeout=60)
        r.raise_for_status()
        data = r.json()
        job_id = data.get("id")
        if not job_id:
            return None
        status_url = f"{RUNPOD_BASE}/{self.endpoint_id}/status/{job_id}"
        for _ in range(150):
            if self.isInterruptionRequested():
                return None
            time.sleep(2)
            sr = requests.get(status_url, headers=headers, timeout=30)
            sr.raise_for_status()
            status_data = sr.json()
            status = status_data.get("status")
            if status == "COMPLETED":
                return status_data.get("output")
            if status == "FAILED":
                raise RuntimeError(status_data.get("error", "Job failed"))
        raise TimeoutError("RunPod job timed out")

    def _output_to_pil(self, output):
        """Convert RunPod job output to PIL Image. Handles list, dict, nested, URL, base64."""
        if output is None:
            return None
        # RunPod qwen-image-t2i-lora returns {"cost": ..., "result": {...}} — unwrap first
        if isinstance(output, dict) and "result" in output and len(output) >= 1:
            img = self._output_to_pil(output["result"])
            if img is not None:
                return img
        if isinstance(output, list) and len(output) > 0:
            for item in output:
                img = self._output_to_pil(item)
                if img is not None:
                    return img
            return None
        if isinstance(output, str):
            s = output.strip()
            if not s:
                return None
            if s.startswith(("http://", "https://")):
                if requests:
                    r = requests.get(s, timeout=60)
                    r.raise_for_status()
                    return PILImage.open(io.BytesIO(r.content)).convert("RGB")
                return None
            try:
                raw = base64.b64decode(s)
                return PILImage.open(io.BytesIO(raw)).convert("RGB")
            except Exception:
                return None
        if isinstance(output, dict):
            for key in ("image", "output", "base64", "data", "result"):
                val = output.get(key)
                if val is None:
                    continue
                if isinstance(val, str):
                    img = self._output_to_pil(val)
                    if img is not None:
                        return img
                elif isinstance(val, (dict, list)):
                    img = self._output_to_pil(val)
                    if img is not None:
                        return img
            for key in ("output_url", "url", "image_url"):
                url = output.get(key)
                if url and isinstance(url, str) and requests:
                    try:
                        r = requests.get(url, timeout=60)
                        r.raise_for_status()
                        return PILImage.open(io.BytesIO(r.content)).convert("RGB")
                    except Exception:
                        continue
            if "output" in output and isinstance(output["output"], (dict, list)):
                return self._output_to_pil(output["output"])
            # Fallback: try any value that looks like base64 or a list (edit API may use custom keys)
            for val in output.values():
                if isinstance(val, str) and len(val) > 100:
                    img = self._output_to_pil(val)
                    if img is not None:
                        return img
                if isinstance(val, list) and len(val) > 0:
                    img = self._output_to_pil(val[0])
                    if img is not None:
                        return img
        return None


class RunPodImageEditThread(QThread):
    """
    Thread for image editing via RunPod API (qwen-image-edit-2511).
    Input: local image path (or base64 string). Same signals as ImageGenerationThread.
    """

    finished = Signal(object)  # PIL Image
    progress = Signal(str, int)
    error = Signal(str)

    def __init__(
        self,
        prompt: str,
        image_path: str = "",
        image_base64: str = "",
        api_key: str = "",
        endpoint_id: str = None,
        size: str = "1024*1024",
        seed: int = -1,
        output_format: str = "jpeg",
        enable_base64_output: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self.prompt = (prompt or "").strip()
        self.image_path = (image_path or "").strip()
        self.image_base64 = (image_base64 or "").strip()
        self.api_key = (api_key or "").strip()
        self.endpoint_id = endpoint_id or RUNPOD_EDIT_ENDPOINT
        self.size = size
        self.seed = seed
        self.output_format = output_format
        self.enable_base64_output = enable_base64_output

    def run(self):
        if not requests:
            if not self.isInterruptionRequested():
                self.error.emit("RunPod image edit requires the 'requests' library.")
            return
        if not self.api_key:
            if not self.isInterruptionRequested():
                self.error.emit("RunPod API key is required for image edit.")
            return
        if not PILImage:
            if not self.isInterruptionRequested():
                self.error.emit("PIL is required to encode/decode images.")
            return
        if not self.prompt:
            if not self.isInterruptionRequested():
                self.error.emit("Edit prompt is required.")
            return

        image_b64 = self.image_base64
        if not image_b64 and self.image_path:
            try:
                with open(self.image_path, "rb") as f:
                    image_b64 = base64.b64encode(f.read()).decode("utf-8")
            except Exception as e:
                if not self.isInterruptionRequested():
                    self.error.emit(f"Could not read input image: {e}")
                return
        if not image_b64:
            if not self.isInterruptionRequested():
                self.error.emit("Provide an input image (file path or base64).")
            return

        url_sync = f"{RUNPOD_BASE}/{self.endpoint_id}/runsync?wait=120000"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        payload = {
            "input": {
                "prompt": self.prompt,
                "images": [image_b64],
                "enable_base64_output": self.enable_base64_output,
                "output_format": self.output_format,
                "seed": self.seed,
                "size": self.size,
            }
        }

        try:
            self.progress.emit("Editing image on RunPod…", 20)
            if self.isInterruptionRequested():
                return
            r = requests.post(url_sync, headers=headers, json=payload, timeout=150)
            r.raise_for_status()
            data = r.json()
            status = data.get("status")
            if status == "FAILED":
                err = data.get("error", "Unknown error")
                if not self.isInterruptionRequested():
                    self.error.emit(f"RunPod edit failed: {err}")
                return
            output = data.get("output")
            img = self._output_to_pil(output)
            if img is not None and not self.isInterruptionRequested():
                self.progress.emit("Done", 100)
                self.finished.emit(img)
            elif not self.isInterruptionRequested():
                if isinstance(output, dict):
                    logger.warning("RunPod edit output keys: %s", list(output.keys()))
                elif isinstance(output, list):
                    logger.warning("RunPod edit output list len=%s", len(output))
                self.error.emit("RunPod returned no image data.")
        except requests.RequestException as e:
            if not self.isInterruptionRequested():
                msg = str(e)
                if hasattr(e, "response") and e.response is not None:
                    try:
                        body = e.response.json()
                        msg = body.get("error", body.get("message", msg))
                    except Exception:
                        pass
                self.error.emit(f"RunPod request failed: {msg}")
        except Exception as e:
            if not self.isInterruptionRequested():
                logger.exception("RunPod image edit failed")
                self.error.emit(f"RunPod edit failed: {e}")

    def _output_to_pil(self, output):
        """Same robust parsing as RunPodImageGenerationThread; add edit-specific keys."""
        if output is None:
            return None
        if isinstance(output, dict) and "result" in output and len(output) >= 1:
            img = self._output_to_pil(output["result"])
            if img is not None:
                return img
        if isinstance(output, list) and len(output) > 0:
            for item in output:
                img = self._output_to_pil(item)
                if img is not None:
                    return img
            return None
        if isinstance(output, str):
            s = output.strip()
            if not s:
                return None
            if s.startswith(("http://", "https://")):
                if requests:
                    r = requests.get(s, timeout=60)
                    r.raise_for_status()
                    return PILImage.open(io.BytesIO(r.content)).convert("RGB")
                return None
            if s.startswith("data:") and "base64," in s:
                s = s.split("base64,", 1)[-1].strip()
            s = s.replace("\n", "").replace("\r", "").strip()
            try:
                raw = base64.b64decode(s)
                return PILImage.open(io.BytesIO(raw)).convert("RGB")
            except Exception:
                return None
        if isinstance(output, dict):
            # Same as T2I: unwrap "result" first (edit returns {"cost": ..., "result": ...})
            if "result" in output:
                img = self._output_to_pil(output["result"])
                if img is not None:
                    return img
            if "images" in output and isinstance(output["images"], list) and len(output["images"]) > 0:
                img = self._output_to_pil(output["images"][0])
                if img is not None:
                    return img
            for key in ("image", "edited_image", "edited", "output", "base64", "data", "result"):
                val = output.get(key)
                if val is None:
                    continue
                if isinstance(val, str):
                    img = self._output_to_pil(val)
                    if img is not None:
                        return img
                elif isinstance(val, (dict, list)):
                    img = self._output_to_pil(val)
                    if img is not None:
                        return img
            for key in ("output_url", "url", "image_url"):
                url = output.get(key)
                if url and isinstance(url, str) and requests:
                    try:
                        r = requests.get(url, timeout=60)
                        r.raise_for_status()
                        return PILImage.open(io.BytesIO(r.content)).convert("RGB")
                    except Exception:
                        continue
            if "output" in output and isinstance(output["output"], (dict, list)):
                return self._output_to_pil(output["output"])
            # Fallback: try any value that looks like base64 or a list (edit API may use custom keys)
            for val in output.values():
                if isinstance(val, str) and len(val) > 100:
                    img = self._output_to_pil(val)
                    if img is not None:
                        return img
                if isinstance(val, list) and len(val) > 0:
                    img = self._output_to_pil(val[0])
                    if img is not None:
                        return img
        return None


class RunPodComfyUIGenerationThread(QThread):
    """
    Text-to-image via RunPod ComfyUI: either Serverless (endpoint ID + API key)
    or direct Pod (ComfyUI base URL, e.g. Alchemist one-click template).
    Same signals as ImageGenerationThread: progress(str, int), finished(PIL Image), error(str).
    """

    finished = Signal(object)
    progress = Signal(str, int)
    error = Signal(str)

    def __init__(
        self,
        prompt: str,
        api_key: str = "",
        endpoint: str = "",
        seed: int = -1,
        width: int = 512,
        height: int = 512,
        parent=None,
    ):
        super().__init__(parent)
        self.prompt = (prompt or "").strip()
        self.api_key = (api_key or "").strip()
        self.endpoint = (endpoint or "").strip().rstrip("/")
        self.seed = seed
        self.width = width
        self.height = height

    def _is_serverless(self):
        """True if endpoint is RunPod Serverless (ID or api.runpod.ai URL)."""
        if not self.endpoint:
            return True
        if "://" in self.endpoint and "api.runpod.ai" in self.endpoint:
            return True
        if "://" not in self.endpoint and self.endpoint:
            return True
        return False

    def _serverless_base_url(self):
        if "://" in self.endpoint:
            return self.endpoint.rstrip("/")
        return f"{RUNPOD_BASE}/{self.endpoint}"

    def run(self):
        if not requests:
            if not self.isInterruptionRequested():
                self.error.emit("RunPod ComfyUI requires the 'requests' library.")
            return
        if not PILImage:
            if not self.isInterruptionRequested():
                self.error.emit("PIL is required to decode ComfyUI image output.")
            return
        if not self.prompt:
            if not self.isInterruptionRequested():
                self.error.emit("Prompt is required.")
            return
        if self._is_serverless() and not self.api_key:
            if not self.isInterruptionRequested():
                self.error.emit("RunPod API key is required for Serverless ComfyUI.")
            return
        if not self._is_serverless() and not self.endpoint:
            if not self.isInterruptionRequested():
                self.error.emit("ComfyUI base URL is required (e.g. https://your-pod.runpod.io).")
            return

        try:
            if self._is_serverless():
                self._run_serverless()
            else:
                self._run_direct_comfyui()
        except Exception as e:
            if not self.isInterruptionRequested():
                logger.exception("RunPod ComfyUI generation failed")
                self.error.emit(f"RunPod ComfyUI failed: {e}")

    def _run_serverless(self):
        workflow = _default_comfyui_flux_workflow(
            self.prompt, seed=self.seed, width=self.width, height=self.height
        )
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}",
        }
        payload = {"input": {"workflow": workflow}}
        base = self._serverless_base_url()
        url_sync = f"{base}/runsync?wait=120000"
        self.progress.emit("Generating image on RunPod ComfyUI…", 20)
        if self.isInterruptionRequested():
            return
        r = requests.post(url_sync, headers=headers, json=payload, timeout=180)
        if r.status_code in (404, 405):
            output = self._serverless_async_poll(headers, payload, base)
        else:
            r.raise_for_status()
            data = r.json()
            if data.get("status") == "FAILED":
                err = data.get("error", "Unknown error")
                if not self.isInterruptionRequested():
                    self.error.emit(f"RunPod ComfyUI job failed: {err}")
                return
            output = data.get("output")
        img = self._comfyui_output_to_pil(output)
        if img is not None and not self.isInterruptionRequested():
            self.progress.emit("Done", 100)
            self.finished.emit(img)
        elif not self.isInterruptionRequested():
            self.error.emit("RunPod ComfyUI returned no image data.")

    def _serverless_async_poll(self, headers, payload, base):
        url_run = f"{base}/run"
        r = requests.post(url_run, headers=headers, json=payload, timeout=60)
        r.raise_for_status()
        job_id = r.json().get("id")
        if not job_id:
            return None
        status_url = f"{base}/status/{job_id}"
        for _ in range(180):
            if self.isInterruptionRequested():
                return None
            time.sleep(2)
            sr = requests.get(status_url, headers=headers, timeout=30)
            sr.raise_for_status()
            data = sr.json()
            if data.get("status") == "COMPLETED":
                return data.get("output")
            if data.get("status") == "FAILED":
                raise RuntimeError(data.get("error", "Job failed"))
        raise TimeoutError("RunPod ComfyUI job timed out")

    def _run_direct_comfyui(self):
        base = self.endpoint
        workflow = _default_comfyui_flux_workflow(
            self.prompt, seed=self.seed, width=self.width, height=self.height
        )
        self.progress.emit("Queueing ComfyUI prompt…", 10)
        if self.isInterruptionRequested():
            return
        r = requests.post(
            f"{base}/prompt",
            json={"prompt": workflow},
            timeout=60,
        )
        r.raise_for_status()
        out = r.json()
        prompt_id = out.get("prompt_id")
        if not prompt_id:
            if not self.isInterruptionRequested():
                self.error.emit("ComfyUI did not return a prompt_id.")
            return
        self.progress.emit("Waiting for ComfyUI result…", 50)
        for _ in range(120):
            if self.isInterruptionRequested():
                return
            time.sleep(2)
            hr = requests.get(f"{base}/history/{prompt_id}", timeout=30)
            hr.raise_for_status()
            hist = hr.json()
            if prompt_id not in hist:
                continue
            outputs = hist[prompt_id].get("outputs", {})
            for node_out in outputs.values():
                images = node_out.get("images", [])
                if not images:
                    continue
                info = images[0]
                filename = info.get("filename", "")
                subfolder = info.get("subfolder", "")
                type_ = info.get("type", "output")
                if not filename:
                    continue
                params = {"filename": filename, "subfolder": subfolder, "type": type_}
                view_url = f"{base}/view?{urlencode(params)}"
                img_r = requests.get(view_url, timeout=60)
                img_r.raise_for_status()
                img = PILImage.open(io.BytesIO(img_r.content)).convert("RGB")
                if not self.isInterruptionRequested():
                    self.progress.emit("Done", 100)
                    self.finished.emit(img)
                return
        if not self.isInterruptionRequested():
            self.error.emit("ComfyUI did not return an image in time.")

    def _comfyui_output_to_pil(self, output):
        """Parse RunPod ComfyUI serverless output (message = data:image/png;base64,... or images[].data)."""
        if output is None:
            return None
        if isinstance(output, dict):
            msg = output.get("message")
            if isinstance(msg, str) and msg.strip():
                s = msg.strip()
                if "base64," in s:
                    s = s.split("base64,", 1)[-1].strip()
                s = s.replace("\n", "").replace("\r", "")
                try:
                    raw = base64.b64decode(s)
                    return PILImage.open(io.BytesIO(raw)).convert("RGB")
                except Exception:
                    pass
            images = output.get("images", [])
            if isinstance(images, list) and len(images) > 0:
                first = images[0]
                if isinstance(first, dict):
                    data = first.get("data")
                    if isinstance(data, str):
                        if "base64," in data:
                            data = data.split("base64,", 1)[-1].strip()
                        try:
                            raw = base64.b64decode(data)
                            return PILImage.open(io.BytesIO(raw)).convert("RGB")
                        except Exception:
                            pass
        return None
