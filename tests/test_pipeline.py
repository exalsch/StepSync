from pathlib import Path
from unittest.mock import patch

from stepsync.models import SessionMetadata, SessionPaths, TranscriptSegment
from stepsync.pipeline import ProcessingPipeline


def test_pipeline_deletes_audio_file_after_successful_processing(tmp_path: Path) -> None:
    audio_file = tmp_path / "audio.wav"
    audio_file.write_bytes(b"fake audio")
    paths = SessionPaths(
        root=tmp_path,
        screenshots_dir=tmp_path,
        audio_file=audio_file,
        metadata_file=tmp_path / "metadata.json",
        transcript_file=tmp_path / "transcript.json",
        instructions_markdown_file=tmp_path / "instructions.md",
        instructions_json_file=tmp_path / "instructions.json",
    )
    metadata = SessionMetadata(
        session_name="session_20260314_160000",
        created_at_iso="2026-03-14T16:00:00",
        base_directory=str(tmp_path),
        audio_file="audio.wav",
        documentation_overview="Create a concise how-to manual.",
        transcription_model="base",
        screenshots=[],
    )
    transcript_segments = [TranscriptSegment(start=0.0, end=1.0, text="Open the app.")]

    with (
        patch("stepsync.pipeline.FasterWhisperTranscriber.transcribe", return_value=transcript_segments),
        patch("stepsync.pipeline.write_instructions_package"),
    ):
        output_path = ProcessingPipeline().run(paths, metadata)

    assert output_path == paths.instructions_markdown_file
    assert not audio_file.exists()
