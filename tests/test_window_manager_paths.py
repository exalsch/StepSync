from pathlib import Path

from stepsync.capture.window_target import MacOSWindowManager


def test_window_manager_points_to_source_helper_in_dev_mode() -> None:
    manager = MacOSWindowManager()

    assert manager._source_path == Path.cwd() / "stepsync" / "native" / "macos_window_helper.swift"
    assert manager._binary_path == Path.home() / "Library" / "Caches" / "StepSync" / "macos_window_helper"
