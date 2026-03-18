"""macOS window manager — thin wrapper around the existing MacOSWindowManager."""
from __future__ import annotations

from pathlib import Path

from stepsync.capture.window_target import MacOSWindowManager as _Impl
from stepsync.platform.base import BaseWindowManager, WindowInfo as BaseWindowInfo


def _to_base(w) -> BaseWindowInfo:
    return BaseWindowInfo(
        window_id=w.window_id,
        owner_name=w.owner_name,
        title=w.title,
        bundle_identifier=w.bundle_identifier,
        left=w.left,
        top=w.top,
        width=w.width,
        height=w.height,
    )


class MacOSWindowManager(BaseWindowManager):
    def __init__(self, logger=None) -> None:
        self._impl = _Impl(logger=logger)

    @staticmethod
    def is_supported() -> bool:
        return _Impl.is_supported()

    def list_windows(self) -> list[BaseWindowInfo]:
        return [_to_base(w) for w in self._impl.list_windows()]

    def has_screen_recording_permission(self) -> bool:
        return self._impl.has_screen_recording_permission()

    def request_screen_recording_permission(self) -> bool:
        return self._impl.request_screen_recording_permission()

    def capture_window(self, window_id: int, output_path: Path) -> None:
        self._impl.capture_window(window_id, output_path)

    def get_window(self, window_id: int) -> BaseWindowInfo | None:
        w = self._impl.get_window(window_id)
        return _to_base(w) if w is not None else None
