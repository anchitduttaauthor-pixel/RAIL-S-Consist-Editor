"""
builder.py — Core construction & TRAINSET scanning module for RAIL-S Consist Editor.
Handles:
  - Default blank .con skeleton & block templates (in memory)
  - Scanning the TRAINSET folder for .eng and .wag files (clean display names)
  - Adding/removing Engine & Wagon blocks with Multiplier and Flip support
  - Solo locomotive and wagon-only consist safety
  - Counting units and writing the finalized TrainCfg name (called by save.py)
"""

import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple


# ---------------------------------------------------------------------------
# Data structure for each scanned rolling-stock item
# ---------------------------------------------------------------------------
@dataclass
class TrainsetUnit:
    unit_type: str      # "engine" or "wagon"
    display_name: str   # Filename without .eng / .wag (shown in UI)
    file_stem: str      # Exact filename without extension (used in EngineData/WagonData)
    folder_name: str    # Immediate parent folder inside TRAINSET
    full_path: str      # Full path to the .eng or .wag file (used by review.py for MaxVelocity)


# ---------------------------------------------------------------------------
# Default Templates (stored in memory)
# ---------------------------------------------------------------------------
DEFAULT_CON_SKELETON = """SIMISA@@@@@@@@@@JINX0D0t______
Train (
\tTrainCfg ( )
\tMaxVelocity ( 0.00000 1.00000 )
\tNextWagonUID ( 1 )
\tDurability ( 1.00000 )
)
"""

ENGINE_BLOCK_TEMPLATE = (
    "\tEngine (\n"
    "\t\tUiD ( {uid} )\n"
    "{flip_line}"
    "\t\tEngineData ( {file_stem} {folder_name} )\n"
    "\t)\n"
)

WAGON_BLOCK_TEMPLATE = (
    "\tWagon (\n"
    "\t\tUiD ( {uid} )\n"
    "{flip_line}"
    "\t\tWagonData ( {file_stem} {folder_name} )\n"
    "\t)\n"
)


# ---------------------------------------------------------------------------
# New Project
# ---------------------------------------------------------------------------
def get_new_project_text() -> str:
    """Returns the clean blank .con skeleton for a New Project."""
    return DEFAULT_CON_SKELETON


# ---------------------------------------------------------------------------
# TRAINSET Scanner
# ---------------------------------------------------------------------------
def _quote_if_needed(value: str) -> str:
    """Wraps a folder or file stem in quotes if it contains spaces."""
    if " " in value and not (value.startswith('"') and value.endswith('"')):
        return f'"{value}"'
    return value


def scan_trainset(trainset_dir: str) -> Dict[str, List[TrainsetUnit]]:
    """
    Walks the TRAINSET folder and returns:
        {
            "engines": [TrainsetUnit, ...],
            "wagons":  [TrainsetUnit, ...]
        }
    Display names omit .eng / .wag extensions, while exact stems and
    parent folder names are preserved internally.
    """
    engines: List[TrainsetUnit] = []
    wagons: List[TrainsetUnit] = []

    if not trainset_dir or not os.path.isdir(trainset_dir):
        return {"engines": engines, "wagons": wagons}

    for root, _, files in os.walk(trainset_dir):
        folder_name = os.path.basename(root)
        for filename in sorted(files, key=str.lower):
            lower_name = filename.lower()
            if not (lower_name.endswith(".eng") or lower_name.endswith(".wag")):
                continue

            stem, ext = os.path.splitext(filename)
            full_path = os.path.join(root, filename)

            if ext.lower() == ".eng":
                engines.append(
                    TrainsetUnit(
                        unit_type="engine",
                        display_name=stem,
                        file_stem=stem,
                        folder_name=folder_name,
                        full_path=full_path,
                    )
                )
            else:
                wagons.append(
                    TrainsetUnit(
                        unit_type="wagon",
                        display_name=stem,
                        file_stem=stem,
                        folder_name=folder_name,
                        full_path=full_path,
                    )
                )

    engines.sort(key=lambda u: u.display_name.lower())
    wagons.sort(key=lambda u: u.display_name.lower())
    return {"engines": engines, "wagons": wagons}


def filter_units(units: List[TrainsetUnit], query: str) -> List[TrainsetUnit]:
    """Filters a list of TrainsetUnit items by the search box text."""
    q = (query or "").strip().lower()
    if not q:
        return units
    return [u for u in units if q in u.display_name.lower() or q in u.folder_name.lower()]


# ---------------------------------------------------------------------------
# Internal block helpers
# ---------------------------------------------------------------------------
def _find_block_spans(text: str, keyword: str) -> List[Tuple[int, int]]:
    """
    Finds character (start, end) spans for top-level Engine ( ... ) or
    Wagon ( ... ) blocks using balanced parenthesis matching.
    """
    spans: List[Tuple[int, int]] = []
    pattern = re.compile(rf"(?<!\w){keyword}\s*\(", re.IGNORECASE)

    pos = 0
    while True:
        match = pattern.search(text, pos)
        if not match:
            break

        start = match.start()
        line_start = text.rfind("\n", 0, start)
        if line_start != -1 and text[line_start + 1 : start].strip() == "":
            start = line_start + 1

        open_idx = match.end() - 1
        depth = 0
        i = open_idx
        while i < len(text):
            ch = text[i]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    end = i + 1
                    if end < len(text) and text[end] == "\n":
                        end += 1
                    spans.append((start, end))
                    pos = end
                    break
            i += 1
        else:
            break

    return spans


def _get_next_uid(text: str) -> int:
    """Returns the next sequential UiD based on existing Engine/Wagon blocks."""
    engine_count = len(_find_block_spans(text, "Engine"))
    wagon_count = len(_find_block_spans(text, "Wagon"))
    return engine_count + wagon_count + 1


def _find_insertion_index(text: str) -> int:
    """
    Finds the index right before the final closing ')' of the outer Train ( ) block.
    If no closing ')' is found, appends at the end of the text.
    """
    last_paren = text.rfind(")")
    if last_paren == -1:
        return len(text)
    return last_paren


def _format_unit_block(unit: TrainsetUnit, uid: int, flip: bool) -> str:
    """Formats a single Engine ( ... ) or Wagon ( ... ) block."""
    flip_line = "\t\tFlip ( )\n" if flip else ""
    stem_out = _quote_if_needed(unit.file_stem)
    folder_out = _quote_if_needed(unit.folder_name)

    template = ENGINE_BLOCK_TEMPLATE if unit.unit_type == "engine" else WAGON_BLOCK_TEMPLATE
    return template.format(
        uid=uid,
        flip_line=flip_line,
        file_stem=stem_out,
        folder_name=folder_out,
    )


# ---------------------------------------------------------------------------
# Add / Remove Units (with Multiplier & Flip support)
# ---------------------------------------------------------------------------
def add_units(
    text: str,
    unit: TrainsetUnit,
    multiplier: int = 1,
    flip: bool = False,
) -> str:
    """
    Inserts `multiplier` copies of the selected Engine or Wagon block
    into the consist text. Applies Flip ( ) to every added copy if True.
    """
    count = max(1, int(multiplier))
    start_uid = _get_next_uid(text)

    blocks = "".join(
        _format_unit_block(unit, start_uid + i, flip)
        for i in range(count)
    )

    insert_at = _find_insertion_index(text)
    before = text[:insert_at]
    after = text[insert_at:]

    if before and not before.endswith("\n"):
        before += "\n"

    return before + blocks + after


def remove_last_units(
    text: str,
    unit_type: str,
    multiplier: int = 1,
) -> Tuple[str, int]:
    """
    Removes up to `multiplier` of the last matching blocks ('engine' or 'wagon').
    Safe for solo locomotive and wagon-only consists: if fewer matching blocks
    exist than `multiplier`, removes only what is present without touching other types.

    Returns:
        (updated_text, removed_count)
    """
    count = max(1, int(multiplier))
    keyword = "Engine" if unit_type.lower() == "engine" else "Wagon"

    removed = 0
    current_text = text

    for _ in range(count):
        spans = _find_block_spans(current_text, keyword)
        if not spans:
            break
        start, end = spans[-1]
        current_text = current_text[:start] + current_text[end:]
        removed += 1

    return current_text, removed


# ---------------------------------------------------------------------------
# Unit Counting (for the Live Info Strip)
# ---------------------------------------------------------------------------
def count_units(text: str) -> Tuple[int, int]:
    """Returns (engine_count, wagon_count) in the current consist text."""
    return (
        len(_find_block_spans(text, "Engine")),
        len(_find_block_spans(text, "Wagon")),
    )


# ---------------------------------------------------------------------------
# TrainCfg Name Helpers (called by save.py)
# ---------------------------------------------------------------------------
def get_traincfg_name(text: str) -> Optional[str]:
    """Extracts the existing TrainCfg name if present, otherwise returns None."""
    match = re.search(r"TrainCfg\s*\(\s*([^\s\)]+)", text, re.IGNORECASE)
    if not match:
        return None
    name = match.group(1).strip().strip('"')
    return name if name else None


def _ensure_closing_traincfg(text: str) -> str:
    """Appends the closing '\\t)' right above the final ')' if missing."""
    stripped = text.rstrip()
    if stripped.endswith(")"):
        opens = text.count("(")
        closes = text.count(")")
        if opens == closes + 1:
            last_idx = stripped.rfind(")")
            return stripped[:last_idx].rstrip() + "\n\t)\n)\n"
    return text


def write_traincfg_name(text: str, consist_name: str) -> str:
    """
    Always writes TrainCfg ( "<consist_name>" with quotes, strips any early
    closing ')' on that line, and ensures the file ends with matching '\\t)\\n)'.
    """
    clean_name = consist_name.strip().strip('"')
    formatted_name = f'"{clean_name}"'

    # Case 1: Empty TrainCfg ( ) -> open it and close at bottom later
    empty_pattern = re.compile(r"(TrainCfg\s*\(\s*)(\))", re.IGNORECASE)
    if empty_pattern.search(text):
        updated = empty_pattern.sub(rf"\1{formatted_name}", text, count=1)
        return _ensure_closing_traincfg(updated)

    # Case 2: Existing TrainCfg ( OldName ... ) -> quote and strip early ')'
    existing_pattern = re.compile(
        r"^(\s*TrainCfg\s*\(\s*)([^)\r\n]*?)(\s*\))?\s*$",
        re.IGNORECASE | re.MULTILINE,
    )
    if existing_pattern.search(text):
        updated = existing_pattern.sub(rf"\1{formatted_name}", text, count=1)
        return _ensure_closing_traincfg(updated)

    # Fallback: insert TrainCfg inside Train ( if somehow missing
    train_pattern = re.compile(r"(Train\s*\(\s*\n?)", re.IGNORECASE)
    if train_pattern.search(text):
        updated = train_pattern.sub(rf"\1\tTrainCfg ( {formatted_name}\n", text, count=1)
        return _ensure_closing_traincfg(updated)

    return text
