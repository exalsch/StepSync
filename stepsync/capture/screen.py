from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path
from threading import Event, Thread

from stepsync.models import ScreenshotRecord


class ScreenCapturer:
    def __init__(
        self,
        logger=None,
        capture_callback=None,
    ) -> None:
        self._logger = logger or (lambda message: None)
        self._capture_callback = capture_callback or (lambda record: None)
        self._stop_event = Event()
        self._thread: Thread | None = None

    def start(self, screenshots_dir: Path, interval_seconds: float, session_started_monotonic: float) -> None:
        if self._thread and self._thread.is_alive():
            raise RuntimeError("Screenshot capture is already in progress.")

        self._ensure_dependencies()
        self._stop_event.clear()
        self._thread = Thread(
            target=self._worker,
            args=(screenshots_dir, interval_seconds, session_started_monotonic),
            daemon=True,
        )
        self._thread.start()
        self._logger("Screenshot capture started.")

    def stop(self, timeout: float = 5.0) -> None:
        if not self._thread:
            return

        self._stop_event.set()
        self._thread.join(timeout=timeout)
        if self._thread.is_alive():
            raise TimeoutError("Screenshot capture did not stop cleanly.")
        self._thread = None
        self._logger("Screenshot capture stopped.")

    def _ensure_dependencies(self) -> None:
        try:
            import mss  # noqa: F401
            import mss.tools  # noqa: F401
        except ImportError as exc:
            raise RuntimeError("Screenshot dependency is missing. Install mss.") from exc

    def _worker(self, screenshots_dir: Path, interval_seconds: float, session_started_monotonic: float) -> None:
        import mss
        import mss.tools

        with mss.mss() as sct:
            primary_monitor = sct.monitors[1]
            next_capture_at = time.monotonic()
            while not self._stop_event.is_set():
                now = time.monotonic()
                if now >= next_capture_at:
                    captured_at = datetime.now()
                    elapsed_ms = int((now - session_started_monotonic) * 1000)
                    filename = f"{elapsed_ms:010d}.png"
                    output_path = screenshots_dir / filename
                    shot = sct.grab(primary_monitor)
                    mss.tools.to_png(shot.rgb, shot.size, output=str(output_path))
                    record = ScreenshotRecord(
                        filename=filename,
                        relative_path=f"screenshots/{filename}",
                        captured_at_iso=captured_at.isoformat(timespec="milliseconds"),
                        elapsed_ms=elapsed_ms,
                    )
                    self._capture_callback(record)
                    self._logger(f"Screenshot captured: {filename}")
                    next_capture_at = now + interval_seconds
                time.sleep(0.1)
