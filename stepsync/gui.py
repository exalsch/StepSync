from __future__ import annotations

import platform
import subprocess
import time
from pathlib import Path
from queue import Empty, Queue
from threading import Thread

from stepsync.capture.audio import AudioRecorder
from stepsync.capture.screen import ScreenCapturer
from stepsync.models import ScreenshotRecord, SessionMetadata, SessionPaths
from stepsync.pipeline import ProcessingPipeline
from stepsync.session import SessionManager

try:
    from tkinter import filedialog

    import customtkinter as ctk
except ModuleNotFoundError as exc:
    _GUI_IMPORT_ERROR = exc
    ctk = None
    filedialog = None
else:
    _GUI_IMPORT_ERROR = None


def ensure_gui_available() -> None:
    if _GUI_IMPORT_ERROR is not None:
        raise RuntimeError(
            "Tkinter is not available in this Python installation. "
            "Use a Python build with Tk support before launching the StepSync GUI."
        ) from _GUI_IMPORT_ERROR


class StepSyncApp(ctk.CTk if ctk is not None else object):
    def __init__(self) -> None:
        ensure_gui_available()
        super().__init__()
        self.title("StepSync")
        self.geometry("900x640")
        self.minsize(820, 580)

        ctk.set_appearance_mode("system")
        ctk.set_default_color_theme("blue")

        self._logs: Queue[str] = Queue()
        self._session_manager = SessionManager()
        self._pipeline = ProcessingPipeline(logger=self.log)
        self._audio_recorder = AudioRecorder(logger=self.log)
        self._screen_capturer = ScreenCapturer(logger=self.log, capture_callback=self._handle_screenshot)

        self._session_paths: SessionPaths | None = None
        self._session_metadata: SessionMetadata | None = None
        self._session_started_monotonic: float | None = None
        self._timer_job: str | None = None
        self._last_manual_path: Path | None = None
        self._is_recording = False

        self._build_layout()
        self.after(150, self._flush_logs)

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        header = ctk.CTkLabel(self, text="StepSync", font=ctk.CTkFont(size=30, weight="bold"))
        header.grid(row=0, column=0, padx=24, pady=(24, 10), sticky="w")

        controls = ctk.CTkFrame(self)
        controls.grid(row=1, column=0, padx=24, pady=10, sticky="nsew")
        controls.grid_columnconfigure(1, weight=1)

        folder_label = ctk.CTkLabel(controls, text="Project Folder")
        folder_label.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="w")

        self.folder_var = ctk.StringVar(value=str(Path.cwd() / "sessions"))
        folder_entry = ctk.CTkEntry(controls, textvariable=self.folder_var)
        folder_entry.grid(row=0, column=1, padx=(0, 10), pady=(16, 8), sticky="ew")

        browse_button = ctk.CTkButton(controls, text="Browse", width=120, command=self._select_folder)
        browse_button.grid(row=0, column=2, padx=(0, 16), pady=(16, 8), sticky="e")

        interval_label = ctk.CTkLabel(controls, text="Screenshot Interval (seconds)")
        interval_label.grid(row=1, column=0, padx=16, pady=8, sticky="w")

        self.interval_var = ctk.DoubleVar(value=5.0)
        interval_slider = ctk.CTkSlider(controls, from_=2.0, to=30.0, number_of_steps=28, variable=self.interval_var)
        interval_slider.grid(row=1, column=1, padx=(0, 10), pady=8, sticky="ew")

        self.interval_value_label = ctk.CTkLabel(controls, text="5s")
        self.interval_value_label.grid(row=1, column=2, padx=(0, 16), pady=8, sticky="e")
        interval_slider.configure(command=self._update_interval_label)

        status_frame = ctk.CTkFrame(self)
        status_frame.grid(row=2, column=0, padx=24, pady=10, sticky="ew")
        status_frame.grid_columnconfigure((0, 1), weight=1)

        self.status_label = ctk.CTkLabel(status_frame, text="Idle", font=ctk.CTkFont(size=18, weight="bold"))
        self.status_label.grid(row=0, column=0, padx=16, pady=16, sticky="w")

        self.timer_label = ctk.CTkLabel(status_frame, text="00:00", font=ctk.CTkFont(size=18))
        self.timer_label.grid(row=0, column=1, padx=16, pady=16)

        button_frame = ctk.CTkFrame(status_frame, fg_color="transparent")
        button_frame.grid(row=0, column=2, padx=16, pady=16, sticky="e")

        self.open_manual_button = ctk.CTkButton(
            button_frame,
            text="Open Manual",
            command=self._open_manual,
            state="disabled",
            width=130,
        )
        self.open_manual_button.grid(row=0, column=0, padx=(0, 10))

        self.toggle_button = ctk.CTkButton(button_frame, text="Start Recording", command=self._toggle_recording, width=150)
        self.toggle_button.grid(row=0, column=1)

        log_frame = ctk.CTkFrame(self)
        log_frame.grid(row=3, column=0, padx=24, pady=(10, 24), sticky="nsew")
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(1, weight=1)

        log_label = ctk.CTkLabel(log_frame, text="Session Log")
        log_label.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="w")

        self.log_box = ctk.CTkTextbox(log_frame, wrap="word")
        self.log_box.grid(row=1, column=0, padx=16, pady=(0, 16), sticky="nsew")
        self.log_box.configure(state="disabled")

    def _select_folder(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.folder_var.get())
        if selected:
            self.folder_var.set(selected)

    def _update_interval_label(self, value: float) -> None:
        self.interval_value_label.configure(text=f"{round(value):.0f}s")

    def _toggle_recording(self) -> None:
        if self._is_recording:
            self._stop_session()
        else:
            self._start_session()

    def _start_session(self) -> None:
        interval_seconds = round(float(self.interval_var.get()))
        try:
            paths, metadata = self._session_manager.create_session(self.folder_var.get(), interval_seconds)
        except FileExistsError:
            self.log("Session folder already exists. Try again.")
            return
        except OSError as exc:
            self.log(f"Failed to create session folder: {exc}")
            return

        self._session_paths = paths
        self._session_metadata = metadata
        self._session_started_monotonic = time.monotonic()

        try:
            self._audio_recorder.start(paths.audio_file)
            self._screen_capturer.start(paths.screenshots_dir, interval_seconds, self._session_started_monotonic)
        except Exception as exc:  # noqa: BLE001
            self.log(f"Failed to start capture: {exc}")
            self._is_recording = False
            self.status_label.configure(text="Error")
            return

        self._is_recording = True
        self.status_label.configure(text="Recording")
        self.toggle_button.configure(text="Stop Recording")
        self.open_manual_button.configure(state="disabled")
        self.log(f"Session created: {paths.root}")
        self._schedule_timer()

    def _stop_session(self) -> None:
        self._is_recording = False
        self.status_label.configure(text="Processing")
        self.toggle_button.configure(text="Processing...", state="disabled")

        try:
            self._audio_recorder.stop()
            self._screen_capturer.stop()
        except Exception as exc:  # noqa: BLE001
            self.log(f"Failed to stop capture cleanly: {exc}")

        if self._timer_job is not None:
            self.after_cancel(self._timer_job)
            self._timer_job = None

        if self._session_paths is None or self._session_metadata is None:
            self._finish_processing(error="Session state was lost before processing.")
            return

        Thread(target=self._run_processing, args=(self._session_paths, self._session_metadata), daemon=True).start()

    def _run_processing(self, paths: SessionPaths, metadata: SessionMetadata) -> None:
        try:
            manual_path = self._pipeline.run(paths, metadata)
        except Exception as exc:  # noqa: BLE001
            self.after(0, lambda: self._finish_processing(error=str(exc)))
            return

        self.after(0, lambda: self._finish_processing(manual_path=manual_path, screenshots_dir=paths.screenshots_dir))

    def _finish_processing(self, manual_path: Path | None = None, screenshots_dir: Path | None = None, error: str | None = None) -> None:
        if error:
            self.status_label.configure(text="Error")
            self.log(f"Processing failed: {error}")
        else:
            self.status_label.configure(text="Complete")
            if manual_path is not None:
                self._last_manual_path = manual_path
                self.log(f"Manual created: {manual_path}")
                self.open_manual_button.configure(state="normal")
                self._open_path(manual_path)
            if screenshots_dir is not None:
                self._open_path(screenshots_dir)

        self.toggle_button.configure(text="Start Recording", state="normal")
        self.timer_label.configure(text="00:00")
        self._session_paths = None
        self._session_metadata = None
        self._session_started_monotonic = None

    def _handle_screenshot(self, record: ScreenshotRecord) -> None:
        if self._session_paths is None or self._session_metadata is None:
            return
        self._session_metadata = self._session_manager.append_screenshot(
            self._session_paths.metadata_file,
            self._session_metadata,
            record,
        )

    def _schedule_timer(self) -> None:
        if not self._is_recording or self._session_started_monotonic is None:
            return
        elapsed_seconds = int(time.monotonic() - self._session_started_monotonic)
        minutes, seconds = divmod(elapsed_seconds, 60)
        self.timer_label.configure(text=f"{minutes:02d}:{seconds:02d}")
        self._timer_job = self.after(500, self._schedule_timer)

    def log(self, message: str) -> None:
        self._logs.put(message)

    def _flush_logs(self) -> None:
        updated = False
        while True:
            try:
                message = self._logs.get_nowait()
            except Empty:
                break
            else:
                timestamp = time.strftime("%H:%M:%S")
                self.log_box.configure(state="normal")
                self.log_box.insert("end", f"[{timestamp}] {message}\n")
                self.log_box.see("end")
                self.log_box.configure(state="disabled")
                updated = True
        if updated:
            self.update_idletasks()
        self.after(150, self._flush_logs)

    def _open_manual(self) -> None:
        if self._last_manual_path is None:
            self.log("No generated manual is available yet.")
            return
        self._open_path(self._last_manual_path)

    def _open_path(self, path: Path) -> None:
        try:
            system = platform.system()
            if system == "Darwin":
                subprocess.run(["open", str(path)], check=False)
            elif system == "Windows":
                subprocess.run(["explorer", str(path)], check=False)
            else:
                subprocess.run(["xdg-open", str(path)], check=False)
        except OSError as exc:
            self.log(f"Could not open output folder automatically: {exc}")
