"""Windows global hotkey listener using pynput (already a project dependency)."""
from __future__ import annotations

import time

from stepsync.platform.base import BaseHotkeyListener

try:
    from pynput import keyboard as _kb
    _PYNPUT_AVAILABLE = True
except ImportError:
    _PYNPUT_AVAILABLE = False


class WindowsHotkeyListener(BaseHotkeyListener):
    """Triggers *on_shift_capture* when either Shift key is pressed."""

    _DEBOUNCE_SECONDS = 0.2

    def __init__(self) -> None:
        self._listener = None
        self._on_shift_capture: callable | None = None
        self._last_trigger_at: float = 0.0

    @staticmethod
    def is_supported() -> bool:
        return _PYNPUT_AVAILABLE

    def start(self, on_shift_capture: callable) -> None:
        if not self.is_supported():
            return
        self._on_shift_capture = on_shift_capture
        self._listener = _kb.Listener(on_press=self._on_press)
        self._listener.start()

    def stop(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener = None

    def _on_press(self, key) -> None:
        if self._on_shift_capture is None:
            return
        if key not in (_kb.Key.shift, _kb.Key.shift_r, _kb.Key.shift_l):
            return
        now = time.monotonic()
        if now - self._last_trigger_at < self._DEBOUNCE_SECONDS:
            return
        self._last_trigger_at = now
        self._on_shift_capture()
