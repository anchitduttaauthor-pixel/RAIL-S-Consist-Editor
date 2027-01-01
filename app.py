"""
app.py — Main GUI for RAIL-S Consist Editor v2.0.
Ties together builder.py, history.py, review.py, and save.py.
Features:
  - First-Time Setup Wizard: Terms of Service & TRAINSET/CONSISTS folder picker (saved in config.json)
  - Multi-installation folder switching dropdown on the "Change" buttons
  - Windows "Open with..." support for .con files (sys.argv[1])
  - Unsaved changes guard (WM_DELETE_WINDOW, New Project, Open .con)
  - Non-blocking "Scanning files..." popup with progress bar (background thread)
  - Dedicated history.py Undo/Redo manager (buttons + Ctrl+Z / Ctrl+Y)
  - Keyboard shortcuts: Ctrl+S (Save), Ctrl+O (Open), Ctrl+F (Search Unit)
  - Silent background GitHub release update check on startup
  - Auto-detects Windows Dark Mode on startup via winreg
  - Embedded line-diagram train-on-rails title-bar icon (no external files)
  - Top menu bar: Help, Contact Us, About
  - Light & Dark mode themes with live .con syntax highlighting
"""

import json
import os
import re
import sys
import threading
import tkinter as tk
import urllib.request
import webbrowser
from tkinter import filedialog, messagebox, ttk
from typing import List, Optional

import builder
import history
import review
import save
import sv_ttk
import pywinstyles




# ---------------------------------------------------------------------------
# App Metadata & First-Run Configuration Helpers
# ---------------------------------------------------------------------------
APP_VERSION = "2.0"
GITHUB_REPO = "anchitduttaauthor-pixel/RAIL-S-Consist-Editor"  # <-- Update if your repo name differs

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

CONFIG_FILE = os.path.join(APP_DIR, "config.json")
EDITOR_FONT_SIZE = 12


def _load_config() -> Optional[dict]:
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                # Ensure multi-installation lists exist (backward-compatible)
                ts = data.get("trainset_dir", "")
                con = data.get("consists_dir", "")
                ts_list = list(data.get("saved_trainset_dirs", []))
                con_list = list(data.get("saved_consists_dirs", []))
                if ts and ts not in ts_list:
                    ts_list.append(ts)
                if con and con not in con_list:
                    con_list.append(con)
                data["saved_trainset_dirs"] = ts_list
                data["saved_consists_dirs"] = con_list
                return data
        except (OSError, json.JSONDecodeError):
            return None
    return None


def _save_config(
    trainset_dir: str,
    consists_dir: str,
    saved_trainset_dirs: Optional[List[str]] = None,
    saved_consists_dirs: Optional[List[str]] = None,
) -> None:
    ts_list = list(saved_trainset_dirs) if saved_trainset_dirs is not None else []
    con_list = list(saved_consists_dirs) if saved_consists_dirs is not None else []
    if trainset_dir and trainset_dir not in ts_list:
        ts_list.append(trainset_dir)
    if consists_dir and consists_dir not in con_list:
        con_list.append(consists_dir)

    data = {
        "accepted_tos": True,
        "trainset_dir": trainset_dir,
        "consists_dir": consists_dir,
        "saved_trainset_dirs": ts_list,
        "saved_consists_dirs": con_list,
    }
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except OSError:
        pass


def _parse_version_tuple(tag: str) -> tuple:
    """Converts 'v2.0.1' or '2.0' into a comparable tuple of ints, e.g. (2, 0, 1)."""
    nums = re.findall(r"\d+", tag or "")
    return tuple(int(n) for n in nums) if nums else (0,)


# ---------------------------------------------------------------------------
# Color Themes (Light & Dark Mode) & Windows Theme Detection
# ---------------------------------------------------------------------------
THEMES = {
    "light": {
        "bg": "#f4f5f7",
        "panel": "#ffffff",
        "border": "#d0d4dc",
        "fg": "#1e2229",
        "muted": "#5c6470",
        "accent": "#2563eb",
        "accent_fg": "#ffffff",
        "status_ok_bg": "#ecfdf5",
        "status_ok_fg": "#065f46",
        "status_err_bg": "#fef2f2",
        "status_err_fg": "#991b1b",
        "line_num_bg": "#f0f2f5",
        "line_num_fg": "#7a828e",
        "error_line_bg": "#fee2e2",
        "editor_bg": "#ffffff",
        "editor_fg": "#1e2229",
        "editor_select": "#bfdbfe",
        "syn_header": "#4b5563",
        "syn_keyword": "#1d4ed8",
        "syn_block": "#0f766e",
        "syn_field": "#6d28d9",
        "syn_string": "#15803d",
        "syn_number": "#b45309",
        "syn_flip": "#be123c",
        "list_select_bg": "#dbeafe",
        "list_select_fg": "#1e3a8a",
    },
    "dark": {
        "bg": "#1a1d21",
        "panel": "#22262c",
        "border": "#363c46",
        "fg": "#e5e7eb",
        "muted": "#9ca3af",
        "accent": "#3b82f6",
        "accent_fg": "#ffffff",
        "status_ok_bg": "#064e3b",
        "status_ok_fg": "#a7f3d0",
        "status_err_bg": "#7f1d1d",
        "status_err_fg": "#fecaca",
        "line_num_bg": "#1d2025",
        "line_num_fg": "#6b7280",
        "error_line_bg": "#5c1f24",
        "editor_bg": "#1f2329",
        "editor_fg": "#e5e7eb",
        "editor_select": "#1e40af",
        "syn_header": "#9ca3af",
        "syn_keyword": "#60a5fa",
        "syn_block": "#2dd4bf",
        "syn_field": "#c084fc",
        "syn_string": "#4ade80",
        "syn_number": "#fbbf24",
        "syn_flip": "#fb7185",
        "list_select_bg": "#1e3a8a",
        "list_select_fg": "#eff6ff",
    },
}


def _detect_windows_theme() -> str:
    """Returns 'dark' if Windows App Mode is dark, otherwise 'light'."""
    try:
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if value == 1 else "dark"
    except Exception:
        return "light"


# ---------------------------------------------------------------------------
# Embedded Line-Diagram Train-on-Rails Title-Bar Icon (no external files)
# ---------------------------------------------------------------------------
def _create_train_icon(size: int = 32) -> tk.PhotoImage:
    """Draws a crisp monochrome train-on-rails line diagram in memory."""
    img = tk.PhotoImage(width=size, height=size)
    fg = "#1e293b"
    bg = "#ffffff"

    img.put(bg, to=(0, 0, size, size))

    def hline(x1: int, x2: int, y: int, thickness: int = 1) -> None:
        img.put(fg, to=(x1, y, x2, y + thickness))

    def vline(x: int, y1: int, y2: int, thickness: int = 1) -> None:
        img.put(fg, to=(x, y1, x + thickness, y2))

    # Locomotive body outline
    hline(6, 26, 7, 2)
    vline(6, 7, 21, 2)
    vline(24, 7, 21, 2)
    hline(6, 26, 20, 2)

    # Cab window
    hline(10, 22, 11, 1)
    hline(10, 22, 15, 1)
    vline(10, 11, 16, 1)
    vline(21, 11, 16, 1)

    # Headlight
    img.put(fg, to=(15, 17, 17, 19))

    # Wheels
    img.put(fg, to=(9, 22, 13, 25))
    img.put(fg, to=(19, 22, 23, 25))

    # Rails (horizontal line + sleepers)
    hline(2, 30, 26, 2)
    for sx in (4, 10, 16, 22, 27):
        vline(sx, 28, 30, 2)

    return img


# ---------------------------------------------------------------------------
# Main Application Class
# ---------------------------------------------------------------------------
class RailSConsistEditor(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(f"RAIL-S Consist Editor v{APP_VERSION}")
        self.geometry("1220x740")
        self.minsize(980, 620)

        self._app_icon = _create_train_icon(32)
        self.iconphoto(True, self._app_icon)

        # First-Time Setup check
        cfg = _load_config()
        if not cfg or not cfg.get("accepted_tos"):
            self.withdraw()
            cfg = self._run_first_time_setup()
            if not cfg:
                self.destroy()
                return
            self.deiconify()

        # App state (auto-detect Windows Dark/Light mode)
        detected_theme = _detect_windows_theme()
        self.current_theme = detected_theme
        self.review_completed = False
        self._is_dirty = False
        self.active_file_name = "(New Project)"
        self.trainset_dir = cfg.get("trainset_dir", "")
        self.consists_dir = cfg.get("consists_dir", "")
        self.saved_trainset_dirs: List[str] = list(cfg.get("saved_trainset_dirs", []))
        self.saved_consists_dirs: List[str] = list(cfg.get("saved_consists_dirs", []))
        self._all_engines: List[builder.TrainsetUnit] = []
        self._all_wagons: List[builder.TrainsetUnit] = []
        self._displayed_units: List[builder.TrainsetUnit] = []
        self._active_tab = "engines"
        self._internal_update = False
        self._history = history.UndoRedoManager()

        self._build_menu()
        self._build_ui()
        self._apply_theme(detected_theme)

        # Window close guard & keyboard shortcuts
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind_all("<Control-s>", self._shortcut_save)
        self.bind_all("<Control-o>", self._shortcut_open)
        self.bind_all("<Control-f>", self._shortcut_find)
        self.bind_all("<Control-z>", self._shortcut_undo)
        self.bind_all("<Control-y>", self._shortcut_redo)

        # Load file passed via Windows "Open with..." if present
        startup_con_path = self._get_startup_con_file()
        if startup_con_path:
            self._open_con_from_path(startup_con_path)
        else:
            self._load_editor_text(
                builder.get_new_project_text(),
                mark_reviewed=False,
                mark_dirty=False,
                reset_undo=True,
            )
            self._update_info_strip()

        # Start non-blocking TRAINSET scan & silent GitHub update check
        self.after(50, self._refresh_trainset_list_async)
        self._check_for_updates_async()

    # -----------------------------------------------------------------------
    # Startup Helpers ("Open with..." & Silent Update Check)
    # -----------------------------------------------------------------------
    def _get_startup_con_file(self) -> Optional[str]:
        if len(sys.argv) > 1:
            candidate = sys.argv[1].strip('"')
            if candidate.lower().endswith(".con") and os.path.isfile(candidate):
                return candidate
        return None

    def _open_con_from_path(self, path: str) -> None:
        content = review._read_text_with_fallback(path)
        self.active_file_name = os.path.basename(path)
        self._load_editor_text(
            content,
            mark_reviewed=False,
            mark_dirty=False,
            reset_undo=True,
        )
        self._set_status(f"Opened '{self.active_file_name}'. Click 'Review Consist' before saving.", is_error=False)

    def _check_for_updates_async(self) -> None:
        def worker() -> None:
            try:
                url = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
                req = urllib.request.Request(
                    url,
                    headers={"User-Agent": f"RAIL-S-Consist-Editor/{APP_VERSION}"},
                )
                with urllib.request.urlopen(req, timeout=4) as resp:
                    if resp.status != 200:
                        return
                    data = json.loads(resp.read().decode("utf-8"))
                latest_tag = data.get("tag_name", "").strip()
                html_url = data.get("html_url", "").strip()
                if (
                    latest_tag
                    and html_url
                    and _parse_version_tuple(latest_tag) > _parse_version_tuple(APP_VERSION)
                ):
                    self.after(0, lambda: self._prompt_update_available(latest_tag, html_url))
            except Exception:
                # Completely silent when offline, rate-limited, or up to date
                return

        threading.Thread(target=worker, daemon=True).start()

    def _prompt_update_available(self, latest_tag: str, release_url: str) -> None:
        if messagebox.askyesno(
            "Update Available",
            f"A newer version of RAIL-S Consist Editor ({latest_tag}) is available!\n"
            f"You are currently running v{APP_VERSION}.\n\n"
            "Would you like to open the download page?",
            parent=self,
        ):
            webbrowser.open(release_url)

    # -----------------------------------------------------------------------
    # Keyboard Shortcuts & Unsaved Changes Guard
    # -----------------------------------------------------------------------
    def _shortcut_save(self, _event=None) -> str:
        self._on_save()
        return "break"

    def _shortcut_open(self, _event=None) -> str:
        self._on_open_con()
        return "break"

    def _shortcut_find(self, _event=None) -> str:
        self.search_entry.focus_set()
        self.search_entry.select_range(0, tk.END)
        return "break"

    def _shortcut_undo(self, _event=None) -> str:
        self._on_undo()
        return "break"

    def _shortcut_redo(self, _event=None) -> str:
        self._on_redo()
        return "break"

    def _confirm_discard_or_save(self) -> bool:
        """
        Returns True if it is safe to continue (no unsaved changes, user chose 'No',
        or user chose 'Yes' and save succeeded). Returns False if cancelled.
        """
        if not self._is_dirty:
            return True

        choice = messagebox.askyesnocancel(
            "Unsaved Changes",
            f"You have unsaved changes in '{self.active_file_name}'.\n\n"
            "Do you want to save before continuing?",
            parent=self,
        )
        if choice is None:
            return False  # Cancel
        if choice is True:
            self._on_save()
            return not self._is_dirty
        return True  # No (discard)

    def _on_close(self) -> None:
        if self._confirm_discard_or_save():
            self.destroy()

    # -----------------------------------------------------------------------
    # First-Time Setup Wizard (Terms of Service + Folder Selection)
    # -----------------------------------------------------------------------
    def _run_first_time_setup(self) -> Optional[dict]:
        """One-time Terms of Service and TRAINSET/CONSISTS folder selector."""
        result: dict = {"cfg": None}

        dlg = tk.Toplevel(self)
        dlg.title(f"RAIL-S Consist Editor v{APP_VERSION} — First-Time Setup")
        dlg.resizable(False, False)
        dlg.grab_set()
        dlg.protocol("WM_DELETE_WINDOW", dlg.destroy)

        frame = ttk.Frame(dlg, padding=16)
        frame.pack(fill="both", expand=True)

        ttk.Label(frame, text=f"Welcome to RAIL-S Consist Editor v{APP_VERSION}", font=("Segoe UI", 12, "bold")).pack(anchor="w", pady=(0, 8))

        ttk.Label(frame, text="Terms of Service:", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        tos_box = tk.Text(frame, height=5, width=56, wrap="word", font=("Segoe UI", 9))
        tos_box.insert(
            "1.0",
            "Copyright (c) 2026-2027 All Rights Reserved.\n\n"
            "This software is provided for personal, non-commercial use only. "
            "Do not copy, modify, reverse-engineer, or redistribute without written permission. "
            "The author is not responsible for any accidental changes to your Open Rails / MSTS files."
        )
        tos_box.config(state="disabled")
        tos_box.pack(fill="x", pady=(2, 8))

        accepted_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(frame, text="I accept the Terms of Service", variable=accepted_var).pack(anchor="w", pady=(0, 10))

        ts_var = tk.StringVar()
        con_var = tk.StringVar()

        ttk.Label(frame, text="TRAINSET Folder:", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        ts_row = ttk.Frame(frame)
        ts_row.pack(fill="x", pady=(2, 8))
        ttk.Entry(ts_row, textvariable=ts_var, width=44).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(
            ts_row,
            text="Browse...",
            command=lambda: ts_var.set(filedialog.askdirectory(parent=dlg, title="Select TRAINSET Folder") or ts_var.get()),
        ).pack(side="left")

        ttk.Label(frame, text="CONSISTS Folder:", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        con_row = ttk.Frame(frame)
        con_row.pack(fill="x", pady=(2, 12))
        ttk.Entry(con_row, textvariable=con_var, width=44).pack(side="left", fill="x", expand=True, padx=(0, 6))
        ttk.Button(
            con_row,
            text="Browse...",
            command=lambda: con_var.set(filedialog.askdirectory(parent=dlg, title="Select CONSISTS Folder") or con_var.get()),
        ).pack(side="left")

        def on_finish() -> None:
            if not accepted_var.get():
                messagebox.showwarning("Terms Required", "Please accept the Terms of Service to continue.", parent=dlg)
                return
            ts_path = ts_var.get().strip()
            con_path = con_var.get().strip()
            if not os.path.isdir(ts_path) or not os.path.isdir(con_path):
                messagebox.showwarning("Folders Required", "Please select valid TRAINSET and CONSISTS folders.", parent=dlg)
                return
            _save_config(ts_path, con_path, [ts_path], [con_path])
            result["cfg"] = {
                "accepted_tos": True,
                "trainset_dir": ts_path,
                "consists_dir": con_path,
                "saved_trainset_dirs": [ts_path],
                "saved_consists_dirs": [con_path],
            }
            dlg.destroy()

        btn_row = ttk.Frame(frame)
        btn_row.pack(fill="x")
        ttk.Button(btn_row, text="Finish & Launch", command=on_finish).pack(side="right", padx=(6, 0))
        ttk.Button(btn_row, text="Cancel", command=dlg.destroy).pack(side="right")

        dlg.update_idletasks()
        dlg.wait_window()
        return result["cfg"]

    # -----------------------------------------------------------------------
    # Menu Bar: Help, Contact Us, About
    # -----------------------------------------------------------------------
    def _build_menu(self) -> None:
        menubar = tk.Menu(self)
        menubar.add_command(label="Help", command=self._show_help)
        menubar.add_command(label="Contact Us", command=self._show_contact)
        menubar.add_command(label="About", command=self._show_about)
        self.config(menu=menubar)

    def _show_help(self) -> None:
        messagebox.showinfo(
            f"Help — RAIL-S Consist Editor v{APP_VERSION}",
            "Quick Start:\n"
            "1. Set your TRAINSET and CONSISTS folders at the bottom bar.\n"
            "2. Search and select an Engine (.eng) or Wagon (.wag) on the right.\n"
            "3. Set Multiplier and optionally check Flip (Reverse direction).\n"
            "4. Click '+ Add Engine' / '+ Add Wagon' (or '− Remove Last').\n"
            "5. Click 'Review Consist' to auto-fix UiDs, NextWagonUID, and MaxVelocity.\n"
            "6. Click 'Save Consist (.con)' to save as UTF-16 LE with BOM.\n\n"
            "Shortcuts:\n"
            "• Ctrl+S — Save Consist (.con)\n"
            "• Ctrl+O — Open Consist (.con)\n"
            "• Ctrl+F — Search Unit\n"
            "• Ctrl+Z / Ctrl+Y — Undo / Redo\n\n"
            "Note: Solo locomotives and wagon-only consists are fully supported.",
            parent=self,
        )

    def _show_contact(self) -> None:
        messagebox.showinfo(
            "Contact Us",
            f"RAIL-S Consist Editor v{APP_VERSION}\n\n"
            "For bug reports, feature feedback, or licensing inquiries,\n"
            "please contact:\n"
            "anchitduttaauthor@gmail.com",
            parent=self,
        )

    def _show_about(self) -> None:
        messagebox.showinfo(
            "About RAIL-S Consist Editor",
            f"RAIL-S Consist Editor v{APP_VERSION}\n"
            "A minimalist consist editor for Open Rails / MSTS (.con) files.\n\n"
            "Copyright (c) 2026-2027 All Rights Reserved.\n"
            "For personal, non-commercial use only. Do not copy, modify,\n"
            "or redistribute without written permission.",
            parent=self,
        )

    # -----------------------------------------------------------------------
    # Main UI Layout
    # -----------------------------------------------------------------------
    def _build_ui(self) -> None:
        # ---- Top Header / Toolbar ----
        self.header_frame = tk.Frame(self, padx=12, pady=8)
        self.header_frame.pack(fill="x")

        self.title_label = tk.Label(
            self.header_frame,
            text=f"RAIL-S Consist Editor v{APP_VERSION}",
            font=("Segoe UI", 14, "bold italic"),
        )
        self.title_label.pack(side="left", padx=(0, 14))

        self.undo_btn = ttk.Button(self.header_frame, text="↩ Undo", command=self._on_undo)
        self.undo_btn.pack(side="left", padx=2)

        self.redo_btn = ttk.Button(self.header_frame, text="↪ Redo", command=self._on_redo)
        self.redo_btn.pack(side="left", padx=2)

        self.new_btn = ttk.Button(self.header_frame, text="New Project", command=self._on_new_project)
        self.new_btn.pack(side="left", padx=(10, 2))

        self.open_btn = ttk.Button(self.header_frame, text="Open .con", command=self._on_open_con)
        self.open_btn.pack(side="left", padx=2)

        self.theme_btn = ttk.Button(self.header_frame, text="Dark Mode", command=self._toggle_theme)
        self.theme_btn.pack(side="right", padx=(8, 0))

        self.info_strip_var = tk.StringVar(value="Active: (New Project)  |  Units: 0 (0 ENG, 0 WAG)  |  Status: Not Reviewed")
        self.info_strip_label = tk.Label(
            self.header_frame,
            textvariable=self.info_strip_var,
            font=("Segoe UI", 9),
        )
        self.info_strip_label.pack(side="right", padx=(0, 8))

        # ---- Main Paned Area (Left Editor | Right Library & Controls) ----
        self.main_pane = tk.Frame(self, padx=12, pady=4)
        self.main_pane.pack(fill="both", expand=True)
        self.main_pane.columnconfigure(0, weight=3)
        self.main_pane.columnconfigure(1, weight=2, minsize=340)
        self.main_pane.rowconfigure(0, weight=1)

        # ---- LEFT PANEL: Live .con Editor ----
        self.left_frame = tk.Frame(self.main_pane, bd=1, relief="solid")
        self.left_frame.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        self.editor_header = tk.Label(
            self.left_frame,
            text="Consist Editor (Live .con Text)",
            font=("Segoe UI", 10, "bold"),
            anchor="w",
            padx=8,
            pady=5,
        )
        self.editor_header.pack(fill="x")

        editor_body = tk.Frame(self.left_frame)
        editor_body.pack(fill="both", expand=True)

        self.line_numbers = tk.Text(
            editor_body,
            width=4,
            padx=4,
            pady=6,
            takefocus=0,
            bd=0,
            state="disabled",
            font=("Consolas", EDITOR_FONT_SIZE),
        )
        self.line_numbers.pack(side="left", fill="y")

        # Built-in undo disabled because history.py handles Undo/Redo reliably
        self.editor = tk.Text(
            editor_body,
            wrap="none",
            undo=False,
            padx=6,
            pady=6,
            bd=0,
            font=("Consolas", EDITOR_FONT_SIZE),
        )
        self.editor.pack(side="left", fill="both", expand=True)

        y_scroll = ttk.Scrollbar(editor_body, orient="vertical", command=self._on_editor_scroll)
        y_scroll.pack(side="right", fill="y")
        self.editor.config(yscrollcommand=lambda *args: (y_scroll.set(*args), self.line_numbers.yview_moveto(args[0])))

        x_scroll = ttk.Scrollbar(self.left_frame, orient="horizontal", command=self.editor.xview)
        x_scroll.pack(fill="x")
        self.editor.config(xscrollcommand=x_scroll.set)

        self.editor.bind("<<Modified>>", self._on_editor_modified)
        self.editor.bind("<KeyRelease>", lambda _e: self._sync_editor_visuals())
        self.editor.bind("<MouseWheel>", lambda _e: self.after(10, self._update_line_numbers))

        # Slim Status Strip directly below the editor
        self.status_var = tk.StringVar(value="Ready. Add units and click 'Review Consist' before saving.")
        self.status_strip = tk.Label(
            self.left_frame,
            textvariable=self.status_var,
            anchor="w",
            padx=8,
            pady=4,
            font=("Segoe UI", 9),
        )
        self.status_strip.pack(fill="x")

        # ---- RIGHT PANEL: TRAINSET Library & Builder Controls ----
        self.right_frame = tk.Frame(self.main_pane, bd=1, relief="solid", padx=10, pady=8)
        self.right_frame.grid(row=0, column=1, sticky="nsew")

        self.lib_header = tk.Label(
            self.right_frame,
            text="TRAINSET Library & Builder Controls",
            font=("Segoe UI", 10, "bold"),
            anchor="w",
        )
        self.lib_header.pack(fill="x", pady=(0, 6))

        # Search box
        search_row = tk.Frame(self.right_frame)
        search_row.pack(fill="x", pady=(0, 6))
        self.search_label = tk.Label(search_row, text="Search Unit:", font=("Segoe UI", 9))
        self.search_label.pack(side="left", padx=(0, 6))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._apply_search_filter())
        self.search_entry = ttk.Entry(search_row, textvariable=self.search_var)
        self.search_entry.pack(side="left", fill="x", expand=True)

        # Tabs: Engines (.eng) | Wagons (.wag)
        tab_row = tk.Frame(self.right_frame)
        tab_row.pack(fill="x", pady=(0, 4))
        self.tab_eng_btn = ttk.Button(
            tab_row,
            text="Engines (.eng)",
            command=lambda: self._switch_tab("engines"),
        )
        self.tab_eng_btn.pack(side="left", fill="x", expand=True, padx=(0, 2))
        self.tab_wag_btn = ttk.Button(
            tab_row,
            text="Wagons (.wag)",
            command=lambda: self._switch_tab("wagons"),
        )
        self.tab_wag_btn.pack(side="left", fill="x", expand=True, padx=(2, 0))

        # Listbox
        list_frame = tk.Frame(self.right_frame)
        list_frame.pack(fill="both", expand=True, pady=(0, 8))
        self.unit_listbox = tk.Listbox(
            list_frame,
            font=("Segoe UI", 9),
            exportselection=False,
            activestyle="none",
        )
        self.unit_listbox.pack(side="left", fill="both", expand=True)
        list_scroll = ttk.Scrollbar(list_frame, orient="vertical", command=self.unit_listbox.yview)
        list_scroll.pack(side="right", fill="y")
        self.unit_listbox.config(yscrollcommand=list_scroll.set)
        self.unit_listbox.bind("<<ListboxSelect>>", lambda _e: self._update_smart_buttons())

        # Multiplier & Flip controls
        opts_row = tk.Frame(self.right_frame)
        opts_row.pack(fill="x", pady=(0, 8))
        self.mult_label = tk.Label(opts_row, text="Multiplier:", font=("Segoe UI", 9))
        self.mult_label.pack(side="left", padx=(0, 4))
        self.multiplier_var = tk.IntVar(value=1)
        self.multiplier_spin = ttk.Spinbox(
            opts_row,
            from_=1,
            to=99,
            width=5,
            textvariable=self.multiplier_var,
        )
        self.multiplier_spin.pack(side="left", padx=(0, 14))

        self.flip_var = tk.BooleanVar(value=False)
        self.flip_check = ttk.Checkbutton(
            opts_row,
            text="Flip (Reverse direction)",
            variable=self.flip_var,
        )
        self.flip_check.pack(side="left")

        # Add / Remove Engine row
        eng_btn_row = tk.Frame(self.right_frame)
        eng_btn_row.pack(fill="x", pady=2)
        self.eng_lbl = tk.Label(eng_btn_row, text="Engine:", width=7, anchor="w", font=("Segoe UI", 9))
        self.eng_lbl.pack(side="left")
        self.add_eng_btn = ttk.Button(eng_btn_row, text="+ Add Engine", command=lambda: self._on_add_unit("engine"))
        self.add_eng_btn.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.rem_eng_btn = ttk.Button(eng_btn_row, text="− Remove Last Engine", command=lambda: self._on_remove_unit("engine"))
        self.rem_eng_btn.pack(side="left", fill="x", expand=True)

        # Add / Remove Wagon row
        wag_btn_row = tk.Frame(self.right_frame)
        wag_btn_row.pack(fill="x", pady=(2, 10))
        self.wag_lbl = tk.Label(wag_btn_row, text="Wagon:", width=7, anchor="w", font=("Segoe UI", 9))
        self.wag_lbl.pack(side="left")
        self.add_wag_btn = ttk.Button(wag_btn_row, text="+ Add Wagon", command=lambda: self._on_add_unit("wagon"))
        self.add_wag_btn.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.rem_wag_btn = ttk.Button(wag_btn_row, text="− Remove Last Wagon", command=lambda: self._on_remove_unit("wagon"))
        self.rem_wag_btn.pack(side="left", fill="x", expand=True)

        # Bold reminder directly above Review & Save buttons
        self.reminder_label = tk.Label(
            self.right_frame,
            text="Please click Review first before clicking Save.",
            font=("Segoe UI", 9, "bold"),
            anchor="center",
        )
        self.reminder_label.pack(fill="x", pady=(6, 4))

        # Action Buttons (Save Consist stays enabled at all times)
        action_row = tk.Frame(self.right_frame)
        action_row.pack(fill="x")
        self.review_btn = ttk.Button(action_row, text="✓  Review Consist", command=self._on_review)
        self.review_btn.pack(side="left", fill="x", expand=True, padx=(0, 4), ipady=6)
        self.save_btn = ttk.Button(action_row, text="💾  Save Consist (.con)", command=self._on_save)
        self.save_btn.pack(side="left", fill="x", expand=True, padx=(4, 0), ipady=6)

        # ---- Bottom Default Folders Bar ----
        self.folders_bar = tk.Frame(self, padx=12, pady=7)
        self.folders_bar.pack(fill="x")

        self.ts_label = tk.Label(self.folders_bar, text="TRAINSET:", font=("Segoe UI", 9, "bold"))
        self.ts_label.pack(side="left", padx=(0, 4))
        self.ts_path_var = tk.StringVar(value=self.trainset_dir)
        self.ts_path_lbl = tk.Label(self.folders_bar, textvariable=self.ts_path_var, font=("Segoe UI", 9))
        self.ts_path_lbl.pack(side="left", padx=(0, 6))
        self.ts_change_btn = ttk.Button(self.folders_bar, text="Change", command=self._on_click_change_trainset)
        self.ts_change_btn.pack(side="left", padx=(0, 18))

        self.con_label = tk.Label(self.folders_bar, text="CONSISTS:", font=("Segoe UI", 9, "bold"))
        self.con_label.pack(side="left", padx=(0, 4))
        self.con_path_var = tk.StringVar(value=self.consists_dir)
        self.con_path_lbl = tk.Label(self.folders_bar, textvariable=self.con_path_var, font=("Segoe UI", 9))
        self.con_path_lbl.pack(side="left", padx=(0, 6))
        self.con_change_btn = ttk.Button(self.folders_bar, text="Change", command=self._on_click_change_consists)
        self.con_change_btn.pack(side="left")

        self._update_smart_buttons()

    # -----------------------------------------------------------------------
    # Theme & Syntax Highlighting
    # -----------------------------------------------------------------------
    def _toggle_theme(self) -> None:
        new_theme = "dark" if self.current_theme == "light" else "light"
        self._apply_theme(new_theme)

    def _apply_theme(self, mode: str) -> None:
        self.current_theme = mode
        t = THEMES[mode]

        # Apply Windows 11 Sun Valley theme
        sv_ttk.set_theme(mode)

        # Match Windows 11 title bar to light/dark mode
        try:
            pywinstyles.apply_style(self, "dark" if mode == "dark" else "light")
        except Exception:
            pass

        self.theme_btn.config(text="Light Mode" if mode == "dark" else "Dark Mode")


        self.configure(bg=t["bg"])
        self.header_frame.configure(bg=t["bg"])
        self.title_label.configure(bg=t["bg"], fg=t["fg"])
        self.info_strip_label.configure(bg=t["bg"], fg=t["muted"])

        self.main_pane.configure(bg=t["bg"])
        self.left_frame.configure(bg=t["panel"], highlightbackground=t["border"])
        self.editor_header.configure(bg=t["bg"], fg=t["fg"])

        self.line_numbers.configure(bg=t["line_num_bg"], fg=t["line_num_fg"])
        self.editor.configure(
            bg=t["editor_bg"],
            fg=t["editor_fg"],
            insertbackground=t["fg"],
            selectbackground=t["editor_select"],
        )

        self.status_strip.configure(
            bg=t["status_err_bg"] if "Cannot save" in self.status_var.get() else t["status_ok_bg"],
            fg=t["status_err_fg"] if "Cannot save" in self.status_var.get() else t["status_ok_fg"],
        )

        self.right_frame.configure(bg=t["panel"])
        self.lib_header.configure(bg=t["panel"], fg=t["fg"])
        self.search_label.configure(bg=t["panel"], fg=t["fg"])
        self.mult_label.configure(bg=t["panel"], fg=t["fg"])
        self.eng_lbl.configure(bg=t["panel"], fg=t["fg"])
        self.wag_lbl.configure(bg=t["panel"], fg=t["fg"])
        self.reminder_label.configure(bg=t["panel"], fg=t["fg"])

        self.unit_listbox.configure(
            bg=t["editor_bg"],
            fg=t["editor_fg"],
            selectbackground=t["list_select_bg"],
            selectforeground=t["list_select_fg"],
        )

        self.folders_bar.configure(bg=t["bg"])
        self.ts_label.configure(bg=t["bg"], fg=t["fg"])
        self.ts_path_lbl.configure(bg=t["bg"], fg=t["muted"])
        self.con_label.configure(bg=t["bg"], fg=t["fg"])
        self.con_path_lbl.configure(bg=t["bg"], fg=t["muted"])

        self.editor.tag_configure("syn_header", foreground=t["syn_header"])
        self.editor.tag_configure("syn_keyword", foreground=t["syn_keyword"], font=("Consolas", EDITOR_FONT_SIZE, "bold"))
        self.editor.tag_configure("syn_block", foreground=t["syn_block"], font=("Consolas", EDITOR_FONT_SIZE, "bold"))
        self.editor.tag_configure("syn_field", foreground=t["syn_field"])
        self.editor.tag_configure("syn_string", foreground=t["syn_string"])
        self.editor.tag_configure("syn_number", foreground=t["syn_number"])
        self.editor.tag_configure("syn_flip", foreground=t["syn_flip"], font=("Consolas", EDITOR_FONT_SIZE, "bold"))
        self.editor.tag_configure("error_line", background=t["error_line_bg"])

        self._apply_syntax_highlighting()

    def _apply_syntax_highlighting(self) -> None:
        text = self.editor.get("1.0", "end-1c")
        for tag in ("syn_header", "syn_keyword", "syn_block", "syn_field", "syn_string", "syn_number", "syn_flip"):
            self.editor.tag_remove(tag, "1.0", "end")

        rules = [
            ("syn_header", r"^SIMISA[^\n]*"),
            ("syn_keyword", r"\b(Train|TrainCfg)\b"),
            ("syn_block", r"\b(Engine|Wagon)\b"),
            ("syn_field", r"\b(Name|MaxVelocity|NextWagonUID|Durability|UiD|EngineData|WagonData)\b"),
            ("syn_flip", r"\bFlip\b"),
            ("syn_string", r'"[^"]*"'),
            ("syn_number", r"\b\d+(?:\.\d+)?\b"),
        ]

        for tag, pattern in rules:
            for match in re.finditer(pattern, text, re.MULTILINE):
                start = f"1.0+{match.start()}c"
                end = f"1.0+{match.end()}c"
                self.editor.tag_add(tag, start, end)

    def _highlight_error_line(self, line_num: Optional[int]) -> None:
        self.editor.tag_remove("error_line", "1.0", "end")
        if line_num is not None and line_num >= 1:
            self.editor.tag_add("error_line", f"{line_num}.0", f"{line_num}.end+1c")
            self.editor.see(f"{line_num}.0")

    # -----------------------------------------------------------------------
    # Editor Helpers
    # -----------------------------------------------------------------------
    def _on_editor_scroll(self, *args) -> None:
        self.editor.yview(*args)
        self.line_numbers.yview(*args)

    def _update_line_numbers(self) -> None:
        line_count = int(self.editor.index("end-1c").split(".")[0])
        nums = "\n".join(str(i) for i in range(1, line_count + 1))
        self.line_numbers.config(state="normal")
        self.line_numbers.delete("1.0", "end")
        self.line_numbers.insert("1.0", nums)
        self.line_numbers.config(state="disabled")
        self.line_numbers.yview_moveto(self.editor.yview()[0])

    def _sync_editor_visuals(self) -> None:
        self._update_line_numbers()
        self._apply_syntax_highlighting()
        self._update_info_strip()

    def _load_editor_text(
        self,
        text: str,
        mark_reviewed: bool = False,
        mark_dirty: bool = False,
        reset_undo: bool = False,
    ) -> None:
        current = self.editor.get("1.0", "end-1c")
        if reset_undo:
            self._history.clear()
        else:
            self._history.record(current, text)

        self._internal_update = True
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", text)
        self.editor.edit_modified(False)
        self._internal_update = False
        self.review_completed = mark_reviewed
        self._is_dirty = mark_dirty
        self._highlight_error_line(None)
        self._sync_editor_visuals()

    def _on_editor_modified(self, _event=None) -> None:
        if self.editor.edit_modified():
            if not self._internal_update:
                self.review_completed = False
                self._is_dirty = True
                self._highlight_error_line(None)
                self._update_info_strip()
            self.editor.edit_modified(False)

    def _update_info_strip(self) -> None:
        text = self.editor.get("1.0", "end-1c")
        eng_cnt, wag_cnt = builder.count_units(text)
        total = eng_cnt + wag_cnt
        dirty_mark = " *" if self._is_dirty else ""
        status = "Review Passed - Ready to Save" if self.review_completed else "Not Reviewed"
        self.info_strip_var.set(
            f"Active: {self.active_file_name}{dirty_mark}  |  Units: {total} ({eng_cnt} ENG, {wag_cnt} WAG)  |  Status: {status}"
        )

    def _set_status(self, message: str, is_error: bool = False) -> None:
        t = THEMES[self.current_theme]
        self.status_var.set(message)
        self.status_strip.configure(
            bg=t["status_err_bg"] if is_error else t["status_ok_bg"],
            fg=t["status_err_fg"] if is_error else t["status_ok_fg"],
        )

    # -----------------------------------------------------------------------
    # Toolbar Actions (Undo / Redo powered by history.py)
    # -----------------------------------------------------------------------
    def _on_undo(self) -> None:
        current = self.editor.get("1.0", "end-1c")
        previous = self._history.undo(current)
        if previous is None:
            return
        self._internal_update = True
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", previous)
        self.editor.edit_modified(False)
        self._internal_update = False
        self._is_dirty = True
        self._highlight_error_line(None)
        self._sync_editor_visuals()

    def _on_redo(self) -> None:
        current = self.editor.get("1.0", "end-1c")
        next_text = self._history.redo(current)
        if next_text is None:
            return
        self._internal_update = True
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", next_text)
        self.editor.edit_modified(False)
        self._internal_update = False
        self._is_dirty = True
        self._highlight_error_line(None)
        self._sync_editor_visuals()

    def _on_new_project(self) -> None:
        if not self._confirm_discard_or_save():
            return
        self.active_file_name = "(New Project)"
        self._load_editor_text(
            builder.get_new_project_text(),
            mark_reviewed=False,
            mark_dirty=False,
            reset_undo=True,
        )
        self._set_status("New blank project loaded. Add units and click 'Review Consist'.", is_error=False)

    def _on_open_con(self) -> None:
        if not self._confirm_discard_or_save():
            return
        initial = self.consists_dir if os.path.isdir(self.consists_dir) else os.getcwd()
        path = filedialog.askopenfilename(
            parent=self,
            title="Open Consist File (.con)",
            initialdir=initial,
            filetypes=[("Consist files", "*.con"), ("All files", "*.*")],
        )
        if not path:
            return
        self._open_con_from_path(path)

    # -----------------------------------------------------------------------
    # Multi-Installation Folder Controls (Dropdown Menu)
    # -----------------------------------------------------------------------
    def _on_click_change_trainset(self) -> None:
        others = [p for p in self.saved_trainset_dirs if p != self.trainset_dir]
        if not others:
            self._browse_trainset_dir()
            return

        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="Choose from device...", command=self._browse_trainset_dir)
        menu.add_separator()
        for path in others:
            menu.add_command(label=path, command=lambda p=path: self._set_trainset_dir(p))
        x = self.ts_change_btn.winfo_rootx()
        y = self.ts_change_btn.winfo_rooty() - 4
        menu.tk_popup(x, y)

    def _browse_trainset_dir(self) -> None:
        chosen = filedialog.askdirectory(parent=self, title="Select TRAINSET Folder", initialdir=self.trainset_dir)
        if chosen:
            self._set_trainset_dir(chosen)

    def _set_trainset_dir(self, path: str) -> None:
        self.trainset_dir = path
        self.ts_path_var.set(path)
        if path not in self.saved_trainset_dirs:
            self.saved_trainset_dirs.append(path)
        _save_config(
            self.trainset_dir,
            self.consists_dir,
            self.saved_trainset_dirs,
            self.saved_consists_dirs,
        )
        self._refresh_trainset_list_async()

    def _on_click_change_consists(self) -> None:
        others = [p for p in self.saved_consists_dirs if p != self.consists_dir]
        if not others:
            self._browse_consists_dir()
            return

        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="Choose from device...", command=self._browse_consists_dir)
        menu.add_separator()
        for path in others:
            menu.add_command(label=path, command=lambda p=path: self._set_consists_dir(p))
        x = self.con_change_btn.winfo_rootx()
        y = self.con_change_btn.winfo_rooty() - 4
        menu.tk_popup(x, y)

    def _browse_consists_dir(self) -> None:
        chosen = filedialog.askdirectory(parent=self, title="Select CONSISTS Folder", initialdir=self.consists_dir)
        if chosen:
            self._set_consists_dir(chosen)

    def _set_consists_dir(self, path: str) -> None:
        self.consists_dir = path
        self.con_path_var.set(path)
        if path not in self.saved_consists_dirs:
            self.saved_consists_dirs.append(path)
        _save_config(
            self.trainset_dir,
            self.consists_dir,
            self.saved_trainset_dirs,
            self.saved_consists_dirs,
        )

    # -----------------------------------------------------------------------
    # Non-Blocking TRAINSET Scanner with Progress Bar Popup
    # -----------------------------------------------------------------------
    def _refresh_trainset_list_async(self) -> None:
        if not self.trainset_dir or not os.path.isdir(self.trainset_dir):
            self._all_engines = []
            self._all_wagons = []
            self._apply_search_filter()
            return

        splash = tk.Toplevel(self)
        splash.title("Scanning...")
        splash.resizable(False, False)
        splash.transient(self)
        splash.grab_set()
        splash.protocol("WM_DELETE_WINDOW", lambda: None)

        frame = ttk.Frame(splash, padding=18)
        frame.pack(fill="both", expand=True)
        ttk.Label(
            frame,
            text="Scanning TRAINSET files...",
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w", pady=(0, 8))
        bar = ttk.Progressbar(frame, mode="indeterminate", length=280)
        bar.pack(fill="x")
        bar.start(10)

        # Center splash relative to main window
        splash.update_idletasks()
        px = self.winfo_rootx() + (self.winfo_width() - splash.winfo_width()) // 2
        py = self.winfo_rooty() + (self.winfo_height() - splash.winfo_height()) // 2
        splash.geometry(f"+{max(0, px)}+{max(0, py)}")

        target_dir = self.trainset_dir

        def worker() -> None:
            data = builder.scan_trainset(target_dir)
            self.after(0, lambda: self._finish_trainset_scan(data, splash, bar))

        threading.Thread(target=worker, daemon=True).start()

    def _finish_trainset_scan(self, data: dict, splash: tk.Toplevel, bar: ttk.Progressbar) -> None:
        try:
            bar.stop()
            splash.grab_release()
            splash.destroy()
        except tk.TclError:
            pass
        self._all_engines = data["engines"]
        self._all_wagons = data["wagons"]
        self._apply_search_filter()

    # -----------------------------------------------------------------------
    # TRAINSET Library & Builder Controls
    # -----------------------------------------------------------------------
    def _switch_tab(self, tab_name: str) -> None:
        self._active_tab = tab_name
        self._apply_search_filter()
        self._update_smart_buttons()

    def _apply_search_filter(self) -> None:
        source = self._all_engines if self._active_tab == "engines" else self._all_wagons
        self._displayed_units = builder.filter_units(source, self.search_var.get())
        self.unit_listbox.delete(0, tk.END)
        for unit in self._displayed_units:
            self.unit_listbox.insert(tk.END, unit.display_name)
        self._update_smart_buttons()

    def _update_smart_buttons(self) -> None:
        selection = self.unit_listbox.curselection()
        if not selection:
            self.add_eng_btn.state(["disabled"])
            self.add_wag_btn.state(["disabled"])
            return

        selected_unit = self._displayed_units[selection[0]]
        if selected_unit.unit_type == "engine":
            self.add_eng_btn.state(["!disabled"])
            self.add_wag_btn.state(["disabled"])
        else:
            self.add_eng_btn.state(["disabled"])
            self.add_wag_btn.state(["!disabled"])

    def _get_multiplier(self) -> int:
        try:
            return max(1, int(self.multiplier_var.get()))
        except (ValueError, tk.TclError):
            self.multiplier_var.set(1)
            return 1

    def _on_add_unit(self, expected_type: str) -> None:
        selection = self.unit_listbox.curselection()
        if not selection:
            return
        unit = self._displayed_units[selection[0]]
        if unit.unit_type != expected_type:
            return

        mult = self._get_multiplier()
        flip = self.flip_var.get()
        current_text = self.editor.get("1.0", "end-1c")
        updated = builder.add_units(current_text, unit, multiplier=mult, flip=flip)

        self._load_editor_text(updated, mark_reviewed=False, mark_dirty=True)
        self.multiplier_var.set(1)
        self._set_status(
            f"Added {mult}x '{unit.display_name}'{' (Flipped)' if flip else ''}. Click 'Review Consist' before saving.",
            is_error=False,
        )

    def _on_remove_unit(self, unit_type: str) -> None:
        mult = self._get_multiplier()
        current_text = self.editor.get("1.0", "end-1c")
        updated, removed = builder.remove_last_units(current_text, unit_type, multiplier=mult)

        if removed == 0:
            self.multiplier_var.set(1)
            self._set_status(f"No {unit_type} blocks found to remove.", is_error=False)
            return

        self._load_editor_text(updated, mark_reviewed=False, mark_dirty=True)
        self.multiplier_var.set(1)
        self._set_status(
            f"Removed last {removed} {unit_type}(s). Click 'Review Consist' before saving.",
            is_error=False,
        )

    # -----------------------------------------------------------------------
    # Review & Save Actions
    # -----------------------------------------------------------------------
    def _on_review(self) -> None:
        current_text = self.editor.get("1.0", "end-1c")
        result = review.review_consist(current_text, self.trainset_dir)

        if not result.passed:
            self.review_completed = False
            self._highlight_error_line(result.error_line)
            self._set_status(result.status_text, is_error=True)
            self._update_info_strip()
            messagebox.showerror(
                result.error_title or "Cannot save file",
                result.error_message or result.status_text,
                parent=self,
            )
            return

        self._load_editor_text(result.updated_text, mark_reviewed=True, mark_dirty=self._is_dirty)
        self._set_status(result.status_text, is_error=False)

    def _on_save(self) -> None:
        current_text = self.editor.get("1.0", "end-1c")
        result = save.save_consist(
            parent=self,
            text=current_text,
            consists_dir=self.consists_dir,
            review_completed=self.review_completed,
        )

        if result.saved and result.updated_text is not None:
            self.active_file_name = f"{result.consist_name}.con"
            self._load_editor_text(result.updated_text, mark_reviewed=True, mark_dirty=False)
            self._set_status(f"Saved successfully to '{result.file_path}' (UTF-16 LE with BOM).", is_error=False)
            messagebox.showinfo(
                "Saved",
                f"Consist saved successfully:\n{result.file_path}",
                parent=self,
            )


if __name__ == "__main__":
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass

    app = RailSConsistEditor()
    app.mainloop()
