"""Windows window manager using pywin32 + mss for enumeration and capture."""
from __future__ import annotations

import platform
from pathlib import Path

from stepsync.platform.base import BaseWindowManager, WindowInfo

try:
    import win32gui
    import win32process
    import win32con
    import psutil
    _WIN32_AVAILABLE = True
except ImportError:
    _WIN32_AVAILABLE = False

try:
    import mss
    _MSS_AVAILABLE = True
except ImportError:
    _MSS_AVAILABLE = False


class WindowsWindowManager(BaseWindowManager):
    def __init__(self, logger=None) -> None:
        self._logger = logger or (lambda _msg: None)

    @staticmethod
    def is_supported() -> bool:
        return platform.system() == "Windows" and _WIN32_AVAILABLE

    def list_windows(self) -> list[WindowInfo]:
        if not self.is_supported():
            return []
        windows: list[WindowInfo] = []

        def _enum_callback(hwnd, _extra):
            if not win32gui.IsWindowVisible(hwnd):
                return
            title = win32gui.GetWindowText(hwnd)
            if not title:
                return
            try:
                rect = win32gui.GetWindowRect(hwnd)
                left, top, right, bottom = rect
                width = right - left
                height = bottom - top
                if width <= 0 or height <= 0:
                    return
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                try:
                    proc = psutil.Process(pid)
                    owner_name = proc.name()
                    exe_path = proc.exe()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    owner_name = "Unknown"
                    exe_path = ""
                windows.append(WindowInfo(
                    window_id=hwnd,
                    owner_name=owner_name,
                    title=title,
                    bundle_identifier=exe_path,
                    left=left,
                    top=top,
                    width=width,
                    height=height,
                ))
            except Exception:  # noqa: BLE001
                pass

        win32gui.EnumWindows(_enum_callback, None)
        return sorted(windows, key=lambda w: (w.owner_name.lower(), w.title.lower(), w.window_id))

    def has_screen_recording_permission(self) -> bool:
        # Windows does not require an explicit screen-recording permission grant.
        return True

    def request_screen_recording_permission(self) -> bool:
        return True

    def capture_window(self, window_id: int, output_path: Path) -> None:
        if not _MSS_AVAILABLE:
            raise RuntimeError("mss is required for screen capture on Windows. Run: pip install mss")
        if not _WIN32_AVAILABLE:
            raise RuntimeError("pywin32 is required for window capture on Windows.")

        rect = win32gui.GetWindowRect(window_id)
        left, top, right, bottom = rect
        monitor = {"left": left, "top": top, "width": right - left, "height": bottom - top}

        with mss.mss() as sct:
            screenshot = sct.grab(monitor)
            from PIL import Image
            img = Image.frombytes("RGB", screenshot.size, screenshot.bgra, "raw", "BGRX")
            img.save(str(output_path), "PNG")

        if not output_path.exists():
            raise RuntimeError("Failed to capture the selected window.")

    def get_window(self, window_id: int) -> WindowInfo | None:
        for window in self.list_windows():
            if window.window_id == window_id:
                return window
        return None

    def get_window_at_point(self, x: int, y: int) -> WindowInfo | None:
        if not self.is_supported():
            return None
        hwnd = win32gui.WindowFromPoint((x, y))
        if not hwnd:
            return None
        # Walk up to the top-level (root) window
        GA_ROOT = 2
        hwnd = win32gui.GetAncestor(hwnd, GA_ROOT)
        if not hwnd:
            return None
        return self.get_window(hwnd)
