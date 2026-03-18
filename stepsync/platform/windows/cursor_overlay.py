"""Windows cursor overlay using a borderless, transparent tkinter window."""
from __future__ import annotations

import platform
import threading

from stepsync.platform.base import BaseCursorOverlay

try:
    import tkinter as tk
    _TK_AVAILABLE = True
except ImportError:
    _TK_AVAILABLE = False

try:
    import win32api
    import win32con
    import win32gui
    _WIN32_AVAILABLE = True
except ImportError:
    _WIN32_AVAILABLE = False


class WindowsCursorOverlay(BaseCursorOverlay):
    """Transparent topmost window that draws a red ring at the cursor position."""

    def __init__(self, logger=None, diameter: int = 54) -> None:
        self._logger = logger or (lambda _msg: None)
        self._diameter = diameter
        self._root: tk.Tk | None = None
        self._canvas = None
        self._visible = False
        self._lock = threading.Lock()

    @staticmethod
    def is_supported() -> bool:
        return platform.system() == "Windows" and _TK_AVAILABLE

    def show(self) -> None:
        if not self.is_supported():
            return
        with self._lock:
            if self._root is None:
                self._build_window()
            self._root.deiconify()
            self._visible = True
        self.update_position()

    def hide(self) -> None:
        if not self.is_supported() or self._root is None:
            return
        with self._lock:
            self._root.withdraw()
            self._visible = False

    def update_position(self) -> None:
        if not self.is_supported() or self._root is None or not self._visible:
            return
        try:
            x, y = win32api.GetCursorPos() if _WIN32_AVAILABLE else self._tk_cursor_pos()
        except Exception:  # noqa: BLE001
            return
        radius = self._diameter // 2
        self._root.geometry(f"{self._diameter}x{self._diameter}+{x - radius}+{y - radius}")
        self._root.lift()

    def _build_window(self) -> None:
        self._root = tk.Tk()
        self._root.overrideredirect(True)
        self._root.attributes("-topmost", True)
        self._root.attributes("-transparentcolor", "white")
        self._root.configure(bg="white")
        d = self._diameter
        self._canvas = tk.Canvas(self._root, width=d, height=d, bg="white", highlightthickness=0)
        self._canvas.pack()
        # Outer ring
        inset = 3
        self._canvas.create_oval(
            inset, inset, d - inset, d - inset,
            outline="#ff3b30", width=4, fill="",
        )
        # Centre dot
        inner = 18
        self._canvas.create_oval(
            inner, inner, d - inner, d - inner,
            outline="#ff3b30", width=2, fill="white",
        )
        self._root.withdraw()

    def _tk_cursor_pos(self):
        # Fallback when pywin32 is unavailable
        return self._root.winfo_pointerxy()
