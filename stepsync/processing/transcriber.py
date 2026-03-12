from __future__ import annotations

import json
from pathlib import Path

from stepsync.models import TranscriptSegment


class FasterWhisperTranscriber:
    def __init__(self, model_size: str = "base", logger: callable | None = None) -> None:
        self._model_size = model_size
        self._logger = logger or (lambda message: None)

    def transcribe(self, audio_path: Path, output_path: Path) -> list[TranscriptSegment]:
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError(
                "Transcription dependency is missing. Install faster-whisper."
            ) from exc

        self._logger(f"Loading Faster-Whisper model: {self._model_size}")
        model = WhisperModel(self._model_size)
        segments, info = model.transcribe(str(audio_path), beam_size=5, vad_filter=True)

        transcript_segments = [
            TranscriptSegment(start=segment.start, end=segment.end, text=segment.text.strip())
            for segment in segments
            if segment.text.strip()
        ]
        payload = {
            "language": info.language,
            "language_probability": info.language_probability,
            "segments": [segment.to_dict() for segment in transcript_segments],
        }
        output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        self._logger(f"Transcript saved: {output_path.name}")
        return transcript_segments
