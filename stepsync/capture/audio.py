from __future__ import annotations

from pathlib import Path
from queue import Empty, Queue
from threading import Event, Thread


class AudioRecorder:
    def __init__(self, logger=None, samplerate: int = 44100, channels: int = 1) -> None:
        self._logger = logger or (lambda message: None)
        self._samplerate = samplerate
        self._channels = channels
        self._stop_event = Event()
        self._thread: Thread | None = None
        self._queue: Queue | None = None
        self._stream = None

    def start(self, output_path: Path) -> None:
        if self._thread and self._thread.is_alive():
            raise RuntimeError("Audio recording is already in progress.")

        self._ensure_dependencies()
        self._stop_event.clear()
        self._queue = Queue()
        self._thread = Thread(target=self._record_worker, args=(output_path,), daemon=True)
        self._thread.start()
        self._logger("Audio recording started.")

    def stop(self, timeout: float = 5.0) -> None:
        if not self._thread:
            return

        self._stop_event.set()
        self._thread.join(timeout=timeout)
        if self._thread.is_alive():
            raise TimeoutError("Audio recording did not stop cleanly.")
        self._thread = None
        self._logger("Audio recording stopped.")

    def _ensure_dependencies(self) -> None:
        try:
            import sounddevice  # noqa: F401
            import soundfile  # noqa: F401
        except ImportError as exc:
            raise RuntimeError(
                "Audio dependencies are missing. Install sounddevice and soundfile."
            ) from exc

    def _record_worker(self, output_path: Path) -> None:
        import sounddevice as sd
        import soundfile as sf

        def callback(indata, frames, time_info, status) -> None:  # noqa: ANN001
            if status:
                self._logger(f"Audio stream status: {status}")
            if self._queue is not None:
                self._queue.put(indata.copy())

        with sf.SoundFile(
            str(output_path),
            mode="w",
            samplerate=self._samplerate,
            channels=self._channels,
        ) as audio_file:
            with sd.InputStream(
                samplerate=self._samplerate,
                channels=self._channels,
                callback=callback,
            ) as stream:
                self._stream = stream
                self._logger("Audio buffering.")
                while not self._stop_event.is_set() or (self._queue is not None and not self._queue.empty()):
                    if self._queue is None:
                        break
                    try:
                        chunk = self._queue.get(timeout=0.25)
                    except Empty:
                        continue
                    audio_file.write(chunk)
