from stepsync.ui.cursor_overlay import CursorHighlightOverlay


def test_cursor_overlay_frame_is_centered_on_cursor() -> None:
    assert CursorHighlightOverlay.frame_for_cursor(100.0, 200.0, 54.0) == (73.0, 173.0, 54.0, 54.0)
