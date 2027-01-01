"""
review.py — Validation, auto-fix, and error-reporting module for RAIL-S Consist Editor.
Handles:
  - Backup header skeleton restoration (if accidentally deleted)
  - Severe error blocking: empty file, no EngineData/WagonData, mid-file syntax errors
  - Reporting exact 1-based line numbers for red line highlighting in the editor
  - Auto-fixing minor issues: missing closing ')' at EOF, UiD renumbering (skipping NextWagonUID),
    NextWagonUID, Durability ( 1.00000 ), and MaxVelocity (m/s) from TRAINSET files
  - Supporting solo locomotive and wagon-only consists as completely valid
  - Leaving blank TrainCfg ( ) intact for save.py to fill in
"""

import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass
class ReviewResult:
    passed: bool
    updated_text: str
    fixes_applied: List[str] = field(default_factory=list)
    error_title: Optional[str] = None
    error_message: Optional[str] = None
    error_line: Optional[int] = None   # 1-based line number to highlight in red
    status_text: str = ""
    engine_count: int = 0
    wagon_count: int = 0
    max_velocity_ms: float = 0.0


# ---------------------------------------------------------------------------
# Internal helpers: Unit file reading & MaxVelocity conversion
# ---------------------------------------------------------------------------
def _read_text_with_fallback(path: str) -> str:
    """Reads MSTS/Open Rails .eng or .wag files across common encodings."""
    for encoding in ("utf-16", "utf-16-le", "utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            with open(path, "r", encoding=encoding) as f:
                return f.read()
        except (UnicodeDecodeError, UnicodeError, OSError):
            continue
    return ""


def _parse_max_velocity_ms(file_path: str) -> Optional[float]:
    """
    Extracts MaxVelocity from an .eng or .wag file and converts it to m/s.
    Supports mph, kph/kmh, and m/s. Returns None if not found.
    """
    content = _read_text_with_fallback(file_path)
    if not content:
        return None

    match = re.search(
        r"MaxVelocity\s*\(\s*([0-9]+(?:\.[0-9]+)?)\s*(mph|kph|km/h|kmh|m/s|ms)?\s*\)",
        content,
        re.IGNORECASE,
    )
    if not match:
        return None

    value = float(match.group(1))
    unit = (match.group(2) or "mph").lower()

    if unit == "mph":
        return value * 0.44704
    elif unit in ("kph", "km/h", "kmh"):
        return value / 3.6
    elif unit in ("m/s", "ms"):
        return value
    return value * 0.44704


def _build_unit_lookup(trainset_dir: str) -> Dict[Tuple[str, str], str]:
    """
    Builds a lowercase lookup dictionary mapping (file_stem, folder_name) -> full_path
    for all .eng and .wag files inside TRAINSET.
    """
    lookup: Dict[Tuple[str, str], str] = {}
    if not trainset_dir or not os.path.isdir(trainset_dir):
        return lookup

    for root, _, files in os.walk(trainset_dir):
        folder_name = os.path.basename(root).lower()
        for filename in files:
            low = filename.lower()
            if low.endswith(".eng") or low.endswith(".wag"):
                stem = os.path.splitext(filename)[0].lower()
                lookup[(stem, folder_name)] = os.path.join(root, filename)
    return lookup


def _extract_unit_refs(text: str) -> List[Tuple[str, str]]:
    """
    Extracts (file_stem, folder_name) pairs from EngineData ( ... ) and WagonData ( ... ).
    Handles both quoted and unquoted names.
    """
    refs: List[Tuple[str, str]] = []
    pattern = re.compile(
        r"(?:EngineData|WagonData)\s*\(\s*(\"[^\"]+\"|[^\s\)]+)\s+(\"[^\"]+\"|[^\s\)]+)",
        re.IGNORECASE,
    )
    for match in pattern.finditer(text):
        stem = match.group(1).strip('"').lower()
        folder = match.group(2).strip('"').lower()
        refs.append((stem, folder))
    return refs


# ---------------------------------------------------------------------------
# Internal helpers: Parenthesis & syntax validation
# ---------------------------------------------------------------------------
def _check_parentheses(text: str) -> Tuple[bool, int, Optional[int], str]:
    """
    Checks parenthesis balance while ignoring quoted strings.
    Returns:
        (is_balanced, unclosed_at_eof_count, error_line_1based, reason)
    If a stray ')' closes more than is open mid-file, it is NOT auto-fixable.
    """
    stack: List[int] = []   # Stores 1-based line numbers of open '('
    in_quotes = False
    line_num = 1

    for ch in text:
        if ch == "\n":
            line_num += 1
            continue
        if ch == '"':
            in_quotes = not in_quotes
            continue
        if in_quotes:
            continue

        if ch == "(":
            stack.append(line_num)
        elif ch == ")":
            if not stack:
                return (
                    False,
                    0,
                    line_num,
                    f"Unexpected closing parenthesis ')' at line {line_num}",
                )
            stack.pop()

    if stack:
        return (False, len(stack), stack[-1], f"Unclosed '(' starting at line {stack[-1]}")

    return (True, 0, None, "")


def _has_mid_block_syntax_error(text: str) -> Optional[Tuple[int, str]]:
    """
    Detects broken parentheses inside the middle of Engine/Wagon blocks
    (for example, a missing ')' on an EngineData, WagonData, UiD, or Flip line).
    Returns (line_number, reason) if found, otherwise None.
    """
    lines = text.splitlines()
    for idx, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue

        if re.match(
            r"^(UiD|EngineData|WagonData|Flip|MaxVelocity|NextWagonUID|Durability)\s*\(",
            stripped,
            re.IGNORECASE,
        ):
            opens = stripped.count("(")
            closes = stripped.count(")")
            if opens != closes:
                return (
                    idx,
                    f"Unbalanced parentheses in '{stripped.split('(')[0].strip()}' at line {idx}",
                )

    return None


# ---------------------------------------------------------------------------
# Internal helpers: Auto-fix passes
# ---------------------------------------------------------------------------
def _restore_header_skeleton(text: str, fixes: List[str]) -> str:
    """Restores missing SIMISA, Train (, TrainCfg ( ), Durability, etc. if deleted."""
    updated = text

    if "SIMISA" not in updated.upper():
        updated = "SIMISA@@@@@@@@@@JINX0D0t______\n" + updated
        fixes.append("Restored SIMISA header")

    if not re.search(r"Train\s*\(", updated, re.IGNORECASE):
        updated = re.sub(
            r"(SIMISA[^\n]*\n?)",
            r"\1Train (\n",
            updated,
            count=1,
            flags=re.IGNORECASE,
        )
        if not updated.rstrip().endswith(")"):
            updated = updated.rstrip() + "\n)\n"
        fixes.append("Restored Train ( ) block")

    if not re.search(r"TrainCfg\s*\(", updated, re.IGNORECASE):
        updated = re.sub(
            r"(Train\s*\(\s*\n?)",
            r"\1\tTrainCfg ( )\n",
            updated,
            count=1,
            flags=re.IGNORECASE,
        )
        fixes.append("Restored blank TrainCfg ( )")

    if not re.search(r"Durability\s*\(", updated, re.IGNORECASE):
        updated = re.sub(
            r"(TrainCfg\s*\([^\n]*\n?)",
            r"\1\tDurability ( 1.00000 )\n",
            updated,
            count=1,
            flags=re.IGNORECASE,
        )
        fixes.append("Added Durability ( 1.00000 )")

    return updated


def _renumber_uids(text: str) -> Tuple[str, int]:
    """Renumbers standalone UiD ( ... ) lines sequentially from 1, skipping NextWagonUID."""
    counter = 0

    def repl(match: re.Match) -> str:
        nonlocal counter
        counter += 1
        return f"{match.group(1)}{counter}{match.group(2)}"

    updated = re.sub(
        r"(\bUiD\s*\(\s*)\d*(\s*\))",
        repl,
        text,
        flags=re.IGNORECASE,
    )
    return updated, counter


def _update_next_wagon_uid(text: str, next_uid: int, fixes: List[str]) -> str:
    """Sets NextWagonUID ( <total_units + 1> )."""
    pattern = re.compile(r"(NextWagonUID\s*\(\s*)\d*(\s*\))", re.IGNORECASE)
    if pattern.search(text):
        updated = pattern.sub(rf"\g<1>{next_uid}\2", text, count=1)
        if updated != text:
            fixes.append(f"Updated NextWagonUID to {next_uid}")
        return updated

    fixes.append(f"Added NextWagonUID ( {next_uid} )")
    return re.sub(
        r"(TrainCfg\s*\([^\n]*\n?)",
        rf"\1\tNextWagonUID ( {next_uid} )\n",
        text,
        count=1,
        flags=re.IGNORECASE,
    )


def _update_max_velocity(
    text: str,
    trainset_dir: str,
    fixes: List[str],
) -> Tuple[str, float]:
    """
    Computes the lowest MaxVelocity (in m/s) across all units in the consist
    by reading their .eng/.wag files in TRAINSET, and updates the header.
    """
    lookup = _build_unit_lookup(trainset_dir)
    refs = _extract_unit_refs(text)
    speeds: List[float] = []

    for stem, folder in refs:
        path = lookup.get((stem, folder))
        if not path:
            continue
        spd = _parse_max_velocity_ms(path)
        if spd is not None and spd > 0:
            speeds.append(spd)

    lowest_speed = min(speeds) if speeds else 0.0
    formatted = f"{lowest_speed:.5f}"

    pattern = re.compile(
        r"(MaxVelocity\s*\(\s*)[^\)]*(\s*\))",
        re.IGNORECASE,
    )
    new_val = f"MaxVelocity ( {formatted} 1.00000 )"

    if pattern.search(text):
        updated = pattern.sub(new_val, text, count=1)
        if updated != text:
            fixes.append(f"Updated MaxVelocity to {formatted} m/s")
        return updated, lowest_speed

    fixes.append(f"Added {new_val}")
    updated = re.sub(
        r"(TrainCfg\s*\([^\n]*\n?)",
        rf"\1\t{new_val}\n",
        text,
        count=1,
        flags=re.IGNORECASE,
    )
    return updated, lowest_speed


# ---------------------------------------------------------------------------
# Main entry point called by the UI when clicking "Review Consist"
# ---------------------------------------------------------------------------
def review_consist(text: str, trainset_dir: str = "") -> ReviewResult:
    """
    Validates and auto-fixes the consist text.
    - Returns ReviewResult(passed=False, error_line=..., ...) on severe errors.
    - Returns ReviewResult(passed=True, updated_text=..., ...) when ready to save.
    """
    # 1. Severe Error: Empty editor
    if not text or not text.strip():
        return ReviewResult(
            passed=False,
            updated_text=text,
            error_title="Cannot save file",
            error_message="Not auto-fixable: The consist editor is completely empty.",
            error_line=1,
            status_text="Cannot save file — Not auto-fixable: Editor is empty.",
        )

    # 2. Severe Error: Mid-block unbalanced parentheses
    mid_error = _has_mid_block_syntax_error(text)
    if mid_error is not None:
        line_num, reason = mid_error
        return ReviewResult(
            passed=False,
            updated_text=text,
            error_title="Cannot save file",
            error_message=f"Not auto-fixable: {reason}.",
            error_line=line_num,
            status_text=f"Cannot save file — Not auto-fixable: {reason}",
        )

    # 3. Check overall parenthesis balance
    balanced, unclosed_count, err_line, err_reason = _check_parentheses(text)
    if not balanced and unclosed_count == 0:
        return ReviewResult(
            passed=False,
            updated_text=text,
            error_title="Cannot save file",
            error_message=f"Not auto-fixable: {err_reason}.",
            error_line=err_line,
            status_text=f"Cannot save file — Not auto-fixable: {err_reason}",
        )

    # 4. Severe Error: Zero EngineData AND zero WagonData (solo engine or wagon-only is valid!)
    engine_count = len(re.findall(r"(?<!\w)EngineData\s*\(", text, re.IGNORECASE))
    wagon_count = len(re.findall(r"(?<!\w)WagonData\s*\(", text, re.IGNORECASE))
    if engine_count == 0 and wagon_count == 0:
        return ReviewResult(
            passed=False,
            updated_text=text,
            error_title="Cannot save file",
            error_message="No EngineData or WagonData exists in the consist.\nPlease add at least one engine or wagon before saving.",
            error_line=None,
            status_text="Cannot save file — No EngineData or WagonData exists.",
        )

    # 5. Apply minor auto-fixes
    fixes: List[str] = []
    updated = text

    if not balanced and unclosed_count > 0:
        updated = updated.rstrip() + "\n" + ("\n".join(")" for _ in range(unclosed_count))) + "\n"
        fixes.append(f"Auto-closed {unclosed_count} missing ')' at end of file")

    updated = _restore_header_skeleton(updated, fixes)

    updated, uid_count = _renumber_uids(updated)
    total_units = engine_count + wagon_count
    if uid_count > 0:
        fixes.append(f"Renumbered UiD (1–{uid_count})")

    updated = _update_next_wagon_uid(updated, total_units + 1, fixes)

    updated, max_vel = _update_max_velocity(updated, trainset_dir, fixes)

    if fixes:
        fix_summary = "; ".join(fixes)
        status_text = f"Review passed — {fix_summary}. Ready to save."
    else:
        status_text = (
            f"Review completed successfully. {total_units} unit(s) "
            f"(MaxVelocity: {max_vel:.5f} m/s, NextWagonUID: {total_units + 1}). Ready to save."
        )

    return ReviewResult(
        passed=True,
        updated_text=updated,
        fixes_applied=fixes,
        status_text=status_text,
        engine_count=engine_count,
        wagon_count=wagon_count,
        max_velocity_ms=max_vel,
    )
