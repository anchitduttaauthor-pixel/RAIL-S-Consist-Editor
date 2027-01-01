"""
history.py — Standalone, Tkinter-free Undo/Redo manager for RAIL-S Consist Editor.
Uses explicit text snapshots so Undo/Redo steps cleanly one action at a time.
"""

from typing import List, Optional


class UndoRedoManager:
    def __init__(self, max_history: int = 100) -> None:
        self._undo_stack: List[str] = []
        self._redo_stack: List[str] = []
        self._max_history = max_history

    def clear(self) -> None:
        """Wipes history (used when opening a file or starting a New Project)."""
        self._undo_stack.clear()
        self._redo_stack.clear()

    def record(self, previous_text: str, new_text: str) -> None:
        """Saves a snapshot before a change (Add, Remove, Review, etc.)."""
        if previous_text == new_text:
            return
        self._undo_stack.append(previous_text)
        if len(self._undo_stack) > self._max_history:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def undo(self, current_text: str) -> Optional[str]:
        """Returns the previous text snapshot, or None if nothing to undo."""
        if not self._undo_stack:
            return None
        self._redo_stack.append(current_text)
        return self._undo_stack.pop()

    def redo(self, current_text: str) -> Optional[str]:
        """Returns the next text snapshot, or None if nothing to redo."""
        if not self._redo_stack:
            return None
        self._undo_stack.append(current_text)
        return self._redo_stack.pop()

    def can_undo(self) -> bool:
        return bool(self._undo_stack)

    def can_redo(self) -> bool:
        return bool(self._redo_stack)
