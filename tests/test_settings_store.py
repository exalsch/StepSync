import json
from pathlib import Path

from stepsync.settings_store import SettingsStore


def test_settings_store_round_trip(tmp_path: Path) -> None:
    store = SettingsStore(tmp_path / "settings.json")
    payload = {
        "project_folder": "/tmp/stepsync",
        "capture_mode": "Selected Window",
        "hide_while_recording": True,
    }

    store.save(payload)

    assert store.load() == payload


def test_settings_store_returns_empty_dict_for_invalid_json(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("{broken", encoding="utf-8")
    store = SettingsStore(path)

    assert store.load() == {}


def test_settings_store_creates_parent_directory(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "config" / "settings.json"
    store = SettingsStore(path)

    store.save({"hide_while_recording": False})

    assert json.loads(path.read_text(encoding="utf-8")) == {"hide_while_recording": False}
