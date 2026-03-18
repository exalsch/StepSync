"""Drag-to-select window picker widget.

Press and drag the crosshair button onto any window to pick it.
Currently Windows-only; on other platforms the button is disabled.
"""
from __future__ import annotations

import platform
import tkinter as tk
from typing import TYPE_CHECKING, Callable

try:
    import customtkinter as ctk
except ImportError:
    ctk = None

if TYPE_CHECKING:
    from stepsync.platform.base import WindowInfo

_IS_WINDOWS = platform.system() == "Windows"

if _IS_WINDOWS:
    try:
        import win32gui
        import win32con
        import win32process
        import psutil
        _WIN32_OK = True
    except ImportError:
        _WIN32_OK = False
else:
    _WIN32_OK = False

# Windows constant for GetAncestor
GA_ROOT = 2


class _HighlightOverlay:
    """Transparent toplevel with a coloured border used to highlight a window."""

    def __init__(self, root: tk.Tk) -> None:
        self._win = tk.Toplevel(root)
        self._win.withdraw()
        self._win.overrideredirect(True)
        self._win.attributes("-topmost", True)
        # Make the interior transparent so only the border frame is visible.
        self._win.attributes("-transparentcolor", "magenta")
        self._win.configure(bg="magenta")

        self._border = tk.Frame(self._win, bg="#f97316", bd=0)
        self._border.place(relx=0, rely=0, relwidth=1, relheight=1)

        self._inner = tk.Frame(self._border, bg="magenta", bd=0)
        self._inner.place(x=3, y=3, relwidth=1, relheight=1, width=-6, height=-6)

    def show(self, left: int, top: int, width: int, height: int) -> None:
        self._win.geometry(f"{width}x{height}+{left}+{top}")
        self._win.deiconify()
        self._win.lift()

    def hide(self) -> None:
        self._win.withdraw()

    def destroy(self) -> None:
        self._win.destroy()


def _hwnd_to_window_info(hwnd: int):
    """Build a WindowInfo from an HWND. Returns None on failure."""
    from stepsync.platform.base import WindowInfo

    if not win32gui.IsWindow(hwnd):
        return None
    title = win32gui.GetWindowText(hwnd)
    if not title:
        return None
    try:
        rect = win32gui.GetWindowRect(hwnd)
    except Exception:
        return None
    left, top, right, bottom = rect
    width, height = right - left, bottom - top
    if width <= 0 or height <= 0:
        return None
    try:
        _, pid = win32process.GetWindowThreadProcessId(hwnd)
        proc = psutil.Process(pid)
        owner_name = proc.name()
        exe_path = proc.exe()
    except Exception:
        owner_name = "Unknown"
        exe_path = ""
    return WindowInfo(
        window_id=hwnd,
        owner_name=owner_name,
        title=title,
        bundle_identifier=exe_path,
        left=left, top=top, width=width, height=height,
    )


class WindowPicker(ctk.CTkButton if ctk else object):
    """A small crosshair button: press-and-drag to pick a window."""

    def __init__(
        self,
        master,
        on_window_picked: Callable[[WindowInfo], None],
        own_hwnd_getter: Callable[[], int | None] | None = None,
        **kwargs,
    ) -> None:
        kwargs.setdefault("text", "\u2295")  # ⊕
        kwargs.setdefault("width", 36)
        kwargs.setdefault("height", 28)
        super().__init__(master, **kwargs)

        self._on_window_picked = on_window_picked
        self._own_hwnd_getter = own_hwnd_getter
        self._picking = False
        self._highlight: _HighlightOverlay | None = None
        self._last_hwnd: int | None = None

        if not _WIN32_OK:
            self.configure(state="disabled")
            return

        self.bind("<ButtonPress-1>", self._on_press, add=True)
        self.bind("<B1-Motion>", self._on_motion, add=True)
        self.bind("<ButtonRelease-1>", self._on_release, add=True)

    # -- event handlers -------------------------------------------------------

    def _on_press(self, event: tk.Event) -> None:
        self._picking = True
        self._last_hwnd = None
        root = self.winfo_toplevel()
        self._highlight = _HighlightOverlay(root)
        root.configure(cursor="crosshair")

    def _on_motion(self, event: tk.Event) -> None:
        if not self._picking:
            return
        # Screen coordinates
        sx = self.winfo_rootx() + event.x
        sy = self.winfo_rooty() + event.y
        hwnd = win32gui.WindowFromPoint((sx, sy))
        if hwnd:
            hwnd = win32gui.GetAncestor(hwnd, GA_ROOT)

        # Skip own window
        own = self._own_hwnd_getter() if self._own_hwnd_getter else None
        if hwnd == own:
            hwnd = None

        if hwnd and hwnd != self._last_hwnd:
            try:
                rect = win32gui.GetWindowRect(hwnd)
                left, top, right, bottom = rect
                self._highlight.show(left, top, right - left, bottom - top)
            except Exception:
                self._highlight.hide()
            self._last_hwnd = hwnd
        elif not hwnd:
            if self._highlight:
                self._highlight.hide()
            self._last_hwnd = None

    def _on_release(self, event: tk.Event) -> None:
        if not self._picking:
            return
        self._picking = False
        root = self.winfo_toplevel()
        root.configure(cursor="")
        if self._highlight:
            self._highlight.hide()
            self._highlight.destroy()
            self._highlight = None

        if self._last_hwnd:
            info = _hwnd_to_window_info(self._last_hwnd)
            if info is not None:
                self._on_window_picked(info)
        self._last_hwnd = None
