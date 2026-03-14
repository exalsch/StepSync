from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from threading import Lock

from stepsync.models import ScreenshotRecord, SessionMetadata, SessionPaths, default_session_name


class SessionManager:
    def __init__(self) -> None:
        self._lock = Lock()

    def create_session(
        self,
        base_directory: str | Path,
        documentation_overview: str,
        transcription_model: str,
    ) -> tuple[SessionPaths, SessionMetadata]:
        base_path = Path(base_directory).expanduser().resolve()
        base_path.mkdir(parents=True, exist_ok=True)

        session_root = base_path / default_session_name()
        session_root.mkdir(parents=True, exist_ok=False)

        paths = SessionPaths(
            root=session_root,
            screenshots_dir=session_root,
            audio_file=session_root / "audio.wav",
            metadata_file=session_root / "metadata.json",
            transcript_file=session_root / "transcript.json",
            instructions_markdown_file=session_root / "instructions.md",
            instructions_json_file=session_root / "instructions.json",
        )
        metadata = SessionMetadata(
            session_name=session_root.name,
            created_at_iso=datetime.now().isoformat(timespec="seconds"),
            base_directory=str(base_path),
            audio_file=paths.audio_file.name,
            documentation_overview=documentation_overview.strip(),
            transcription_model=transcription_model.strip(),
        )
        self.write_metadata(paths.metadata_file, metadata)
        return paths, metadata

    def append_screenshot(
        self,
        metadata_file: Path,
        metadata: SessionMetadata,
        record: ScreenshotRecord,
    ) -> SessionMetadata:
        with self._lock:
            updated = replace(metadata, screenshots=[*metadata.screenshots, record])
            self.write_metadata(metadata_file, updated)
            return updated

    def write_metadata(self, metadata_file: Path, metadata: SessionMetadata) -> None:
        metadata_file.write_text(json.dumps(metadata.to_dict(), indent=2), encoding="utf-8")
