"""Windows single-instance manager using a Named Pipe."""
from __future__ import annotations

import threading

from stepsync.platform.base import BaseSingleInstance

try:
    import win32pipe
    import win32file
    import pywintypes
    _WIN32_AVAILABLE = True
except ImportError:
    _WIN32_AVAILABLE = False

_PIPE_TIMEOUT_MS = 250
_PIPE_BUFFER = 512


def _pipe_name(app_name: str) -> str:
    return rf"\\.\pipe\{app_name}"


class WindowsSingleInstance(BaseSingleInstance):
    """Uses a Windows Named Pipe to enforce single-instance and signal 'show'."""

    def __init__(self, app_name: str = "stepsync") -> None:
        self._app_name = app_name
        self._pipe_name = _pipe_name(app_name)
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._pipe_handle = None

    def notify_existing_instance(self) -> bool:
        if not _WIN32_AVAILABLE:
            return False
        try:
            handle = win32file.CreateFile(
                self._pipe_name,
                win32file.GENERIC_WRITE,
                0,
                None,
                win32file.OPEN_EXISTING,
                0,
                None,
            )
            win32file.WriteFile(handle, b"show")
            win32file.CloseHandle(handle)
            return True
        except pywintypes.error:
            return False

    def start(self, on_show_requested: callable) -> None:
        if not _WIN32_AVAILABLE:
            return
        # Check if another instance is already running
        if self.notify_existing_instance():
            raise RuntimeError("Another StepSync instance is already running.")

        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._serve, args=(on_show_requested,), daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._pipe_handle is not None:
            try:
                win32file.CloseHandle(self._pipe_handle)
            except Exception:  # noqa: BLE001
                pass
            self._pipe_handle = None
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None

    def _serve(self, on_show_requested: callable) -> None:
        while not self._stop_event.is_set():
            try:
                pipe = win32pipe.CreateNamedPipe(
                    self._pipe_name,
                    win32pipe.PIPE_ACCESS_INBOUND,
                    win32pipe.PIPE_TYPE_BYTE | win32pipe.PIPE_READMODE_BYTE | win32pipe.PIPE_WAIT,
                    1,
                    _PIPE_BUFFER,
                    _PIPE_BUFFER,
                    _PIPE_TIMEOUT_MS,
                    None,
                )
                self._pipe_handle = pipe
                # Wait for a client; ConnectNamedPipe blocks until connected or error
                try:
                    win32pipe.ConnectNamedPipe(pipe, None)
                except pywintypes.error:
                    win32file.CloseHandle(pipe)
                    continue

                try:
                    _, data = win32file.ReadFile(pipe, _PIPE_BUFFER)
                    if data.rstrip(b"\x00") == b"show":
                        on_show_requested()
                except pywintypes.error:
                    pass
                finally:
                    win32file.CloseHandle(pipe)
                    self._pipe_handle = None
            except pywintypes.error:
                if self._stop_event.is_set():
                    break
