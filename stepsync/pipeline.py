from __future__ import annotations

from pathlib import Path

from stepsync.models import SessionMetadata, SessionPaths
from stepsync.processing.synthesizer import synthesize_manual
from stepsync.processing.transcriber import FasterWhisperTranscriber


class ProcessingPipeline:
    def __init__(self, logger: callable | None = None, model_size: str = "base") -> None:
        self._logger = logger or (lambda message: None)
        self._transcriber = FasterWhisperTranscriber(model_size=model_size, logger=self._logger)

    def run(self, paths: SessionPaths, metadata: SessionMetadata) -> Path:
        self._logger("Starting transcription.")
        transcript_segments = self._transcriber.transcribe(paths.audio_file, paths.transcript_file)
        self._logger("Starting manual synthesis.")
        synthesize_manual(
            session_name=metadata.session_name,
            transcript_segments=transcript_segments,
            screenshots=metadata.screenshots,
            output_path=paths.manual_file,
            logger=self._logger,
        )
        return paths.manual_file
