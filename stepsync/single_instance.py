from __future__ import annotations

import socket
import tempfile
from pathlib import Path
from threading import Event, Thread


class SingleInstanceManager:
    def __init__(self, app_name: str = "stepsync") -> None:
        self._socket_path = Path(tempfile.gettempdir()) / f"{app_name}.sock"
        self._server_socket: socket.socket | None = None
        self._stop_event = Event()
        self._thread: Thread | None = None

    @property
    def socket_path(self) -> Path:
        return self._socket_path

    def notify_existing_instance(self) -> bool:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
                client.connect(str(self._socket_path))
                client.sendall(b"show")
            return True
        except OSError:
            return False

    def start(self, on_show_requested: callable) -> None:
        self._cleanup_stale_socket()
        server_socket = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server_socket.bind(str(self._socket_path))
        server_socket.listen(1)
        server_socket.settimeout(0.25)
        self._server_socket = server_socket
        self._stop_event.clear()
        self._thread = Thread(target=self._serve, args=(on_show_requested,), daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._server_socket is not None:
            try:
                self._server_socket.close()
            except OSError:
                pass
            self._server_socket = None
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        try:
            self._socket_path.unlink()
        except FileNotFoundError:
            pass
        except OSError:
            pass

    def _serve(self, on_show_requested: callable) -> None:
        if self._server_socket is None:
            return
        while not self._stop_event.is_set():
            try:
                client, _address = self._server_socket.accept()
            except TimeoutError:
                continue
            except OSError:
                break
            with client:
                try:
                    payload = client.recv(32)
                except OSError:
                    continue
            if payload == b"show":
                on_show_requested()

    def _cleanup_stale_socket(self) -> None:
        if not self._socket_path.exists():
            return
        if self.notify_existing_instance():
            raise RuntimeError("Another StepSync instance is already running.")
        try:
            self._socket_path.unlink()
        except OSError as exc:
            raise RuntimeError(f"Could not prepare the StepSync instance socket: {exc}") from exc
