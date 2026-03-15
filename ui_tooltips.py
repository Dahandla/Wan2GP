# -*- coding: utf-8 -*-
"""
Centralized tooltips for Wan2GP Pro UI.

Import in `wan2gp_pro_gui.py` and use with QWidget.setToolTip().
"""

UI_TOOLTIPS = {
    # --- Left dock: Model / Generation ---
    "model_combo": (
        "Select which Wan / LTX model to use.\n\n"
        "- Larger models (e.g. 22B) give higher quality but use more VRAM.\n"
        "- Distilled / smaller models are faster and lighter."
    ),
    "category_combo": (
        "Resolution category for the selected model.\n\n"
        "This groups resolutions into sensible ranges (e.g. portrait, landscape).\n"
        "Changing this affects aspect ratio, detail level, and VRAM usage."
    ),
    "resolution_combo": (
        "Exact video resolution (width × height).\n\n"
        "- Higher resolutions look sharper but are slower and heavier on VRAM.\n"
        "- Match this to your target platform (e.g. 16:9 for YouTube)."
    ),
    "frames_spin": (
        "Number of frames to generate.\n\n"
        "Combined with FPS this controls clip duration. More frames = longer video and higher cost."
    ),
    "steps_spin": (
        "Number of diffusion steps per frame.\n\n"
        "More steps usually improve quality and temporal stability but slow generation."
    ),
    "seed_entry": (
        "Random seed for reproducibility.\n\n"
        "- -1: random every run.\n"
        "- Any other integer: same seed → same motion / look (given same settings)."
    ),
    "output_entry": (
        "Directory where final videos will be written.\n\n"
        "Use a dedicated folder so you can easily find generated clips."
    ),
    "gen_mode_combo": (
        "How audio is used during generation.\n\n"
        "- Text only: video and sound are driven by your prompt.\n"
        "- Soundtrack + Text: video follows both your soundtrack and text.\n"
        "- Control video + audio: use an existing video + its audio as guidance."
    ),
    "soundtrack_edit": (
        "Optional audio file to drive timing and mood.\n\n"
        "Best used with 'Generate Video based on Soundtrack and Text Prompt'."
    ),
    "audio_strength": (
        "How strongly the audio guide influences the result (0–100%).\n\n"
        "Higher = motion and pacing follow the audio more closely."
    ),
    "repeat_gen_spin": (
        "How many separate videos to generate for the same prompt.\n\n"
        "Use this to get multiple variations in one run."
    ),
    "prompt_lines_combo": (
        "How multiple lines in the Prompt tab are interpreted.\n\n"
        "- New video per line.\n"
        "- Sliding window over one long generation.\n"
        "- Treat all lines as one big prompt."
    ),

    # --- Input media ---
    "start_image_edit": (
        "Optional starting keyframe image.\n\n"
        "The first frames will resemble this image, then evolve according to the prompt."
    ),
    "end_image_edit": (
        "Optional ending keyframe image.\n\n"
        "The last frames will move toward this layout / pose."
    ),
    "source_video_edit": (
        "Optional source video to be stylized or transformed.\n\n"
        "Good for \"make this video look like X\" style prompts."
    ),
    "control_video_edit": (
        "Optional control video used for motion / depth / edges.\n\n"
        "Together with 'Control process' this behaves like a ControlNet input."
    ),
    "control_process_combo": (
        "What to extract from the control video.\n\n"
        "- Human motion\n- Depth\n- Canny edges\n- Raw guides depending on the model."
    ),

    # --- LoRAs ---
    "lora_list": (
        "List of available LoRA adapters for the selected model.\n\n"
        "Check one or more to inject specific styles or characters."
    ),
    "lora_mult_text": (
        "Strength multipliers for selected LoRAs (space- or newline-separated).\n\n"
        "1.0 is neutral; >1.0 strengthens the LoRA; <1.0 makes it more subtle."
    ),

    # --- Voice (Qwen3‑TTS) ---
    "voice_mode": (
        "Qwen3‑TTS mode.\n\n"
        "- Custom voice: choose from built‑in speakers by name.\n"
        "- Voice design: describe the voice in natural language (age, mood, style)."
    ),
    "voice_text": (
        "What the synthesized voice will say.\n\n"
        "Supports multiple languages depending on Language selection."
    ),
    "voice_language": (
        "Target language for speech.\n\n"
        "Set to match the text whenever possible for best pronunciation."
    ),
    "voice_speaker": (
        "Built‑in speaker profile for Custom Voice.\n\n"
        "Examples: Vivian (CN), Ryan (EN), Ono_Anna (JP), Sohee (KR)."
    ),
    "voice_instruct": (
        "Optional style / emotion instruction.\n\n"
        "Examples: \"Very happy\", \"Sad and calm\", \"Excited, fast speaking\"."
    ),
    "voice_output_dir": (
        "Folder for saving Qwen3‑TTS voice WAV files.\n\n"
        "The latest path is also wired into the Soundtrack field."
    ),

    # --- Voice Clone ---
    "clone_ref_audio": (
        "Short reference clip of the voice you want to clone.\n\n"
        "3–10 seconds of clean speech works best."
    ),
    "clone_ref_text": (
        "Exact transcript of the reference audio.\n\n"
        "Required for best cloning quality unless X‑vector only mode is enabled."
    ),
    "clone_x_vector_only": (
        "If checked, only the speaker embedding is used (no transcript).\n\n"
        "Easier to use but cloning quality may be slightly lower."
    ),
    "clone_text": (
        "What the cloned voice should say in the new clip."
    ),
    "clone_language": (
        "Language to use for the cloned speech."
    ),
    "clone_output_dir": (
        "Folder where cloned voice WAVs are written.\n\n"
        "The path is automatically pushed into Soundtrack."
    ),

    # --- Music (ACE‑Step) ---
    "music_desc": (
        "High‑level description of the music.\n\n"
        "Include genre, mood, instruments and intensity (e.g. 'calm piano and strings, no drums')."
    ),
    "music_duration": (
        "Target length of the generated music in seconds.\n\n"
        "ACE‑Step will respect this as closely as possible."
    ),
    "music_output_dir": (
        "Directory to store generated music tracks.\n\n"
        "The latest track is also applied as Soundtrack for video generation."
    ),

    # --- Prompt / Image (SD 3.5) tabs ---
    "prompt_edit": (
        "Main video prompt.\n\n"
        "Tip: follow this structure for best results:\n"
        "[Shot Type] of [Subject] [Primary Action]. [Facial Expression] and body movement.\n"
        "[Script/Dialogue in quotes]. Camera move (dolly, orbit, jib, etc.).\n"
        "Style and atmosphere (lighting, film stock, subtle background motion)."
    ),
    "flux_prompt_edit": (
        "Image prompt for the SD 3.5 Turbo image tab.\n\n"
        "Use the same cinematography rules as the video prompt:\n"
        "describe shot type, subject, expression, camera feel, style and atmosphere.\n"
        "Good images here make strong starting frames for your videos."
    ),
}