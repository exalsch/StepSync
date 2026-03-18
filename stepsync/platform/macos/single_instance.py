"""macOS single-instance manager — thin wrapper around the existing implementation."""
from __future__ import annotations

from stepsync.platform.base import BaseSingleInstance
from stepsync.single_instance import SingleInstanceManager as _Impl


class MacOSSingleInstance(BaseSingleInstance):
    def __init__(self, app_name: str = "stepsync") -> None:
        self._impl = _Impl(app_name=app_name)

    def notify_existing_instance(self) -> bool:
        return self._impl.notify_existing_instance()

    def start(self, on_show_requested: callable) -> None:
        self._impl.start(on_show_requested)

    def stop(self) -> None:
        self._impl.stop()
