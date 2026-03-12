import json
from pathlib import Path

from stepsync.session import SessionManager


def test_create_session_initializes_expected_files(tmp_path: Path) -> None:
    manager = SessionManager()

    paths, metadata = manager.create_session(tmp_path, interval_seconds=5)

    assert paths.root.exists()
    assert paths.screenshots_dir.exists()
    assert paths.metadata_file.exists()
    payload = json.loads(paths.metadata_file.read_text(encoding="utf-8"))
    assert payload["session_name"] == metadata.session_name
    assert payload["audio_file"] == "audio.wav"
    assert payload["screenshot_interval_seconds"] == 5
    assert payload["screenshots"] == []
