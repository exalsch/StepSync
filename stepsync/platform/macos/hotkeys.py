"""macOS global hotkey listener using AppKit NSEvent monitors."""
from __future__ import annotations

import time

from stepsync.platform.base import BaseHotkeyListener

try:
    import AppKit
except ModuleNotFoundError:
    AppKit = None


class MacOSHotkeyListener(BaseHotkeyListener):
    """Listens for Shift key presses globally via AppKit and calls a callback."""

    _DEBOUNCE_SECONDS = 0.2

    def __init__(self) -> None:
        self._global_monitor = None
        self._local_monitor = None
        self._on_shift_capture: callable | None = None
        self._last_trigger_at: float = 0.0

    @staticmethod
    def is_supported() -> bool:
        return AppKit is not None

    def start(self, on_shift_capture: callable) -> None:
        if not self.is_supported():
            return
        self._on_shift_capture = on_shift_capture
        mask = AppKit.NSEventMaskKeyDown | AppKit.NSEventMaskFlagsChanged
        self._global_monitor = AppKit.NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
            mask, self._handle_event
        )
        self._local_monitor = AppKit.NSEvent.addLocalMonitorForEventsMatchingMask_handler_(
            mask, self._handle_local_event
        )

    def stop(self) -> None:
        if AppKit is None:
            return
        if self._global_monitor is not None:
            try:
                AppKit.NSEvent.removeMonitor_(self._global_monitor)
            except Exception:  # noqa: BLE001
                pass
            self._global_monitor = None
        if self._local_monitor is not None:
            try:
                AppKit.NSEvent.removeMonitor_(self._local_monitor)
            except Exception:  # noqa: BLE001
                pass
            self._local_monitor = None

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _handle_event(self, event) -> None:
        self._process(event)

    def _handle_local_event(self, event):
        self._process(event)
        return event

    def _process(self, event) -> None:
        if self._on_shift_capture is None:
            return
        event_type = int(event.type())
        if event_type != int(AppKit.NSEventTypeFlagsChanged):
            return
        if int(event.keyCode()) not in {56, 60}:  # left/right Shift
            return
        if not bool(int(event.modifierFlags()) & int(AppKit.NSEventModifierFlagShift)):
            return
        now = time.monotonic()
        if now - self._last_trigger_at < self._DEBOUNCE_SECONDS:
            return
        self._last_trigger_at = now
        self._on_shift_capture()
