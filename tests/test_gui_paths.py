from pathlib import Path

from stepsync.gui import StepSyncApp


def test_default_sessions_directory_uses_repo_sessions_in_dev_mode() -> None:
    assert StepSyncApp._default_sessions_directory() == Path.cwd() / "sessions"
