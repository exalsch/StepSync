from __future__ import annotations

import json
import platform
from pathlib import Path
from threading import Lock

from stepsync.models import TranscriptSegment


TRANSCRIPTION_MODELS: tuple[tuple[str, str], ...] = (
    ("tiny", "Tiny - fastest, lowest accuracy"),
    ("base", "Base - balanced default"),
    ("small", "Small - better accuracy"),
    ("medium", "Medium - strong accuracy"),
    ("large-v3", "Large v3 - best accuracy"),
    ("distil-large-v3", "Distil Large v3 - high accuracy, faster"),
)


def transcription_model_ids() -> list[str]:
    return [model_id for model_id, _label in TRANSCRIPTION_MODELS]


def transcription_model_label(model_id: str) -> str:
    for candidate_id, label in TRANSCRIPTION_MODELS:
        if candidate_id == model_id:
            return label
    return model_id


def default_model_cache_dir() -> Path:
    if platform.system() == "Darwin":
        return Path.home() / "Library" / "Caches" / "StepSync" / "models"
    return Path.home() / ".cache" / "stepsync" / "models"


def download_transcription_model(model_size: str, logger: callable | None = None) -> Path:
    try:
        from faster_whisper.utils import download_model
    except ImportError as exc:
        raise RuntimeError(
            "Transcription dependency is missing. Install faster-whisper."
        ) from exc

    cache_dir = default_model_cache_dir()
    cache_dir.mkdir(parents=True, exist_ok=True)
    active_logger = logger or (lambda _message: None)
    active_logger(f"Downloading Faster-Whisper model: {model_size}")
    model_path = download_model(model_size, output_dir=str(cache_dir), cache_dir=str(cache_dir))
    resolved_path = Path(model_path).expanduser().resolve()
    active_logger(f"Model ready: {resolved_path}")
    return resolved_path


class FasterWhisperTranscriber:
    _cache_lock = Lock()
    _model_cache: dict[str, object] = {}
    _model_load_locks: dict[str, Lock] = {}

    def __init__(self, model_size: str = "base", logger: callable | None = None) -> None:
        self._model_size = model_size
        self._logger = logger or (lambda message: None)

    @classmethod
    def preload_model(cls, model_size: str, logger: callable | None = None) -> object:
        active_logger = logger or (lambda _message: None)
        model, created = cls._get_or_create_model(model_size, active_logger)
        if not created:
            active_logger(f"Transcription model already ready in memory: {model_size}")
        return model

    def transcribe(self, audio_path: Path, output_path: Path) -> list[TranscriptSegment]:
        model, created = self._get_or_create_model(self._model_size, self._logger)
        if not created:
            self._logger(f"Using cached Faster-Whisper model: {self._model_size}")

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

    @classmethod
    def _get_or_create_model(cls, model_size: str, logger: callable) -> tuple[object, bool]:
        with cls._cache_lock:
            cached_model = cls._model_cache.get(model_size)
            if cached_model is not None:
                return cached_model, False
            model_lock = cls._model_load_locks.setdefault(model_size, Lock())

        with model_lock:
            with cls._cache_lock:
                cached_model = cls._model_cache.get(model_size)
                if cached_model is not None:
                    return cached_model, False

            logger(f"Loading Faster-Whisper model into memory: {model_size}")
            model_class = cls._load_whisper_model_class()
            cache_dir = default_model_cache_dir()
            cache_dir.mkdir(parents=True, exist_ok=True)
            model = model_class(model_size, download_root=str(cache_dir))

            with cls._cache_lock:
                cls._model_cache[model_size] = model

            logger(f"Transcription model ready in memory: {model_size}")
            return model, True

    @staticmethod
    def _load_whisper_model_class():
        try:
            from faster_whisper import WhisperModel
        except ImportError as exc:
            raise RuntimeError(
                "Transcription dependency is missing. Install faster-whisper."
            ) from exc
        return WhisperModel
