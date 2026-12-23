"""
app_tkinter.py
GUI Tkinter (style flat modern inspiré Apple) :
- 1 onglet par piste (01_instanced_spheres, 02_locked_particles, 03_point_cloud_sprites, 04_vertex_colors_remesh)
- Temps A : Pipeline complet (avec purge auto des fichiers de travail au démarrage)
- Temps B : Filtrage par zones Mixamo -> nouveau .blend suffixé + bouton 'Ouvrir zones dans Blender'
- Console de logs temps réel alimentée via ProcessRunner + queue
"""

from __future__ import annotations

import json
import queue
import subprocess
import sys
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.common.process_runner import LogEvent, ProcessRunner, drain_queue

TRACKS = [
    ("01_instanced_spheres", "01"),
    ("02_locked_particles", "02"),
    ("03_point_cloud_sprites", "03"),
    ("04_vertex_colors_remesh", "04"),
]

COMMON_EXCLUSIONS = [
    "Ch22_Eyelashes",
    "Ch22_Hair",
    "Eyelashes",
    "Hair",
    "Eyebrows",
    "Eyes",
    "Teeth",
    "Tongue",
    "Beard",
    "Mustache",
    "Glasses",
    "Hat",
    "Helmet",
    "Bag",
    "Backpack",
    "Jewelry",
    "Props",
    "Accessories",
]

DISTRIBUTION_OPTIONS = [
    (
        "vertices",
        "Sommets",
        0.12,
        0.10,
        "Répartition sur les sommets filtrés par seed fixe (défauts : 0.12 / 0.10).",
    ),
    (
        "surface",
        "Surface",
        0.04,
        0.045,
        "Répartition uniforme sur la surface des faces, densité plafonnée (défauts : 0.04 / 0.045).",
    ),
    (
        "edges",
        "Arêtes",
        0.10,
        0.05,
        "Répartition le long des arêtes pour un rendu filaire/graphique (défauts : 0.10 / 0.05).",
    ),
    (
        "faces",
        "Centres de faces",
        0.15,
        0.07,
        "Une sphère/particule/sprite par face sélectionnée pour un effet mosaïque (défauts : 0.15 / 0.07).",
    ),
]

DISTRIBUTION_PRESETS = {
    value: (ratio, radius) for value, _label, ratio, radius, _tip in DISTRIBUTION_OPTIONS
}

ZONE_OPTIONS = [
    ("arms", "Bras", "Conserve les éléments sur les bras / épaules."),
    ("hands", "Mains", "Conserve les éléments sur les mains / poignets / doigts."),
    ("feet", "Pieds", "Conserve les éléments sur les pieds / chevilles / orteils."),
    ("legs", "Jambes", "Conserve les éléments sur les jambes / cuisses."),
    ("torso", "Torse", "Conserve les éléments sur le bassin / torse."),
    ("head", "Tête", "Conserve les éléments sur la tête / cou."),
]

PARTICLES_RENDER_MODE_OPTIONS = [
    ("instances", "Instances 3D (icosphères)"),
    ("points_shader", "Points / sprites shader"),
]

SPRITE_MODE_OPTIONS = [
    ("billboards", "Billboards (quads orientés caméra)"),
    ("points", "Points Cycles"),
]

REMESH_MODE_OPTIONS = [
    ("VOXEL", "Voxel"),
    ("BLOCKS", "Blocs"),
    ("SHARP", "Sharp"),
]


class Tooltip:
    """Bulle d'aide légère au survol d'un widget Tkinter."""

    def __init__(self, widget: tk.Widget, text: str, delay_ms: int = 350) -> None:
        self.widget = widget
        self.text = text
        self.delay_ms = delay_ms
        self._tip_window: tk.Toplevel | None = None
        self._after_id: str | None = None

        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _event=None) -> None:
        self._cancel()
        self._after_id = self.widget.after(self.delay_ms, self._show)

    def _cancel(self) -> None:
        if self._after_id is not None:
            self.widget.after_cancel(self._after_id)
            self._after_id = None

    def _show(self) -> None:
        if self._tip_window is not None or not self.text:
            return
        x = self.widget.winfo_rootx() + 14
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
        tw = tk.Toplevel(self.widget)
        tw.wm_overrideredirect(True)
        tw.wm_geometry(f"+{x}+{y}")
        label = tk.Label(
            tw,
            text=self.text,
            justify="left",
            background="#1D1D1F",
            foreground="#FFFFFF",
            relief="flat",
            padx=8,
            pady=5,
            font=("Segoe UI", 9),
            wraplength=320,
        )
        label.pack()
        self._tip_window = tw

    def _hide(self, _event=None) -> None:
        self._cancel()
        if self._tip_window is not None:
            self._tip_window.destroy()
            self._tip_window = None


class RangeTimeline(tk.Canvas):
    """Timeline interactive permettant de sélectionner un intervalle [start, end] par glisser."""

    def __init__(
        self,
        parent: tk.Widget,
        start_var: tk.StringVar,
        end_var: tk.StringVar,
        min_frame: int = 1,
        max_frame: int = 250,
        height: int = 44,
    ) -> None:
        super().__init__(
            parent,
            height=height,
            bg="#F5F5F7",
            highlightthickness=1,
            highlightbackground="#E2E2E7",
        )
        self.start_var = start_var
        self.end_var = end_var
        self.min_frame = min_frame
        self.max_frame = max(min_frame + 1, max_frame)
        self._drag_mode: str | None = None
        self._drag_offset = 0
        self._syncing = False

        self.bind("<Configure>", lambda _e: self.redraw())
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)

        self.start_var.trace_add("write", lambda *_: self._on_var_changed())
        self.end_var.trace_add("write", lambda *_: self._on_var_changed())

    def set_bounds(self, min_frame: int, max_frame: int) -> None:
        self.min_frame = min_frame
        self.max_frame = max(min_frame + 1, max_frame)
        s = self._safe_int(self.start_var.get(), self.min_frame)
        e = self._safe_int(self.end_var.get(), min(self.max_frame, self.min_frame + 9))
        s = max(self.min_frame, min(s, self.max_frame))
        e = max(s, min(e, self.max_frame))
        self._syncing = True
        self.start_var.set(str(s))
        self.end_var.set(str(e))
        self._syncing = False
        self.redraw()

    @staticmethod
    def _safe_int(raw: str, fallback: int) -> int:
        try:
            return int(float(raw.strip()))
        except ValueError:
            return fallback

    def _on_var_changed(self) -> None:
        if self._syncing:
            return
        self.redraw()

    def _track_geometry(self) -> tuple[int, int, int]:
        pad_x = 14
        width = max(self.winfo_width(), 120)
        x0 = pad_x
        x1 = width - pad_x
        y_mid = max(self.winfo_height(), 44) // 2
        return x0, x1, y_mid

    def _frame_to_x(self, frame: int) -> float:
        x0, x1, _ = self._track_geometry()
        span = max(1, self.max_frame - self.min_frame)
        ratio = (frame - self.min_frame) / span
        return x0 + ratio * (x1 - x0)

    def _x_to_frame(self, x: float) -> int:
        x0, x1, _ = self._track_geometry()
        span = max(1, self.max_frame - self.min_frame)
        ratio = (x - x0) / max(1, x1 - x0)
        ratio = max(0.0, min(1.0, ratio))
        return int(round(self.min_frame + ratio * span))

    def redraw(self) -> None:
        self.delete("all")
        x0, x1, y_mid = self._track_geometry()
        start_f = max(
            self.min_frame, min(self._safe_int(self.start_var.get(), self.min_frame), self.max_frame)
        )
        end_f = max(start_f, min(self._safe_int(self.end_var.get(), self.max_frame), self.max_frame))

        self.create_line(x0, y_mid, x1, y_mid, fill="#D1D1D6", width=6, capstyle="round")

        ticks = 10
        for i in range(ticks + 1):
            tx = x0 + (i / ticks) * (x1 - x0)
            self.create_line(tx, y_mid + 8, tx, y_mid + 14, fill="#A1A1A6", width=1)

        xs = self._frame_to_x(start_f)
        xe = self._frame_to_x(end_f)
        self.create_line(xs, y_mid, xe, y_mid, fill="#007AFF", width=6, capstyle="round")

        for hx, tag in ((xs, "start"), (xe, "end")):
            self.create_oval(
                hx - 7,
                y_mid - 9,
                hx + 7,
                y_mid + 9,
                fill="#FFFFFF",
                outline="#007AFF",
                width=2,
                tags=tag,
            )

        self.create_text(x0, 9, text=f"{self.min_frame}", anchor="w", fill="#6E6E73", font=("Segoe UI", 8))
        self.create_text(x1, 9, text=f"{self.max_frame}", anchor="e", fill="#6E6E73", font=("Segoe UI", 8))

    def _on_press(self, event: tk.Event) -> None:
        start_f = self._safe_int(self.start_var.get(), self.min_frame)
        end_f = self._safe_int(self.end_var.get(), self.max_frame)
        xs = self._frame_to_x(start_f)
        xe = self._frame_to_x(end_f)

        if abs(event.x - xs) <= 10:
            self._drag_mode = "start"
        elif abs(event.x - xe) <= 10:
            self._drag_mode = "end"
        elif xs < event.x < xe:
            self._drag_mode = "range"
            self._drag_offset = self._x_to_frame(event.x) - start_f
        else:
            clicked = self._x_to_frame(event.x)
            if abs(clicked - start_f) <= abs(clicked - end_f):
                self._drag_mode = "start"
                self._set_range(clicked, end_f)
            else:
                self._drag_mode = "end"
                self._set_range(start_f, clicked)

    def _on_drag(self, event: tk.Event) -> None:
        if not self._drag_mode:
            return
        start_f = self._safe_int(self.start_var.get(), self.min_frame)
        end_f = self._safe_int(self.end_var.get(), self.max_frame)
        cur = self._x_to_frame(event.x)

        if self._drag_mode == "start":
            self._set_range(min(cur, end_f), end_f)
        elif self._drag_mode == "end":
            self._set_range(start_f, max(cur, start_f))
        elif self._drag_mode == "range":
            length = end_f - start_f
            new_start = max(self.min_frame, min(cur - self._drag_offset, self.max_frame - length))
            self._set_range(new_start, new_start + length)

    def _on_release(self, _event: tk.Event) -> None:
        self._drag_mode = None

    def _set_range(self, start_f: int, end_f: int) -> None:
        self._syncing = True
        self.start_var.set(str(start_f))
        self.end_var.set(str(end_f))
        self._syncing = False
        self.redraw()


class TrackTabState:
    """État UI et widgets associés à un onglet de piste (01, 02, 03 ou 04)."""

    def __init__(self, track_name: str, mode: str) -> None:
        self.track_name = track_name
        self.mode = mode  # "01" | "02" | "03" | "04"
        self.default_radius = "0.05" if mode == "03" else ("0.06" if mode == "02" else "0.10")

        self.fbx_var = tk.StringVar()
        self.out_var = tk.StringVar()
        self.fps_var = tk.StringVar(value="30")
        self.ratio_var = tk.StringVar(value="0.12")
        self.radius_var = tk.StringVar(value=self.default_radius)
        self.seed_var = tk.StringVar(value="42")
        self.jitter_var = tk.StringVar(value="0.0")
        self.distribution_var = tk.StringVar(value="vertices")
        self.render_mode_var = tk.StringVar(value="instances")
        self.sprite_mode_var = tk.StringVar(value="billboards")
        self.remesh_mode_var = tk.StringVar(value="VOXEL")
        self.voxel_size_var = tk.StringVar(value="0.025")
        self.extra_exclude_var = tk.StringVar(value="")

        self.frame_start_var = tk.StringVar(value="1")
        self.frame_end_var = tk.StringVar(value="10")
        self.frame_info_var = tk.StringVar(value="Frames : inconnues")
        self.exclude_all_var = tk.BooleanVar(value=False)
        self.apply_zones_in_pipeline_var = tk.BooleanVar(value=False)

        self.exclude_checks: dict[str, tk.BooleanVar] = {}
        self.zone_checks: dict[str, tk.BooleanVar] = {}
        self._syncing_exclude_all = False
        self.auto_inspect_pending = False

        self.timeline: RangeTimeline | None = None
        self.run_btn: ttk.Button | None = None
        self.pipeline_btn: ttk.Button | None = None
        self.open_blender_btn: ttk.Button | None = None
        self.stop_btn: ttk.Button | None = None
        self.filter_btn: ttk.Button | None = None
        self.open_zones_blender_btn: ttk.Button | None = None


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("3D Models Apparence — Mixamo 30 fps")
        self.geometry("1180x980")
        self.minsize(980, 780)

        self.config_data = self._load_config()
        self.runner = ProcessRunner()
        self.log_queue: queue.Queue[LogEvent] = queue.Queue()
        self.tab_states: dict[str, TrackTabState] = {}

        self._apply_apple_flat_theme()
        self._build_ui()
        self._refresh_all_blender_buttons_state()
        for state in self.tab_states.values():
            self._probe_fbx_frames(state, auto_inspect_if_missing=False)
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._poll_logs()

    def _load_config(self) -> dict:
        cfg_path = ROOT_DIR / "config" / "project_config.json"
        if cfg_path.exists():
            return json.loads(cfg_path.read_text(encoding="utf-8"))
        return {
            "fps": 30,
            "blender_executable": "C:/Program Files/Blender Foundation/Blender 5.0/blender.exe",
            "mixamo_dir": "assets/mixamo",
        }

    def _blender_exe(self) -> str:
        return self.config_data.get(
            "blender_executable", "C:/Program Files/Blender Foundation/Blender 5.0/blender.exe"
        )

    def _apply_apple_flat_theme(self) -> None:
        bg, surface, border, text, muted, accent = (
            "#F5F5F7",
            "#FFFFFF",
            "#E2E2E7",
            "#1D1D1F",
            "#6E6E73",
            "#007AFF",
        )
        self.configure(bg=bg)
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(".", background=bg, foreground=text, font=("Segoe UI", 10))
        style.configure("Surface.TFrame", background=surface)
        style.configure("Surface.TCheckbutton", background=surface, foreground=text)
        style.configure("Surface.TRadiobutton", background=surface, foreground=text)
        style.configure("Muted.TLabel", background=bg, foreground=muted, font=("Segoe UI", 9))
        style.configure("SurfaceMuted.TLabel", background=surface, foreground=muted, font=("Segoe UI", 9))
        style.configure("Section.TLabel", background=surface, foreground=text, font=("Segoe UI", 10, "bold"))
        style.configure("TNotebook", background=bg, borderwidth=0)
        style.configure(
            "TNotebook.Tab",
            background=bg,
            foreground=muted,
            padding=(16, 8),
            borderwidth=0,
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "TNotebook.Tab",
            background=[("selected", surface)],
            foreground=[("selected", text)],
        )
        style.configure(
            "TEntry", fieldbackground=surface, bordercolor=border, relief="flat", padding=6
        )
        style.configure(
            "Accent.TButton",
            background=accent,
            foreground="#FFFFFF",
            borderwidth=0,
            focusthickness=0,
            padding=(14, 7),
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "Accent.TButton",
            background=[("active", "#0066D6"), ("disabled", "#B4D2F7")],
        )
        style.configure(
            "Success.TButton",
            background="#28A745",
            foreground="#FFFFFF",
            borderwidth=0,
            focusthickness=0,
            padding=(12, 7),
            font=("Segoe UI", 10, "bold"),
        )
        style.map(
            "Success.TButton",
            background=[("active", "#218838"), ("disabled", "#9BD3A8")],
        )
        style.configure(
            "Ghost.TButton",
            background="#EAEAEF",
            foreground=text,
            borderwidth=0,
            focusthickness=0,
            padding=(12, 7),
        )
        style.map("Ghost.TButton", background=[("active", "#DCDCE2")])

    def _build_ui(self) -> None:
        root = ttk.Frame(self, padding=16)
        root.pack(fill="both", expand=True)

        notebook = ttk.Notebook(root)
        notebook.pack(fill="x", expand=False)

        for track_name, mode in TRACKS:
            tab = ttk.Frame(notebook, style="Surface.TFrame", padding=16)
            notebook.add(tab, text=track_name)
            self._build_track_tab(tab, track_name, mode=mode)

        console_hdr = ttk.Frame(root)
        console_hdr.pack(fill="x", pady=(14, 6))
        ttk.Label(console_hdr, text="Console", font=("Segoe UI", 10, "bold")).pack(side="left")
        clr_btn = ttk.Button(
            console_hdr, text="Effacer", style="Ghost.TButton", command=self._clear_console
        )
        clr_btn.pack(side="right")
        Tooltip(clr_btn, "Vide uniquement le texte affiché dans la console (ne supprime aucun fichier).")

        console_wrap = tk.Frame(
            root, bg="#FFFFFF", highlightthickness=1, highlightbackground="#E2E2E7"
        )
        console_wrap.pack(fill="both", expand=True)
        self.console = tk.Text(
            console_wrap,
            bg="#FFFFFF",
            fg="#1D1D1F",
            relief="flat",
            font=("Cascadia Mono", 9),
            wrap="none",
            padx=10,
            pady=8,
            state="disabled",
        )
        scroll_y = ttk.Scrollbar(console_wrap, orient="vertical", command=self.console.yview)
        self.console.configure(yscrollcommand=scroll_y.set)
        scroll_y.pack(side="right", fill="y")
        self.console.pack(side="left", fill="both", expand=True)

        self.console.tag_config("info", foreground="#007AFF")
        self.console.tag_config("err", foreground="#D70015")

    def _build_track_tab(self, parent: ttk.Frame, track_name: str, mode: str) -> None:
        default_fbx = str(
            ROOT_DIR / self.config_data.get("mixamo_dir", "assets/mixamo") / "demo.fbx"
        )
        default_out = str(ROOT_DIR / f"tracks/{track_name}/logs/demo_inspect.json")
        prefix = {"01": "1", "02": "2", "03": "3", "04": "4"}[mode]

        state = TrackTabState(track_name, mode=mode)
        state.fbx_var.set(default_fbx)
        state.out_var.set(default_out)
        state.fps_var.set(str(self.config_data.get("fps", 30)))

        state.fbx_var.trace_add("write", lambda *_: self._on_fbx_changed(state))
        self.tab_states[track_name] = state

        sec_a = ttk.Frame(parent, style="Surface.TFrame")
        sec_a.pack(fill="x")
        sec_a.columnconfigure(1, weight=1)

        ttk.Label(
            sec_a,
            text=f"{prefix}A — Pipeline complet (purge auto au démarrage)",
            style="Section.TLabel",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 6))

        self._row_path(
            sec_a, 1, "FBX source", state.fbx_var, lambda s=state: self._pick_fbx(s), "Chemin du fichier Mixamo .fbx à traiter."
        )
        self._row_path(
            sec_a,
            2,
            "Rapport JSON",
            state.out_var,
            lambda s=state: self._pick_out(s),
            "Destination du rapport d'inspection (meshes, UV, textures, armatures).",
        )

        frames_lbl = ttk.Label(sec_a, text="Frames / Timeline", background="#FFFFFF")
        frames_lbl.grid(row=3, column=0, sticky="nw", pady=4)
        frames_box = ttk.Frame(sec_a, style="Surface.TFrame")
        frames_box.grid(row=3, column=1, columnspan=2, sticky="ew", padx=8, pady=4)

        top_frames = ttk.Frame(frames_box, style="Surface.TFrame")
        top_frames.pack(fill="x")

        info_lbl = ttk.Label(top_frames, textvariable=state.frame_info_var, style="SurfaceMuted.TLabel")
        info_lbl.pack(side="left")
        Tooltip(info_lbl, "Nombre total de frames détectées sur le FBX (action Mixamo / scène).")

        ttk.Label(top_frames, text="Début", background="#FFFFFF").pack(side="left", padx=(16, 4))
        start_entry = ttk.Entry(top_frames, textvariable=state.frame_start_var, width=6)
        start_entry.pack(side="left")

        ttk.Label(top_frames, text="Fin", background="#FFFFFF").pack(side="left", padx=(10, 4))
        end_entry = ttk.Entry(top_frames, textvariable=state.frame_end_var, width=6)
        end_entry.pack(side="left")

        probe_btn = ttk.Button(
            top_frames,
            text="Détecter frames",
            style="Ghost.TButton",
            command=lambda s=state: self._probe_fbx_frames(s, auto_inspect_if_missing=True),
        )
        probe_btn.pack(side="left", padx=(10, 0))

        state.timeline = RangeTimeline(
            frames_box, state.frame_start_var, state.frame_end_var, min_frame=1, max_frame=250
        )
        state.timeline.pack(fill="x", pady=(6, 0))

        fps_lbl = ttk.Label(sec_a, text="FPS", background="#FFFFFF")
        fps_lbl.grid(row=4, column=0, sticky="w", pady=4)
        fps_entry = ttk.Entry(sec_a, textvariable=state.fps_var, width=10)
        fps_entry.grid(row=4, column=1, sticky="w", padx=8, pady=4)

        next_row = 5
        if mode == "04":
            remesh_lbl = ttk.Label(sec_a, text="Mode remesh", background="#FFFFFF")
            remesh_lbl.grid(row=next_row, column=0, sticky="w", pady=4)
            remesh_row = ttk.Frame(sec_a, style="Surface.TFrame")
            remesh_row.grid(row=next_row, column=1, columnspan=2, sticky="w", padx=8, pady=4)
            for value, label in REMESH_MODE_OPTIONS:
                rb = ttk.Radiobutton(
                    remesh_row,
                    text=label,
                    value=value,
                    variable=state.remesh_mode_var,
                    style="Surface.TRadiobutton",
                )
                rb.pack(side="left", padx=(0, 16))
            ttk.Label(remesh_row, text="Voxel (m)", background="#FFFFFF").pack(side="left", padx=(14, 4))
            voxel_entry = ttk.Entry(remesh_row, textvariable=state.voxel_size_var, width=8)
            voxel_entry.pack(side="left")
            Tooltip(voxel_entry, "Taille de voxel (défaut : 0.025). Plus petit = plus détaillé.")
            next_row += 1
        else:
            params_lbl = ttk.Label(sec_a, text="Ratio / Rayon / Seed", background="#FFFFFF")
            params_lbl.grid(row=next_row, column=0, sticky="w", pady=4)
            params_row = ttk.Frame(sec_a, style="Surface.TFrame")
            params_row.grid(row=next_row, column=1, columnspan=2, sticky="w", padx=8, pady=4)

            ttk.Entry(params_row, textvariable=state.ratio_var, width=8).pack(side="left")
            ttk.Entry(params_row, textvariable=state.radius_var, width=8).pack(side="left", padx=(6, 0))
            ttk.Entry(params_row, textvariable=state.seed_var, width=8).pack(side="left", padx=(6, 0))

            preset_btn = ttk.Button(
                params_row,
                text="Défauts du mode",
                style="Ghost.TButton",
                command=lambda s=state: self._apply_distribution_preset(s),
            )
            preset_btn.pack(side="left", padx=(10, 0))

            if mode == "02":
                ttk.Label(params_row, text="Jitter", background="#FFFFFF").pack(side="left", padx=(14, 4))
                jitter_entry = ttk.Entry(params_row, textvariable=state.jitter_var, width=7)
                jitter_entry.pack(side="left")
                Tooltip(jitter_entry, "0.0 = collé strictement à la silhouette Mixamo.")
            next_row += 1

            dist_lbl = ttk.Label(sec_a, text="Répartition", background="#FFFFFF")
            dist_lbl.grid(row=next_row, column=0, sticky="w", pady=4)
            dist_row = ttk.Frame(sec_a, style="Surface.TFrame")
            dist_row.grid(row=next_row, column=1, columnspan=2, sticky="w", padx=8, pady=4)

            for value, label, _ratio, _radius, tip in DISTRIBUTION_OPTIONS:
                rb = ttk.Radiobutton(
                    dist_row,
                    text=label,
                    value=value,
                    variable=state.distribution_var,
                    command=lambda s=state: self._apply_distribution_preset(s),
                    style="Surface.TRadiobutton",
                )
                rb.pack(side="left", padx=(0, 14))
                Tooltip(rb, tip)
            next_row += 1

            if mode == "02":
                mode_lbl = ttk.Label(sec_a, text="Mode particules", background="#FFFFFF")
                mode_lbl.grid(row=next_row, column=0, sticky="w", pady=4)
                mode_row = ttk.Frame(sec_a, style="Surface.TFrame")
                mode_row.grid(row=next_row, column=1, columnspan=2, sticky="w", padx=8, pady=4)
                for value, label in PARTICLES_RENDER_MODE_OPTIONS:
                    rb = ttk.Radiobutton(
                        mode_row,
                        text=label,
                        value=value,
                        variable=state.render_mode_var,
                        style="Surface.TRadiobutton",
                    )
                    rb.pack(side="left", padx=(0, 16))
                next_row += 1
            elif mode == "03":
                mode_lbl = ttk.Label(sec_a, text="Mode sprites", background="#FFFFFF")
                mode_lbl.grid(row=next_row, column=0, sticky="w", pady=4)
                mode_row = ttk.Frame(sec_a, style="Surface.TFrame")
                mode_row.grid(row=next_row, column=1, columnspan=2, sticky="w", padx=8, pady=4)
                for value, label in SPRITE_MODE_OPTIONS:
                    rb = ttk.Radiobutton(
                        mode_row,
                        text=label,
                        value=value,
                        variable=state.sprite_mode_var,
                        style="Surface.TRadiobutton",
                    )
                    rb.pack(side="left", padx=(0, 16))
                next_row += 1

        excl_lbl = ttk.Label(sec_a, text="Exclure (cocher)", background="#FFFFFF")
        excl_lbl.grid(row=next_row, column=0, sticky="nw", pady=(8, 4))

        checks_wrap = ttk.Frame(sec_a, style="Surface.TFrame")
        checks_wrap.grid(row=next_row, column=1, columnspan=2, sticky="ew", padx=8, pady=(6, 4))

        all_cb = ttk.Checkbutton(
            checks_wrap,
            text="Tout",
            variable=state.exclude_all_var,
            command=lambda s=state: self._toggle_all_exclusions(s),
            style="Surface.TCheckbutton",
        )
        all_cb.pack(anchor="w", pady=(0, 4))

        checks_frame = ttk.Frame(checks_wrap, style="Surface.TFrame")
        checks_frame.pack(fill="x")
        cols = 6
        for idx, name in enumerate(COMMON_EXCLUSIONS):
            var = tk.BooleanVar(value=False)
            var.trace_add("write", lambda *_, s=state: self._sync_exclude_all_state(s))
            state.exclude_checks[name] = var
            cb = ttk.Checkbutton(checks_frame, text=name, variable=var, style="Surface.TCheckbutton")
            cb.grid(row=idx // cols, column=idx % cols, sticky="w", padx=(0, 10), pady=2)
        next_row += 1

        extra_lbl = ttk.Label(sec_a, text="Autres exclusions", background="#FFFFFF")
        extra_lbl.grid(row=next_row, column=0, sticky="w", pady=4)
        extra_entry = ttk.Entry(sec_a, textvariable=state.extra_exclude_var)
        extra_entry.grid(row=next_row, column=1, sticky="ew", padx=8, pady=4)
        next_row += 1

        btns_a = ttk.Frame(sec_a, style="Surface.TFrame")
        btns_a.grid(row=next_row, column=0, columnspan=3, sticky="ew", pady=(10, 4))

        state.run_btn = ttk.Button(
            btns_a, text="Inspecter FBX", style="Ghost.TButton", command=lambda s=state: self._run_inspect(s)
        )
        state.run_btn.pack(side="left")

        state.pipeline_btn = ttk.Button(
            btns_a,
            text=f"{prefix}A — Pipeline complet",
            style="Accent.TButton",
            command=lambda s=state: self._run_pipeline(s),
        )
        state.pipeline_btn.pack(side="left", padx=(8, 0))

        state.open_blender_btn = ttk.Button(
            btns_a,
            text="Ouvrir dans Blender",
            style="Ghost.TButton",
            command=lambda s=state: self._open_pipeline_in_blender(s),
        )
        state.open_blender_btn.pack(side="left", padx=(8, 0))
        Tooltip(state.open_blender_btn, "Devient vert dès que le .blend final (ou intermédiaire) existe.")

        state.stop_btn = ttk.Button(
            btns_a, text="Stop", style="Ghost.TButton", command=self.runner.stop, state="disabled"
        )
        state.stop_btn.pack(side="right")

        ttk.Separator(parent, orient="horizontal").pack(fill="x", pady=14)

        sec_b = ttk.Frame(parent, style="Surface.TFrame")
        sec_b.pack(fill="x")

        hdr_b = ttk.Frame(sec_b, style="Surface.TFrame")
        hdr_b.pack(fill="x", pady=(0, 6))
        ttk.Label(
            hdr_b,
            text=f"{prefix}B — Filtrage par zones (nouveau .blend suffixé par parties gardées)",
            style="Section.TLabel",
        ).pack(side="left")

        apply_2a_cb = ttk.Checkbutton(
            hdr_b,
            text=f"Inclure ces zones dans {prefix}A",
            variable=state.apply_zones_in_pipeline_var,
            style="Surface.TCheckbutton",
        )
        apply_2a_cb.pack(side="right")
        Tooltip(
            apply_2a_cb,
            f"Décoché par défaut : {prefix}A garde tout le corps. Cocher uniquement si tu veux filtrer dès {prefix}A.",
        )

        zones_row = ttk.Frame(sec_b, style="Surface.TFrame")
        zones_row.pack(fill="x")

        for zone_key, zone_label, tip in ZONE_OPTIONS:
            var = tk.BooleanVar(value=False)
            var.trace_add("write", lambda *_, s=state: self._refresh_blender_buttons_state(s))
            state.zone_checks[zone_key] = var
            cb = ttk.Checkbutton(zones_row, text=zone_label, variable=var, style="Surface.TCheckbutton")
            cb.pack(side="left", padx=(0, 12))
            Tooltip(cb, tip)

        clear_zones_btn = ttk.Button(
            zones_row,
            text="Tout le corps",
            style="Ghost.TButton",
            command=lambda s=state: self._clear_zone_checks(s),
        )
        clear_zones_btn.pack(side="left", padx=(6, 0))

        btns_b = ttk.Frame(sec_b, style="Surface.TFrame")
        btns_b.pack(fill="x", pady=(10, 0))

        state.filter_btn = ttk.Button(
            btns_b,
            text=f"{prefix}B — Appliquer zones (.blend)",
            style="Accent.TButton",
            command=lambda s=state: self._run_filter_zones(s),
        )
        state.filter_btn.pack(side="left")

        state.open_zones_blender_btn = ttk.Button(
            btns_b,
            text="Ouvrir zones dans Blender",
            style="Ghost.TButton",
            command=lambda s=state: self._open_zones_in_blender(s),
        )
        state.open_zones_blender_btn.pack(side="left", padx=(8, 0))
        Tooltip(state.open_zones_blender_btn, "Devient vert dès que le .blend zones existe.")

    def _toggle_all_exclusions(self, state: TrackTabState) -> None:
        target = bool(state.exclude_all_var.get())
        state._syncing_exclude_all = True
        for var in state.exclude_checks.values():
            var.set(target)
        state._syncing_exclude_all = False

    def _sync_exclude_all_state(self, state: TrackTabState) -> None:
        if state._syncing_exclude_all or not state.exclude_checks:
            return
        state.exclude_all_var.set(all(var.get() for var in state.exclude_checks.values()))

    def _on_fbx_changed(self, state: TrackTabState) -> None:
        self._refresh_blender_buttons_state(state)
        stem = Path(state.fbx_var.get()).stem or "demo"
        state.out_var.set(str(ROOT_DIR / f"tracks/{state.track_name}/logs" / f"{stem}_inspect.json"))
        self._probe_fbx_frames(state, auto_inspect_if_missing=False)

    def _probe_fbx_frames(self, state: TrackTabState, auto_inspect_if_missing: bool) -> None:
        fbx_path = Path(state.fbx_var.get())
        if not fbx_path.exists():
            state.frame_info_var.set("Frames : FBX introuvable")
            return

        inspect_json = Path(state.out_var.get())
        if not inspect_json.exists():
            inspect_json = ROOT_DIR / f"tracks/{state.track_name}/logs" / f"{fbx_path.stem}_inspect.json"

        if inspect_json.exists():
            try:
                data = json.loads(inspect_json.read_text(encoding="utf-8"))
                start_f = int(data.get("scene_frame_start", 1))
                end_f = int(data.get("scene_frame_end", 250))
                actions = data.get("actions") or []
                if actions:
                    act_start = int(actions[0].get("frame_start", start_f))
                    act_end = int(actions[0].get("frame_end", end_f))
                    total = max(1, act_end - act_start + 1)
                    state.frame_info_var.set(f"Frames : {total} (action {act_start}–{act_end})")
                    if state.timeline:
                        state.timeline.set_bounds(act_start, act_end)
                else:
                    total = max(1, end_f - start_f + 1)
                    state.frame_info_var.set(f"Frames : {total} (scène {start_f}–{end_f})")
                    if state.timeline:
                        state.timeline.set_bounds(start_f, end_f)
                return
            except Exception:
                pass

        state.frame_info_var.set("Frames : non inspectées")
        if auto_inspect_if_missing and not self.runner.is_running:
            state.auto_inspect_pending = True
            self._run_inspect(state)

    def _clear_zone_checks(self, state: TrackTabState) -> None:
        for var in state.zone_checks.values():
            var.set(False)
        self._refresh_blender_buttons_state(state)

    def _collect_zones(self, state: TrackTabState) -> list[str]:
        selected = [key for key, var in state.zone_checks.items() if var.get()]
        return selected if selected else ["all"]

    def _apply_distribution_preset(self, state: TrackTabState) -> None:
        preset = DISTRIBUTION_PRESETS.get(state.distribution_var.get())
        if not preset:
            return
        ratio, radius = preset
        state.ratio_var.set(f"{ratio:g}")
        state.radius_var.set(f"{radius:g}")

    def _pipeline_blend_candidates(self, state: TrackTabState, blend_dir: Path, stem: str) -> tuple[Path, ...]:
        if state.mode == "02":
            return (blend_dir / f"{stem}_final.blend", blend_dir / f"{stem}_particles.blend", blend_dir / f"{stem}_uv_color.blend")
        if state.mode == "03":
            return (blend_dir / f"{stem}_final.blend", blend_dir / f"{stem}_sprites.blend", blend_dir / f"{stem}_uv_color.blend")
        if state.mode == "04":
            return (blend_dir / f"{stem}_final.blend", blend_dir / f"{stem}_remesh.blend", blend_dir / f"{stem}_uv_color.blend")
        return (blend_dir / f"{stem}_final.blend", blend_dir / f"{stem}_spheres.blend", blend_dir / f"{stem}_uv_color.blend")

    def _find_pipeline_blend(self, state: TrackTabState) -> Path | None:
        stem = Path(state.fbx_var.get()).stem or "demo"
        blend_dir = ROOT_DIR / f"tracks/{state.track_name}/blend"
        for candidate in self._pipeline_blend_candidates(state, blend_dir, stem):
            if candidate.exists():
                return candidate
        return None

    def _zones_blend_path(self, state: TrackTabState) -> Path:
        stem = Path(state.fbx_var.get()).stem or "demo"
        suffix = "_".join(self._collect_zones(state))
        return ROOT_DIR / f"tracks/{state.track_name}/blend" / f"{stem}_zones_{suffix}.blend"

    def _refresh_blender_buttons_state(self, state: TrackTabState) -> None:
        if state.open_blender_btn is not None:
            has_pipe = self._find_pipeline_blend(state) is not None
            state.open_blender_btn.configure(style="Success.TButton" if has_pipe else "Ghost.TButton")
        if state.open_zones_blender_btn is not None:
            has_zones = self._zones_blend_path(state).exists()
            state.open_zones_blender_btn.configure(
                style="Success.TButton" if has_zones else "Ghost.TButton"
            )

    def _refresh_all_blender_buttons_state(self) -> None:
        for state in self.tab_states.values():
            self._refresh_blender_buttons_state(state)

    def _row_path(self, parent: ttk.Frame, row: int, label: str, var: tk.StringVar, cmd, tip: str) -> None:
        ttk.Label(parent, text=label, background="#FFFFFF").grid(row=row, column=0, sticky="w", pady=4)
        entry = ttk.Entry(parent, textvariable=var)
        entry.grid(row=row, column=1, sticky="ew", padx=8, pady=4)
        Tooltip(entry, tip)
        browse_btn = ttk.Button(parent, text="Parcourir", style="Ghost.TButton", command=cmd)
        browse_btn.grid(row=row, column=2, pady=4)

    def _collect_excludes(self, state: TrackTabState) -> list[str]:
        selected = [name for name, var in state.exclude_checks.items() if var.get()]
        extras = [tok for tok in state.extra_exclude_var.get().split() if tok]
        seen: set[str] = set()
        result: list[str] = []
        for item in [*selected, *extras]:
            key = item.lower()
            if key not in seen:
                seen.add(key)
                result.append(item)
        return result

    def _pick_fbx(self, state: TrackTabState) -> None:
        p = filedialog.askopenfilename(filetypes=[("FBX files", "*.fbx"), ("All", "*.*")])
        if p:
            state.fbx_var.set(p)
            self._probe_fbx_frames(state, auto_inspect_if_missing=True)

    def _pick_out(self, state: TrackTabState) -> None:
        p = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")])
        if p:
            state.out_var.set(p)

    def _set_running_state(self, running: bool) -> None:
        state_run = "disabled" if running else "normal"
        for state in self.tab_states.values():
            for btn in (state.run_btn, state.pipeline_btn, state.filter_btn):
                if btn is not None:
                    btn.configure(state=state_run)
            if state.stop_btn is not None:
                state.stop_btn.configure(state="normal" if running else "disabled")

    def _run_inspect(self, state: TrackTabState) -> None:
        if self.runner.is_running:
            return
        script = ROOT_DIR / "tracks/01_instanced_spheres/scripts/inspect_fbx.py"
        cmd = [
            self._blender_exe(),
            "--background",
            "--python-exit-code",
            "1",
            "--python",
            str(script),
            "--",
            "--input",
            state.fbx_var.get(),
            "--output",
            state.out_var.get(),
            "--fps",
            state.fps_var.get() or "30",
            "--strict-uv",
            "--list-textures",
        ]
        self._set_running_state(True)
        self.runner.start(cmd, self.log_queue, cwd=ROOT_DIR)

    def _run_pipeline(self, state: TrackTabState) -> None:
        if self.runner.is_running:
            return
        pipeline_script = ROOT_DIR / f"tracks/{state.track_name}/scripts/run_pipeline.py"
        fbx_path = Path(state.fbx_var.get())
        stem = fbx_path.stem or "demo"
        pipeline_zones = (
            self._collect_zones(state)
            if state.apply_zones_in_pipeline_var.get()
            else ["all"]
        )

        cmd = [
            sys.executable,
            str(pipeline_script),
            "--blender",
            self._blender_exe(),
            "--input",
            str(fbx_path),
            "--name",
            stem,
            "--fps",
            state.fps_var.get() or "30",
            "--zones",
            *pipeline_zones,
            "--frame-start",
            state.frame_start_var.get() or "1",
            "--frame-end",
            state.frame_end_var.get() or "10",
            "--purge-first",
        ]
        if state.mode == "04":
            cmd.extend([
                "--remesh-mode",
                state.remesh_mode_var.get() or "VOXEL",
                "--voxel-size",
                state.voxel_size_var.get() or "0.025",
            ])
        else:
            cmd.extend([
                "--ratio",
                state.ratio_var.get() or "0.12",
                "--radius",
                state.radius_var.get() or state.default_radius,
                "--seed",
                state.seed_var.get() or "42",
                "--distribution",
                state.distribution_var.get() or "vertices",
            ])
            if state.mode == "02":
                cmd.extend([
                    "--render-mode",
                    state.render_mode_var.get() or "instances",
                    "--jitter",
                    state.jitter_var.get() or "0.0",
                ])
            elif state.mode == "03":
                cmd.extend([
                    "--sprite-mode",
                    state.sprite_mode_var.get() or "billboards",
                ])
        excludes = self._collect_excludes(state)
        if excludes:
            cmd.extend(["--exclude", *excludes])

        self._set_running_state(True)
        self.runner.start(cmd, self.log_queue, cwd=ROOT_DIR)

    def _run_filter_zones(self, state: TrackTabState) -> None:
        if self.runner.is_running:
            return
        stem = Path(state.fbx_var.get()).stem or "demo"
        blend_dir = ROOT_DIR / f"tracks/{state.track_name}/blend"
        candidates = self._pipeline_blend_candidates(state, blend_dir, stem)[:2]
        src = next((p for p in candidates if p.exists()), None)
        if src is None:
            messagebox.showwarning(
                "Blend source introuvable",
                f"Lance d'abord le pipeline complet pour générer le .blend source dans {blend_dir}.",
            )
            return

        out_blend = self._zones_blend_path(state)
        script = ROOT_DIR / f"tracks/{state.track_name}/scripts/filter_zones_blend.py"
        cmd = [
            self._blender_exe(),
            "--background",
            "--python-exit-code",
            "1",
            "--python",
            str(script),
            "--",
            "--input",
            str(src),
            "--output",
            str(out_blend),
            "--name",
            stem,
            "--zones",
            *self._collect_zones(state),
        ]
        if state.mode == "04":
            cmd.extend([
                "--remesh-mode",
                state.remesh_mode_var.get() or "VOXEL",
                "--voxel-size",
                state.voxel_size_var.get() or "0.025",
            ])
        else:
            cmd.extend([
                "--ratio",
                state.ratio_var.get() or "0.12",
                "--radius",
                state.radius_var.get() or state.default_radius,
                "--seed",
                state.seed_var.get() or "42",
                "--distribution",
                state.distribution_var.get() or "vertices",
            ])
            if state.mode == "02":
                cmd.extend([
                    "--render-mode",
                    state.render_mode_var.get() or "instances",
                    "--jitter",
                    state.jitter_var.get() or "0.0",
                ])
            elif state.mode == "03":
                cmd.extend([
                    "--sprite-mode",
                    state.sprite_mode_var.get() or "billboards",
                ])
        excludes = self._collect_excludes(state)
        if excludes:
            cmd.extend(["--exclude", *excludes])

        self._set_running_state(True)
        self.runner.start(cmd, self.log_queue, cwd=ROOT_DIR)

    def _launch_blender_file(self, target: Path | None, missing_msg: str) -> None:
        if target is None or not target.exists():
            messagebox.showwarning("Fichier introuvable", missing_msg)
            return
        try:
            subprocess.Popen([self._blender_exe(), str(target)], cwd=str(ROOT_DIR))
            self._append_log(LogEvent("info", f"[OPEN] Ouverture dans Blender : {target}"))
        except OSError as exc:
            messagebox.showerror("Erreur Blender", f"Impossible de lancer Blender :\n{exc}")

    def _open_pipeline_in_blender(self, state: TrackTabState) -> None:
        stem = Path(state.fbx_var.get()).stem or "demo"
        self._launch_blender_file(
            self._find_pipeline_blend(state),
            f"Aucun .blend pipeline trouvé pour '{stem}' dans tracks/{state.track_name}/blend.",
        )

    def _open_zones_in_blender(self, state: TrackTabState) -> None:
        target = self._zones_blend_path(state)
        self._launch_blender_file(target, f"Fichier zones introuvable :\n{target}")

    def _append_log(self, ev: LogEvent) -> None:
        tag = "info" if ev.kind == "info" else ("err" if ev.return_code not in (None, 0) else "")
        self.console.configure(state="normal")
        self.console.insert("end", ev.text + "\n", tag)
        self.console.see("end")
        self.console.configure(state="disabled")

    def _clear_console(self) -> None:
        self.console.configure(state="normal")
        self.console.delete("1.0", "end")
        self.console.configure(state="disabled")

    def _poll_logs(self) -> None:
        saw_exit = drain_queue(self.log_queue, self._append_log)
        if saw_exit or not self.runner.is_running:
            self._set_running_state(False)
            self._refresh_all_blender_buttons_state()
            if saw_exit:
                for state in self.tab_states.values():
                    if state.auto_inspect_pending:
                        state.auto_inspect_pending = False
                        self._probe_fbx_frames(state, auto_inspect_if_missing=False)
        self.after(60, self._poll_logs)

    def _on_close(self) -> None:
        self.runner.stop()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
