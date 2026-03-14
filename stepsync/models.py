from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path


@dataclass(slots=True)
class ScreenshotRecord:
    filename: str
    relative_path: str
    captured_at_iso: str
    elapsed_ms: int

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(slots=True)
class TranscriptSegment:
    start: float
    end: float
    text: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(slots=True)
class SessionPaths:
    root: Path
    screenshots_dir: Path
    audio_file: Path
    metadata_file: Path
    transcript_file: Path
    instructions_markdown_file: Path
    instructions_json_file: Path


@dataclass(slots=True)
class SessionMetadata:
    session_name: str
    created_at_iso: str
    base_directory: str
    audio_file: str
    documentation_overview: str
    transcription_model: str
    screenshots: list[ScreenshotRecord] = field(default_factory=list)

    def to_dict(self) -> dict:
        data = asdict(self)
        data["screenshots"] = [record.to_dict() for record in self.screenshots]
        return data


def default_session_name(now: datetime | None = None) -> str:
    current = now or datetime.now()
    return current.strftime("session_%Y%m%d_%H%M%S")
