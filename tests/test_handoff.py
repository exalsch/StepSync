import json
from pathlib import Path

from stepsync.models import ScreenshotRecord, SessionMetadata, TranscriptSegment
from stepsync.processing.handoff import write_instructions_package


def test_instructions_package_contains_timeline_and_screenshots(tmp_path: Path) -> None:
    metadata = SessionMetadata(
        session_name="session_20260313_140000",
        created_at_iso="2026-03-13T14:00:00",
        base_directory=str(tmp_path),
        audio_file="audio.wav",
        documentation_overview="Document the onboarding flow for a new employee.",
        transcription_model="large-v3",
        screenshots=[
            ScreenshotRecord(
                filename="0000001000.png",
                relative_path="0000001000.png",
                captured_at_iso="2026-03-13T14:00:01.000",
                elapsed_ms=1000,
            )
        ],
    )
    transcript_segments = [
        TranscriptSegment(start=0.8, end=1.6, text="Open the onboarding page.")
    ]

    markdown_path = tmp_path / "instructions.md"
    json_path = tmp_path / "instructions.json"

    write_instructions_package(
        metadata=metadata,
        transcript_segments=transcript_segments,
        markdown_output_path=markdown_path,
        json_output_path=json_path,
    )

    markdown_text = markdown_path.read_text(encoding="utf-8")
    payload = json.loads(json_path.read_text(encoding="utf-8"))

    assert "Recommended Prompt" in markdown_text
    assert "Open the onboarding page." in markdown_text
    assert payload["instruction_timeline"][0]["type"] == "transcript"
    assert payload["instruction_timeline"][1]["type"] == "screenshot"
    assert payload["instruction_timeline"][1]["relative_path"] == "0000001000.png"
    assert sum(1 for item in payload["instruction_timeline"] if item["type"] == "screenshot") == 1
    assert payload["transcription_model"] == "large-v3"
