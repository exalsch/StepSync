from __future__ import annotations

from pathlib import Path

from stepsync.models import SessionMetadata, SessionPaths
from stepsync.processing.handoff import write_instructions_package
from stepsync.processing.transcriber import FasterWhisperTranscriber


class ProcessingPipeline:
    def __init__(self, logger: callable | None = None) -> None:
        self._logger = logger or (lambda message: None)

    def run(self, paths: SessionPaths, metadata: SessionMetadata) -> Path:
        self._logger("Starting transcription.")
        transcriber = FasterWhisperTranscriber(
            model_size=metadata.transcription_model,
            logger=self._logger,
        )
        transcript_segments = transcriber.transcribe(paths.audio_file, paths.transcript_file)
        write_instructions_package(
            metadata=metadata,
            transcript_segments=transcript_segments,
            markdown_output_path=paths.instructions_markdown_file,
            json_output_path=paths.instructions_json_file,
            logger=self._logger,
        )
        self._cleanup_audio_file(paths.audio_file)
        return paths.instructions_markdown_file

    def _cleanup_audio_file(self, audio_file: Path) -> None:
        try:
            audio_file.unlink(missing_ok=True)
        except OSError as exc:
            self._logger(f"Could not delete audio file after processing: {exc}")
            return
        self._logger(f"Audio file deleted after processing: {audio_file.name}")
