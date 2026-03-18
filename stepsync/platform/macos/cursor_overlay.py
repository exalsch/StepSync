"""macOS cursor overlay — thin wrapper around the existing CursorHighlightOverlay."""
from __future__ import annotations

from stepsync.platform.base import BaseCursorOverlay
from stepsync.ui.cursor_overlay import CursorHighlightOverlay as _Impl


class MacOSCursorOverlay(BaseCursorOverlay):
    def __init__(self, logger=None, diameter: float = 54.0) -> None:
        self._impl = _Impl(logger=logger, diameter=diameter)

    @staticmethod
    def is_supported() -> bool:
        return _Impl.is_supported()

    def show(self) -> None:
        self._impl.show()

    def hide(self) -> None:
        self._impl.hide()

    def update_position(self) -> None:
        self._impl.update_position()
