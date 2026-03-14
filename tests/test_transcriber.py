from __future__ import annotations

from types import SimpleNamespace

from stepsync.processing.transcriber import TRANSCRIPTION_MODELS, transcription_model_ids, transcription_model_label
from stepsync.processing.transcriber import FasterWhisperTranscriber


def test_transcription_model_options_include_more_accurate_choices() -> None:
    model_ids = transcription_model_ids()

    assert "base" in model_ids
    assert "large-v3" in model_ids
    assert "distil-large-v3" in model_ids


def test_transcription_model_label_returns_human_readable_text() -> None:
    assert transcription_model_label("large-v3") == "Large v3 - best accuracy"
    assert transcription_model_label("unknown-model") == "unknown-model"


def test_transcription_model_catalog_has_unique_ids() -> None:
    model_ids = [model_id for model_id, _label in TRANSCRIPTION_MODELS]

    assert len(model_ids) == len(set(model_ids))


def test_transcriber_reuses_cached_model_between_warmup_and_transcription(tmp_path, monkeypatch) -> None:
    constructed_models: list[tuple[str, str]] = []

    class FakeWhisperModel:
        def __init__(self, model_size: str, download_root: str) -> None:
            constructed_models.append((model_size, download_root))

        def transcribe(self, _audio_path: str, beam_size: int, vad_filter: bool):
            assert beam_size == 5
            assert vad_filter is True
            return (
                [SimpleNamespace(start=0.0, end=1.0, text=" First action ")],
                SimpleNamespace(language="en", language_probability=0.98),
            )

    monkeypatch.setattr(FasterWhisperTranscriber, "_model_cache", {})
    monkeypatch.setattr(FasterWhisperTranscriber, "_model_load_locks", {})
    monkeypatch.setattr(
        FasterWhisperTranscriber,
        "_load_whisper_model_class",
        staticmethod(lambda: FakeWhisperModel),
    )

    output_path = tmp_path / "transcript.json"
    audio_path = tmp_path / "audio.wav"
    audio_path.write_bytes(b"fake")
    logs: list[str] = []

    FasterWhisperTranscriber.preload_model("base", logger=logs.append)
    FasterWhisperTranscriber.preload_model("base", logger=logs.append)

    segments = FasterWhisperTranscriber(model_size="base", logger=logs.append).transcribe(
        audio_path=audio_path,
        output_path=output_path,
    )

    assert len(constructed_models) == 1
    assert segments[0].text == "First action"
    assert output_path.exists()
    assert "Transcription model already ready in memory: base" in logs
    assert "Using cached Faster-Whisper model: base" in logs
