"""
Simple desktop GUI for Wan2GP Standalone (tkinter — no extra install).
Run: python wgp_standalone.py --gui   or   python wgp_standalone_gui.py
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from tkinter import ttk, scrolledtext, filedialog, messagebox
import re
import time

try:
    import cv2
except Exception:
    cv2 = None

try:
    from PIL import Image, ImageTk
except Exception:
    Image = None
    ImageTk = None

# Dark blue theme colors
DARK_BG = "#0d1321"
DARK_FG = "#e2e8f0"
DARK_FRAME = "#151d2e"
DARK_ENTRY = "#1e2a3d"
DARK_ACCENT = "#3b82f6"
DARK_SELECT = "#1d4ed8"
DARK_LABEL_FG = "#94a3b8"
DARK_BORDER = "#334155"


def _apply_dark_theme(root):
    root.configure(bg=DARK_BG)
    style = ttk.Style()
    style.theme_use("clam")
    style.configure(".", background=DARK_FRAME, foreground=DARK_FG, font=("Segoe UI", 9))
    style.configure("TFrame", background=DARK_FRAME)
    style.configure("TLabel", background=DARK_FRAME, foreground=DARK_LABEL_FG)
    style.configure("TLabelframe", background=DARK_FRAME, foreground=DARK_LABEL_FG)
    style.configure("TLabelframe.Label", background=DARK_FRAME, foreground=DARK_LABEL_FG, font=("Segoe UI", 9, "bold"))
    style.configure("TButton", background=DARK_ENTRY, foreground=DARK_FG, padding=(8, 4))
    style.map("TButton", background=[("active", DARK_ACCENT), ("pressed", DARK_SELECT)])
    style.configure("TEntry", fieldbackground=DARK_ENTRY, foreground=DARK_FG, insertcolor=DARK_FG)
    style.configure("TCombobox", fieldbackground=DARK_ENTRY, foreground=DARK_FG, background=DARK_ENTRY)
    style.map("TCombobox", fieldbackground=[("readonly", DARK_ENTRY)], background=[("readonly", DARK_ENTRY)])
    style.configure("TSpinbox", fieldbackground=DARK_ENTRY, foreground=DARK_FG, background=DARK_ENTRY)
    style.configure("Horizontal.TScale", background=DARK_FRAME, troughcolor=DARK_ENTRY)
    style.configure("Horizontal.TProgressbar", background=DARK_ACCENT, troughcolor=DARK_ENTRY, thickness=8)
    style.configure("Vertical.TScrollbar", background=DARK_ENTRY, troughcolor=DARK_FRAME)


def _ensure_wgp():
    """Set up path/cwd and stub Gradio so wgp can be imported without the real Gradio."""
    _root = os.path.dirname(os.path.abspath(__file__))
    if _root not in sys.path:
        sys.path.insert(0, _root)
    if os.getcwd() != _root:
        os.chdir(_root)
    if "gradio" not in sys.modules:
        import gradio_stub
        sys.modules["gradio"] = gradio_stub
    if "gradio_rangeslider" not in sys.modules:
        _m = type(sys)("gradio_rangeslider")
        _m.RangeSlider = type("RangeSlider", (), {})
        sys.modules["gradio_rangeslider"] = _m


def run_gui():
    _ensure_wgp()
    import wgp

    root = tk.Tk()
    root.title("Wan2GP Standalone")
    root.minsize(1000, 520)
    root.geometry("1280x580")
    _apply_dark_theme(root)

    # Two-column layout: left = form, right = LoRAs + embedded preview
    paned = ttk.PanedWindow(root, orient=tk.HORIZONTAL)
    paned.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

    left_pane = ttk.Frame(paned, padding=8)
    paned.add(left_pane, weight=1)
    right_pane = ttk.Frame(paned, padding=8)
    paned.add(right_pane, weight=0)
    try:
        paned.pane(1, size=320)  # right column width for LoRAs + preview
    except Exception:
        pass

    # Scrollable left content: canvas + scrollbar, inner frame holds all form widgets
    left_canvas = tk.Canvas(left_pane, highlightthickness=0, bg=DARK_FRAME)
    left_scrollbar = ttk.Scrollbar(left_pane, orient=tk.VERTICAL, command=left_canvas.yview)
    content_frame = ttk.Frame(left_canvas)
    content_frame.bind(
        "<Configure>",
        lambda e: left_canvas.configure(scrollregion=left_canvas.bbox("all")),
    )
    left_canvas.create_window((0, 0), window=content_frame, anchor=tk.NW)
    left_canvas.configure(yscrollcommand=left_scrollbar.set)

    def _on_canvas_configure(evt):
        left_canvas.itemconfigure(content_frame, width=evt.width)

    left_canvas.bind("<Configure>", _on_canvas_configure)

    def _scroll_canvas(evt):
        w = evt.widget
        while w:
            if w == left_pane:
                left_canvas.yview_scroll(int(-1 * (evt.delta / 120)), "units")
                break
            w = w.master if hasattr(w, "master") else None

    root.bind_all("<MouseWheel>", _scroll_canvas)
    left_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    left_scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    # All main form content goes into content_frame (scrollable)
    main = content_frame

    # Model list: friendly display names; prefer "LTX 2.3 22B Distilled" when available
    _raw = list(getattr(wgp, "displayed_model_types", None) or [])
    if not _raw:
        _raw = list(getattr(wgp, "models_def", {}).keys())
    if not _raw:
        _raw = ["ltxv_13B", "ltx2_19B", "ltx2_22B", "ltx2_22B_distilled"]
    def _model_order(name):
        if name.startswith("ltx2_22B"): return (0, name)
        if name.startswith("ltx2_19B"): return (1, name)
        if name.startswith("ltxv"): return (2, name)
        return (3, name)
    _raw = sorted(_raw, key=_model_order)

    def _display_name(mt):
        md = getattr(wgp, "models_def", {}).get(mt) or {}
        name = (md.get("model") or {}).get("name") if isinstance(md.get("model"), dict) else None
        if not name:
            name = md.get("name") or mt
        return str(name).strip() or mt

    model_display_list = [_display_name(m) for m in _raw]
    model_type_list = _raw
    last_model = (getattr(wgp, "server_config", None) or {}).get("last_model_type", "")
    default_model = last_model if last_model in model_type_list else (model_type_list[0] if model_type_list else "")
    if default_model not in model_type_list and "ltx2_22B_distilled" in model_type_list:
        default_model = "ltx2_22B_distilled"
    default_idx = model_type_list.index(default_model) if default_model in model_type_list else 0

    main = ttk.Frame(root, padding=10)
    main.pack(fill=tk.BOTH, expand=True)

    ttk.Label(main, text="Model", font=("", 10, "bold")).pack(anchor=tk.W)
    model_combo = ttk.Combobox(main, values=model_display_list, state="readonly", width=50)
    model_combo.current(default_idx)
    model_combo.pack(fill=tk.X, pady=(0, 8))

    def get_selected_model_type():
        i = model_combo.current()
        if 0 <= i < len(model_type_list):
            return model_type_list[i]
        return model_type_list[0] if model_type_list else ""

    ttk.Label(main, text="Prompt", font=("", 10, "bold")).pack(anchor=tk.W)
    prompt_text = scrolledtext.ScrolledText(main, height=5, width=50, wrap=tk.WORD, font=("Segoe UI", 10), bg=DARK_ENTRY, fg=DARK_FG, insertbackground=DARK_FG, selectbackground=DARK_ACCENT, selectforeground=DARK_FG)
    prompt_text.pack(fill=tk.BOTH, expand=True, pady=(0, 8))
    prompt_text.insert(tk.END, "A calm ocean wave rolling onto a sandy beach at sunset.")

    # Generation settings: resolution/category, frames/duration
    gen_frame = ttk.LabelFrame(main, text="Generation settings")
    gen_frame.pack(fill=tk.X, pady=(0, 8))

    resolution_choices, _ = wgp.get_resolution_choices(None, None)
    # Keep (label,res) pairs for mapping back to WxH
    _all_res_pairs = list(resolution_choices or [])

    def _ratio_from_label(lbl: str):
        m = re.search(r"\(([^)]+)\)\s*$", str(lbl or ""))
        return m.group(1) if m else ""

    def _model_def_for(mt: str):
        md = getattr(wgp, "models_def", {}).get(mt)
        return md if isinstance(md, dict) else {}

    def _get_model_fps(mt: str) -> int:
        md = _model_def_for(mt)
        try:
            return int(md.get("fps", 24) or 24)
        except Exception:
            return 24

    # Category (480p/720p/1080p...) + resolution dropdown
    row = ttk.Frame(gen_frame)
    row.pack(fill=tk.X, pady=2)
    ttk.Label(row, text="Category:", width=12, anchor=tk.W).pack(side=tk.LEFT, padx=(0, 4))
    category_var = tk.StringVar(value="480p")
    category_combo = ttk.Combobox(row, textvariable=category_var, state="readonly", width=10)
    category_combo.pack(side=tk.LEFT, padx=(0, 12))
    ttk.Label(row, text="Resolution:", width=10, anchor=tk.W).pack(side=tk.LEFT, padx=(0, 4))
    resolution_var = tk.StringVar(value="832x480")
    resolution_combo = ttk.Combobox(row, textvariable=resolution_var, state="readonly", width=24)
    resolution_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)

    ratio_label = ttk.Label(gen_frame, text="Aspect ratio: -")
    ratio_label.pack(anchor=tk.W, pady=(2, 0))

    # Frames + duration (slider and spinner both control the same value)
    FRAMES_MIN, FRAMES_MAX = 17, 737
    row2 = ttk.Frame(gen_frame)
    row2.pack(fill=tk.X, pady=(6, 2))
    ttk.Label(row2, text="Frames:", width=12, anchor=tk.W).pack(side=tk.LEFT, padx=(0, 4))
    frames_var = tk.IntVar(value=241)
    frames_spin = ttk.Spinbox(row2, from_=FRAMES_MIN, to=3000, textvariable=frames_var, width=10)
    frames_spin.pack(side=tk.LEFT, padx=(0, 8))
    duration_label = ttk.Label(row2, text="Duration: -")
    duration_label.pack(side=tk.LEFT, padx=(12, 0))

    row2b = ttk.Frame(gen_frame)
    row2b.pack(fill=tk.X, pady=(2, 4))
    ttk.Label(row2b, text="", width=12).pack(side=tk.LEFT, padx=(0, 4))
    frames_slider = ttk.Scale(
        row2b, from_=FRAMES_MIN, to=FRAMES_MAX, orient=tk.HORIZONTAL,
        command=lambda v: frames_var.set(round(float(v)))
    )
    frames_slider.set(241)
    frames_slider.pack(side=tk.LEFT, fill=tk.X, expand=True)
    def _update_duration_label():
        mt = get_selected_model_type()
        fps = _get_model_fps(mt)
        dur = float(frames_var.get() or 0) / float(max(1, fps))
        duration_label.configure(text=f"Duration: {dur:.2f}s @ {fps} fps")

    # Keep slider in sync when spinbox (frames_var) is edited; update duration when frames change (slider or spinner)
    def _frames_sync(*_):
        try:
            n = int(frames_var.get() or 241)
            n = min(FRAMES_MAX, max(FRAMES_MIN, n))
            frames_slider.set(n)
        except (ValueError, tk.TclError):
            pass
        _update_duration_label()
    frames_var.trace_add("write", _frames_sync)

    def _group_res_pairs_for_model(mt: str, selected_res: str):
        md = _model_def_for(mt)
        pairs, sel = wgp.get_resolution_choices(selected_res, md.get("resolutions"))
        groups, group_pairs, sel_group = wgp.group_resolutions(md, pairs, sel)
        return groups, group_pairs, sel_group, sel

    def _refresh_resolution_dropdowns(*_):
        mt = get_selected_model_type()
        md = _model_def_for(mt)
        # default from model's default settings
        try:
            defaults = wgp.get_default_settings(mt)
            selected_res = defaults.get("resolution") or resolution_var.get() or "832x480"
            if isinstance(selected_res, str) and "x" in selected_res:
                resolution_var.set(selected_res)
        except Exception:
            selected_res = resolution_var.get() or "832x480"

        groups, group_pairs, sel_group, selected_res = _group_res_pairs_for_model(mt, selected_res)
        if groups:
            category_combo.configure(values=groups)
            if category_var.get() not in groups:
                category_var.set(sel_group or groups[0])
        else:
            category_combo.configure(values=["Locked"])
            category_var.set("Locked")

        # filter to selected category
        chosen_group = category_var.get()
        if chosen_group and chosen_group != "Locked":
            # recompute group pairs based on chosen group
            pairs, sel = wgp.get_resolution_choices(selected_res, md.get("resolutions"))
            grouped = {}
            for lab, res in pairs:
                g = wgp.categorize_resolution(res)
                grouped.setdefault(g, []).append((lab, res))
            group_pairs = grouped.get(chosen_group, group_pairs)

        labels = [lab for lab, _ in group_pairs] if group_pairs else [lab for lab, _ in _all_res_pairs]
        label_to_res = {lab: res for lab, res in (group_pairs or _all_res_pairs)}
        resolution_combo.configure(values=labels)

        # Try to set current label matching selected_res
        current_label = None
        for lab, res in (group_pairs or _all_res_pairs):
            if res == selected_res:
                current_label = lab
                break
        if current_label is None and labels:
            current_label = labels[0]
        if current_label:
            resolution_var.set(current_label)
            ratio = _ratio_from_label(current_label)
            ratio_label.configure(text=f"Aspect ratio: {ratio or '-'}")

        _update_duration_label()

    def _selected_resolution_value() -> str:
        # resolution_var holds the LABEL; map to WxH
        mt = get_selected_model_type()
        md = _model_def_for(mt)
        # base list depends on category, but for mapping we can search all choices for model
        current_label = resolution_var.get()
        pairs, _ = wgp.get_resolution_choices(None, md.get("resolutions"))
        for lab, res in (pairs or []):
            if lab == current_label:
                return res
        # fallback: if user typed WxH (shouldn't, readonly) or label missing
        if "x" in current_label:
            return current_label
        # fallback to default
        try:
            defaults = wgp.get_default_settings(mt)
            return defaults.get("resolution") or "832x480"
        except Exception:
            return "832x480"

    model_combo.bind("<<ComboboxSelected>>", _refresh_resolution_dropdowns)
    category_combo.bind("<<ComboboxSelected>>", _refresh_resolution_dropdowns)
    resolution_combo.bind("<<ComboboxSelected>>", _refresh_resolution_dropdowns)
    frames_spin.bind("<KeyRelease>", _refresh_resolution_dropdowns)
    frames_spin.bind("<<Increment>>", _refresh_resolution_dropdowns)
    frames_spin.bind("<<Decrement>>", _refresh_resolution_dropdowns)
    _refresh_resolution_dropdowns()

    # Input media (optional): start image, end image, source video, control video
    media_frame = ttk.LabelFrame(main, text="Input media (optional)")
    media_frame.pack(fill=tk.X, pady=(0, 8))

    _img_ext = (("Images", "*.png *.jpg *.jpeg *.webp *.bmp"), ("All", "*.*"))
    _vid_ext = (("Videos", "*.mp4 *.mkv *.webm *.mov *.avi *.m4v"), ("All", "*.*"))

    def _row(parent, label, ext):
        f = ttk.Frame(parent)
        f.pack(fill=tk.X, pady=2)
        ttk.Label(f, text=label, width=14, anchor=tk.W).pack(side=tk.LEFT, padx=(0, 4))
        var = tk.StringVar()
        ent = ttk.Entry(f, textvariable=var, width=48)
        ent.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))
        def browse_file():
            p = filedialog.askopenfilename(filetypes=ext)
            if p:
                var.set(p)
        ttk.Button(f, text="Browse…", command=browse_file).pack(side=tk.LEFT)
        return var

    start_image_var = _row(media_frame, "Start image:", _img_ext)
    end_image_var = _row(media_frame, "End image:", _img_ext)
    source_video_var = _row(media_frame, "Source video:", _vid_ext)
    control_video_var = _row(media_frame, "Control video:", _vid_ext)

    # Control video process (ControlNet-style: motion / depth / canny)
    control_frame = ttk.LabelFrame(main, text="Control video (ControlNet-style)")
    control_frame.pack(fill=tk.X, pady=(0, 8))
    row_c = ttk.Frame(control_frame)
    row_c.pack(fill=tk.X, pady=2)
    ttk.Label(row_c, text="Control process:", width=14, anchor=tk.W).pack(side=tk.LEFT, padx=(0, 4))
    control_process_var = tk.StringVar(value="")
    control_process_combo = ttk.Combobox(
        row_c, textvariable=control_process_var, state="readonly", width=28
    )
    control_process_combo.pack(side=tk.LEFT, fill=tk.X, expand=True)
    # Default options (LTX-2 distilled); refreshed from model's guide_preprocessing when model changes
    control_process_choices = [
        ("No Control Video", ""),
        ("Transfer Human Motion", "PVG"),
        ("Transfer Depth", "DVG"),
        ("Transfer Canny Edges", "EVG"),
        ("Use LTX-2 raw format", "VG"),
    ]
    control_process_combo["values"] = [t[0] for t in control_process_choices]
    control_process_combo.current(0)

    def get_control_process_value():
        label = control_process_var.get()
        for lbl, val in control_process_choices:
            if lbl == label:
                return val
        return ""

    def refresh_control_process_choices():
        nonlocal control_process_choices
        mt = get_selected_model_type()
        md = _model_def_for(mt)
        gp = md.get("guide_preprocessing")
        if gp and isinstance(gp, dict) and gp.get("selection"):
            sel = gp["selection"]
            labels = gp.get("labels") or {}
            fallback = {"PVG": "Transfer Human Motion", "DVG": "Transfer Depth", "EVG": "Transfer Canny Edges", "VG": "Use raw format"}
            control_process_choices = [("No Control Video", "")]
            for v in sel:
                if v == "":
                    continue
                control_process_choices.append((labels.get(v) or fallback.get(v) or v, v))
        else:
            control_process_choices = [
                ("No Control Video", ""),
                ("Transfer Human Motion", "PVG"),
                ("Transfer Depth", "DVG"),
                ("Transfer Canny Edges", "EVG"),
                ("Use LTX-2 raw format", "VG"),
            ]
        control_process_combo["values"] = [c[0] for c in control_process_choices]
        control_process_combo.current(0)

    # ----- Right pane: embedded preview + LoRAs -----
    preview_embed_frame = ttk.LabelFrame(right_pane, text="Preview")
    preview_embed_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 8))
    preview_path_label = ttk.Label(preview_embed_frame, text="No video yet", wraplength=280)
    preview_path_label.pack(anchor=tk.W, padx=4, pady=2)
    preview_img_label = ttk.Label(preview_embed_frame, text="Preview will appear here when a run starts.", anchor=tk.CENTER)
    preview_img_label.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

    lora_frame = ttk.LabelFrame(right_pane, text="LoRAs")
    lora_frame.pack(fill=tk.BOTH, expand=True, pady=(0, 8))

    lora_top = ttk.Frame(lora_frame)
    lora_top.pack(fill=tk.X, pady=(0, 4))
    ttk.Label(lora_top, text="Activated LoRAs:", width=14, anchor=tk.W).pack(side=tk.LEFT)
    lora_dir_label = ttk.Label(lora_top, text="")
    lora_dir_label.pack(side=tk.LEFT, fill=tk.X, expand=True)

    lora_list = tk.Listbox(lora_frame, selectmode=tk.MULTIPLE, height=6, bg=DARK_ENTRY, fg=DARK_FG, selectbackground=DARK_ACCENT, selectforeground=DARK_FG, font=("Segoe UI", 9))
    lora_list.pack(fill=tk.BOTH, expand=True, padx=2, pady=(0, 6))

    ttk.Label(lora_frame, text="LoRA multipliers (space or newline, default 1.0):").pack(anchor=tk.W)
    lora_mult_text = scrolledtext.ScrolledText(lora_frame, height=2, wrap=tk.WORD, font=("Consolas", 9), bg=DARK_ENTRY, fg=DARK_FG, insertbackground=DARK_FG)
    lora_mult_text.pack(fill=tk.X, expand=False, padx=2, pady=(0, 2))

    lora_paths_cache = []

    def refresh_lora_list():
        nonlocal lora_paths_cache
        mt = get_selected_model_type()
        try:
            ldir = wgp.get_lora_dir(mt)
        except Exception:
            ldir = ""
        lora_dir_label.configure(text=ldir or "(no lora dir)")
        lora_list.delete(0, tk.END)
        lora_paths_cache = []
        if not ldir or not os.path.isdir(ldir):
            return
        # show safetensors first
        exts = (".safetensors", ".pt", ".ckpt", ".bin")
        files = []
        try:
            for n in os.listdir(ldir):
                if n.lower().endswith(exts):
                    files.append(n)
        except Exception:
            files = []
        files.sort(key=lambda s: s.lower())
        for n in files:
            lora_list.insert(tk.END, n)
            lora_paths_cache.append(os.path.join(ldir, n))

    def on_model_change_refresh_loras(_evt=None):
        refresh_lora_list()
        _refresh_resolution_dropdowns()
        refresh_control_process_choices()

    model_combo.bind("<<ComboboxSelected>>", on_model_change_refresh_loras)
    refresh_lora_list()
    refresh_control_process_choices()

    lora_btns = ttk.Frame(lora_frame)
    lora_btns.pack(fill=tk.X, pady=(2, 0))
    ttk.Button(lora_btns, text="Refresh LoRAs", command=refresh_lora_list).pack(side=tk.LEFT)
    ttk.Button(lora_btns, text="Clear selection", command=lambda: lora_list.selection_clear(0, tk.END)).pack(side=tk.LEFT, padx=(8, 0))

    # Bottom row: left = output/steps/seed/progress/run, right = Log (wider, less tall)
    bottom_row = ttk.Frame(main)
    bottom_left = ttk.Frame(bottom_row)
    bottom_right = ttk.Frame(bottom_row)

    opts = ttk.Frame(bottom_left)
    opts.pack(fill=tk.X, pady=2)

    ttk.Label(opts, text="Output dir:").pack(side=tk.LEFT, padx=(0, 4))
    output_var = tk.StringVar(value="outputs")
    output_entry = ttk.Entry(opts, textvariable=output_var, width=24)
    output_entry.pack(side=tk.LEFT, padx=(0, 8))
    def browse():
        d = filedialog.askdirectory(initialdir=output_var.get() or ".")
        if d:
            output_var.set(d)
    ttk.Button(opts, text="Browse…", command=browse).pack(side=tk.LEFT)

    steps_seed_row = ttk.Frame(bottom_left)
    steps_seed_row.pack(fill=tk.X, pady=2)
    ttk.Label(steps_seed_row, text="Steps").pack(side=tk.LEFT, padx=(0, 4))
    steps_var = tk.StringVar(value="30")
    steps_entry = ttk.Entry(steps_seed_row, textvariable=steps_var, width=8)
    steps_entry.pack(side=tk.LEFT, padx=(0, 12))
    ttk.Label(steps_seed_row, text="Seed (-1 = random)").pack(side=tk.LEFT, padx=(0, 4))
    seed_var = tk.StringVar(value="-1")
    seed_entry = ttk.Entry(steps_seed_row, textvariable=seed_var, width=10)
    seed_entry.pack(side=tk.LEFT)

    # Progress + Preview
    progress_frame = ttk.Frame(bottom_left)
    progress_frame.pack(fill=tk.X, pady=(2, 4))

    progress_var = tk.DoubleVar(value=0.0)
    progress_bar = ttk.Progressbar(
        progress_frame,
        orient="horizontal",
        mode="determinate",
        maximum=100.0,
        variable=progress_var,
    )
    progress_bar.pack(side=tk.LEFT, fill=tk.X, expand=True)

    progress_label = ttk.Label(progress_frame, text="Idle")
    progress_label.pack(side=tk.LEFT, padx=(8, 0))

    preview_state = {
        "img_ref": None,
        "current_video": None,
        "last_mtime": 0.0,
        "running": False,
        "output_dir": None,
        "path_label": preview_path_label,
        "img_label": preview_img_label,
    }

    def _find_latest_video(out_dir: str):
        if not out_dir or not os.path.isdir(out_dir):
            return None, 0.0
        exts = (".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v")
        best = None
        best_mtime = 0.0
        try:
            for name in os.listdir(out_dir):
                if not name.lower().endswith(exts):
                    continue
                p = os.path.join(out_dir, name)
                try:
                    m = os.path.getmtime(p)
                except Exception:
                    continue
                if m >= best_mtime:
                    best_mtime = m
                    best = p
        except Exception:
            return None, 0.0
        return best, best_mtime

    def _read_first_frame(video_path: str):
        if cv2 is None or Image is None or ImageTk is None:
            return None, "Preview needs opencv-python + pillow (cv2/PIL not available)"
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            return None, "Could not open video (still being written?)"
        ok, frame = cap.read()
        cap.release()
        if not ok or frame is None:
            return None, "Could not read video frame"
        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        pil = Image.fromarray(frame)
        pil.thumbnail((640, 360))
        return ImageTk.PhotoImage(pil), None

    def refresh_preview():
        if not preview_state["running"]:
            return
        out_dir = preview_state["output_dir"]
        latest, mtime = _find_latest_video(out_dir)
        if latest and (latest != preview_state["current_video"] or mtime > preview_state["last_mtime"]):
            preview_state["current_video"] = latest
            preview_state["last_mtime"] = mtime
            pl = preview_state.get("path_label")
            il = preview_state.get("img_label")
            if pl is not None:
                pl.configure(text=os.path.basename(latest))
            img, err = _read_first_frame(latest)
            if img is not None and il is not None:
                preview_state["img_ref"] = img
                il.configure(image=img, text="")
            elif err and il is not None:
                il.configure(image="", text=err[:80])
        root.after(1500, refresh_preview)

    def open_latest_video():
        out_dir = (output_var.get() or "").strip()
        latest, _ = _find_latest_video(out_dir)
        if not latest:
            messagebox.showinfo("No video found", "No output video found in the output directory yet.")
            return
        try:
            os.startfile(latest)  # Windows
        except Exception as e:
            messagebox.showerror("Open failed", str(e))

    preview_btns = ttk.Frame(bottom_left)
    preview_btns.pack(fill=tk.X, pady=(0, 4))
    ttk.Button(preview_btns, text="Open latest video", command=open_latest_video).pack(side=tk.LEFT)

    out_frame = ttk.LabelFrame(bottom_right, text="Log")
    out_frame.pack(fill=tk.BOTH, expand=True)
    log_text = scrolledtext.ScrolledText(out_frame, height=6, wrap=tk.WORD, font=("Consolas", 9), bg=DARK_ENTRY, fg=DARK_FG, insertbackground=DARK_FG, selectbackground=DARK_ACCENT, selectforeground=DARK_FG)
    log_text.pack(fill=tk.BOTH, expand=True)

    def log(msg, end="\n"):
        log_text.insert(tk.END, msg + end)
        log_text.see(tk.END)
        root.update_idletasks()

    progress_re = re.compile(r"\[(\d+)\s*/\s*(\d+)\]")

    def set_progress(step=None, total=None, text=None):
        if text is not None:
            progress_label.configure(text=text[:60])
        if step is None or total is None or total == 0:
            progress_bar.configure(mode="indeterminate")
            progress_bar.start(10)
            return
        progress_bar.stop()
        progress_bar.configure(mode="determinate")
        pct = max(0.0, min(100.0, 100.0 * (float(step) / float(total))))
        progress_var.set(pct)

    def run_generation():
        model_type = get_selected_model_type()
        prompt = prompt_text.get("1.0", tk.END).strip()
        if not prompt:
            messagebox.showwarning("Prompt missing", "Enter a prompt.")
            return
        if not model_type:
            messagebox.showwarning("Model missing", "Select a model.")
            return

        try:
            defaults = wgp.get_default_settings(model_type)
        except Exception as e:
            messagebox.showerror("Settings error", str(e))
            return

        params = {**defaults, "model_type": model_type, "prompt": prompt}
        # Resolution / frames
        params["resolution"] = _selected_resolution_value()
        params["video_length"] = int(frames_var.get() or params.get("video_length") or 81)
        try:
            s = steps_var.get().strip()
            if s:
                params["num_inference_steps"] = int(s)
        except ValueError:
            pass
        try:
            s = seed_var.get().strip()
            if s:
                params["seed"] = int(s)
        except ValueError:
            pass

        # Optional input media: set paths and prompt-type flags so pipeline uses them
        image_prompt_type = params.get("image_prompt_type") or ""
        video_prompt_type = params.get("video_prompt_type") or ""
        start_path = (start_image_var.get() or "").strip()
        end_path = (end_image_var.get() or "").strip()
        source_path = (source_video_var.get() or "").strip()
        control_path = (control_video_var.get() or "").strip()
        if start_path and os.path.isfile(start_path):
            params["image_start"] = [start_path]
            if "S" not in image_prompt_type:
                image_prompt_type += "S"
        if end_path and os.path.isfile(end_path):
            params["image_end"] = [end_path]
            if "E" not in image_prompt_type:
                image_prompt_type += "E"
        if source_path and os.path.isfile(source_path):
            params["video_source"] = source_path
            if "V" not in image_prompt_type:
                image_prompt_type += "V"
        control_process = get_control_process_value()
        if control_path and os.path.isfile(control_path) and control_process:
            params["video_guide"] = control_path
            if "V" not in video_prompt_type:
                video_prompt_type += "V"
            video_prompt_type += control_process  # e.g. PVG, DVG, EVG, VG (ControlNet-style)
        params["image_prompt_type"] = image_prompt_type
        params["video_prompt_type"] = video_prompt_type

        # LoRAs
        selected_indices = list(lora_list.curselection())
        if selected_indices:
            selected_paths = [lora_paths_cache[i] for i in selected_indices if 0 <= i < len(lora_paths_cache)]
            params["activated_loras"] = selected_paths
        else:
            params["activated_loras"] = []
        params["loras_multipliers"] = (lora_mult_text.get("1.0", tk.END) or "").strip()

        task = {"id": 1, "params": params, "prompt": prompt, "plugin_data": {}}
        fd, path = tempfile.mkstemp(suffix=".json", prefix="wgp_gui_")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump([task], f, indent=2)
        except Exception as e:
            messagebox.showerror("Error", f"Failed to write temp file: {e}")
            return

        out_dir = output_var.get().strip() or "outputs"
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wgp_standalone.py")
        cmd = [sys.executable, script, "--process", path, "--output-dir", out_dir]

        preview_state["running"] = True
        preview_state["output_dir"] = out_dir
        preview_state["current_video"] = None
        preview_state["last_mtime"] = 0.0
        progress_var.set(0.0)
        set_progress(step=None, total=None, text="Starting…")
        root.after(200, refresh_preview)

        log("Running: " + " ".join(cmd) + "\n")
        log("Processing… (this may take a long time)\n")

        def run():
            try:
                proc = subprocess.Popen(
                    cmd,
                    cwd=os.path.dirname(os.path.abspath(__file__)),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                )
                for line in proc.stdout:
                    m = progress_re.search(line)
                    if m:
                        try:
                            step = int(m.group(1))
                            total = int(m.group(2))
                            # best-effort extract trailing message
                            msg = line[m.end():].strip()
                            root.after(0, lambda s=step, t=total, msg=msg: set_progress(s, t, msg or f"{s}/{t}"))
                        except Exception:
                            pass
                    root.after(0, lambda l=line: log(l, end=""))
                proc.wait()
                root.after(0, lambda: log(f"\nExit code: {proc.returncode}\n"))
                root.after(0, lambda: progress_bar.stop())
                root.after(0, lambda: progress_bar.configure(mode="determinate"))
                root.after(0, lambda: progress_var.set(100.0 if proc.returncode == 0 else progress_var.get()))
                root.after(0, lambda: progress_label.configure(text="Done" if proc.returncode == 0 else "Error"))
                if proc.returncode == 0:
                    root.after(0, lambda: messagebox.showinfo("Done", "Generation finished. Check the output directory."))
                else:
                    root.after(0, lambda: messagebox.showwarning("Finished with errors", f"Exit code: {proc.returncode}"))
            except Exception as e:
                root.after(0, lambda: log(f"Error: {e}\n"))
                root.after(0, lambda: messagebox.showerror("Error", str(e)))
            finally:
                preview_state["running"] = False
                try:
                    os.unlink(path)
                except Exception:
                    pass

        threading.Thread(target=run, daemon=True).start()

    btn_run = ttk.Button(bottom_left, text="Run generation", command=run_generation)
    btn_run.pack(pady=(4, 0))

    # Pack bottom row: controls left, log right
    bottom_left.pack(side=tk.LEFT, fill=tk.Y, padx=(0, 10))
    bottom_right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    bottom_row.pack(fill=tk.BOTH, expand=True, pady=(4, 0))

    root.mainloop()


if __name__ == "__main__":
    run_gui()
