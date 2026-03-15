# Push Wan2GP to GitHub (Dahandla/Wan2GP)

Use these steps to push your local project to **https://github.com/Dahandla/Wan2GP**.

## 1. Open a terminal in the project folder

- In PowerShell or CMD, go to the project root:
  ```bash
  cd R:\Wan2GP
  ```

## 2. Initialize Git and add the remote

Run these one by one:

```bash
git init
git remote add origin https://github.com/Dahandla/Wan2GP.git
```

If you see `fatal: remote origin already exists`, use:

```bash
git remote set-url origin https://github.com/Dahandla/Wan2GP.git
```

## 3. Stage and commit your files

Your `.gitignore` already excludes large files (models, ckpts, outputs, etc.). Add everything that’s not ignored and commit:

```bash
git add .
git status
```

Check that the right files are staged (e.g. `Dockerfile.runpod.comfyui`, `.github/workflows/build-comfyui-runpod.yml`, Python files, README). Then:

```bash
git commit -m "Initial push: Wan2GP with RunPod ComfyUI workflow"
```

## 4. Push to GitHub

If the repo on GitHub is **empty** (no README yet):

```bash
git branch -M main
git push -u origin main
```

If the repo **already has a README** (or other commits) and the push is rejected:

```bash
git branch -M main
git pull origin main --allow-unrelated-histories
```

If Git opens an editor for a merge message, save and close it. Then:

```bash
git push -u origin main
```

If you’re sure you want your local version to overwrite GitHub completely (you will lose anything that’s only on GitHub):

```bash
git push -u origin main --force
```

## 5. Authenticate when Git asks

When you run `git push`, Git may ask for your GitHub username and **password**. Use:

- **Username:** your GitHub username (e.g. `Dahandla`)
- **Password:** a **Personal Access Token (PAT)**, not your GitHub password  
  - Create one: GitHub → **Settings** → **Developer settings** → **Personal access tokens** → **Tokens (classic)** → **Generate new token**. Give it `repo` scope.

## 6. After the push: GitHub Actions (Docker build)

1. In the repo on GitHub go to **Settings** → **Secrets and variables** → **Actions**.
2. Add two repository secrets:
   - **`DOCKERHUB_USERNAME`** = your Docker Hub username (e.g. `dahandla`)
   - **`DOCKERHUB_TOKEN`** = a Docker Hub [Access Token](https://hub.docker.com/settings/security) (read/write)
3. Open the **Actions** tab → **“Build and push ComfyUI RunPod image”** → **Run workflow**.

When the workflow finishes, the image `dahandla/wan2gp-comfyui-runpod:latest` will be on Docker Hub. Use it when creating your RunPod Serverless endpoint (see `DEPLOY_RUNPOD_COMFYUI.md`).
