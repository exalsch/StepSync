from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path
from threading import Event, Thread

from stepsync.models import ScreenshotRecord
from stepsync.capture.window_target import WindowInfo


class ScreenCapturer:
    def __init__(
        self,
        logger=None,
        capture_callback=None,
    ) -> None:
        self._logger = logger or (lambda message: None)
        self._capture_callback = capture_callback or (lambda record: None)
        self._stop_event = Event()
        self._manual_capture_event = Event()
        self._thread: Thread | None = None

    def start(
        self,
        screenshots_dir: Path,
        interval_seconds: float,
        session_started_monotonic: float,
        initial_delay_seconds: float = 0.0,
        target_window: WindowInfo | None = None,
    ) -> None:
        if self._thread and self._thread.is_alive():
            raise RuntimeError("Screenshot capture is already in progress.")

        self._ensure_dependencies()
        self._stop_event.clear()
        self._manual_capture_event.clear()
        self._thread = Thread(
            target=self._worker,
            args=(screenshots_dir, interval_seconds, session_started_monotonic, initial_delay_seconds, target_window),
            daemon=True,
        )
        self._thread.start()
        self._logger("Screenshot capture started.")

    def request_capture(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            raise RuntimeError("Screenshot capture is not running.")
        self._manual_capture_event.set()

    def capture_primary_screen_image(self, include_cursor_marker: bool = True):
        self._ensure_dependencies()
        import mss
        from PIL import Image

        with mss.mss() as sct:
            # monitors[0] is the virtual screen spanning all monitors
            virtual_screen = sct.monitors[0]
            shot = sct.grab(virtual_screen)
            image = Image.frombytes("RGB", shot.size, shot.rgb)
            if include_cursor_marker:
                self._draw_cursor_marker(
                    image=image,
                    region_left=virtual_screen["left"],
                    region_top=virtual_screen["top"],
                    region_width=shot.size.width,
                    region_height=shot.size.height,
                )
            return image, virtual_screen

    def save_image_capture(
        self,
        image,
        screenshots_dir: Path,
        session_started_monotonic: float,
        captured_at: datetime | None = None,
    ) -> ScreenshotRecord:
        captured_at_value = captured_at or datetime.now()
        elapsed_ms = int((time.monotonic() - session_started_monotonic) * 1000)
        filename = f"{elapsed_ms:010d}.png"
        output_path = screenshots_dir / filename
        image.save(output_path)
        record = ScreenshotRecord(
            filename=filename,
            relative_path=filename,
            captured_at_iso=captured_at_value.isoformat(timespec="milliseconds"),
            elapsed_ms=elapsed_ms,
        )
        self._capture_callback(record)
        self._logger(f"Screenshot captured: {filename}")
        return record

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
            from PIL import Image, ImageDraw  # noqa: F401
            from pynput import mouse  # noqa: F401
        except ImportError as exc:
            raise RuntimeError("Screenshot dependencies are missing. Install mss, pillow, and pynput.") from exc

    def _worker(
        self,
        screenshots_dir: Path,
        interval_seconds: float,
        session_started_monotonic: float,
        initial_delay_seconds: float,
        target_window: WindowInfo | None,
    ) -> None:
        if target_window is None:
            self._capture_full_screen(
                screenshots_dir,
                interval_seconds,
                session_started_monotonic,
                initial_delay_seconds,
            )
            return

        self._capture_target_window(
            screenshots_dir,
            interval_seconds,
            session_started_monotonic,
            initial_delay_seconds,
            target_window,
        )

    def _capture_full_screen(
        self,
        screenshots_dir: Path,
        interval_seconds: float,
        session_started_monotonic: float,
        initial_delay_seconds: float,
    ) -> None:
        import mss

        with mss.mss() as sct:
            primary_monitor = sct.monitors[1]
            next_capture_at = self._next_capture_deadline(interval_seconds, initial_delay_seconds)
            while not self._stop_event.is_set():
                now = time.monotonic()
                if self._should_capture(now, next_capture_at):
                    captured_at = datetime.now()
                    elapsed_ms = int((now - session_started_monotonic) * 1000)
                    filename = f"{elapsed_ms:010d}.png"
                    output_path = screenshots_dir / filename
                    shot = sct.grab(primary_monitor)
                    self._save_capture_with_cursor(
                        shot=shot,
                        output_path=output_path,
                        region_left=primary_monitor["left"],
                        region_top=primary_monitor["top"],
                    )
                    record = ScreenshotRecord(
                        filename=filename,
                        relative_path=filename,
                        captured_at_iso=captured_at.isoformat(timespec="milliseconds"),
                        elapsed_ms=elapsed_ms,
                    )
                    self._capture_callback(record)
                    self._logger(f"Screenshot captured: {filename}")
                    next_capture_at = self._next_capture_deadline(interval_seconds, 0.0, now=now)
                time.sleep(0.1)

    def _capture_target_window(
        self,
        screenshots_dir: Path,
        interval_seconds: float,
        session_started_monotonic: float,
        initial_delay_seconds: float,
        target_window: WindowInfo,
    ) -> None:
        from stepsync.capture.window_target import MacOSWindowManager

        manager = MacOSWindowManager(logger=self._logger)
        next_capture_at = self._next_capture_deadline(interval_seconds, initial_delay_seconds)
        self._logger(f"Capturing selected window: {target_window.display_name}")

        while not self._stop_event.is_set():
            now = time.monotonic()
            if self._should_capture(now, next_capture_at):
                captured_at = datetime.now()
                elapsed_ms = int((now - session_started_monotonic) * 1000)
                filename = f"{elapsed_ms:010d}.png"
                output_path = screenshots_dir / filename

                try:
                    current_window = manager.get_window(target_window.window_id)
                    if current_window is None:
                        self._logger("Window capture failed: the selected window is no longer available.")
                        next_capture_at = self._next_capture_deadline(interval_seconds, 0.0, now=now)
                        time.sleep(0.1)
                        continue

                    if current_window.width <= 0 or current_window.height <= 0:
                        self._logger("Window capture skipped: the selected window has no visible bounds.")
                        next_capture_at = self._next_capture_deadline(interval_seconds, 0.0, now=now)
                        time.sleep(0.1)
                        continue

                    manager.capture_window(current_window.window_id, output_path)
                    self._decorate_saved_capture_with_cursor(
                        image_path=output_path,
                        region_left=current_window.left,
                        region_top=current_window.top,
                        region_width=current_window.width,
                        region_height=current_window.height,
                    )
                except Exception as exc:  # noqa: BLE001
                    message = str(exc)
                    if "screen recording" in message.lower() or "not authorized" in message.lower():
                        self._logger(
                            "Window capture failed because macOS denied Screen Recording permission. "
                            "Grant permission in System Settings and try again."
                        )
                        break
                    self._logger(f"Window capture failed: {message}")
                    next_capture_at = self._next_capture_deadline(interval_seconds, 0.0, now=now)
                    time.sleep(0.1)
                    continue

                record = ScreenshotRecord(
                    filename=filename,
                    relative_path=filename,
                    captured_at_iso=captured_at.isoformat(timespec="milliseconds"),
                    elapsed_ms=elapsed_ms,
                )
                self._capture_callback(record)
                self._logger(f"Screenshot captured: {filename}")
                next_capture_at = self._next_capture_deadline(interval_seconds, 0.0, now=now)
            time.sleep(0.1)

    def _should_capture(self, now: float, next_capture_at: float) -> bool:
        if now >= next_capture_at:
            return True
        if self._manual_capture_event.is_set():
            self._manual_capture_event.clear()
            return True
        return False

    @staticmethod
    def _next_capture_deadline(
        interval_seconds: float,
        initial_delay_seconds: float,
        now: float | None = None,
    ) -> float:
        if interval_seconds <= 0:
            return float("inf")
        reference_time = time.monotonic() if now is None else now
        return reference_time + max(0.0, initial_delay_seconds)

    def _save_capture_with_cursor(
        self,
        shot,
        output_path: Path,
        region_left: int,
        region_top: int,
    ) -> None:
        from PIL import Image

        image = Image.frombytes("RGB", shot.size, shot.rgb)
        self._draw_cursor_marker(
            image=image,
            region_left=region_left,
            region_top=region_top,
            region_width=shot.size.width,
            region_height=shot.size.height,
        )
        image.save(output_path)

    def _decorate_saved_capture_with_cursor(
        self,
        image_path: Path,
        region_left: int,
        region_top: int,
        region_width: int,
        region_height: int,
    ) -> None:
        from PIL import Image

        image = Image.open(image_path)
        self._draw_cursor_marker(
            image=image,
            region_left=region_left,
            region_top=region_top,
            region_width=region_width,
            region_height=region_height,
        )
        image.save(image_path)

    def _draw_cursor_marker(
        self,
        image,
        region_left: int,
        region_top: int,
        region_width: int,
        region_height: int,
    ) -> None:
        from PIL import ImageDraw

        cursor_position = self._get_cursor_position()
        if cursor_position is None or region_width <= 0 or region_height <= 0:
            return

        cursor_x, cursor_y = cursor_position
        relative_x = cursor_x - region_left
        relative_y = cursor_y - region_top
        if not (0 <= relative_x < region_width and 0 <= relative_y < region_height):
            return

        scale_x = image.width / region_width
        scale_y = image.height / region_height
        image_x = relative_x * scale_x
        image_y = relative_y * scale_y
        radius_scale = max(scale_x, scale_y)

        draw = ImageDraw.Draw(image, "RGBA")
        outer_radius = max(24, int(round(24 * radius_scale)))
        inner_radius = max(8, int(round(8 * radius_scale)))
        outline_width = max(5, int(round(5 * radius_scale)))
        inner_outline_width = max(3, int(round(3 * radius_scale)))
        draw.ellipse(
            (
                image_x - outer_radius,
                image_y - outer_radius,
                image_x + outer_radius,
                image_y + outer_radius,
            ),
            outline=(255, 59, 48, 220),
            width=outline_width,
        )
        draw.ellipse(
            (
                image_x - inner_radius,
                image_y - inner_radius,
                image_x + inner_radius,
                image_y + inner_radius,
            ),
            fill=(255, 255, 255, 220),
            outline=(255, 59, 48, 255),
            width=inner_outline_width,
        )

    def _get_cursor_position(self) -> tuple[int, int] | None:
        try:
            from pynput import mouse

            controller = mouse.Controller()
            x, y = controller.position
            return int(x), int(y)
        except Exception as exc:  # noqa: BLE001
            self._logger(f"Could not determine cursor position: {exc}")
            return None
