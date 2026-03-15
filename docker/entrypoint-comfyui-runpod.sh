#!/usr/bin/env bash
# Download LTX-2.3 and related models at container startup if not already present.
# This keeps the image small and CI builds fast; models are fetched once per instance/volume.
# Set HF_TOKEN in RunPod template for faster Hugging Face downloads (optional).

set -e
[ -n "${HF_TOKEN:-}" ] && export HF_TOKEN
COMFY_ROOT="${COMFYUI_PATH:-/comfyui}"
cd "$COMFY_ROOT"

download_if_missing() {
  local dir="$1"
  local file="$2"
  local url="$3"
  local dest="${dir}/${file}"
  if [ -f "$dest" ]; then
    echo "[comfyui-models] Already present: $dest"
    return 0
  fi
  echo "[comfyui-models] Downloading: $file"
  comfy model download --url "$url" --relative-path "$dir" --filename "$file" || {
    echo "[comfyui-models] WARNING: download failed for $file" >&2
    return 1
  }
}

echo "[comfyui-models] Checking LTX-2.3 models under $COMFY_ROOT ..."

download_if_missing "models/checkpoints" "ltx-2.3-22b-dev-fp8.safetensors" \
  "https://huggingface.co/Lightricks/LTX-2.3-fp8/resolve/main/ltx-2.3-22b-dev-fp8.safetensors" || true

download_if_missing "models/diffusion_models" "lotus-depth-d-v1-1.safetensors" \
  "https://huggingface.co/Comfy-Org/lotus/resolve/main/lotus-depth-d-v1-1.safetensors" || true

download_if_missing "models/diffusion_models" "MelBandRoformer_fp32.safetensors" \
  "https://huggingface.co/Kijai/MelBandRoFormer_comfy/resolve/main/MelBandRoformer_fp32.safetensors" || true

download_if_missing "models/text_encoders" "gemma_3_12B_it_fp8_e4m3fn.safetensors" \
  "https://huggingface.co/GitMylo/LTX-2-comfy_gemma_fp8_e4m3fn/resolve/main/gemma_3_12B_it_fp8_e4m3fn.safetensors" || true

download_if_missing "models/loras" "ltx-2.3-22b-distilled-lora-384.safetensors" \
  "https://huggingface.co/Lightricks/LTX-2.3/resolve/main/ltx-2.3-22b-distilled-lora-384.safetensors" || true

download_if_missing "models/upscale_models" "ltx-2.3-spatial-upscaler-x2-1.0.safetensors" \
  "https://huggingface.co/Lightricks/LTX-2.3/resolve/main/ltx-2.3-spatial-upscaler-x2-1.0.safetensors" || true

echo "[comfyui-models] Model check complete. Starting worker."
exec "$@"
