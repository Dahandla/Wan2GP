# Deploy ComfyUI (LTX-2.3) as RunPod Serverless from Your Pod Log

This guide uses the **log from your running Pod** (e.g. `Log Viewer - Last 500 lines.md`) to build a **RunPod Serverless** Docker image that matches that setup: ComfyUI on port 8188, LTX-2.3 models, and the same custom nodes.

## What the log told us

From your pod log we extracted:

| Item | Value |
|------|--------|
| **ComfyUI path** | `/workspace/ComfyUI` (pod) → worker uses `/comfyui` |
| **Port** | 8188 |
| **Python** | 3.12.3 |
| **PyTorch** | 2.9.1+cu128 |
| **Model config** | `model_config_ltx2_3.json` (poomshift/comfyui-docker-new) |
| **Models** | ltx-2.3-22b-dev-fp8, lotus-depth, MelBandRoformer, gemma text encoder, loras, upscaler |
| **Missing dep** | `soundfile` (Bjornulf_custom_nodes failed without it) |
| **Custom nodes** | ComfyUI-MelBandRoFormer, ComfyUI-LTXVideo, ComfyUI-WanVideoWrapper, rgthree-comfy, ComfyUI-Manager, ComfyUI-RunpodDirect, etc. |

## 1. Build the serverless image

**Models are not baked into the image.** They are downloaded at **container startup** by `docker/entrypoint-comfyui-runpod.sh`. That keeps the image small and CI builds fast (~10–30 min). The first time a worker starts (or on a fresh volume), it will download the LTX-2.3 models once; restarts reuse existing files.

From the **project root** (where `Dockerfile.runpod.comfyui` lives):

```bash
docker build -f Dockerfile.runpod.comfyui -t YOUR_REGISTRY/wan2gp-comfyui-runpod:latest .
```

Example with Docker Hub:

```bash
docker build -f Dockerfile.runpod.comfyui -t dahandla/wan2gp-comfyui-runpod:latest .
```

Optional: pin the worker base version (edit the `ARG` in the Dockerfile or pass build-arg):

```bash
docker build -f Dockerfile.runpod.comfyui --build-arg WORKER_VERSION=5.7.1 -t dahandla/wan2gp-comfyui-runpod:latest .
```

## 2. Push to a container registry

```bash
docker push YOUR_REGISTRY/wan2gp-comfyui-runpod:latest
```

## 3. Create a Serverless endpoint on RunPod

1. Open [RunPod Serverless](https://www.runpod.io/console/serverless).
2. **New Endpoint**.
3. **Container image**: `YOUR_REGISTRY/wan2gp-comfyui-runpod:latest`.
4. **Container disk**: 50–100 GB+ (for ComfyUI + LTX-2.3 models; they are downloaded on first start).
5. **GPU**: 24 GB+ VRAM (e.g. RTX 4090, A10, L40) to match your pod.
6. **Scaling**: Min workers 0, Max workers as needed.
7. **Execution timeout**: 300–600 s or more for heavy workflows.
8. **Optional – faster model downloads**: In the endpoint/template **Environment Variables**, add `HF_TOKEN` = your [Hugging Face token](https://huggingface.co/settings/tokens). The entrypoint uses it for faster, less rate-limited downloads.
9. Save and note the **Endpoint ID**.

## 4. Call the endpoint

Same API as RunPod’s official ComfyUI worker: send a workflow in `input.workflow`.

**Sync (wait for result):**

```bash
curl -X POST "https://api.runpod.ai/v2/ENDPOINT_ID/runsync?wait=120000" \
  -H "Authorization: Bearer YOUR_RUNPOD_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"input": {"workflow": { ... }}}'
```

**Async (job ID + poll status):**

```bash
# Submit
curl -X POST "https://api.runpod.ai/v2/ENDPOINT_ID/run" \
  -H "Authorization: Bearer YOUR_RUNPOD_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"input": {"workflow": { ... }}}'

# Poll (use id from response)
curl "https://api.runpod.ai/v2/ENDPOINT_ID/status/JOB_ID" \
  -H "Authorization: Bearer YOUR_RUNPOD_API_KEY"
```

Use workflow JSON that matches your LTX-2.3 setup (e.g. checkpoint `ltx-2.3-22b-dev-fp8.safetensors`). You can export a workflow from your pod’s ComfyUI and use it here.

## 5. Use from Wan2GP GUI

In **wan2gp_pro_gui.py**:

- **Image backend**: “RunPod ComfyUI (Alchemist / custom)”.
- **ComfyUI endpoint**: your **Serverless Endpoint ID** (e.g. `abc123xyz`), not the pod URL. The app will use `https://api.runpod.ai/v2/<endpoint_id>` when it detects an endpoint ID.
- **RunPod API key**: set as in the Image tab (or `RUNPOD_API_KEY` env).

Then image generation will use this serverless ComfyUI endpoint.

## Customization

- **More custom nodes**: add `RUN comfy-node-install <name>` in the Dockerfile. Names from [Comfy Registry](https://registry.comfy.org). If a node fails to install, check the registry for the exact package name.
- **More models**: add a `download_if_missing` block in `docker/entrypoint-comfyui-runpod.sh` (same pattern as the existing LTX-2.3 entries). Models are downloaded at container startup, not during image build.
- **Static inputs**: create an `input/` directory next to the Dockerfile, add files, and uncomment in the Dockerfile: `COPY input/ /comfyui/input/`.
- **Base version**: set `ARG WORKER_VERSION=5.7.1` to another [worker-comfyui release](https://github.com/runpod-workers/worker-comfyui/releases) if needed.

## Differences from your pod

- The **pod** runs a full ComfyUI server (with optional GUI); the **serverless** worker starts ComfyUI in the background and processes one job at a time via the same RunPod handler.
- Serverless uses the official `runpod/worker-comfyui` base image; your pod likely used a different base (e.g. poomshift/comfyui-docker-new). We matched models and nodes from your log; models are downloaded at startup via `docker/entrypoint-comfyui-runpod.sh`; add more with `download_if_missing` in that script or more nodes with `comfy-node-install` in the Dockerfile.
- If a custom node fails to install (e.g. wrong name), remove it from the Dockerfile or replace with the correct Comfy Registry name.

## Files

| File | Purpose |
|------|--------|
| `Dockerfile.runpod.comfyui` | Builds serverless image: RunPod ComfyUI base + custom nodes + soundfile (no models in image). |
| `docker/entrypoint-comfyui-runpod.sh` | Runs at container start: downloads LTX-2.3 models if missing, then starts the worker. |
| `DEPLOY_RUNPOD_COMFYUI.md` | This guide. |
| `Log Viewer - Last 500 lines.md` | Source log from your pod used to derive models and nodes. |

## Build with GitHub Actions (recommended: no local Docker needed)

Push the repo to GitHub and let Actions build and push the image. No Docker on your PC or Pod required.

1. **Push this project to a GitHub repo** (if not already).
2. **Add secrets** in the repo: **Settings → Secrets and variables → Actions**:
   - `DOCKERHUB_USERNAME` = your Docker Hub username (e.g. `dahandla`)
   - `DOCKERHUB_TOKEN` = a Docker Hub [Access Token](https://hub.docker.com/settings/security) (read/write).
3. **Run the workflow**: **Actions → "Build and push ComfyUI RunPod image" → Run workflow** (or push a change to `Dockerfile.runpod.comfyui` on `main`/`master`).
4. When it finishes, the image `dahandla/wan2gp-comfyui-runpod:latest` will be on Docker Hub. Create your RunPod Serverless endpoint using that image.

The workflow file is `.github/workflows/build-comfyui-runpod.yml`. Edit the `IMAGE_NAME` or `tags` there if you use a different Docker Hub repo name.

---

## Build on RunPod Pod (Docker often not available)

If Docker Desktop on Windows repeatedly hits **input/output error**, you might try building on a RunPod Pod. **Note:** Many RunPod Pods run inside a container, so the Docker daemon may not start (`policy-rc.d denied execution` or "Cannot connect to the Docker daemon"). In that case use **GitHub Actions** above instead.

1. **Start a RunPod Pod** (any GPU or even CPU-only; we only need Docker): [RunPod Pods](https://www.runpod.io/console/pods). Use a small instance (e.g. CPU or smallest GPU) to save cost; you can stop it after the build.

2. **SSH into the Pod** (or use the web terminal). Install Docker if your template doesn’t have it:
   ```bash
   curl -fsSL https://get.docker.com | sh
   sudo usermod -aG docker $USER
   # log out and back in, or: newgrp docker
   ```

3. **Copy your project into the Pod** (only the Dockerfile and any `input/` you use):
   - Option A: clone from Git if the repo is pushed:
     ```bash
     git clone https://github.com/YOUR_USER/Wan2GP.git && cd Wan2GP
     ```
   - Option B: from your Windows machine, from `R:\Wan2GP` run (replace with your Pod’s SSH address):
     ```bash
     scp -r Dockerfile.runpod.comfyui DEPLOY_RUNPOD_COMFYUI.md user@YOUR_POD_IP:~/
     ```
     Then on the Pod create a dir and put the Dockerfile there:
     ```bash
     mkdir -p ~/wan2gp-build && mv ~/Dockerfile.runpod.comfyui ~/wan2gp-build/
     cd ~/wan2gp-build
     ```

4. **Log in to Docker Hub** on the Pod:
   ```bash
   docker login
   ```

5. **Build and push** (replace with your Docker Hub username if different):
   ```bash
   docker build -f Dockerfile.runpod.comfyui -t dahandla/wan2gp-comfyui-runpod:latest .
   docker push dahandla/wan2gp-comfyui-runpod:latest
   ```

6. **Create your Serverless endpoint** on RunPod using image `dahandla/wan2gp-comfyui-runpod:latest` (see step 3 above). You can stop the Pod after the push.

---

## Troubleshooting Docker build (I/O error on Windows)

If the build fails with:

```text
failed to copy: ... input/output error
failed to perform sync: ... input/output error
```

that’s a **Docker Desktop / disk I/O** issue (common with the ~9GB base image). Try:

1. **Build on RunPod instead** – See **Build on RunPod** above; avoids Windows Docker entirely.
2. **Retry** – Sometimes transient; run the same `docker build` again.
3. **Restart Docker Desktop** – Fully quit and start again, then retry.
4. **Prune build cache** – Frees and repairs cache:
   ```bash
   docker builder prune -f
   docker build -f Dockerfile.runpod.comfyui -t dahandla/wan2gp-comfyui-runpod:latest .
   ```
5. **Free disk space** – Ensure the drive where Docker stores data (e.g. `C:\`) has plenty of free space (20GB+); the base image is large (~9GB+).
6. **Legacy builder** – Can avoid some BuildKit I/O bugs on Windows:
   ```bash
   set DOCKER_BUILDKIT=0
   docker build -f Dockerfile.runpod.comfyui -t dahandla/wan2gp-comfyui-runpod:latest .
   ```
7. **Docker Desktop settings** – Increase **Memory** and **Disk image size** (Settings → Resources), then restart.

**"Cannot connect to the Docker daemon" on a RunPod Pod:** The Pod is usually a container; Docker-in-Docker often doesn’t run (e.g. `policy-rc.d denied execution`). Use **GitHub Actions** (see above) to build and push the image instead.

## Reference

- [RunPod ComfyUI Serverless tutorial](https://docs.runpod.io/tutorials/serverless/comfyui)
- [worker-comfyui customization](https://github.com/runpod-workers/worker-comfyui/blob/main/docs/customization.md)
- [worker-comfyui releases](https://github.com/runpod-workers/worker-comfyui/releases)
- [LTX-2.3 model config (poomshift)](https://raw.githubusercontent.com/poomshift/comfyui-docker-new/main/model_config_ltx2_3.json)
