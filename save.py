r"""
save.py — Safeguard, naming popup, and UTF-16 LE file I/O module for RAIL-S Consist Editor.
Handles:
  - Enforcing the mandatory Review step before saving (Save button stays enabled)
  - Showing 'Please click Review first.' popup if review_completed is False
  - Name-input popup (pre-filled if TrainCfg already has a name)
  - Live validation against illegal Windows filename characters (\ / : * ? " < > |)
  - Overwrite confirmation when a .con file with the same name already exists
  - Passing the finalized name to builder.py to write into TrainCfg
  - Writing the .con file in UTF-16 LE with BOM encoding inside the CONSISTS folder
"""

import shutil
import os
import re
from dataclasses import dataclass
from typing import Optional
import tkinter as tk
from tkinter import messagebox, ttk

import builder


ILLEGAL_FILENAME_CHARS_PATTERN = re.compile(r'[\\/:*?"<>|]')


@dataclass
class SaveResult:
    saved: bool
    file_path: Optional[str] = None
    consist_name: Optional[str] = None
    updated_text: Optional[str] = None
    reason: str = ""  # "not_reviewed", "cancelled", "invalid_dir", "io_error", "ok"


# ---------------------------------------------------------------------------
# Safeguard Popup (called when review_completed is False)
# ---------------------------------------------------------------------------
def _show_review_first_popup(parent: Optional[tk.Misc]) -> None:
    """Shows the safeguard warning popup instructing the user to run Review first."""
    messagebox.showwarning(
        "Review Required",
        "Please click Review first.",
        parent=parent,
    )


# ---------------------------------------------------------------------------
# Filename Validation Helper
# ---------------------------------------------------------------------------
def validate_filename(name: str) -> Optional[str]:
    """
    Validates a proposed consist filename (without .con extension).
    Returns an error message string if invalid, or None if valid.
    """
    stripped = name.strip()
    if not stripped:
        return "Please enter a consist name."

    if ILLEGAL_FILENAME_CHARS_PATTERN.search(stripped):
        return 'Invalid characters: \\ / : * ? " < > | are not allowed.'

    if stripped.endswith(".") or stripped.endswith(" "):
        return "Filename cannot end with a space or period."

    return None


# ---------------------------------------------------------------------------
# Name-Input Dialog with Live Illegal-Character Validation
# ---------------------------------------------------------------------------
def _prompt_consist_name(
    parent: Optional[tk.Misc],
    initial_name: str,
) -> Optional[str]:
    """
    Opens a modal popup asking for the consist name (without .con).
    Disables the Save button live whenever illegal characters are typed or empty.
    Returns the cleaned name string, or None if the user cancelled.
    """
    result: dict = {"name": None}

    dialog = tk.Toplevel(parent)
    dialog.title("Save Consist (.con)")
    dialog.resizable(False, False)
    dialog.transient(parent)
    dialog.grab_set()

    # Main container
    frame = ttk.Frame(dialog, padding=16)
    frame.pack(fill="both", expand=True)

    ttk.Label(
        frame,
        text="Enter Consist Name (saved as .con):",
        font=("Segoe UI", 10, "bold"),
    ).pack(anchor="w", pady=(0, 6))

    name_var = tk.StringVar(value=initial_name)
    entry = ttk.Entry(frame, textvariable=name_var, width=42, font=("Segoe UI", 10))
    entry.pack(fill="x", pady=(0, 6))
    entry.focus_set()
    entry.select_range(0, tk.END)

    error_var = tk.StringVar(value="")
    error_label = tk.Label(
        frame,
        textvariable=error_var,
        fg="#c62828",
        font=("Segoe UI", 9),
        anchor="w",
        justify="left",
    )
    error_label.pack(fill="x", pady=(0, 12))

    btn_frame = ttk.Frame(frame)
    btn_frame.pack(fill="x")

    def on_save() -> None:
        err = validate_filename(name_var.get())
        if err:
            error_var.set(err)
            return
        result["name"] = name_var.get().strip()
        dialog.destroy()

    def on_cancel() -> None:
        result["name"] = None
        dialog.destroy()

    save_btn = ttk.Button(btn_frame, text="Save", command=on_save)
    save_btn.pack(side="right", padx=(6, 0))

    cancel_btn = ttk.Button(btn_frame, text="Cancel", command=on_cancel)
    cancel_btn.pack(side="right")

    def on_text_change(*_args) -> None:
        err = validate_filename(name_var.get())
        if err:
            error_var.set(err)
            save_btn.state(["disabled"])
        else:
            error_var.set("")
            save_btn.state(["!disabled"])

    name_var.trace_add("write", on_text_change)
    on_text_change()

    dialog.bind("<Return>", lambda _e: on_save() if "disabled" not in save_btn.state() else None)
    dialog.bind("<Escape>", lambda _e: on_cancel())

    # Center popup relative to parent window
    dialog.update_idletasks()
    if parent is not None:
        px = parent.winfo_rootx() + (parent.winfo_width() - dialog.winfo_width()) // 2
        py = parent.winfo_rooty() + (parent.winfo_height() - dialog.winfo_height()) // 2
        dialog.geometry(f"+{max(0, px)}+{max(0, py)}")

    dialog.wait_window()
    return result["name"]


# ---------------------------------------------------------------------------
# Main Entry Point called by the UI when clicking "Save Consist (.con)"
# ---------------------------------------------------------------------------
def save_consist(
    parent: Optional[tk.Misc],
    text: str,
    consists_dir: str,
    review_completed: bool,
) -> SaveResult:
    """
    Runs the full Save workflow:
      1. Safeguard check: blocks saving if review_completed is False.
      2. Prompts for the consist name (pre-filled from TrainCfg if available).
      3. Handles overwrite confirmation if <name>.con already exists.
      4. Calls builder.write_traincfg_name() to insert the finalized name.
      5. Writes the file using UTF-16 LE with BOM encoding ('utf-16').
    """
    # 1. Safeguard Check (runs first every time Save is clicked)
    if not review_completed:
        _show_review_first_popup(parent)
        return SaveResult(saved=False, reason="not_reviewed")

    # 2. Ensure CONSISTS folder is valid
    if not consists_dir or not os.path.isdir(consists_dir):
        messagebox.showerror(
            "Invalid CONSISTS Folder",
            "The selected CONSISTS folder does not exist.\nPlease click 'Change' next to CONSISTS and choose a valid folder.",
            parent=parent,
        )
        return SaveResult(saved=False, reason="invalid_dir")

    # 3. Pre-fill name if TrainCfg already has one
    existing_name = builder.get_traincfg_name(text) or ""

    # Loop allows "Change name" if user declines overwriting an existing file
    while True:
        chosen_name = _prompt_consist_name(parent, existing_name)
        if chosen_name is None:
            return SaveResult(saved=False, reason="cancelled")

        file_name = chosen_name if chosen_name.lower().endswith(".con") else f"{chosen_name}.con"
        clean_stem = os.path.splitext(file_name)[0]
        target_path = os.path.join(consists_dir, file_name)

        # 4. Overwrite check
        if os.path.exists(target_path):
            overwrite = messagebox.askyesno(
                "File Already Exists",
                f"'{file_name}' already exists in your CONSISTS folder.\n\n"
                "Click 'Yes' to overwrite it, or 'No' to choose a different name.",
                parent=parent,
            )
            if not overwrite:
                existing_name = clean_stem
                continue

        # 5. Pass finalized name to builder.py to write into TrainCfg
        final_text = builder.write_traincfg_name(text, clean_stem)

        # 5b. Auto-backup existing .con file before overwriting
        if os.path.exists(target_path):
            try:
                shutil.copy2(target_path, target_path + ".bak")
            except OSError:
                pass


        # 6. Write file as UTF-16 LE with BOM ('utf-16' in Python writes BOM automatically on Windows)
        try:
            with open(target_path, "w", encoding="utf-16", newline="\r\n") as f:
                f.write(final_text)
        except OSError as exc:
            messagebox.showerror(
                "Save Error",
                f"Could not save '{file_name}':\n{exc}",
                parent=parent,
            )
            return SaveResult(saved=False, reason="io_error")

        return SaveResult(
            saved=True,
            file_path=target_path,
            consist_name=clean_stem,
            updated_text=final_text,
            reason="ok",
        )
