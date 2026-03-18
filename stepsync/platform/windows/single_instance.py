"""Windows single-instance manager using a Named Pipe."""
from __future__ import annotations

import threading

from stepsync.platform.base import BaseSingleInstance

try:
    import win32pipe
    import win32file
    import win32event
    import pywintypes
    _WIN32_AVAILABLE = True
except ImportError:
    _WIN32_AVAILABLE = False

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
        self._cancel_event = None  # win32 event to unblock ConnectNamedPipe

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
        if self.notify_existing_instance():
            raise RuntimeError("Another StepSync instance is already running.")

        self._cancel_event = win32event.CreateEvent(None, True, False, None)
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._serve, args=(on_show_requested,), daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        # Signal the overlapped event to unblock ConnectNamedPipe
        if self._cancel_event is not None:
            try:
                win32event.SetEvent(self._cancel_event)
            except Exception:  # noqa: BLE001
                pass
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        if self._cancel_event is not None:
            try:
                win32file.CloseHandle(self._cancel_event)
            except Exception:  # noqa: BLE001
                pass
            self._cancel_event = None

    def _serve(self, on_show_requested: callable) -> None:
        while not self._stop_event.is_set():
            try:
                pipe = win32pipe.CreateNamedPipe(
                    self._pipe_name,
                    win32pipe.PIPE_ACCESS_INBOUND | win32file.FILE_FLAG_OVERLAPPED,
                    win32pipe.PIPE_TYPE_BYTE | win32pipe.PIPE_READMODE_BYTE | win32pipe.PIPE_WAIT,
                    1,
                    _PIPE_BUFFER,
                    _PIPE_BUFFER,
                    0,
                    None,
                )

                # Use overlapped ConnectNamedPipe so we can cancel via event
                overlapped = pywintypes.OVERLAPPED()
                overlapped.hEvent = win32event.CreateEvent(None, True, False, None)

                try:
                    win32pipe.ConnectNamedPipe(pipe, overlapped)
                except pywintypes.error:
                    pass

                # Wait for either a client connection or the cancel signal
                result = win32event.WaitForMultipleObjects(
                    [overlapped.hEvent, self._cancel_event],
                    False,  # wait for ANY
                    1000,   # 1 second timeout for periodic stop check
                )

                if result == win32event.WAIT_TIMEOUT:
                    win32file.CloseHandle(overlapped.hEvent)
                    win32file.CloseHandle(pipe)
                    continue

                if result != win32event.WAIT_OBJECT_0:
                    # Cancel event or error — exit
                    win32file.CloseHandle(overlapped.hEvent)
                    win32file.CloseHandle(pipe)
                    break

                win32file.CloseHandle(overlapped.hEvent)

                try:
                    _, data = win32file.ReadFile(pipe, _PIPE_BUFFER)
                    if data.rstrip(b"\x00") == b"show":
                        on_show_requested()
                except pywintypes.error:
                    pass
                finally:
                    win32file.CloseHandle(pipe)
            except pywintypes.error:
                if self._stop_event.is_set():
                    break
