from __future__ import annotations

import json
import platform
from pathlib import Path


class SettingsStore:
    def __init__(self, path: Path | None = None) -> None:
        self._path = path or self.default_path()

    @property
    def path(self) -> Path:
        return self._path

    @staticmethod
    def default_path() -> Path:
        system = platform.system()
        if system == "Darwin":
            return Path.home() / "Library" / "Application Support" / "StepSync" / "settings.json"
        if system == "Windows":
            return Path.home() / "AppData" / "Roaming" / "StepSync" / "settings.json"
        return Path.home() / ".config" / "stepsync" / "settings.json"

    def load(self) -> dict[str, object]:
        if not self._path.exists():
            return {}
        try:
            payload = json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        if not isinstance(payload, dict):
            return {}
        return payload

    def save(self, settings: dict[str, object]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(settings, indent=2), encoding="utf-8")
