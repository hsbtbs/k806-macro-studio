"""
K806 Macro Studio — Modern Native Windows Macro Recorder & Hardware Programmer
for K806 / X806 8-Key USB Macro Pads (VID_30FA & PID_1340).

Flashes macros, shortcuts, text snippets, single keys (including F13-F24),
and media/mouse bindings directly into the pad's onboard 4KB EEPROM.
Zero background software required once flashed!
"""

from __future__ import annotations

import copy
import ctypes
import json
import os
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Dict, List, Optional, Tuple

from k806_hid import (
    DEFAULT_KEY_TO_SLOT,
    DeviceInfo,
    HID_MOUSE_LEFT,
    HID_MOUSE_MIDDLE,
    HID_MOUSE_RIGHT,
    HID_NAMES,
    K806ButtonMonitor,
    K806Device,
    KeyBinding,
    MACRO_DATA_BASE,
    MEDIA_KEYS,
    MODIFIER_HIDS,
    MOUSE_DIRECT_KEYS,
    PROFILE_IDS,
    PROFILE_NAMES,
    ROTATED_180_KEY_TO_SLOT,
    build_chord_events,
    build_text_events,
    default_profile_bindings,
    find_conflicting_stock_processes,
    hid_name,
)
from k806_hook import MacroRecorder, ProbeKeyListener, ShortcutCapturer

# Enable crisp HiDPI rendering & proper taskbar icon grouping on Windows
try:
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("K806.MacroStudio.App.1")
except Exception:
    pass
try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

def _resolve_dirs() -> Tuple[str, str]:
    """Return (resource_dir, writable_data_dir) safely for both .pyw and frozen PyInstaller .exe."""
    if getattr(sys, "frozen", False):
        res_dir = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
        exe_dir = os.path.dirname(sys.executable)
    else:
        res_dir = os.path.dirname(os.path.abspath(__file__))
        exe_dir = res_dir

    # Prefer storing backups/meta next to the app (portable), fallback to LocalAppData if read-only
    data_dir = exe_dir
    try:
        probe = os.path.join(exe_dir, ".k806_write_test")
        with open(probe, "w", encoding="utf-8") as f:
            f.write("")
        os.remove(probe)
    except Exception:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        data_dir = os.path.join(base, "K806 Macro Studio")
        os.makedirs(data_dir, exist_ok=True)
    return res_dir, data_dir


RESOURCE_DIR, APP_DIR = _resolve_dirs()
ICON_FILE = (
    os.path.join(RESOURCE_DIR, "k806_studio.ico")
    if os.path.exists(os.path.join(RESOURCE_DIR, "k806_studio.ico"))
    else os.path.join(APP_DIR, "k806_studio.ico")
)
BACKUP_DIR = os.path.join(APP_DIR, "backups")
ORIGINAL_BACKUP = os.path.join(BACKUP_DIR, "k806_original_backup.json")
META_FILE = os.path.join(APP_DIR, "k806_studio_meta.json")

# Dark modern color palette
C_BG = "#0D1117"
C_CARD = "#161B22"
C_CARD2 = "#1D2430"
C_BORDER = "#2B3445"
C_TEXT = "#F1F5F9"
C_MUTED = "#8B98AB"
C_ACCENT = "#38BDF8"
C_ACCENT_DARK = "#0284C7"
C_INDIGO = "#818CF8"
C_GREEN = "#10B981"
C_GREEN_HOVER = "#059669"
C_RED = "#EF4444"
C_RED_HOVER = "#DC2626"
C_AMBER = "#F59E0B"
C_ROSE = "#F472B6"
C_KEY_BG = "#212836"
C_KEY_HOVER = "#2A3446"
C_KEY_SEL = "#1B334B"

MODE_COLORS = {
    "macro": C_ACCENT,
    "single": C_INDIGO,
    "media": C_AMBER,
    "mouse": C_ROSE,
    "disabled": "#64748B",
}

QUICK_SHORTCUTS: List[Tuple[str, List[int]]] = [
    ("Copy (Ctrl+C)", [0xE0, 0x06]),
    ("Paste (Ctrl+V)", [0xE0, 0x19]),
    ("Cut (Ctrl+X)", [0xE0, 0x1B]),
    ("Undo (Ctrl+Z)", [0xE0, 0x1D]),
    ("Redo (Ctrl+Y)", [0xE0, 0x1C]),
    ("Select All (Ctrl+A)", [0xE0, 0x04]),
    ("Save (Ctrl+S)", [0xE0, 0x16]),
    ("Find (Ctrl+F)", [0xE0, 0x09]),
    ("Paste Plain", [0xE0, 0xE1, 0x19]),
    ("Screenshot", [0xE3, 0xE1, 0x16]),
    ("Task Manager", [0xE0, 0xE1, 0x29]),
    ("Lock PC (Win+L)", [0xE3, 0x0F]),
    ("Show Desktop", [0xE3, 0x07]),
    ("Close App (Alt+F4)", [0xE2, 0x3D]),
    ("Switch App (Alt+Tab)", [0xE2, 0x2B]),
    ("Reopen Tab", [0xE0, 0xE1, 0x17]),
    ("New Tab (Ctrl+T)", [0xE0, 0x17]),
    ("Close Tab (Ctrl+W)", [0xE0, 0x1A]),
    ("Desktop Left", [0xE3, 0xE0, 0x50]),
    ("Desktop Right", [0xE3, 0xE0, 0x4F]),
]


class K806MacroStudioApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("K806 Macro Studio — Hardware Macro Programmer")
        try:
            self._dpi_scale = max(1.0, min(1.75, self.root.winfo_fpixels("1i") / 96.0))
        except Exception:
            self._dpi_scale = 1.0
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        win_w = min(sw - 40, int(1180 * self._dpi_scale))
        win_h = min(sh - 70, int(785 * self._dpi_scale))
        self.root.geometry(f"{win_w}x{win_h}")
        self.root.minsize(min(sw - 60, int(1060 * self._dpi_scale)), min(sh - 80, int(700 * self._dpi_scale)))
        self.root.configure(bg=C_BG)
        if os.path.exists(ICON_FILE):
            try:
                self.root.iconbitmap(ICON_FILE)
            except Exception:
                pass

        self.dev = K806Device()
        self._selected_device_path: Optional[str] = None
        self._device_key_maps: Dict[str, Dict[int, int]] = {}
        self.profiles: Dict[int, Dict[int, KeyBinding]] = {
            pid: default_profile_bindings() for pid in PROFILE_IDS
        }
        self.active_profile: int = 0
        self.selected_key: int = 1
        self.dirty: bool = False
        self.busy: bool = False

        # Recording & capture state
        self.recorder: Optional[MacroRecorder] = None
        self.capturer: Optional[ShortcutCapturer] = None
        self.btn_monitor: Optional[K806ButtonMonitor] = None
        self._last_rec_ts: Optional[float] = None
        self._rec_pulse_state = False
        self._key_rects: Dict[int, Tuple[int, int, int, int]] = {}
        self._hovered_key: Optional[int] = None
        self._pressed_keys: set = set()

        self._setup_styles()
        self._build_ui()
        self._load_meta()
        self._draw_pad()
        self._load_key_into_editor()
        self._update_memory_meter()

        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(150, self._auto_connect_and_read)

    # ------------------------------------------------------------------
    # Styling & Layout
    # ------------------------------------------------------------------

    def _setup_styles(self) -> None:
        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except Exception:
            pass

        style.configure("Dark.TFrame", background=C_BG)
        style.configure("Card.TFrame", background=C_CARD)
        style.configure("Card2.TFrame", background=C_CARD2)
        style.configure("TLabel", background=C_CARD, foreground=C_TEXT, font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background=C_CARD, foreground=C_MUTED, font=("Segoe UI", 9))

        style.configure(
            "Dark.TNotebook",
            background=C_CARD,
            borderwidth=0,
            tabmargins=[0, 0, 0, 0],
        )
        style.configure(
            "Dark.TNotebook.Tab",
            background=C_CARD2,
            foreground=C_MUTED,
            padding=[10, 7],
            font=("Segoe UI", 9, "bold"),
            borderwidth=0,
        )
        style.map(
            "Dark.TNotebook.Tab",
            background=[("selected", C_ACCENT_DARK), ("active", "#263144")],
            foreground=[("selected", "#FFFFFF"), ("active", C_TEXT)],
        )

        style.configure(
            "Dark.Treeview",
            background="#11161E",
            foreground=C_TEXT,
            fieldbackground="#11161E",
            borderwidth=0,
            rowheight=26,
            font=("Consolas", 9),
        )
        style.configure(
            "Dark.Treeview.Heading",
            background=C_CARD2,
            foreground=C_MUTED,
            font=("Segoe UI", 9, "bold"),
            borderwidth=0,
        )
        style.map("Dark.Treeview", background=[("selected", "#1E3A5F")], foreground=[("selected", "#FFFFFF")])

        style.configure(
            "Dark.TCombobox",
            fieldbackground="#11161E",
            background=C_CARD2,
            foreground=C_TEXT,
            arrowcolor=C_TEXT,
            borderwidth=1,
        )
        style.configure(
            "Green.Horizontal.TProgressbar",
            troughcolor=C_CARD2,
            background=C_ACCENT,
            borderwidth=0,
            thickness=6,
        )

    def _mk_btn(
        self,
        parent,
        text: str,
        cmd,
        bg: str = C_CARD2,
        fg: str = C_TEXT,
        hover: str = "#2A3446",
        font=("Segoe UI", 9, "bold"),
        padx: int = 12,
        pady: int = 6,
        width: Optional[int] = None,
    ) -> tk.Button:
        kw = dict(
            text=text,
            command=cmd,
            bg=bg,
            fg=fg,
            activebackground=hover,
            activeforeground=fg,
            relief="flat",
            bd=0,
            cursor="hand2",
            font=font,
            padx=padx,
            pady=pady,
        )
        if width is not None:
            kw["width"] = width
        b = tk.Button(parent, **kw)
        b._base_bg = bg
        b._hover_bg = hover
        b.bind("<Enter>", lambda _e, btn=b: btn.configure(bg=btn._hover_bg) if btn["state"] != "disabled" else None)
        b.bind("<Leave>", lambda _e, btn=b: btn.configure(bg=btn._base_bg) if btn["state"] != "disabled" else None)
        return b

    def _build_ui(self) -> None:
        # ---- Top Bar ----
        top = tk.Frame(self.root, bg=C_CARD, height=int(64 * self._dpi_scale))
        top.pack(fill="x", side="top")
        top.pack_propagate(False)
        tk.Frame(self.root, bg=C_BORDER, height=1).pack(fill="x", side="top")

        left_hdr = tk.Frame(top, bg=C_CARD)
        left_hdr.pack(side="left", padx=16)
        tk.Label(
            left_hdr, text="K806 Macro Studio", bg=C_CARD, fg=C_TEXT, font=("Segoe UI", 13, "bold")
        ).pack(anchor="w")
        self.lbl_conn = tk.Label(
            left_hdr, text="○ Searching for K806 pad...", bg=C_CARD, fg=C_AMBER, font=("Segoe UI", 9)
        )
        self.lbl_conn.pack(anchor="w")

        # Center Profile Tabs
        prof_bar = tk.Frame(top, bg=C_CARD)
        prof_bar.pack(side="left", padx=16)
        self.prof_buttons: Dict[int, tk.Button] = {}
        for idx, pid in enumerate(PROFILE_IDS):
            b = self._mk_btn(
                prof_bar,
                f"Profile {idx + 1}",
                lambda p=pid: self._select_profile(p),
                bg=C_ACCENT_DARK if pid == self.active_profile else C_CARD2,
                fg="#FFFFFF" if pid == self.active_profile else C_MUTED,
                hover="#1E4B6E",
                padx=10,
                pady=5,
            )
            b.pack(side="left", padx=3)
            self.prof_buttons[pid] = b

        # Right Actions
        right_hdr = tk.Frame(top, bg=C_CARD)
        right_hdr.pack(side="right", padx=14)

        self.btn_devices = self._mk_btn(
            right_hdr, "🔌 Devices", self._open_devices_dialog, bg=C_CARD2, fg=C_TEXT, hover="#2B3648", padx=9
        )
        self.btn_devices.pack(side="left", padx=(0, 6))

        self.btn_read = self._mk_btn(
            right_hdr, "↻ Read Pad", self._read_from_pad_async, bg=C_CARD2, fg=C_TEXT, hover="#2B3648", padx=10
        )
        self.btn_read.pack(side="left", padx=(0, 6))

        self.btn_flash = self._mk_btn(
            right_hdr,
            "⚡ Flash to Pad",
            self._flash_to_pad_async,
            bg=C_GREEN,
            fg="#FFFFFF",
            hover=C_GREEN_HOVER,
            font=("Segoe UI", 10, "bold"),
            padx=14,
            pady=6,
        )
        self.btn_flash.pack(side="left")

        # ---- Main Two-Column Body ----
        body = tk.Frame(self.root, bg=C_BG)
        body.pack(fill="both", expand=True, padx=14, pady=12)

        # Left column: Hardware Pad Visual + Key Meta + Tools
        left_col = tk.Frame(body, bg=C_BG, width=int(445 * min(self._dpi_scale, 1.15)))
        left_col.pack(side="left", fill="y", padx=(0, 12))
        left_col.pack_propagate(False)

        # Pad card
        pad_card = tk.Frame(left_col, bg=C_CARD, highlightbackground=C_BORDER, highlightthickness=1)
        pad_card.pack(fill="x")

        pad_hdr = tk.Frame(pad_card, bg=C_CARD)
        pad_hdr.pack(fill="x", padx=14, pady=(10, 4))
        tk.Label(pad_hdr, text="K806 8-KEY LAYOUT", bg=C_CARD, fg=C_MUTED, font=("Segoe UI", 8, "bold")).pack(
            side="left"
        )
        self.btn_calibrate = self._mk_btn(
            pad_hdr,
            "🎯 Calibrate Keys",
            self._open_calibrate_dialog,
            bg=C_CARD2,
            fg=C_ACCENT,
            hover="#263448",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=2,
        )
        self.btn_calibrate.pack(side="right", padx=(6, 0))
        self.lbl_dirty = tk.Label(pad_hdr, text="", bg=C_CARD, fg=C_AMBER, font=("Segoe UI", 8, "bold"))
        self.lbl_dirty.pack(side="right")

        self.pad_canvas = tk.Canvas(
            pad_card, width=415, height=232, bg=C_CARD, highlightthickness=0, cursor="hand2"
        )
        self.pad_canvas.pack(padx=12, pady=(4, 10))
        self.pad_canvas.bind("<Button-1>", self._on_pad_click)
        self.pad_canvas.bind("<Motion>", self._on_pad_motion)
        self.pad_canvas.bind("<Leave>", self._on_pad_leave)

        # Legend row
        leg = tk.Frame(pad_card, bg=C_CARD)
        leg.pack(fill="x", padx=14, pady=(0, 10))
        for name, col in [
            ("Macro", C_ACCENT),
            ("Single Key", C_INDIGO),
            ("Media", C_AMBER),
            ("Mouse", C_ROSE),
            ("Off", "#64748B"),
        ]:
            f = tk.Frame(leg, bg=C_CARD)
            f.pack(side="left", padx=(0, 10))
            tk.Label(f, text="●", bg=C_CARD, fg=col, font=("Segoe UI", 9)).pack(side="left")
            tk.Label(f, text=name, bg=C_CARD, fg=C_MUTED, font=("Segoe UI", 8)).pack(side="left", padx=(2, 0))

        # Selected Key Quick Settings Card
        meta_card = tk.Frame(left_col, bg=C_CARD, highlightbackground=C_BORDER, highlightthickness=1)
        meta_card.pack(fill="x", pady=(10, 0))

        self.lbl_sel_title = tk.Label(
            meta_card, text="Selected: Key 1", bg=C_CARD, fg=C_ACCENT, font=("Segoe UI", 10, "bold")
        )
        self.lbl_sel_title.pack(anchor="w", padx=14, pady=(10, 6))

        lbl_row = tk.Frame(meta_card, bg=C_CARD)
        lbl_row.pack(fill="x", padx=14, pady=(0, 8))
        tk.Label(lbl_row, text="Custom Name:", bg=C_CARD, fg=C_MUTED, font=("Segoe UI", 9)).pack(side="left")
        self.var_key_label = tk.StringVar()
        self.var_key_label.trace_add("write", lambda *_: self._on_label_change())
        ent_lbl = tk.Entry(
            lbl_row,
            textvariable=self.var_key_label,
            bg="#11161E",
            fg=C_TEXT,
            insertbackground=C_TEXT,
            relief="flat",
            highlightbackground=C_BORDER,
            highlightthickness=1,
            font=("Segoe UI", 9),
        )
        ent_lbl.pack(side="left", fill="x", expand=True, padx=(8, 0), ipady=3)

        opt_row = tk.Frame(meta_card, bg=C_CARD)
        opt_row.pack(fill="x", padx=14, pady=(0, 10))
        self.var_led_react = tk.BooleanVar(value=True)
        tk.Checkbutton(
            opt_row,
            text="Flash key LED on press",
            variable=self.var_led_react,
            command=self._on_led_react_toggle,
            bg=C_CARD,
            fg=C_TEXT,
            selectcolor="#11161E",
            activebackground=C_CARD,
            activeforeground=C_TEXT,
            font=("Segoe UI", 9),
        ).pack(side="left")

        self._mk_btn(
            opt_row,
            "Copy Key →",
            self._copy_key_dialog,
            bg=C_CARD2,
            fg=C_MUTED,
            hover="#2A3446",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=3,
        ).pack(side="right")

        # EEPROM Memory Meter Card
        mem_card = tk.Frame(left_col, bg=C_CARD, highlightbackground=C_BORDER, highlightthickness=1)
        mem_card.pack(fill="x", pady=(10, 0))

        mem_top = tk.Frame(mem_card, bg=C_CARD)
        mem_top.pack(fill="x", padx=14, pady=(10, 4))
        tk.Label(mem_top, text="ONBOARD EEPROM MEMORY", bg=C_CARD, fg=C_MUTED, font=("Segoe UI", 8, "bold")).pack(
            side="left"
        )
        self.lbl_mem = tk.Label(mem_top, text="0 / 3,064 B", bg=C_CARD, fg=C_TEXT, font=("Consolas", 9))
        self.lbl_mem.pack(side="right")

        self.mem_bar = ttk.Progressbar(
            mem_card, style="Green.Horizontal.TProgressbar", orient="horizontal", mode="determinate"
        )
        self.mem_bar.pack(fill="x", padx=14, pady=(0, 12))

        # Presets & Backup Card
        tools_card = tk.Frame(left_col, bg=C_CARD, highlightbackground=C_BORDER, highlightthickness=1)
        tools_card.pack(fill="x", pady=(10, 0))
        tk.Label(tools_card, text="PRESETS & SAFETY", bg=C_CARD, fg=C_MUTED, font=("Segoe UI", 8, "bold")).pack(
            anchor="w", padx=14, pady=(10, 6)
        )

        g1 = tk.Frame(tools_card, bg=C_CARD)
        g1.pack(fill="x", padx=14, pady=(0, 6))
        self._mk_btn(g1, "💾 Save Preset", self._save_preset, padx=10, pady=5).pack(
            side="left", fill="x", expand=True, padx=(0, 4)
        )
        self._mk_btn(g1, "📂 Load Preset", self._load_preset, padx=10, pady=5).pack(
            side="left", fill="x", expand=True, padx=(4, 0)
        )

        g2 = tk.Frame(tools_card, bg=C_CARD)
        g2.pack(fill="x", padx=14, pady=(0, 12))
        self._mk_btn(g2, "↺ Reset Profile (1-8)", self._reset_current_profile, padx=10, pady=5).pack(
            side="left", fill="x", expand=True, padx=(0, 4)
        )
        self._mk_btn(g2, "🛡 Restore Backup", self._restore_backup_async, padx=10, pady=5).pack(
            side="left", fill="x", expand=True, padx=(4, 0)
        )

        # ---- Right Column: Key Action Editor ----
        right_col = tk.Frame(body, bg=C_CARD, highlightbackground=C_BORDER, highlightthickness=1)
        right_col.pack(side="left", fill="both", expand=True)

        self.notebook = ttk.Notebook(right_col, style="Dark.TNotebook")
        self.notebook.pack(fill="both", expand=True, padx=10, pady=10)

        self._build_tab_recorder()
        self._build_tab_shortcut()
        self._build_tab_text()
        self._build_tab_single()
        self._build_tab_media_mouse()

        # ---- Bottom Status Bar ----
        bot = tk.Frame(self.root, bg=C_CARD, height=34)
        bot.pack(fill="x", side="bottom")
        bot.pack_propagate(False)
        tk.Frame(self.root, bg=C_BORDER, height=1).pack(fill="x", side="bottom")

        self.lbl_status = tk.Label(
            bot,
            text="Ready — Select a key, record or pick an action, then click ⚡ Flash to K806 Pad.",
            bg=C_CARD,
            fg=C_MUTED,
            font=("Segoe UI", 9),
        )
        self.lbl_status.pack(side="left", padx=14)

        self.io_bar = ttk.Progressbar(
            bot, style="Green.Horizontal.TProgressbar", orient="horizontal", length=180, mode="determinate"
        )
        self.io_bar.pack(side="right", padx=14)

    # ------------------------------------------------------------------
    # Tab 1: Live Macro Recorder & Step Editor
    # ------------------------------------------------------------------

    def _build_tab_recorder(self) -> None:
        tab = tk.Frame(self.notebook, bg=C_CARD)
        self.notebook.add(tab, text=" ● Record Macro ")

        # Top Recording Controls
        ctrl = tk.Frame(tab, bg=C_CARD2, highlightbackground=C_BORDER, highlightthickness=1)
        ctrl.pack(fill="x", padx=6, pady=(8, 8))

        row1 = tk.Frame(ctrl, bg=C_CARD2)
        row1.pack(fill="x", padx=12, pady=(10, 6))

        self.btn_record = self._mk_btn(
            row1,
            "●  Start Recording",
            self._toggle_recording,
            bg=C_RED,
            fg="#FFFFFF",
            hover=C_RED_HOVER,
            font=("Segoe UI", 10, "bold"),
            padx=18,
            pady=8,
        )
        self.btn_record.pack(side="left")

        self.lbl_rec_banner = tk.Label(
            row1,
            text="Click Start, type your macro anywhere, then click Stop (or press Pause).",
            bg=C_CARD2,
            fg=C_MUTED,
            font=("Segoe UI", 9),
            wraplength=int(420 * self._dpi_scale),
            justify="left",
        )
        self.lbl_rec_banner.pack(side="left", padx=12)

        row2 = tk.Frame(ctrl, bg=C_CARD2)
        row2.pack(fill="x", padx=12, pady=(2, 10))

        self.var_real_timing = tk.BooleanVar(value=True)
        tk.Checkbutton(
            row2,
            text="Record real delays",
            variable=self.var_real_timing,
            bg=C_CARD2,
            fg=C_TEXT,
            selectcolor="#11161E",
            activebackground=C_CARD2,
            activeforeground=C_TEXT,
            font=("Segoe UI", 9),
        ).pack(side="left")

        tk.Label(row2, text="Default (ms):", bg=C_CARD2, fg=C_MUTED, font=("Segoe UI", 9)).pack(
            side="left", padx=(10, 4)
        )
        self.var_fixed_delay = tk.IntVar(value=20)
        tk.Spinbox(
            row2,
            from_=4,
            to=2000,
            increment=4,
            textvariable=self.var_fixed_delay,
            width=5,
            bg="#11161E",
            fg=C_TEXT,
            buttonbackground=C_CARD,
            relief="flat",
            font=("Consolas", 9),
        ).pack(side="left")

        self.var_cap_mouse = tk.BooleanVar(value=False)
        tk.Checkbutton(
            row2,
            text="Capture mouse clicks",
            variable=self.var_cap_mouse,
            bg=C_CARD2,
            fg=C_TEXT,
            selectcolor="#11161E",
            activebackground=C_CARD2,
            activeforeground=C_TEXT,
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(14, 0))

        self.var_append_rec = tk.BooleanVar(value=False)
        tk.Checkbutton(
            row2,
            text="Append to existing",
            variable=self.var_append_rec,
            bg=C_CARD2,
            fg=C_TEXT,
            selectcolor="#11161E",
            activebackground=C_CARD2,
            activeforeground=C_TEXT,
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(14, 0))

        # Loop mode & repeat bar
        loop_row = tk.Frame(tab, bg=C_CARD)
        loop_row.pack(fill="x", padx=6, pady=(0, 6))
        tk.Label(loop_row, text="Playback Mode:", bg=C_CARD, fg=C_MUTED, font=("Segoe UI", 9, "bold")).pack(
            side="left"
        )
        self.var_loop_mode = tk.StringVar(value="Play N times")
        cb_loop = ttk.Combobox(
            loop_row,
            textvariable=self.var_loop_mode,
            values=["Play N times", "Repeat while held", "Toggle (press start / press stop)"],
            state="readonly",
            width=28,
            style="Dark.TCombobox",
        )
        cb_loop.pack(side="left", padx=8)
        cb_loop.bind("<<ComboboxSelected>>", lambda _e: self._on_loop_settings_change())

        tk.Label(loop_row, text="Times:", bg=C_CARD, fg=C_MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(8, 4))
        self.var_repeat = tk.IntVar(value=1)
        self.spin_repeat = tk.Spinbox(
            loop_row,
            from_=1,
            to=999,
            textvariable=self.var_repeat,
            command=self._on_loop_settings_change,
            width=5,
            bg="#11161E",
            fg=C_TEXT,
            buttonbackground=C_CARD2,
            relief="flat",
            font=("Consolas", 9),
        )
        self.spin_repeat.pack(side="left")
        self.spin_repeat.bind("<FocusOut>", lambda _e: self._on_loop_settings_change())
        self.spin_repeat.bind("<Return>", lambda _e: self._on_loop_settings_change())

        # Step List (Treeview)
        tree_frame = tk.Frame(tab, bg="#11161E", highlightbackground=C_BORDER, highlightthickness=1)
        tree_frame.pack(fill="both", expand=True, padx=6, pady=(0, 8))

        cols = ("idx", "action", "key", "delay")
        self.tree = ttk.Treeview(tree_frame, columns=cols, show="headings", style="Dark.Treeview", selectmode="extended")
        self.tree.heading("idx", text="#")
        self.tree.heading("action", text="Action")
        self.tree.heading("key", text="Key / Mouse")
        self.tree.heading("delay", text="Delay After (ms)")
        self.tree.column("idx", width=46, anchor="center", stretch=False)
        self.tree.column("action", width=120, anchor="w", stretch=False)
        self.tree.column("key", width=210, anchor="w", stretch=True)
        self.tree.column("delay", width=130, anchor="e", stretch=False)

        sb = ttk.Scrollbar(tree_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", lambda _e: self._edit_selected_delay())
        self.tree.bind("<Delete>", lambda _e: self._delete_selected_steps())

        # Step Editor Toolbar
        bar = tk.Frame(tab, bg=C_CARD)
        bar.pack(fill="x", padx=6, pady=(0, 6))
        self._mk_btn(bar, "⏱ Delays", self._normalize_delays, padx=7, pady=4).pack(side="left", padx=(0, 4))
        self._mk_btn(bar, "✎ Edit", self._edit_selected_delay, padx=7, pady=4).pack(side="left", padx=(0, 4))
        self._mk_btn(bar, "+ Wait", self._insert_delay_step, padx=7, pady=4).pack(side="left", padx=(0, 4))
        self._mk_btn(bar, "+ L-Click", lambda: self._insert_mouse_click(HID_MOUSE_LEFT), padx=7, pady=4).pack(
            side="left", padx=(0, 4)
        )
        self._mk_btn(bar, "+ R-Click", lambda: self._insert_mouse_click(HID_MOUSE_RIGHT), padx=7, pady=4).pack(
            side="left", padx=(0, 4)
        )
        self._mk_btn(bar, "↑", lambda: self._move_step(-1), padx=6, pady=4).pack(side="left", padx=(0, 2))
        self._mk_btn(bar, "↓", lambda: self._move_step(1), padx=6, pady=4).pack(side="left", padx=(0, 4))
        self._mk_btn(bar, "✕ Del", self._delete_selected_steps, padx=7, pady=4, fg="#FCA5A5").pack(
            side="left", padx=(0, 4)
        )
        self._mk_btn(bar, "Clear", self._clear_macro_steps, padx=7, pady=4, fg="#FCA5A5").pack(side="right")

    # ------------------------------------------------------------------
    # Tab 2: Quick Shortcut / Chord Capture + Presets
    # ------------------------------------------------------------------

    def _build_tab_shortcut(self) -> None:
        tab = tk.Frame(self.notebook, bg=C_CARD)
        self.notebook.add(tab, text=" ⚡ Shortcut ")

        box = tk.Frame(tab, bg=C_CARD2, highlightbackground=C_BORDER, highlightthickness=1)
        box.pack(fill="x", padx=6, pady=(8, 12))

        tk.Label(
            box,
            text="INSTANT KEYBOARD SHORTCUT CAPTURE",
            bg=C_CARD2,
            fg=C_MUTED,
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor="w", padx=14, pady=(12, 4))

        tk.Label(
            box,
            text="Click below and press any combo (like Ctrl+Shift+S, Win+Shift+S, or Alt+F4). Keys are safely swallowed while capturing.",
            bg=C_CARD2,
            fg=C_MUTED,
            font=("Segoe UI", 9),
            wraplength=580,
            justify="left",
        ).pack(anchor="w", padx=14, pady=(0, 10))

        cap_row = tk.Frame(box, bg=C_CARD2)
        cap_row.pack(fill="x", padx=14, pady=(0, 14))

        self.btn_cap_chord = self._mk_btn(
            cap_row,
            "🎯  Click & Press Shortcut...",
            self._start_chord_capture,
            bg=C_ACCENT_DARK,
            fg="#FFFFFF",
            hover="#0369A1",
            font=("Segoe UI", 10, "bold"),
            padx=20,
            pady=10,
        )
        self.btn_cap_chord.pack(side="left")

        self.lbl_chord_preview = tk.Label(
            cap_row,
            text="",
            bg=C_CARD2,
            fg=C_ACCENT,
            font=("Consolas", 12, "bold"),
        )
        self.lbl_chord_preview.pack(side="left", padx=16)

        tk.Label(
            tab,
            text="ONE-CLICK COMMON SHORTCUTS",
            bg=C_CARD,
            fg=C_MUTED,
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor="w", padx=8, pady=(4, 6))

        grid = tk.Frame(tab, bg=C_CARD)
        grid.pack(fill="both", expand=True, padx=6, pady=(0, 8))
        for i in range(4):
            grid.columnconfigure(i, weight=1)

        for idx, (label, codes) in enumerate(QUICK_SHORTCUTS):
            r, c = divmod(idx, 4)
            b = self._mk_btn(
                grid,
                label,
                lambda lbl=label, cs=codes: self._apply_chord(cs, custom_label=lbl.split(" (")[0]),
                bg=C_CARD2,
                fg=C_TEXT,
                hover="#283549",
                font=("Segoe UI", 9),
                padx=8,
                pady=9,
            )
            b.grid(row=r, column=c, sticky="nsew", padx=4, pady=4)

    # ------------------------------------------------------------------
    # Tab 3: Type Text Snippet Generator
    # ------------------------------------------------------------------

    def _build_tab_text(self) -> None:
        tab = tk.Frame(self.notebook, bg=C_CARD)
        self.notebook.add(tab, text=" ⌨ Type Text ")

        tk.Label(
            tab,
            text="TYPE ANY TEXT SNIPPET WITH ONE PRESS",
            bg=C_CARD,
            fg=C_MUTED,
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor="w", padx=8, pady=(10, 4))

        tk.Label(
            tab,
            text="Great for emails, code templates, terminal commands, signatures, or passwords (US QWERTY ASCII).",
            bg=C_CARD,
            fg=C_MUTED,
            font=("Segoe UI", 9),
        ).pack(anchor="w", padx=8, pady=(0, 8))

        self.txt_snippet = tk.Text(
            tab,
            height=9,
            bg="#11161E",
            fg=C_TEXT,
            insertbackground=C_TEXT,
            relief="flat",
            highlightbackground=C_BORDER,
            highlightthickness=1,
            font=("Consolas", 11),
            padx=10,
            pady=8,
        )
        self.txt_snippet.pack(fill="x", padx=8, pady=(0, 10))
        self.txt_snippet.bind("<KeyRelease>", lambda _e: self._update_text_preview())

        opts = tk.Frame(tab, bg=C_CARD)
        opts.pack(fill="x", padx=8, pady=(0, 10))

        self.var_txt_enter = tk.BooleanVar(value=False)
        tk.Checkbutton(
            opts,
            text="Press Enter at the end",
            variable=self.var_txt_enter,
            command=self._update_text_preview,
            bg=C_CARD,
            fg=C_TEXT,
            selectcolor="#11161E",
            activebackground=C_CARD,
            activeforeground=C_TEXT,
            font=("Segoe UI", 9),
        ).pack(side="left")

        tk.Label(opts, text="Key delay (ms):", bg=C_CARD, fg=C_MUTED, font=("Segoe UI", 9)).pack(
            side="left", padx=(18, 6)
        )
        self.var_txt_delay = tk.IntVar(value=16)
        tk.Spinbox(
            opts,
            from_=8,
            to=200,
            increment=4,
            textvariable=self.var_txt_delay,
            command=self._update_text_preview,
            width=5,
            bg="#11161E",
            fg=C_TEXT,
            buttonbackground=C_CARD2,
            relief="flat",
            font=("Consolas", 9),
        ).pack(side="left")

        self.lbl_txt_stats = tk.Label(tab, text="0 characters → 0 hardware events", bg=C_CARD, fg=C_MUTED, font=("Consolas", 9))
        self.lbl_txt_stats.pack(anchor="w", padx=8, pady=(0, 10))

        act = tk.Frame(tab, bg=C_CARD)
        act.pack(fill="x", padx=8)
        self.btn_apply_text = self._mk_btn(
            act,
            "✓  Apply Text Macro to Selected Key",
            self._apply_text_macro,
            bg=C_ACCENT_DARK,
            fg="#FFFFFF",
            hover="#0369A1",
            font=("Segoe UI", 10, "bold"),
            padx=16,
            pady=8,
        )
        self.btn_apply_text.pack(side="left")

    # ------------------------------------------------------------------
    # Tab 4: Native Single Key (Holdable, including F13-F24)
    # ------------------------------------------------------------------

    def _build_tab_single(self) -> None:
        tab = tk.Frame(self.notebook, bg=C_CARD)
        self.notebook.add(tab, text=" 🔑 Single Key ")

        cap = tk.Frame(tab, bg=C_CARD2, highlightbackground=C_BORDER, highlightthickness=1)
        cap.pack(fill="x", padx=6, pady=(8, 12))

        row = tk.Frame(cap, bg=C_CARD2)
        row.pack(fill="x", padx=14, pady=12)

        self.btn_cap_single = self._mk_btn(
            row,
            "🎯  Press Any Key to Bind...",
            self._start_single_key_capture,
            bg=C_INDIGO,
            fg="#FFFFFF",
            hover="#6366F1",
            font=("Segoe UI", 10, "bold"),
            padx=16,
            pady=8,
        )
        self.btn_cap_single.pack(side="left")

        tk.Label(row, text="or pick:", bg=C_CARD2, fg=C_MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(14, 6))
        all_keys = [(code, name) for code, name in sorted(HID_NAMES.items()) if 0x04 <= code <= 0xE7]
        self._single_key_list = all_keys
        self.var_single_combo = tk.StringVar()
        self.cb_single = ttk.Combobox(
            row,
            textvariable=self.var_single_combo,
            values=[f"{name} (0x{code:02X})" for code, name in all_keys],
            state="readonly",
            width=20,
            style="Dark.TCombobox",
        )
        self.cb_single.pack(side="left")
        self.cb_single.bind("<<ComboboxSelected>>", self._on_single_combo_pick)

        # F13-F24 Dedicated Macro Keys section
        tk.Label(
            tab,
            text="DEDICATED EXTRA KEYS (F13 – F24)  •  Ideal for OBS, Discord, AutoHotkey & Streamers",
            bg=C_CARD,
            fg=C_INDIGO,
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor="w", padx=8, pady=(4, 6))

        f_grid = tk.Frame(tab, bg=C_CARD)
        f_grid.pack(fill="x", padx=6, pady=(0, 12))
        for i in range(6):
            f_grid.columnconfigure(i, weight=1)
        for i in range(12):
            code = 0x68 + i
            r, c = divmod(i, 6)
            self._mk_btn(
                f_grid,
                f"F{i + 13}",
                lambda cd=code: self._apply_single_key(cd),
                bg=C_CARD2,
                fg=C_TEXT,
                hover="#312E81",
                padx=6,
                pady=8,
            ).grid(row=r, column=c, sticky="nsew", padx=3, pady=3)

        # Standard quick keys
        tk.Label(
            tab, text="QUICK STANDARD KEYS", bg=C_CARD, fg=C_MUTED, font=("Segoe UI", 8, "bold")
        ).pack(anchor="w", padx=8, pady=(4, 6))

        q_keys = [
            0x1E, 0x1F, 0x20, 0x21, 0x22, 0x23, 0x24, 0x25,
            0x28, 0x2C, 0x29, 0x2B, 0x2A, 0x4C, 0x46, 0x58,
            0x52, 0x51, 0x50, 0x4F, 0x4A, 0x4D, 0x4B, 0x4E,
        ]
        q_grid = tk.Frame(tab, bg=C_CARD)
        q_grid.pack(fill="x", padx=6)
        for i in range(8):
            q_grid.columnconfigure(i, weight=1)
        for idx, code in enumerate(q_keys):
            r, c = divmod(idx, 8)
            self._mk_btn(
                q_grid,
                hid_name(code),
                lambda cd=code: self._apply_single_key(cd),
                bg=C_CARD2,
                fg=C_TEXT,
                hover="#283549",
                font=("Segoe UI", 8, "bold"),
                padx=4,
                pady=7,
            ).grid(row=r, column=c, sticky="nsew", padx=3, pady=3)

    # ------------------------------------------------------------------
    # Tab 5: Media & Mouse & Disable
    # ------------------------------------------------------------------

    def _build_tab_media_mouse(self) -> None:
        tab = tk.Frame(self.notebook, bg=C_CARD)
        self.notebook.add(tab, text=" 🎵 Media & Mouse ")

        tk.Label(
            tab, text="NATIVE HARDWARE MEDIA KEYS", bg=C_CARD, fg=C_AMBER, font=("Segoe UI", 8, "bold")
        ).pack(anchor="w", padx=8, pady=(10, 6))

        m_grid = tk.Frame(tab, bg=C_CARD)
        m_grid.pack(fill="x", padx=6, pady=(0, 14))
        for i in range(4):
            m_grid.columnconfigure(i, weight=1)
        for idx, (mid, (_usage, label)) in enumerate(MEDIA_KEYS.items()):
            r, c = divmod(idx, 4)
            self._mk_btn(
                m_grid,
                label,
                lambda m=mid: self._apply_media_key(m),
                bg=C_CARD2,
                fg=C_TEXT,
                hover="#3D311B",
                padx=8,
                pady=10,
            ).grid(row=r, column=c, sticky="nsew", padx=4, pady=4)

        tk.Label(
            tab, text="NATIVE MOUSE & PAD CONTROLS", bg=C_CARD, fg=C_ROSE, font=("Segoe UI", 8, "bold")
        ).pack(anchor="w", padx=8, pady=(4, 6))

        ms_grid = tk.Frame(tab, bg=C_CARD)
        ms_grid.pack(fill="x", padx=6, pady=(0, 14))
        for i in range(3):
            ms_grid.columnconfigure(i, weight=1)
        for idx, (ms_id, (_act, label)) in enumerate(MOUSE_DIRECT_KEYS.items()):
            r, c = divmod(idx, 3)
            self._mk_btn(
                ms_grid,
                label,
                lambda m=ms_id: self._apply_mouse_key(m),
                bg=C_CARD2,
                fg=C_TEXT,
                hover="#3D1F30",
                padx=8,
                pady=10,
            ).grid(row=r, column=c, sticky="nsew", padx=4, pady=4)

        self._mk_btn(
            tab,
            "⊘  Disable Selected Key",
            self._apply_disabled_key,
            bg="#261D22",
            fg="#FCA5A5",
            hover="#3F2227",
            padx=14,
            pady=8,
        ).pack(anchor="w", padx=10, pady=(6, 0))

    # ------------------------------------------------------------------
    # Interactive 2x4 K806 Pad Canvas
    # ------------------------------------------------------------------

    def _round_rect(self, c: tk.Canvas, x1, y1, x2, y2, r=12, **kw):
        pts = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        return c.create_polygon(pts, smooth=True, **kw)

    def _draw_pad(self) -> None:
        c = self.pad_canvas
        c.delete("all")
        self._key_rects.clear()

        # Outer clear-acrylic chassis matching physical K806 pad
        self._round_rect(c, 8, 12, 407, 222, r=18, fill="#121720", outline="#384459", width=2)
        self._round_rect(c, 14, 18, 401, 216, r=14, fill="#161D28", outline="#242E3F", width=1)

        # Right side hardware details (mode button + microcontroller accent like real clear K806)
        c.create_oval(364, 34, 390, 60, fill="#0D1117", outline="#3B475C", width=1.5)
        c.create_text(377, 72, text="LED", fill="#475569", font=("Segoe UI", 7, "bold"))
        self._round_rect(c, 366, 92, 388, 122, r=4, fill="#0E131A", outline="#2A3446", width=1)
        c.create_text(377, 134, text="K806", fill="#475569", font=("Consolas", 7, "bold"))
        c.create_text(377, 198, text="USB", fill="#38BDF8" if self.dev.is_connected else "#475569", font=("Consolas", 7, "bold"))

        p_map = self.profiles[self.active_profile]
        kx0, ky0 = 26, 30
        kw, kh = 78, 82
        gap_x, gap_y = 7, 10

        for key_num in range(1, 9):
            row = 0 if key_num <= 4 else 1
            col = (key_num - 1) % 4
            x1 = kx0 + col * (kw + gap_x)
            y1 = ky0 + row * (kh + gap_y)
            x2 = x1 + kw
            y2 = y1 + kh
            self._key_rects[key_num] = (x1, y1, x2, y2)

            kb = p_map[key_num]
            is_sel = key_num == self.selected_key
            is_hov = key_num == self._hovered_key
            is_live = key_num in self._pressed_keys
            dot_col = MODE_COLORS.get(kb.mode, C_ACCENT)

            fill = "#133A2E" if is_live else (C_KEY_SEL if is_sel else (C_KEY_HOVER if is_hov else C_KEY_BG))
            outline = C_GREEN if is_live else (C_ACCENT if is_sel else ("#4B5B76" if is_hov else "#2E3A4D"))
            ow = 2.8 if (is_live or is_sel) else 1.2

            # Outer keycap shadow & body
            self._round_rect(c, x1, y1 + 2, x2, y2 + 2, r=10, fill="#090C11", outline="")
            self._round_rect(c, x1, y1, x2, y2, r=10, fill=fill, outline=outline, width=ow)
            # Inner sculpted top dish
            self._round_rect(
                c,
                x1 + 5,
                y1 + 5,
                x2 - 5,
                y2 - 8,
                r=7,
                fill="#164E3B" if is_live else ("#1E3A54" if is_sel else "#19202C"),
                outline="",
            )

            # Crisp numbered badge matching physical K806 keys 1..8
            badge_bg = C_ACCENT_DARK if is_sel else "#263244"
            self._round_rect(c, x1 + 7, y1 + 7, x1 + 25, y1 + 23, r=5, fill=badge_bg, outline="")
            c.create_text(x1 + 16, y1 + 15, text=f"{key_num}", fill="#FFFFFF" if is_sel else C_TEXT, font=("Segoe UI", 8, "bold"))
            # Mode indicator dot
            c.create_oval(x2 - 17, y1 + 10, x2 - 10, y1 + 17, fill=dot_col, outline="")

            # Summary text
            summary = kb.summary()
            if len(summary) > 22:
                summary = summary[:20] + "…"
            c.create_text(
                (x1 + x2) // 2,
                (y1 + y2) // 2 + 5,
                text=summary,
                fill=C_TEXT if kb.mode != "disabled" else "#64748B",
                font=("Segoe UI", 8, "bold"),
                width=kw - 12,
                justify="center",
            )

            # Loop badge for looping macros
            if kb.mode == "macro" and kb.loop_mode in (1, 2):
                tag = "HOLD" if kb.loop_mode == 1 else "TOGGLE"
                c.create_text((x1 + x2) // 2, y2 - 13, text=tag, fill=C_AMBER, font=("Consolas", 6, "bold"))

    def _hit_test_key(self, x: int, y: int) -> Optional[int]:
        for k, (x1, y1, x2, y2) in self._key_rects.items():
            if x1 <= x <= x2 and y1 <= y <= y2:
                return k
        return None

    def _on_pad_click(self, ev) -> None:
        k = self._hit_test_key(ev.x, ev.y)
        if k and k != self.selected_key:
            self._stop_all_captures()
            self.selected_key = k
            self._draw_pad()
            self._load_key_into_editor()

    def _on_pad_motion(self, ev) -> None:
        k = self._hit_test_key(ev.x, ev.y)
        if k != self._hovered_key:
            self._hovered_key = k
            self._draw_pad()

    def _on_pad_leave(self, _ev) -> None:
        if self._hovered_key is not None:
            self._hovered_key = None
            self._draw_pad()

    # ------------------------------------------------------------------
    # State & Editor Sync
    # ------------------------------------------------------------------

    def _cur_binding(self) -> KeyBinding:
        return self.profiles[self.active_profile][self.selected_key]

    def _mark_dirty(self, dirty: bool = True) -> None:
        self.dirty = dirty
        self.lbl_dirty.configure(text="● Unsaved changes (click Flash)" if dirty else "✓ Synced with pad")
        self.lbl_dirty.configure(fg=C_AMBER if dirty else C_GREEN)
        self._draw_pad()
        self._update_memory_meter()

    def _select_profile(self, pid: int) -> None:
        self._stop_all_captures()
        self.active_profile = pid
        for p, btn in self.prof_buttons.items():
            sel = p == pid
            btn._base_bg = C_ACCENT_DARK if sel else C_CARD2
            btn.configure(bg=btn._base_bg, fg="#FFFFFF" if sel else C_MUTED)
        self._draw_pad()
        self._load_key_into_editor()
        self._set_status(f"Switched to {PROFILE_NAMES[pid]}. Click ⚡ Flash to apply on pad.")

    def _load_key_into_editor(self) -> None:
        kb = self._cur_binding()
        self.lbl_sel_title.configure(text=f"Selected: Key {self.selected_key}  •  {kb.summary()}")

        self._suppress_label_trace = True
        self.var_key_label.set(kb.label)
        self._suppress_label_trace = False
        self.var_led_react.set(kb.led_reactive)

        # Populate macro treeview & loop controls
        loop_names = ["Play N times", "Repeat while held", "Toggle (press start / press stop)"]
        self.var_loop_mode.set(loop_names[min(2, max(0, kb.loop_mode))])
        self.var_repeat.set(max(1, kb.repeat_count))
        self.spin_repeat.configure(state="normal" if kb.loop_mode == 0 else "disabled")
        self._refresh_macro_tree()

        # Populate text snippet box
        self.txt_snippet.delete("1.0", "end")
        if kb.source_text:
            self.txt_snippet.insert("1.0", kb.source_text)
        self._update_text_preview()

        # Populate single key dropdown
        for idx, (code, name) in enumerate(self._single_key_list):
            if code == kb.hid_code:
                self.cb_single.current(idx)
                break

        # Auto-focus relevant tab
        tab_map = {"macro": 0, "single": 3, "media": 4, "mouse": 4, "disabled": 4}
        if kb.mode == "macro" and kb.source_text:
            self.notebook.select(2)
        else:
            self.notebook.select(tab_map.get(kb.mode, 0))

    def _refresh_macro_tree(self) -> None:
        self.tree.delete(*self.tree.get_children())
        kb = self._cur_binding()
        for i, ev in enumerate(kb.events):
            if ev.kind == "down":
                act = "▼ Press"
                kstr = hid_name(ev.code)
            elif ev.kind == "up":
                act = "▲ Release"
                kstr = hid_name(ev.code)
            elif ev.kind == "delay":
                act = "⏱ Delay"
                kstr = "—"
            elif ev.kind == "wheel_up":
                act = "⇅ Scroll Up"
                kstr = f"x{ev.count}"
            else:
                act = "⇅ Scroll Down"
                kstr = f"x{ev.count}"
            self.tree.insert("", "end", iid=str(i), values=(i + 1, act, kstr, f"{ev.delay_ms} ms"))

    def _on_label_change(self) -> None:
        if getattr(self, "_suppress_label_trace", False):
            return
        kb = self._cur_binding()
        kb.label = self.var_key_label.get()
        self.lbl_sel_title.configure(text=f"Selected: Key {self.selected_key}  •  {kb.summary()}")
        self._draw_pad()
        self._save_meta()

    def _on_led_react_toggle(self) -> None:
        self._cur_binding().led_reactive = self.var_led_react.get()
        self._mark_dirty()

    def _on_loop_settings_change(self) -> None:
        kb = self._cur_binding()
        val = self.var_loop_mode.get()
        if val.startswith("Repeat"):
            kb.loop_mode = 1
        elif val.startswith("Toggle"):
            kb.loop_mode = 2
        else:
            kb.loop_mode = 0
        try:
            kb.repeat_count = max(1, min(65535, int(self.var_repeat.get())))
        except Exception:
            kb.repeat_count = 1
        self.spin_repeat.configure(state="normal" if kb.loop_mode == 0 else "disabled")
        if kb.mode == "macro":
            self._mark_dirty()

    def _update_memory_meter(self) -> None:
        max_bytes = self.dev.eeprom_limit - MACRO_DATA_BASE
        try:
            _, _, _, used = self.dev.compile_eeprom_image(self.profiles, self.active_profile)
            pct = min(100.0, (used / max_bytes) * 100.0) if max_bytes > 0 else 0
            self.lbl_mem.configure(text=f"{used:,} / {max_bytes:,} B ({pct:.0f}%)", fg=C_AMBER if pct > 85 else C_TEXT)
            self.mem_bar["value"] = pct
        except ValueError as ex:
            self.lbl_mem.configure(text="EEPROM FULL!", fg=C_RED)
            self.mem_bar["value"] = 100
            self._set_status(str(ex))

    # ------------------------------------------------------------------
    # Live Macro Recording (Tab 1)
    # ------------------------------------------------------------------

    def _stop_btn_screen_rect(self) -> Optional[Tuple[int, int, int, int]]:
        try:
            x1 = self.btn_record.winfo_rootx()
            y1 = self.btn_record.winfo_rooty()
            x2 = x1 + self.btn_record.winfo_width()
            y2 = y1 + self.btn_record.winfo_height()
            return (x1, y1, x2, y2)
        except Exception:
            return None

    def _toggle_recording(self) -> None:
        if self.recorder and self.recorder.is_recording:
            self._stop_recording()
        else:
            self._start_recording()

    def _start_recording(self) -> None:
        self._stop_all_captures()
        kb = self._cur_binding()
        kb.mode = "macro"
        kb.source_text = ""
        if not self.var_append_rec.get():
            kb.events = []
        self._refresh_macro_tree()
        self._last_rec_ts = None

        self.recorder = MacroRecorder(
            on_event=lambda kind, code, ts: self.root.after(0, self._on_recorded_event, kind, code, ts),
            capture_mouse=self.var_cap_mouse.get(),
            ignore_rect_provider=self._stop_btn_screen_rect,
            stop_vk=0x13,  # Pause key stops recording instantly
            on_stop_key=lambda: self.root.after(0, self._stop_recording),
        )
        self.recorder.start()
        self.btn_record._base_bg = "#991B1B"
        self.btn_record.configure(text="■  Stop Recording (Pause)", bg="#991B1B")
        self.lbl_rec_banner.configure(text="● RECORDING LIVE — Type your keys now...", fg=C_RED)
        self._set_status("Recording macro for Key %d... Press Pause or click Stop when done." % self.selected_key)
        self._pulse_rec_banner()

    def _pulse_rec_banner(self) -> None:
        if not (self.recorder and self.recorder.is_recording):
            return
        self._rec_pulse_state = not self._rec_pulse_state
        self.lbl_rec_banner.configure(fg=C_RED if self._rec_pulse_state else "#FCA5A5")
        self.root.after(450, self._pulse_rec_banner)

    def _on_recorded_event(self, kind: str, code: int, ts: float) -> None:
        if not (self.recorder and self.recorder.is_recording):
            return
        kb = self._cur_binding()
        default_d = max(4, int(self.var_fixed_delay.get() or 20))
        if self._last_rec_ts is not None and kb.events:
            if self.var_real_timing.get():
                delta_ms = int(round((ts - self._last_rec_ts) * 1000.0))
                # Round to 4ms hardware tick and clamp safely
                delta_ms = max(4, min(10000, ((delta_ms + 2) // 4) * 4))
                kb.events[-1].delay_ms = delta_ms
                # Refresh previous row delay
                prev_iid = str(len(kb.events) - 1)
                if self.tree.exists(prev_iid):
                    vals = list(self.tree.item(prev_iid, "values"))
                    vals[3] = f"{delta_ms} ms"
                    self.tree.item(prev_iid, values=vals)
            else:
                kb.events[-1].delay_ms = default_d
        self._last_rec_ts = ts

        from k806_hid import MacroEvent
        ev = MacroEvent(kind=kind, code=code, delay_ms=default_d)
        kb.events.append(ev)
        idx = len(kb.events) - 1
        act = "▼ Press" if kind == "down" else ("▲ Release" if kind == "up" else kind)
        self.tree.insert("", "end", iid=str(idx), values=(idx + 1, act, hid_name(code), f"{ev.delay_ms} ms"))
        self.tree.see(str(idx))
        self.lbl_rec_banner.configure(text=f"● RECORDING — {len(kb.events)} steps (last: {hid_name(code)})")

    def _stop_recording(self) -> None:
        if self.recorder:
            self.recorder.stop()
            self.recorder = None
        self.btn_record._base_bg = C_RED
        self.btn_record.configure(text="●  Start Recording", bg=C_RED)
        kb = self._cur_binding()
        self.lbl_rec_banner.configure(
            text=f"Recorded {len(kb.events)} steps for Key {self.selected_key}. Edit below or click ⚡ Flash!",
            fg=C_GREEN if kb.events else C_MUTED,
        )
        self.lbl_sel_title.configure(text=f"Selected: Key {self.selected_key}  •  {kb.summary()}")
        self._mark_dirty()

    # ------------------------------------------------------------------
    # Step Editor Helpers
    # ------------------------------------------------------------------

    def _normalize_delays(self) -> None:
        kb = self._cur_binding()
        if not kb.events:
            return
        val = simpledialog.askinteger(
            "Set All Delays",
            "Set delay after every step (ms, multiples of 4ms):",
            initialvalue=20,
            minvalue=4,
            maxvalue=5000,
            parent=self.root,
        )
        if val is None:
            return
        val = max(4, (val // 4) * 4)
        for ev in kb.events:
            ev.delay_ms = val
        self._refresh_macro_tree()
        self._mark_dirty()

    def _edit_selected_delay(self) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        kb = self._cur_binding()
        idx = int(sel[0])
        val = simpledialog.askinteger(
            "Edit Delay",
            f"Delay after step #{idx + 1} (ms):",
            initialvalue=kb.events[idx].delay_ms,
            minvalue=4,
            maxvalue=10000,
            parent=self.root,
        )
        if val is None:
            return
        val = max(4, ((val + 2) // 4) * 4)
        for s in sel:
            kb.events[int(s)].delay_ms = val
        self._refresh_macro_tree()
        self._mark_dirty()

    def _insert_delay_step(self) -> None:
        val = simpledialog.askinteger(
            "Insert Wait / Delay",
            "Pause duration in milliseconds (e.g. 500 = 0.5 sec):",
            initialvalue=200,
            minvalue=4,
            maxvalue=10000,
            parent=self.root,
        )
        if val is None:
            return
        from k806_hid import MacroEvent
        kb = self._cur_binding()
        kb.mode = "macro"
        kb.source_text = ""
        sel = self.tree.selection()
        pos = int(sel[-1]) + 1 if sel else len(kb.events)
        kb.events.insert(pos, MacroEvent("delay", 0x00, max(4, (val // 4) * 4)))
        self._refresh_macro_tree()
        self._mark_dirty()

    def _insert_mouse_click(self, code: int) -> None:
        from k806_hid import MacroEvent
        kb = self._cur_binding()
        kb.mode = "macro"
        kb.source_text = ""
        sel = self.tree.selection()
        pos = int(sel[-1]) + 1 if sel else len(kb.events)
        kb.events.insert(pos, MacroEvent("down", code, 20))
        kb.events.insert(pos + 1, MacroEvent("up", code, 20))
        self._refresh_macro_tree()
        self._mark_dirty()

    def _move_step(self, delta: int) -> None:
        sel = self.tree.selection()
        if len(sel) != 1:
            return
        kb = self._cur_binding()
        i = int(sel[0])
        j = i + delta
        if 0 <= j < len(kb.events):
            kb.events[i], kb.events[j] = kb.events[j], kb.events[i]
            self._refresh_macro_tree()
            self.tree.selection_set(str(j))
            self._mark_dirty()

    def _delete_selected_steps(self) -> None:
        sel = self.tree.selection()
        if not sel:
            return
        kb = self._cur_binding()
        for idx in sorted((int(s) for s in sel), reverse=True):
            if 0 <= idx < len(kb.events):
                del kb.events[idx]
        self._refresh_macro_tree()
        self._mark_dirty()

    def _clear_macro_steps(self) -> None:
        kb = self._cur_binding()
        kb.events = []
        kb.source_text = ""
        self._refresh_macro_tree()
        self._mark_dirty()

    # ------------------------------------------------------------------
    # Quick Shortcut, Text, Single Key, Media/Mouse Actions
    # ------------------------------------------------------------------

    def _start_chord_capture(self) -> None:
        self._stop_all_captures()
        self.btn_cap_chord.configure(text="Listening... Press Shortcut Now!", bg=C_RED)
        self.lbl_chord_preview.configure(text="Waiting for keys...")

        def on_upd(codes: List[int]):
            txt = " + ".join(hid_name(c) for c in codes)
            self.root.after(0, lambda: self.lbl_chord_preview.configure(text=txt))

        def on_done(codes: List[int]):
            self.root.after(0, lambda: self._finish_chord_capture(codes))

        self.capturer = ShortcutCapturer(on_update=on_upd, on_complete=on_done, single_key_only=False)
        self.capturer.start()

    def _finish_chord_capture(self, codes: List[int]) -> None:
        self.capturer = None
        self.btn_cap_chord.configure(text="🎯  Click & Press Shortcut...", bg=C_ACCENT_DARK)
        if not codes:
            self.lbl_chord_preview.configure(text="")
            return
        self._apply_chord(codes)

    def _apply_chord(self, codes: List[int], custom_label: str = "") -> None:
        kb = self._cur_binding()
        if len(codes) == 1 and codes[0] not in MODIFIER_HIDS:
            kb.mode = "single"
            kb.hid_code = codes[0]
            kb.events = []
        else:
            kb.mode = "macro"
            kb.events = build_chord_events(codes, hold_ms=20)
            kb.loop_mode = 0
            kb.repeat_count = 1
        kb.source_text = ""
        if custom_label:
            kb.label = custom_label
        self.lbl_chord_preview.configure(text=" + ".join(hid_name(c) for c in codes))
        self._refresh_macro_tree()
        self._update_text_preview()
        self.lbl_sel_title.configure(text=f"Selected: Key {self.selected_key}  •  {kb.summary()}")
        self._mark_dirty()
        self._save_meta()
        self._set_status(f"Bound Key {self.selected_key} to {'+'.join(hid_name(c) for c in codes)}. Click ⚡ Flash to write to pad.")

    def _update_text_preview(self) -> None:
        txt = self.txt_snippet.get("1.0", "end-1c")
        try:
            d = max(8, int(self.var_txt_delay.get()))
        except Exception:
            d = 16
        evs, unsup = build_text_events(txt, key_delay_ms=d, press_enter=self.var_txt_enter.get())
        msg = f"{len(txt)} chars → {len(evs)} events (~{((2 + len(evs)*2 + 7)//8)*8} B EEPROM)"
        if unsup:
            msg += f"  ⚠ Unsupported chars skipped: {''.join(unsup[:6])}"
        self.lbl_txt_stats.configure(text=msg, fg=C_AMBER if unsup else C_MUTED)
        if hasattr(self, "btn_apply_text"):
            kb = self._cur_binding()
            unapplied = bool(txt) and (kb.mode != "macro" or kb.source_text != txt)
            if unapplied:
                self.btn_apply_text._base_bg = C_AMBER
                self.btn_apply_text._hover_bg = "#D97706"
                self.btn_apply_text.configure(
                    text=f"●  Apply Text Macro to Key {self.selected_key} (Click Before Flash)",
                    bg=C_AMBER,
                    fg="#0D1117",
                )
            else:
                self.btn_apply_text._base_bg = C_ACCENT_DARK
                self.btn_apply_text._hover_bg = "#0369A1"
                self.btn_apply_text.configure(
                    text=f"✓  Apply Text Macro to Key {self.selected_key}",
                    bg=C_ACCENT_DARK,
                    fg="#FFFFFF",
                )

    def _apply_text_macro(self) -> None:
        txt = self.txt_snippet.get("1.0", "end-1c")
        if not txt and not self.var_txt_enter.get():
            messagebox.showinfo("Empty Text", "Type some text in the box first.", parent=self.root)
            return
        try:
            d = max(8, int(self.var_txt_delay.get()))
        except Exception:
            d = 16
        evs, unsup = build_text_events(txt, key_delay_ms=d, press_enter=self.var_txt_enter.get())
        if not evs:
            messagebox.showwarning("No Supported Characters", "Only standard ASCII characters can be typed via USB HID.", parent=self.root)
            return
        kb = self._cur_binding()
        kb.mode = "macro"
        kb.events = evs
        kb.loop_mode = 0
        kb.repeat_count = 1
        kb.source_text = txt
        self._refresh_macro_tree()
        self._update_text_preview()
        self.lbl_sel_title.configure(text=f"Selected: Key {self.selected_key}  •  {kb.summary()}")
        self._mark_dirty()
        self._save_meta()
        self._set_status(f"Text macro ({len(evs)} steps) assigned to Key {self.selected_key}. Click ⚡ Flash to save to pad.")

    def _start_single_key_capture(self) -> None:
        self._stop_all_captures()
        self.btn_cap_single.configure(text="Press Any Key Now...", bg=C_RED)

        def on_done(codes: List[int]):
            self.root.after(0, lambda: self._finish_single_key_capture(codes))

        self.capturer = ShortcutCapturer(on_update=lambda _c: None, on_complete=on_done, single_key_only=True)
        self.capturer.start()

    def _finish_single_key_capture(self, codes: List[int]) -> None:
        self.capturer = None
        self.btn_cap_single.configure(text="🎯  Press Any Key to Bind...", bg=C_INDIGO)
        if codes:
            self._apply_single_key(codes[0])

    def _on_single_combo_pick(self, _ev) -> None:
        idx = self.cb_single.current()
        if 0 <= idx < len(self._single_key_list):
            self._apply_single_key(self._single_key_list[idx][0])

    def _apply_single_key(self, code: int) -> None:
        kb = self._cur_binding()
        kb.mode = "single"
        kb.hid_code = code
        kb.events = []
        kb.source_text = ""
        for idx, (c, _n) in enumerate(self._single_key_list):
            if c == code:
                self.cb_single.current(idx)
                break
        self.lbl_sel_title.configure(text=f"Selected: Key {self.selected_key}  •  {kb.summary()}")
        self._mark_dirty()
        self._set_status(f"Bound Key {self.selected_key} to single key {hid_name(code)}.")

    def _apply_media_key(self, media_id: str) -> None:
        kb = self._cur_binding()
        kb.mode = "media"
        kb.media_id = media_id
        kb.events = []
        kb.source_text = ""
        self.lbl_sel_title.configure(text=f"Selected: Key {self.selected_key}  •  {kb.summary()}")
        self._mark_dirty()
        self._set_status(f"Bound Key {self.selected_key} to {MEDIA_KEYS[media_id][1]}.")

    def _apply_mouse_key(self, mouse_id: str) -> None:
        kb = self._cur_binding()
        kb.mode = "mouse"
        kb.mouse_id = mouse_id
        kb.events = []
        kb.source_text = ""
        self.lbl_sel_title.configure(text=f"Selected: Key {self.selected_key}  •  {kb.summary()}")
        self._mark_dirty()
        self._set_status(f"Bound Key {self.selected_key} to {MOUSE_DIRECT_KEYS[mouse_id][1]}.")

    def _apply_disabled_key(self) -> None:
        kb = self._cur_binding()
        kb.mode = "disabled"
        kb.events = []
        kb.source_text = ""
        self.lbl_sel_title.configure(text=f"Selected: Key {self.selected_key}  •  {kb.summary()}")
        self._mark_dirty()
        self._set_status(f"Key {self.selected_key} disabled.")

    def _copy_key_dialog(self) -> None:
        target = simpledialog.askinteger(
            "Copy Key Binding",
            f"Copy Key {self.selected_key} to which key number (1–8)?",
            minvalue=1,
            maxvalue=8,
            parent=self.root,
        )
        if target and target != self.selected_key:
            self.profiles[self.active_profile][target] = copy.deepcopy(self._cur_binding())
            self._mark_dirty()
            self._set_status(f"Copied Key {self.selected_key} → Key {target}.")

    def _reset_current_profile(self) -> None:
        if not messagebox.askyesno(
            "Reset Profile",
            f"Reset all 8 keys in {PROFILE_NAMES[self.active_profile]} back to factory 1–8?",
            parent=self.root,
        ):
            return
        self.profiles[self.active_profile] = default_profile_bindings()
        self._load_key_into_editor()
        self._mark_dirty()
        self._set_status("Profile reset to 1–8. Click ⚡ Flash to apply on pad.")

    # ------------------------------------------------------------------
    # Presets & Metadata Persistence
    # ------------------------------------------------------------------

    def _backup_path_for_device(self) -> str:
        """Return per-device original backup path (honors legacy k806_original_backup.json if present)."""
        if self.dev.device_key == "30FA_1340" and os.path.exists(ORIGINAL_BACKUP):
            return ORIGINAL_BACKUP
        return os.path.join(BACKUP_DIR, f"k806_backup_{self.dev.device_key}.json")

    def _save_meta(self) -> None:
        self._device_key_maps[self.dev.device_key] = dict(self.dev.key_to_slot)
        meta = {
            "key_to_slot": {str(k): int(v) for k, v in self.dev.key_to_slot.items()},
            "device_key_maps": {
                dk: {str(k): int(v) for k, v in mp.items()}
                for dk, mp in self._device_key_maps.items()
            },
        }
        for pid in PROFILE_IDS:
            meta[str(pid)] = {
                str(k): {"label": kb.label, "source_text": kb.source_text}
                for k, kb in self.profiles[pid].items()
                if kb.label or kb.source_text
            }
        try:
            with open(META_FILE, "w", encoding="utf-8") as f:
                json.dump(meta, f, indent=2)
        except Exception:
            pass

    def _load_meta(self, apply_labels: bool = True) -> None:
        if not os.path.exists(META_FILE):
            return
        try:
            with open(META_FILE, "r", encoding="utf-8") as f:
                meta = json.load(f)
            dk_maps = meta.get("device_key_maps")
            if isinstance(dk_maps, dict):
                for dk, mp in dk_maps.items():
                    if isinstance(mp, dict) and len(mp) == 8:
                        try:
                            self._device_key_maps[str(dk)] = {int(k): int(v) for k, v in mp.items()}
                        except Exception:
                            pass
            chosen_map = self._device_key_maps.get(self.dev.device_key)
            if chosen_map is None:
                raw_map = meta.get("key_to_slot")
                if isinstance(raw_map, dict) and len(raw_map) == 8:
                    try:
                        chosen_map = {int(k): int(v) for k, v in raw_map.items()}
                    except Exception:
                        chosen_map = None
            if chosen_map is not None:
                try:
                    self.dev.set_key_map(chosen_map)
                except Exception:
                    pass
            if apply_labels:
                for pid in PROFILE_IDS:
                    p_meta = meta.get(str(pid), {})
                    for k in range(1, 9):
                        km = p_meta.get(str(k))
                        if km:
                            self.profiles[pid][k].label = km.get("label", "")
                            if self.profiles[pid][k].mode == "macro":
                                self.profiles[pid][k].source_text = km.get("source_text", "")
        except Exception:
            pass

    def _save_preset(self) -> None:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        path = filedialog.asksaveasfilename(
            parent=self.root,
            initialdir=BACKUP_DIR,
            title="Save K806 Macro Preset",
            defaultextension=".json",
            filetypes=[("K806 Preset JSON", "*.json")],
        )
        if not path:
            return
        data = {
            "app": "K806 Macro Studio",
            "version": 1,
            "active_profile": self.active_profile,
            "profiles": {
                str(pid): {str(k): kb.to_dict() for k, kb in self.profiles[pid].items()}
                for pid in PROFILE_IDS
            },
        }
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        self._set_status(f"Saved preset to {os.path.basename(path)}.")

    def _load_preset(self) -> None:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        path = filedialog.askopenfilename(
            parent=self.root,
            initialdir=BACKUP_DIR,
            title="Load K806 Macro Preset",
            filetypes=[("K806 Preset JSON", "*.json")],
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for pid in PROFILE_IDS:
                p_data = data.get("profiles", {}).get(str(pid))
                if p_data:
                    for k in range(1, 9):
                        if str(k) in p_data:
                            self.profiles[pid][k] = KeyBinding.from_dict(p_data[str(k)])
            if data.get("active_profile") in PROFILE_IDS:
                self._select_profile(data["active_profile"])
            else:
                self._load_key_into_editor()
            self._mark_dirty()
            self._save_meta()
            self._set_status(f"Loaded preset {os.path.basename(path)}. Click ⚡ Flash to apply on pad.")
        except Exception as ex:
            messagebox.showerror("Load Error", f"Could not load preset:\n{ex}", parent=self.root)

    # ------------------------------------------------------------------
    # Background USB HID Operations (Read / Flash / Backup / Restore)
    # ------------------------------------------------------------------

    def _set_busy(self, busy: bool, msg: str = "") -> None:
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.btn_flash.configure(state=state)
        self.btn_read.configure(state=state)
        if hasattr(self, "btn_devices"):
            self.btn_devices.configure(state=state)
        if hasattr(self, "btn_calibrate"):
            self.btn_calibrate.configure(state=state)
        if msg:
            self._set_status(msg)

    def _start_button_monitor(self) -> None:
        self._stop_button_monitor()
        try:
            mon = K806ButtonMonitor(
                on_slot_event=lambda slot, pressed: self.root.after(0, self._on_hw_slot_event, slot, pressed),
                filter_vid=self.dev.detected_vid,
                filter_pid=self.dev.detected_pid,
            )
            if mon.start():
                self.btn_monitor = mon
        except Exception:
            pass

    def _open_devices_dialog(self) -> None:
        """Show all detected K806 / Instant-compatible HID devices & hardware diagnostics."""
        if self.busy:
            return
        dlg = tk.Toplevel(self.root)
        dlg.title("K806 Devices & Hardware Diagnostics")
        dlg.configure(bg=C_BG)
        dlg.geometry(f"{int(590 * self._dpi_scale)}x{int(450 * self._dpi_scale)}")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()
        if os.path.exists(ICON_FILE):
            try:
                dlg.iconbitmap(ICON_FILE)
            except Exception:
                pass

        tk.Label(
            dlg,
            text="DETECTED K806 / INSTANT MACRO PADS",
            bg=C_BG,
            fg=C_ACCENT,
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w", padx=18, pady=(14, 4))

        tk.Label(
            dlg,
            text="Works with K806 / X806 and compatible Wuxi Instant (VID 30FA / 18F8) 8-key macro pads.\n"
                 "If you have multiple pads or an Instant mouse connected, pick the exact pad below.",
            bg=C_BG,
            fg=C_MUTED,
            font=("Segoe UI", 9),
            justify="left",
        ).pack(anchor="w", padx=18, pady=(0, 8))

        list_frame = tk.Frame(dlg, bg=C_CARD, highlightbackground=C_BORDER, highlightthickness=1)
        list_frame.pack(fill="x", padx=18, pady=(0, 10))

        lb = tk.Listbox(
            list_frame,
            height=5,
            bg="#11161E",
            fg=C_TEXT,
            selectbackground="#1E3A5F",
            selectforeground="#FFFFFF",
            relief="flat",
            bd=0,
            font=("Consolas", 9),
        )
        lb.pack(fill="x", padx=6, pady=6)

        diag_box = tk.Text(
            dlg,
            height=8,
            bg="#11161E",
            fg=C_MUTED,
            relief="flat",
            highlightbackground=C_BORDER,
            highlightthickness=1,
            font=("Consolas", 9),
            padx=8,
            pady=6,
        )
        diag_box.pack(fill="both", expand=True, padx=18, pady=(0, 10))

        found_devices: List[DeviceInfo] = []

        def refresh() -> None:
            nonlocal found_devices
            lb.delete(0, "end")
            found_devices = K806Device.list_compatible_devices()
            if not found_devices:
                lb.insert("end", "  No compatible K806 / Instant HID devices found.")
            else:
                sel_idx = 0
                for idx, d in enumerate(found_devices):
                    active_mark = "● " if (self.dev.is_connected and self.dev.path and d.path.lower() == self.dev.path.lower()) else "  "
                    mfg = d.manufacturer or "INSTANT"
                    lb.insert("end", f"{active_mark}{d.display_name()}  [{mfg}]")
                    if active_mark == "● ":
                        sel_idx = idx
                lb.selection_set(sel_idx)

            conflicts = find_conflicting_stock_processes()
            kb_kb = (self.dev.eeprom_limit + 8) // 1024 if self.dev.is_connected else 0
            usable = max(0, self.dev.eeprom_limit - MACRO_DATA_BASE) if self.dev.is_connected else 0
            lines = [
                f"App Version   : K806 Macro Studio v2.0",
                f"Connected     : {'YES' if self.dev.is_connected else 'NO'}",
                f"Active Device : {self.dev.product or '—'} (VID {self.dev.detected_vid:04X} / PID {self.dev.detected_pid:04X})" if self.dev.is_connected else "Active Device : None",
                f"EEPROM Size   : {kb_kb} KB (limit 0x{self.dev.eeprom_limit:04X}, {usable:,} B macro space, {self.dev.tick_ms}ms tick)" if self.dev.is_connected else "EEPROM Size   : —",
                f"Key->Slot Map : {self.dev.key_to_slot}",
                f"Data Folder   : {APP_DIR}",
                f"Stock Conflict: {', '.join(conflicts) + ' (CLOSE THIS TO AVOID USB CONFLICTS!)' if conflicts else 'None detected (OK)'}",
            ]
            diag_box.configure(state="normal")
            diag_box.delete("1.0", "end")
            diag_box.insert("1.0", "\n".join(lines))
            diag_box.configure(state="disabled")

        def connect_selected() -> None:
            sel = lb.curselection()
            if not sel or sel[0] >= len(found_devices):
                return
            chosen = found_devices[sel[0]]
            self._selected_device_path = chosen.path
            dlg.destroy()
            self._read_from_pad_async(auto_backup=True)

        def copy_diag() -> None:
            txt = diag_box.get("1.0", "end-1c")
            dlg.clipboard_clear()
            dlg.clipboard_append(txt)
            self._set_status("Copied K806 hardware diagnostics to clipboard.")

        row = tk.Frame(dlg, bg=C_BG)
        row.pack(fill="x", padx=18, pady=(0, 14))
        self._mk_btn(row, "⚡ Connect Selected", connect_selected, bg=C_ACCENT_DARK, fg="#FFFFFF", hover="#0369A1", padx=12, pady=6).pack(side="left", padx=(0, 6))
        self._mk_btn(row, "↻ Rescan USB", refresh, padx=10, pady=6).pack(side="left", padx=(0, 6))
        self._mk_btn(row, "📋 Copy Diagnostics", copy_diag, padx=10, pady=6).pack(side="left")
        self._mk_btn(row, "Close", dlg.destroy, bg=C_CARD, fg=C_MUTED, padx=10, pady=6).pack(side="right")

        refresh()

    def _stop_button_monitor(self) -> None:
        if self.btn_monitor:
            try:
                self.btn_monitor.stop()
            except Exception:
                pass
            self.btn_monitor = None
        if self._pressed_keys:
            self._pressed_keys.clear()
            self._draw_pad()

    def _on_hw_slot_event(self, slot: int, pressed: bool) -> None:
        key_num = self.dev.slot_to_key.get(slot)
        if not key_num:
            return
        if pressed:
            self._pressed_keys.add(key_num)
            self._draw_pad()
            self.root.after(350, lambda k=key_num: self._clear_hw_flash(k))
        else:
            self._clear_hw_flash(key_num)

    def _clear_hw_flash(self, key_num: int) -> None:
        if key_num in self._pressed_keys:
            self._pressed_keys.discard(key_num)
            self._draw_pad()

    # ------------------------------------------------------------------
    # Physical Key Layout Calibration Wizard
    # ------------------------------------------------------------------

    def _open_calibrate_dialog(self) -> None:
        if self.busy:
            return
        if not self.dev.is_connected and not self.dev.connect():
            messagebox.showwarning(
                "Pad Not Connected",
                "Connect your K806 pad via USB first, then try Calibrate Keys again.",
                parent=self.root,
            )
            return

        self._stop_all_captures()
        self._stop_button_monitor()

        dlg = tk.Toplevel(self.root)
        dlg.title("Calibrate K806 Physical Key Mapping")
        dlg.configure(bg=C_BG)
        dlg.geometry(f"{int(540 * self._dpi_scale)}x{int(465 * self._dpi_scale)}")
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.grab_set()
        if os.path.exists(ICON_FILE):
            try:
                dlg.iconbitmap(ICON_FILE)
            except Exception:
                pass

        state = {
            "active": False,
            "step": 1,
            "new_map": {},
            "hid_to_slot": {},
            "listener": None,
            "mon": None,
            "probe_flashed": False,
        }
        profiles_snap = copy.deepcopy(self.profiles)
        active_snap = self.active_profile

        tk.Label(
            dlg,
            text="PHYSICAL KEY LAYOUT CALIBRATION",
            bg=C_BG,
            fg=C_ACCENT,
            font=("Segoe UI", 11, "bold"),
        ).pack(anchor="w", padx=18, pady=(14, 4))

        tk.Label(
            dlg,
            text="If pressing a key on your pad triggers a different position than shown on screen, "
                 "choose a quick layout preset or run the 8-tap Auto-Detect wizard below.",
            bg=C_BG,
            fg=C_MUTED,
            font=("Segoe UI", 9),
            wraplength=int(490 * self._dpi_scale),
            justify="left",
        ).pack(anchor="w", padx=18, pady=(0, 10))

        # Mini pad preview canvas
        cal_canvas = tk.Canvas(dlg, width=464, height=166, bg=C_CARD, highlightthickness=1, highlightbackground=C_BORDER)
        cal_canvas.pack(padx=18, pady=(0, 10))

        lbl_prompt = tk.Label(
            dlg,
            text="Click 'Start 8-Key Auto-Detect' and tap each highlighted key 1 → 8.",
            bg=C_BG,
            fg=C_TEXT,
            font=("Segoe UI", 9, "bold"),
            wraplength=int(490 * self._dpi_scale),
            justify="center",
        )
        lbl_prompt.pack(padx=18, pady=(2, 10))

        def draw_cal_pad() -> None:
            cal_canvas.delete("all")
            self._round_rect(cal_canvas, 12, 10, 452, 156, r=14, fill="#121720", outline="#384459", width=2)
            # Round LED button on top-right
            cal_canvas.create_oval(412, 24, 438, 50, fill="#0D1117", outline="#3B475C", width=1.5)
            cal_canvas.create_text(425, 62, text="LED", fill="#64748B", font=("Segoe UI", 7, "bold"))
            kx0, ky0, kw, kh, gx, gy = 26, 22, 86, 56, 8, 10
            for k in range(1, 9):
                r = 0 if k <= 4 else 1
                c_i = (k - 1) % 4
                x1 = kx0 + c_i * (kw + gx)
                y1 = ky0 + r * (kh + gy)
                x2, y2 = x1 + kw, y1 + kh
                mapped_slot = state["new_map"].get(k) if state["active"] else self.dev.key_to_slot.get(k)
                is_cur = state["active"] and state["step"] == k
                is_done = state["active"] and k in state["new_map"]
                bg_c = "#104260" if is_cur else ("#123B2B" if is_done else C_KEY_BG)
                out_c = C_ACCENT if is_cur else (C_GREEN if is_done else "#2E3A4D")
                self._round_rect(cal_canvas, x1, y1, x2, y2, r=8, fill=bg_c, outline=out_c, width=2.5 if is_cur else 1.2)
                cal_canvas.create_text((x1 + x2) // 2, y1 + 19, text=f"Key {k}", fill="#FFFFFF" if is_cur else C_TEXT, font=("Segoe UI", 9, "bold"))
                sub = "PRESS NOW" if is_cur else (f"Slot {mapped_slot}" if mapped_slot is not None else "—")
                sub_col = C_ACCENT if is_cur else (C_GREEN if is_done else C_MUTED)
                cal_canvas.create_text((x1 + x2) // 2, y1 + 39, text=sub, fill=sub_col, font=("Consolas", 8, "bold"))

        def stop_wizard_hooks() -> None:
            state["active"] = False
            if state["listener"]:
                try:
                    state["listener"].stop()
                except Exception:
                    pass
                state["listener"] = None
            if state["mon"]:
                try:
                    state["mon"].stop()
                except Exception:
                    pass
                state["mon"] = None

        def apply_map_and_reflash(new_map: Dict[int, int], msg: str) -> None:
            stop_wizard_hooks()
            state["probe_flashed"] = False
            lbl_prompt.configure(text="Applying key map & flashing your macros...", fg=C_AMBER)
            for b in (btn_start, btn_std, btn_rot, btn_cancel):
                b.configure(state="disabled")

            def worker():
                try:
                    self.dev.set_key_map(new_map)
                    self.dev.flash_profiles(profiles_snap, active_snap)

                    def done_ui():
                        self._save_meta()
                        self._draw_pad()
                        self._start_button_monitor()
                        self._set_status(msg)
                        dlg.destroy()

                    self.root.after(0, done_ui)
                except Exception as ex:
                    def err_ui():
                        messagebox.showerror("Calibration Flash Error", str(ex), parent=dlg)
                        dlg.destroy()
                        self._start_button_monitor()

                    self.root.after(0, err_ui)

            threading.Thread(target=worker, daemon=True).start()

        def on_slot_detected(slot: int) -> None:
            if not state["active"]:
                return
            if slot in state["new_map"].values():
                prev_k = [k for k, s in state["new_map"].items() if s == slot][0]
                lbl_prompt.configure(
                    text=f"Slot {slot} already mapped to Key {prev_k} — press Key {state['step']} instead!",
                    fg=C_AMBER,
                )
                return
            k = state["step"]
            state["new_map"][k] = slot
            state["step"] = k + 1
            draw_cal_pad()
            if state["step"] <= 8:
                pos_hint = "Top Row" if state["step"] <= 4 else "Bottom Row"
                lbl_prompt.configure(
                    text=f"✓ Key {k} → Slot {slot}.  Now press physical Key {state['step']} ({pos_hint})!",
                    fg=C_ACCENT,
                )
            else:
                apply_map_and_reflash(
                    dict(state["new_map"]),
                    "✓ Physical key layout calibrated and all macros re-flashed!",
                )

        def start_autodetect() -> None:
            for b in (btn_start, btn_std, btn_rot):
                b.configure(state="disabled")
            lbl_prompt.configure(text="Preparing pad for key detection (1 sec)...", fg=C_AMBER)

            def prep_worker():
                try:
                    hid_to_slot = self.dev.flash_calibration_probe()

                    def ready_ui():
                        state["probe_flashed"] = True
                        state["active"] = True
                        state["step"] = 1
                        state["new_map"] = {}
                        state["hid_to_slot"] = hid_to_slot
                        draw_cal_pad()
                        lbl_prompt.configure(
                            text="Press physical Key 1 (Top-Left) on your K806 pad now!",
                            fg=C_ACCENT,
                        )
                        lst = ProbeKeyListener(
                            target_hids=set(hid_to_slot.keys()),
                            on_press=lambda h: dlg.after(0, lambda sl=hid_to_slot[h]: on_slot_detected(sl)),
                        )
                        lst.start()
                        state["listener"] = lst
                        mon = K806ButtonMonitor(
                            on_slot_event=lambda sl, pr: (dlg.after(0, lambda s=sl: on_slot_detected(s)) if pr else None),
                            filter_vid=self.dev.detected_vid,
                            filter_pid=self.dev.detected_pid,
                        )
                        if mon.start():
                            state["mon"] = mon

                    dlg.after(0, ready_ui)
                except Exception as ex:
                    def fail_ui():
                        lbl_prompt.configure(text=f"Error: {ex}", fg=C_RED)
                        for b in (btn_start, btn_std, btn_rot):
                            b.configure(state="normal")

                    dlg.after(0, fail_ui)

            threading.Thread(target=prep_worker, daemon=True).start()

        def on_cancel() -> None:
            stop_wizard_hooks()
            if state["probe_flashed"]:
                # Restore user's real config before closing so pad isn't left in F13..F21 probe mode
                apply_map_and_reflash(dict(self.dev.key_to_slot), "Calibration cancelled — original pad macros restored.")
            else:
                dlg.destroy()
                self._start_button_monitor()

        btn_row1 = tk.Frame(dlg, bg=C_BG)
        btn_row1.pack(fill="x", padx=18, pady=(0, 8))
        btn_start = self._mk_btn(
            btn_row1,
            "▶  Start 8-Key Auto-Detect Wizard",
            start_autodetect,
            bg=C_ACCENT_DARK,
            fg="#FFFFFF",
            hover="#0369A1",
            font=("Segoe UI", 10, "bold"),
            padx=14,
            pady=8,
        )
        btn_start.pack(fill="x")

        btn_row2 = tk.Frame(dlg, bg=C_BG)
        btn_row2.pack(fill="x", padx=18, pady=(0, 8))
        btn_std = self._mk_btn(
            btn_row2,
            "Standard Layout (LED Right)",
            lambda: apply_map_and_reflash(dict(DEFAULT_KEY_TO_SLOT), "✓ Applied Standard layout (LED Right) and re-flashed pad."),
            padx=10,
            pady=6,
        )
        btn_std.pack(side="left", fill="x", expand=True, padx=(0, 4))
        btn_rot = self._mk_btn(
            btn_row2,
            "Rotate 180° (LED Left)",
            lambda: apply_map_and_reflash(dict(ROTATED_180_KEY_TO_SLOT), "✓ Applied Rotated 180° layout (LED Left) and re-flashed pad."),
            padx=10,
            pady=6,
        )
        btn_rot.pack(side="left", fill="x", expand=True, padx=(4, 0))

        btn_cancel = self._mk_btn(dlg, "Close / Cancel", on_cancel, bg=C_CARD, fg=C_MUTED, padx=10, pady=5)
        btn_cancel.pack(pady=(2, 10))

        draw_cal_pad()
        dlg.protocol("WM_DELETE_WINDOW", on_cancel)

    def _set_status(self, msg: str) -> None:
        self.lbl_status.configure(text=msg)

    def _set_progress(self, msg: str, frac: float) -> None:
        self.root.after(0, lambda: (self._set_status(msg), self.io_bar.configure(value=frac * 100.0)))

    def _auto_connect_and_read(self) -> None:
        self._read_from_pad_async(auto_backup=True)
        self.root.after(2000, self._poll_usb_hotplug)

    def _poll_usb_hotplug(self) -> None:
        """Auto-detect when the K806 pad is plugged in or unplugged on any PC."""
        try:
            if not self.busy:
                devs = K806Device.list_compatible_devices()
                if self.dev.is_connected:
                    still_here = any(self.dev.path and d.path.lower() == self.dev.path.lower() for d in devs)
                    if not still_here:
                        self._stop_button_monitor()
                        self.dev.disconnect()
                        self._on_disconnected()
                elif devs:
                    self._read_from_pad_async(auto_backup=True)
        except Exception:
            pass
        if self.root.winfo_exists():
            self.root.after(2000, self._poll_usb_hotplug)

    def _read_from_pad_async(self, auto_backup: bool = False) -> None:
        if self.busy:
            return
        self._stop_all_captures()
        self._set_busy(True, "Connecting to K806 pad...")
        target_path = self._selected_device_path

        def worker():
            try:
                if not self.dev.connect(target_path=target_path):
                    self.root.after(0, self._on_disconnected)
                    return
                # Load per-device key map before reading EEPROM slots
                self._load_meta(apply_labels=False)
                bk_path = self._backup_path_for_device()
                if auto_backup and not os.path.exists(bk_path):
                    self.dev.create_backup(bk_path, progress_cb=self._set_progress)
                profiles, active = self.dev.read_all_profiles(progress_cb=self._set_progress)
                conflicts = find_conflicting_stock_processes()

                def finish():
                    self.profiles = profiles
                    self._load_meta(apply_labels=True)
                    self._select_profile(active)
                    kb_kb = (self.dev.eeprom_limit + 8) // 1024
                    tag = "K806" if (self.dev.detected_vid == 0x30FA and self.dev.detected_pid == 0x1340) else (self.dev.product or "Instant Pad")
                    self.lbl_conn.configure(
                        text=f"● {tag} Connected ({kb_kb}KB EEPROM • VID {self.dev.detected_vid:04X} / PID {self.dev.detected_pid:04X})",
                        fg=C_GREEN,
                    )
                    self._mark_dirty(False)
                    self._start_button_monitor()
                    if conflicts:
                        self._set_busy(
                            False,
                            f"⚠ Loaded pad — close stock {', '.join(conflicts)} in tray to avoid USB conflicts!",
                        )
                    else:
                        self._set_busy(False, "Loaded live configuration from your K806 pad.")
                    self.io_bar.configure(value=0)

                self.root.after(0, finish)
            except Exception as ex:
                self.root.after(0, lambda: self._on_io_error("Read Failed", ex))

        threading.Thread(target=worker, daemon=True).start()

    def _flash_to_pad_async(self) -> None:
        if self.busy:
            return
        self._stop_all_captures()
        conflicts = find_conflicting_stock_processes()
        if conflicts:
            if not messagebox.askyesno(
                "Stock X806 Software Running",
                f"Detected {', '.join(conflicts)} running in the background.\n\n"
                "Running the stock software at the same time can interfere with USB flashing.\n"
                "Close it from your system tray first, or click Yes to flash anyway.",
                parent=self.root,
            ):
                return
        # Validate EEPROM capacity first
        try:
            self.dev.compile_eeprom_image(self.profiles, self.active_profile)
        except ValueError as ex:
            messagebox.showerror("Macro Too Large", str(ex), parent=self.root)
            return

        self._set_busy(True, "Flashing macros to K806 onboard EEPROM...")
        profiles_snap = copy.deepcopy(self.profiles)
        active_snap = self.active_profile
        target_path = self._selected_device_path

        def worker():
            try:
                if not self.dev.is_connected and not self.dev.connect(target_path=target_path):
                    self.root.after(0, self._on_disconnected)
                    return
                written = self.dev.flash_profiles(profiles_snap, active_snap, progress_cb=self._set_progress)

                def finish():
                    self._save_meta()
                    self._mark_dirty(False)
                    self._set_busy(
                        False,
                        f"✓ Flashed to K806 pad ({written} bytes macro data)! Ready to use immediately — you can close this app.",
                    )
                    self.io_bar.configure(value=0)

                self.root.after(0, finish)
            except Exception as ex:
                self.root.after(0, lambda: self._on_io_error("Flash Failed", ex))

        threading.Thread(target=worker, daemon=True).start()

    def _restore_backup_async(self) -> None:
        if self.busy:
            return
        default_bk = self._backup_path_for_device()
        path = default_bk if os.path.exists(default_bk) else filedialog.askopenfilename(
            parent=self.root,
            initialdir=BACKUP_DIR,
            title="Select EEPROM Backup File",
            filetypes=[("K806 Backup JSON", "*.json")],
        )
        if not path or not os.path.exists(path):
            messagebox.showinfo("No Backup Found", "No hardware backup file found yet.", parent=self.root)
            return
        if not messagebox.askyesno(
            "Restore Hardware Backup",
            f"Restore raw EEPROM backup from:\n{os.path.basename(path)}?",
            parent=self.root,
        ):
            return
        self._stop_all_captures()
        self._set_busy(True, "Restoring original EEPROM backup...")

        def worker():
            try:
                if not self.dev.is_connected and not self.dev.connect():
                    self.root.after(0, self._on_disconnected)
                    return
                self.dev.restore_backup(path, progress_cb=self._set_progress)
                profiles, active = self.dev.read_all_profiles(progress_cb=self._set_progress)

                def finish():
                    self.profiles = profiles
                    self._select_profile(active)
                    self._mark_dirty(False)
                    self._set_busy(False, "✓ Original EEPROM backup restored!")
                    self.io_bar.configure(value=0)

                self.root.after(0, finish)
            except Exception as ex:
                self.root.after(0, lambda: self._on_io_error("Restore Failed", ex))

        threading.Thread(target=worker, daemon=True).start()

    def _on_disconnected(self) -> None:
        self.lbl_conn.configure(text="○ K806 Pad Not Found — Plug in USB (auto-detecting...)", fg=C_AMBER)
        self._draw_pad()
        self._set_busy(False, "K806 pad not detected yet. Plug in USB cable — it will auto-connect as soon as detected.")
        self.io_bar.configure(value=0)

    def _on_io_error(self, title: str, ex: Exception) -> None:
        self._set_busy(False, f"{title}: {ex}")
        self.io_bar.configure(value=0)
        messagebox.showerror(title, str(ex), parent=self.root)

    def _stop_all_captures(self) -> None:
        if self.recorder and self.recorder.is_recording:
            self._stop_recording()
        if self.capturer and self.capturer.is_active:
            self.capturer.cancel()
            self.capturer = None
            self.btn_cap_chord.configure(text="🎯  Click & Press Shortcut...", bg=C_ACCENT_DARK)
            self.btn_cap_single.configure(text="🎯  Press Any Key to Bind...", bg=C_INDIGO)

    def _on_close(self) -> None:
        self._stop_all_captures()
        self._stop_button_monitor()
        self._save_meta()
        self.dev.disconnect()
        self.root.destroy()


_INSTANCE_MUTEX = None


def _acquire_single_instance() -> bool:
    """Prevent duplicate app instances from colliding on the K806 USB HID interface."""
    global _INSTANCE_MUTEX
    try:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = ctypes.c_void_p
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
        h = k32.CreateMutexW(None, False, "Local\\K806MacroStudio_SingleInstance_v1")
        err = ctypes.get_last_error()
        if err == 183:  # ERROR_ALREADY_EXISTS
            u32 = ctypes.windll.user32
            hwnd = u32.FindWindowW(None, "K806 Macro Studio — Hardware Macro Programmer")
            if hwnd:
                u32.ShowWindow(hwnd, 9)  # SW_RESTORE
                u32.SetForegroundWindow(hwnd)
            return False
        _INSTANCE_MUTEX = h
    except Exception:
        pass
    return True


def main() -> None:
    if not _acquire_single_instance():
        return
    root = tk.Tk()
    K806MacroStudioApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
