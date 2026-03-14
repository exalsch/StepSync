from collections import namedtuple
from pathlib import Path

from PIL import Image

from stepsync.capture.screen import ScreenCapturer


Size = namedtuple("Size", ["width", "height"])


class StubShot:
    def __init__(self, width: int, height: int, rgb: bytes) -> None:
        self.size = Size(width, height)
        self.rgb = rgb


def test_manual_capture_request_is_consumed() -> None:
    capturer = ScreenCapturer()

    capturer._thread = object()  # type: ignore[assignment]
    capturer._manual_capture_event.set()

    assert capturer._should_capture(now=0.0, next_capture_at=5.0) is True
    assert capturer._manual_capture_event.is_set() is False
    assert capturer._should_capture(now=1.0, next_capture_at=5.0) is False


def test_next_capture_deadline_is_infinite_when_interval_is_disabled() -> None:
    assert ScreenCapturer._next_capture_deadline(interval_seconds=0.0, initial_delay_seconds=2.0) == float("inf")


def test_save_capture_with_cursor_draws_visible_marker(tmp_path: Path) -> None:
    capturer = ScreenCapturer()
    capturer._get_cursor_position = lambda: (20, 20)  # type: ignore[method-assign]
    shot = StubShot(width=40, height=40, rgb=bytes([0, 0, 0] * 40 * 40))
    output_path = tmp_path / "capture.png"

    capturer._save_capture_with_cursor(
        shot=shot,
        output_path=output_path,
        region_left=0,
        region_top=0,
    )

    image = Image.open(output_path)
    assert image.getpixel((20, 20)) != (0, 0, 0)


def test_draw_cursor_marker_scales_for_retina_window_capture() -> None:
    capturer = ScreenCapturer()
    capturer._get_cursor_position = lambda: (20, 20)  # type: ignore[method-assign]
    image = Image.new("RGB", (80, 80), color=(0, 0, 0))

    capturer._draw_cursor_marker(
        image=image,
        region_left=0,
        region_top=0,
        region_width=40,
        region_height=40,
    )

    assert image.getpixel((40, 40)) != (0, 0, 0)
