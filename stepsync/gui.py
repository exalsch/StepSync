from __future__ import annotations

import platform
import subprocess
import sys
import time
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Lock, Thread

from stepsync.capture.audio import AudioRecorder
from stepsync.capture.screen import ScreenCapturer
from stepsync.models import ScreenshotRecord, SessionMetadata, SessionPaths
from stepsync.pipeline import ProcessingPipeline
from stepsync.platform import CursorOverlay, HotkeyListener, SingleInstance, WindowInfo, WindowManager
from stepsync.processing.transcriber import (
    FasterWhisperTranscriber,
    TRANSCRIPTION_MODELS,
    download_transcription_model,
    transcription_model_label,
)
from stepsync.session import SessionManager
from stepsync.settings_store import SettingsStore
from stepsync.ui.region_selector import FrozenRegionSelector
from stepsync.ui.window_picker import WindowPicker

try:
    from tkinter import filedialog, messagebox

    import customtkinter as ctk
except ModuleNotFoundError as exc:
    _GUI_IMPORT_ERROR = exc
    ctk = None
    filedialog = None
    messagebox = None
else:
    _GUI_IMPORT_ERROR = None

try:
    from ApplicationServices import (
        AXIsProcessTrusted,
        AXIsProcessTrustedWithOptions,
        kAXTrustedCheckOptionPrompt,
    )
except (ModuleNotFoundError, ImportError):
    AXIsProcessTrusted = None
    AXIsProcessTrustedWithOptions = None
    kAXTrustedCheckOptionPrompt = None


def ensure_gui_available() -> None:
    if _GUI_IMPORT_ERROR is not None:
        raise RuntimeError(
            "Tkinter is not available in this Python installation. "
            "Use a Python build with Tk support before launching the StepSync GUI."
        ) from _GUI_IMPORT_ERROR


DEFAULT_DOCUMENTATION_OVERVIEW = (
    "Create a professional how-to manual from the recorded spoken steps. "
    "Explain the workflow clearly, keep the tone instructional, and document the outcome of each step."
)

WINDOW_BG = ("#f4f7ff", "#0f172a")
CARD_BG = ("#ffffff", "#111827")
CARD_BORDER = ("#d7def4", "#1f2a44")
SUBTLE_BUTTON_FG = ("#d9deea", "#293245")
SUBTLE_BUTTON_HOVER = ("#c8d0e2", "#364154")
SUCCESS_BUTTON_FG = ("#22c55e", "#16a34a")
SUCCESS_BUTTON_HOVER = ("#16a34a", "#15803d")
DANGER_BUTTON_FG = ("#ef4444", "#dc2626")
DANGER_BUTTON_HOVER = ("#dc2626", "#b91c1c")
PROCESSING_BUTTON_FG = ("#f59e0b", "#d97706")
PROCESSING_BUTTON_HOVER = ("#d97706", "#b45309")
ACCENT_BUTTON_FG = ("#f97316", "#7c3aed")
ACCENT_BUTTON_HOVER = ("#ea580c", "#6d28d9")
TITLE_GRADIENT_COLORS = (
    "#fb923c",
    "#f97316",
    "#f55f45",
    "#ec4899",
    "#d946ef",
    "#b65ce7",
    "#9f67df",
    "#8b5cf6",
)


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
        self._window_manager = WindowManager(logger=self.log) if WindowManager.is_supported() else None

        self._session_paths: SessionPaths | None = None
        self._session_metadata: SessionMetadata | None = None
        self._session_started_monotonic: float | None = None
        self._timer_job: str | None = None
        self._cursor_overlay_job: str | None = None
        self._last_instructions_path: Path | None = None
        self._is_recording = False
        self._window_hidden_for_recording = False
        self._windows_by_label: dict[str, WindowInfo] = {}
        self._hotkey_listener: HotkeyListener | None = None
        self._manual_capture_request_event = Event()
        self._hotkey_permission_prompted = False
        self._is_downloading_model = False
        self._model_warmup_lock = Lock()
        self._warming_model_names: set[str] = set()
        self._settings_store = SettingsStore()
        self._settings_save_job: str | None = None
        self._suspend_settings_save = False
        self._saved_window_selection: str | None = None
        self._single_instance_manager = None
        self._region_selector: FrozenRegionSelector | None = None
        self._region_capture_in_progress = False

        self._build_layout()
        self._load_ui_settings()
        self._bind_settings_persistence()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._start_hotkey_listener()
        if self._window_manager is not None:
            self.after(300, self._refresh_window_list)
        self._sync_capture_controls()
        self.after(450, self._warm_selected_transcription_model)
        self.after(150, self._flush_logs)

    def _build_layout(self) -> None:
        self.configure(fg_color=WINDOW_BG)
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.grid(row=0, column=0, padx=24, pady=(24, 10), sticky="w")

        header = ctk.CTkFrame(header_frame, fg_color="transparent")
        header.grid(row=0, column=0, sticky="w")
        self._build_gradient_title(header, "StepSync")

        header_badge = ctk.CTkLabel(
            header_frame,
            text="Capture Studio",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=("#9a3412", "#fdba74"),
            fg_color=("#ffedd5", "#3b1d33"),
            corner_radius=999,
            padx=12,
            pady=6,
        )
        header_badge.grid(row=0, column=1, padx=(12, 0), pady=(4, 0), sticky="s")

        controls = ctk.CTkFrame(
            self,
            fg_color=CARD_BG,
            border_width=1,
            border_color=CARD_BORDER,
            corner_radius=24,
        )
        controls.grid(row=1, column=0, padx=24, pady=10, sticky="nsew")
        controls.grid_columnconfigure(1, weight=1)

        folder_label = ctk.CTkLabel(controls, text="Project Folder")
        folder_label.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="w")

        self.folder_var = ctk.StringVar(value=str(self._default_sessions_directory()))
        folder_entry = ctk.CTkEntry(controls, textvariable=self.folder_var)
        folder_entry.grid(row=0, column=1, padx=(0, 10), pady=(16, 8), sticky="ew")

        browse_button = ctk.CTkButton(controls, text="Browse", width=120, command=self._select_folder)
        browse_button.grid(row=0, column=2, padx=(0, 16), pady=(16, 8), sticky="e")
        self._apply_button_palette(browse_button, ACCENT_BUTTON_FG, ACCENT_BUTTON_HOVER)

        overview_label = ctk.CTkLabel(controls, text="Documentation Overview")
        overview_label.grid(row=1, column=0, padx=16, pady=(8, 6), sticky="nw")

        self.overview_box = ctk.CTkTextbox(controls, height=80, wrap="word")
        self.overview_box.grid(row=1, column=1, columnspan=2, padx=(0, 16), pady=(8, 6), sticky="ew")
        self.overview_box.insert("1.0", DEFAULT_DOCUMENTATION_OVERVIEW)

        transcription_model_label_widget = ctk.CTkLabel(controls, text="Transcription Model")
        transcription_model_label_widget.grid(row=2, column=0, padx=16, pady=8, sticky="w")

        self.transcription_model_var = ctk.StringVar(value="base")
        self.transcription_model_selector = ctk.CTkComboBox(
            controls,
            variable=self.transcription_model_var,
            values=[model_id for model_id, _label in TRANSCRIPTION_MODELS],
            state="readonly",
            command=self._handle_transcription_model_change,
        )
        self.transcription_model_selector.grid(row=2, column=1, padx=(0, 10), pady=8, sticky="ew")

        self.download_model_button = ctk.CTkButton(
            controls,
            text="Download Model",
            width=120,
            command=self._download_selected_model,
        )
        self.download_model_button.grid(row=2, column=2, padx=(0, 16), pady=8, sticky="e")
        self._apply_button_palette(self.download_model_button, ACCENT_BUTTON_FG, ACCENT_BUTTON_HOVER)

        self.transcription_model_hint = ctk.CTkLabel(
            controls,
            text=transcription_model_label(self.transcription_model_var.get()),
            text_color=("gray30", "gray70"),
        )
        self.transcription_model_hint.grid(row=3, column=0, columnspan=3, padx=16, pady=(0, 6), sticky="w")

        self.capture_mode_var = ctk.StringVar(
            value="Selected Window" if self._window_manager is not None else "Entire Screen"
        )
        self._capture_window_switch_var = ctk.BooleanVar(
            value=self._window_manager is not None,
        )
        capture_mode_frame = ctk.CTkFrame(controls, fg_color="transparent")
        capture_mode_frame.grid(row=4, column=0, columnspan=2, padx=16, pady=(6, 8), sticky="w")
        ctk.CTkLabel(capture_mode_frame, text="Entire Screen(s)").pack(side="left", padx=(0, 8))
        capture_mode_switch = ctk.CTkSwitch(
            capture_mode_frame,
            text="Capture single target window",
            variable=self._capture_window_switch_var,
            command=self._handle_capture_mode_toggle,
            onvalue=True,
            offvalue=False,
        )
        capture_mode_switch.pack(side="left")
        if self._window_manager is None:
            capture_mode_switch.configure(state="disabled")

        refresh_windows_button = ctk.CTkButton(
            controls,
            text="Refresh Windows",
            width=120,
            command=self._refresh_window_list,
        )
        refresh_windows_button.grid(row=4, column=2, padx=(0, 16), pady=(6, 8), sticky="e")
        self._apply_button_palette(refresh_windows_button, ACCENT_BUTTON_FG, ACCENT_BUTTON_HOVER)
        if self._window_manager is None:
            refresh_windows_button.configure(state="disabled")

        target_window_label = ctk.CTkLabel(controls, text="Target Window")
        target_window_label.grid(row=5, column=0, padx=16, pady=8, sticky="w")

        self.window_selection_var = ctk.StringVar(value="No window selected")
        self.window_selector = ctk.CTkComboBox(
            controls,
            variable=self.window_selection_var,
            values=["No window selected"],
            state="readonly",
        )
        self.window_selector.grid(row=5, column=1, padx=0, pady=8, sticky="ew")

        picker_button = WindowPicker(
            controls,
            on_window_picked=self._on_window_picked,
            own_hwnd_getter=self._get_own_window_id,
        )
        picker_button.grid(row=5, column=2, padx=(4, 16), pady=8, sticky="w")
        self._apply_button_palette(picker_button, ACCENT_BUTTON_FG, ACCENT_BUTTON_HOVER)

        settings_row = ctk.CTkFrame(controls, fg_color="transparent")
        settings_row.grid(row=6, column=0, columnspan=3, padx=16, pady=(6, 8), sticky="ew")
        settings_row.grid_columnconfigure((0, 1, 2), weight=1)

        settings_button = ctk.CTkButton(
            settings_row,
            text="Open Screen Recording Settings",
            command=self._open_screen_recording_settings,
        )
        settings_button.grid(row=0, column=0, padx=(0, 8), sticky="ew")
        self._apply_button_palette(settings_button, SUBTLE_BUTTON_FG, SUBTLE_BUTTON_HOVER, text_color=("gray20", "#e5e7eb"))

        microphone_button = ctk.CTkButton(
            settings_row,
            text="Open Microphone Settings",
            command=self._open_microphone_settings,
        )
        microphone_button.grid(row=0, column=1, padx=4, sticky="ew")
        self._apply_button_palette(
            microphone_button,
            SUBTLE_BUTTON_FG,
            SUBTLE_BUTTON_HOVER,
            text_color=("gray20", "#e5e7eb"),
        )

        accessibility_button = ctk.CTkButton(
            settings_row,
            text="Open Accessibility Settings",
            command=self._open_accessibility_settings,
        )
        accessibility_button.grid(row=0, column=2, padx=(8, 0), sticky="ew")
        self._apply_button_palette(
            accessibility_button,
            SUBTLE_BUTTON_FG,
            SUBTLE_BUTTON_HOVER,
            text_color=("gray20", "#e5e7eb"),
        )

        self.hide_while_recording_var = ctk.BooleanVar(value=True)
        self.hide_while_recording_checkbox = ctk.CTkCheckBox(
            controls,
            text="Hide StepSync while recording",
            variable=self.hide_while_recording_var,
            onvalue=True,
            offvalue=False,
        )
        self.hide_while_recording_checkbox.grid(row=7, column=0, columnspan=3, padx=16, pady=(6, 8), sticky="w")
        self.hide_while_recording_checkbox.configure(
            fg_color="#f97316",
            hover_color="#ea580c",
            border_color="#c084fc",
            checkmark_color="#ffffff",
            text_color=("gray15", "#f3f4f6"),
        )

        hotkey_hint = ctk.CTkLabel(
            controls,
            text="Press Shift while recording to freeze the screen and capture a screenshot.\nAnnotate the image, then confirm the capture to save it.",
            text_color=("#9a3412", "#fdba74"),
            font=ctk.CTkFont(size=15, weight="bold"),
            wraplength=760,
            justify="left",
        )
        hotkey_hint.grid(row=8, column=0, columnspan=3, padx=16, pady=(4, 16), sticky="w")

        status_frame = ctk.CTkFrame(
            self,
            fg_color=("#fff8ed", "#151c2d"),
            border_width=1,
            border_color=CARD_BORDER,
            corner_radius=22,
        )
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
            text="Open Instructions",
            command=self._open_manual,
            state="disabled",
            width=130,
        )
        self.open_manual_button.grid(row=0, column=0, padx=(0, 10))
        self._apply_button_palette(self.open_manual_button, ACCENT_BUTTON_FG, ACCENT_BUTTON_HOVER)

        self.toggle_button = ctk.CTkButton(button_frame, text="Start Recording", command=self._toggle_recording, width=150)
        self.toggle_button.grid(row=0, column=1)
        self._set_toggle_button_state("idle")

        log_frame = ctk.CTkFrame(
            self,
            fg_color=CARD_BG,
            border_width=1,
            border_color=CARD_BORDER,
            corner_radius=24,
        )
        log_frame.grid(row=3, column=0, padx=24, pady=(10, 24), sticky="nsew")
        log_frame.grid_columnconfigure(0, weight=1)
        log_frame.grid_rowconfigure(1, weight=1)

        log_label = ctk.CTkLabel(log_frame, text="Session Log")
        log_label.grid(row=0, column=0, padx=16, pady=(16, 8), sticky="w")

        self.log_box = ctk.CTkTextbox(log_frame, wrap="word")
        self.log_box.grid(row=1, column=0, padx=16, pady=(0, 16), sticky="nsew")
        self.log_box.configure(state="disabled")

    @staticmethod
    def _apply_button_palette(button, fg_color, hover_color, text_color=("white", "white")) -> None:
        button.configure(
            fg_color=fg_color,
            hover_color=hover_color,
            text_color=text_color,
            border_width=0,
        )

    @staticmethod
    def _build_gradient_title(parent, text: str) -> None:
        font = ctk.CTkFont(size=32, weight="bold")
        for index, character in enumerate(text):
            label = ctk.CTkLabel(
                parent,
                text=character,
                font=font,
                text_color=TITLE_GRADIENT_COLORS[min(index, len(TITLE_GRADIENT_COLORS) - 1)],
            )
            label.grid(row=0, column=index, sticky="w")

    def _set_toggle_button_state(self, mode: str) -> None:
        if mode == "recording":
            self._apply_button_palette(self.toggle_button, DANGER_BUTTON_FG, DANGER_BUTTON_HOVER)
            self.toggle_button.configure(text="Stop Recording", state="normal")
            return
        if mode == "processing":
            self._apply_button_palette(self.toggle_button, PROCESSING_BUTTON_FG, PROCESSING_BUTTON_HOVER)
            self.toggle_button.configure(text="Processing...", state="disabled")
            return
        self._apply_button_palette(self.toggle_button, SUCCESS_BUTTON_FG, SUCCESS_BUTTON_HOVER)
        self.toggle_button.configure(text="Start Recording", state="normal")

    def _bind_settings_persistence(self) -> None:
        for variable in (
            self.folder_var,
            self.transcription_model_var,
            self.capture_mode_var,
            self.window_selection_var,
            self.hide_while_recording_var,
        ):
            variable.trace_add("write", self._handle_settings_changed)
        self.overview_box.bind("<KeyRelease>", self._handle_overview_changed)
        self.bind("<Configure>", self._handle_window_configure)

    def _load_ui_settings(self) -> None:
        settings = self._settings_store.load()
        model_ids = {model_id for model_id, _label in TRANSCRIPTION_MODELS}
        self._suspend_settings_save = True
        try:
            folder_value = settings.get("project_folder")
            if isinstance(folder_value, str) and folder_value.strip():
                self.folder_var.set(folder_value.strip())

            overview = settings.get("documentation_overview")
            if isinstance(overview, str):
                self.overview_box.delete("1.0", "end")
                self.overview_box.insert("1.0", overview)

            model_name = settings.get("transcription_model")
            if isinstance(model_name, str) and model_name in model_ids:
                self.transcription_model_var.set(model_name)
                self.transcription_model_hint.configure(text=transcription_model_label(model_name))

            capture_mode = settings.get("capture_mode")
            valid_capture_modes = {"Entire Screen", "Selected Window"}
            if isinstance(capture_mode, str) and capture_mode in valid_capture_modes:
                if capture_mode == "Entire Screen" or self._window_manager is not None:
                    self.capture_mode_var.set(capture_mode)
                    self._capture_window_switch_var.set(capture_mode == "Selected Window")

            selected_window = settings.get("target_window")
            if isinstance(selected_window, str) and selected_window.strip():
                self._saved_window_selection = selected_window.strip()

            hide_while_recording = settings.get("hide_while_recording")
            if isinstance(hide_while_recording, bool):
                self.hide_while_recording_var.set(hide_while_recording)

            window_geometry = settings.get("window_geometry")
            if isinstance(window_geometry, str) and window_geometry.strip():
                self.geometry(window_geometry.strip())
        finally:
            self._suspend_settings_save = False

    def _handle_settings_changed(self, *_args) -> None:
        self._schedule_settings_save()

    def _handle_overview_changed(self, _event=None) -> None:
        self._schedule_settings_save()

    def _handle_window_configure(self, _event=None) -> None:
        if self.state() == "normal":
            self._schedule_settings_save()

    def _schedule_settings_save(self) -> None:
        if self._suspend_settings_save:
            return
        if self._settings_save_job is not None:
            self.after_cancel(self._settings_save_job)
        self._settings_save_job = self.after(250, self._persist_ui_settings)

    def _persist_ui_settings(self) -> None:
        self._settings_save_job = None
        if self._suspend_settings_save:
            return
        settings = {
            "project_folder": self.folder_var.get().strip(),
            "documentation_overview": self.overview_box.get("1.0", "end").strip(),
            "transcription_model": self.transcription_model_var.get().strip() or "base",
            "window_geometry": self.geometry() if self.state() == "normal" else "",
            "capture_mode": self.capture_mode_var.get(),
            "target_window": self.window_selection_var.get(),
            "hide_while_recording": bool(self.hide_while_recording_var.get()),
        }
        try:
            self._settings_store.save(settings)
        except OSError as exc:
            self.log(f"Could not save StepSync settings: {exc}")

    def _select_folder(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.folder_var.get())
        if selected:
            self.folder_var.set(selected)

    @staticmethod
    def _default_sessions_directory() -> Path:
        cwd = Path.cwd()
        if not getattr(sys, "_MEIPASS", None) and (cwd / "pyproject.toml").exists() and (cwd / "stepsync").exists():
            return cwd / "sessions"

        documents_dir = Path.home() / "Documents"
        if documents_dir.exists():
            return documents_dir / "StepSync" / "sessions"
        return Path.home() / "StepSync" / "sessions"

    def _handle_transcription_model_change(self, value: str) -> None:
        self.transcription_model_hint.configure(text=transcription_model_label(value))
        self._schedule_settings_save()
        self._warm_transcription_model(value)

    def _warm_selected_transcription_model(self) -> None:
        self._warm_transcription_model(self.transcription_model_var.get().strip() or "base")

    def _warm_transcription_model(self, model_name: str) -> None:
        if not model_name:
            return
        with self._model_warmup_lock:
            if model_name in self._warming_model_names:
                return
            self._warming_model_names.add(model_name)
        self.log(f"Warming transcription model in background: {model_name}")
        Thread(target=self._warm_transcription_model_worker, args=(model_name,), daemon=True).start()

    def _warm_transcription_model_worker(self, model_name: str) -> None:
        error: str | None = None
        try:
            FasterWhisperTranscriber.preload_model(model_name, logger=self.log)
        except Exception as exc:  # noqa: BLE001
            error = str(exc)
        self.after(0, lambda: self._finish_transcription_model_warmup(model_name, error))

    def _finish_transcription_model_warmup(self, model_name: str, error: str | None = None) -> None:
        with self._model_warmup_lock:
            self._warming_model_names.discard(model_name)
        if error is not None:
            self.log(f"Could not warm transcription model {model_name}: {error}")

    def _toggle_recording(self) -> None:
        if self._is_recording:
            self._stop_session()
        else:
            self._start_session()

    def _handle_capture_mode_toggle(self) -> None:
        if self._capture_window_switch_var.get():
            self.capture_mode_var.set("Selected Window")
        else:
            self.capture_mode_var.set("Entire Screen")
        self._handle_capture_mode_change(self.capture_mode_var.get())

    def _handle_capture_mode_change(self, _value: str) -> None:
        if self.capture_mode_var.get() == "Selected Window" and self._window_manager is not None and not self._windows_by_label:
            self._refresh_window_list()
        self._sync_capture_controls()

    def _sync_capture_controls(self) -> None:
        if self.capture_mode_var.get() == "Selected Window":
            self.window_selector.configure(state="readonly")
        else:
            self.window_selector.configure(state="disabled")
        self._schedule_settings_save()

    def _ensure_window_capture_permission(self) -> bool:
        if self._window_manager is None:
            return False

        try:
            if self._window_manager.has_screen_recording_permission():
                return True
        except Exception as exc:  # noqa: BLE001
            self.log(f"Could not verify Screen Recording permission: {exc}")

        self.log("Requesting macOS Screen Recording permission for Python.")
        try:
            if self._window_manager.request_screen_recording_permission():
                self.log("Screen Recording permission granted.")
                return True
        except Exception as exc:  # noqa: BLE001
            self.log(f"Could not request Screen Recording permission: {exc}")

        self.log(
            "Screen Recording permission is required for selected-window capture. "
            f"Enable {self._permission_target_label()} in System Settings > Privacy & Security > Screen & System Audio Recording."
        )
        if messagebox is not None:
            messagebox.showwarning(
                "Screen Recording Required",
                "macOS blocked window capture.\n\n"
                "Open System Settings > Privacy & Security > Screen & System Audio Recording "
                f"and enable {self._permission_target_label()}, then restart StepSync.",
            )
        return False

    def _refresh_window_list(self) -> None:
        if self._window_manager is None:
            return

        try:
            windows = self._window_manager.list_windows()
        except Exception as exc:  # noqa: BLE001
            self.log(f"Could not refresh windows: {exc}")
            return

        own_hwnd = self._get_own_window_id()
        if own_hwnd is not None:
            windows = [w for w in windows if w.window_id != own_hwnd]

        self._windows_by_label = {window.display_name: window for window in windows}
        values = list(self._windows_by_label) or ["No window selected"]
        self.window_selector.configure(values=values)
        selected = values[0]
        current_selection = self.window_selection_var.get()
        if current_selection in self._windows_by_label:
            selected = current_selection
        elif self._saved_window_selection in self._windows_by_label:
            selected = self._saved_window_selection
        self.window_selection_var.set(selected)
        if selected != "No window selected":
            self._saved_window_selection = selected
        self.log(f"Window list refreshed: {len(self._windows_by_label)} available.")

    def _on_window_picked(self, window: WindowInfo) -> None:
        """Called by the WindowPicker when the user drag-selects a window."""
        label = window.display_name
        self._windows_by_label[label] = window
        # Ensure the label is in the combobox values
        current_values = list(self._windows_by_label)
        self.window_selector.configure(values=current_values or ["No window selected"])
        self.window_selection_var.set(label)
        self._saved_window_selection = label
        # Auto-enable "Capture single target window" mode
        if not self._capture_window_switch_var.get():
            self._capture_window_switch_var.set(True)
            self._handle_capture_mode_toggle()
        self.log(f"Window picked: {label}")

    def _get_target_window(self) -> WindowInfo | None:
        if self.capture_mode_var.get() != "Selected Window":
            return None

        label = self.window_selection_var.get()
        target_window = self._windows_by_label.get(label)
        if target_window is None:
            self.log("Select a target window before starting the session.")
        return target_window

    def _get_documentation_overview(self) -> str:
        overview = self.overview_box.get("1.0", "end").strip()
        if overview:
            return overview
        return DEFAULT_DOCUMENTATION_OVERVIEW

    def _start_session(self) -> None:
        documentation_overview = self._get_documentation_overview()
        transcription_model = self.transcription_model_var.get().strip() or "base"
        target_window = self._get_target_window()
        if self.capture_mode_var.get() == "Selected Window" and target_window is None:
            return
        if self.capture_mode_var.get() == "Selected Window" and not self._ensure_window_capture_permission():
            return
        self._ensure_hotkey_permission()

        try:
            paths, metadata = self._session_manager.create_session(
                self.folder_var.get(),
                documentation_overview,
                transcription_model,
            )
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
            self._screen_capturer.start(
                paths.screenshots_dir,
                0.0,
                self._session_started_monotonic,
                initial_delay_seconds=0.0,
                target_window=target_window,
            )
        except Exception as exc:  # noqa: BLE001
            self.log(f"Failed to start capture: {exc}")
            self._is_recording = False
            self.status_label.configure(text="Error")
            return

        self._is_recording = True
        self.status_label.configure(text="Recording")
        self._set_toggle_button_state("recording")
        self.open_manual_button.configure(state="disabled")
        self.log(f"Session created: {paths.root}")
        self.log(f"Using transcription model: {transcription_model}")
        if target_window is not None:
            self.log(f"Using selected window: {target_window.display_name}")
        self.log("Instructions capture mode is active. Press Shift when you want a screenshot.")
        if self.hide_while_recording_var.get():
            self.after(250, self._hide_for_recording)
        self._schedule_timer()

    def _stop_session(self) -> None:
        self._is_recording = False
        self.status_label.configure(text="Processing")
        self._set_toggle_button_state("processing")

        try:
            self._audio_recorder.stop()
            self._screen_capturer.stop()
        except Exception as exc:  # noqa: BLE001
            self.log(f"Failed to stop capture cleanly: {exc}")

        if self._timer_job is not None:
            self.after_cancel(self._timer_job)
            self._timer_job = None

        self._restore_after_recording()

        if self._session_paths is None or self._session_metadata is None:
            self._finish_processing(error="Session state was lost before processing.")
            return

        Thread(target=self._run_processing, args=(self._session_paths, self._session_metadata), daemon=True).start()

    def _run_processing(self, paths: SessionPaths, metadata: SessionMetadata) -> None:
        silent_error = self._detect_silent_audio(paths.audio_file)
        if silent_error is not None:
            self.after(0, lambda: self._finish_processing(error=silent_error))
            return
        try:
            manual_path = self._pipeline.run(paths, metadata)
        except Exception as exc:  # noqa: BLE001
            self.after(0, lambda: self._finish_processing(error=str(exc)))
            return

        self.after(0, lambda: self._finish_processing(manual_path=manual_path))

    def _finish_processing(self, manual_path: Path | None = None, error: str | None = None) -> None:
        if error:
            self.status_label.configure(text="Error")
            self.log(f"Processing failed: {error}")
        else:
            self.status_label.configure(text="Complete")
            if manual_path is not None:
                self._last_instructions_path = manual_path
                self.log(f"Instructions created: {manual_path}")
                self.open_manual_button.configure(state="normal")

        self._set_toggle_button_state("idle")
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
        self._drain_manual_capture_request()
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
        if self._last_instructions_path is None:
            self.log("No generated instructions are available yet.")
            return
        self._open_path(self._last_instructions_path)

    def _open_screen_recording_settings(self) -> None:
        if platform.system() == "Darwin":
            uri = "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"
            try:
                subprocess.run(["open", uri], check=False)
                self.log("Opened macOS Screen Recording settings.")
            except OSError as exc:
                self.log(f"Could not open Screen Recording settings: {exc}")
        elif platform.system() == "Windows":
            try:
                subprocess.run(["start", "ms-settings:privacy-graphicscaptureprogrammatic"], shell=True, check=False)
                self.log("Opened Windows Screen Capture settings.")
            except OSError as exc:
                self.log(f"Could not open Screen Capture settings: {exc}")

    def _open_microphone_settings(self) -> None:
        if platform.system() == "Darwin":
            uri = "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone"
            try:
                subprocess.run(["open", uri], check=False)
                self.log("Opened macOS Microphone settings.")
            except OSError as exc:
                self.log(f"Could not open Microphone settings: {exc}")
        elif platform.system() == "Windows":
            try:
                subprocess.run(["start", "ms-settings:privacy-microphone"], shell=True, check=False)
                self.log("Opened Windows Microphone settings.")
            except OSError as exc:
                self.log(f"Could not open Microphone settings: {exc}")

    def _open_accessibility_settings(self) -> None:
        if platform.system() == "Darwin":
            uri = "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"
            try:
                subprocess.run(["open", uri], check=False)
                self.log("Opened macOS Accessibility settings.")
            except OSError as exc:
                self.log(f"Could not open Accessibility settings: {exc}")
        elif platform.system() == "Windows":
            try:
                subprocess.run(["start", "ms-settings:easeofaccess-display"], shell=True, check=False)
                self.log("Opened Windows Accessibility settings.")
            except OSError as exc:
                self.log(f"Could not open Accessibility settings: {exc}")

    def _get_own_window_id(self) -> int | None:
        if platform.system() != "Windows":
            return None
        try:
            import ctypes
            hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
            return hwnd if hwnd else self.winfo_id()
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def _permission_target_label() -> str:
        if getattr(sys, "_MEIPASS", None):
            return "StepSync"
        return "Python or python3.13"

    def _detect_silent_audio(self, audio_file: Path) -> str | None:
        try:
            import numpy as np
            import soundfile as sf
        except ImportError:
            return None

        try:
            samples, _samplerate = sf.read(str(audio_file), always_2d=False)
        except Exception as exc:  # noqa: BLE001
            self.log(f"Could not inspect recorded audio: {exc}")
            return None

        array = np.asarray(samples)
        if array.size == 0:
            return (
                "Recorded audio is empty. Check the selected microphone and grant Microphone access "
                f"to {self._permission_target_label()} in System Settings > Privacy & Security > Microphone."
            )
        if float(np.max(np.abs(array))) == 0.0:
            return (
                "Recorded audio is silent. Check the selected microphone and grant Microphone access "
                f"to {self._permission_target_label()} in System Settings > Privacy & Security > Microphone."
            )
        return None

    def _start_hotkey_listener(self) -> None:
        if not HotkeyListener.is_supported():
            self.log("Global hotkey support is unavailable on this platform.")
            return
        try:
            self._hotkey_listener = HotkeyListener()
            self._hotkey_listener.start(self._on_shift_hotkey)
            self.log("Global hotkey listener started. Press Shift while recording to capture a screenshot.")
            if not self._has_hotkey_permission():
                self.log("Shift-triggered screenshots need macOS Accessibility permission.")
        except Exception as exc:  # noqa: BLE001
            self.log(f"Could not start global hotkey listener: {exc}")

    def _on_shift_hotkey(self) -> None:
        if self._is_recording:
            self._manual_capture_request_event.set()

    def _has_hotkey_permission(self) -> bool:
        if platform.system() != "Darwin":
            return True
        if AXIsProcessTrusted is None:
            return False
        try:
            return bool(AXIsProcessTrusted())
        except Exception as exc:  # noqa: BLE001
            self.log(f"Could not verify Accessibility permission for hotkeys: {exc}")
            return False

    def _ensure_hotkey_permission(self) -> None:
        if self._has_hotkey_permission():
            return

        if not self._hotkey_permission_prompted and AXIsProcessTrustedWithOptions is not None:
            self._hotkey_permission_prompted = True
            try:
                AXIsProcessTrustedWithOptions({kAXTrustedCheckOptionPrompt: True})
            except Exception as exc:  # noqa: BLE001
                self.log(f"Could not request Accessibility permission for hotkeys: {exc}")

        self.log(
            "Shift-triggered screenshots are blocked until StepSync is allowed in System Settings > "
            "Privacy & Security > Accessibility."
        )
        if messagebox is not None:
            messagebox.showinfo(
                "Accessibility Required for Shift Hotkey",
                "Shift-triggered screenshots need macOS Accessibility permission.\n\n"
                "Allow StepSync in System Settings > Privacy & Security > Accessibility, then restart the app.",
            )

    def _drain_manual_capture_request(self) -> None:
        if not self._manual_capture_request_event.is_set():
            return
        self._manual_capture_request_event.clear()
        self._request_manual_capture()

    def _request_manual_capture(self) -> None:
        self._request_manual_region_capture()

    def _request_manual_region_capture(self) -> None:
        if self._region_capture_in_progress:
            return
        if self._session_paths is None or self._session_started_monotonic is None:
            self.log("Cannot capture a frozen region because no active session is available.")
            return
        try:
            frozen_image, monitor = self._screen_capturer.capture_primary_screen_image(include_cursor_marker=False)
        except Exception as exc:  # noqa: BLE001
            self.log(f"Could not freeze the screen for region capture: {exc}")
            return

        self._region_capture_in_progress = True
        try:
            self.lower()
        except Exception:  # noqa: BLE001
            pass
        selector = FrozenRegionSelector(self, frozen_image, logger=self.log, screen_offset=(monitor["left"], monitor["top"]))
        self._region_selector = selector
        selector.open(
            on_complete=self._finish_manual_region_capture,
            on_cancel=self._cancel_manual_region_capture,
        )

    def _finish_manual_region_capture(self, cropped_image) -> None:
        self._region_selector = None
        self._region_capture_in_progress = False
        if self._session_paths is None or self._session_started_monotonic is None:
            self.log("Frozen region capture was canceled because the session ended.")
            return
        try:
            self._screen_capturer.save_image_capture(
                cropped_image,
                screenshots_dir=self._session_paths.screenshots_dir,
                session_started_monotonic=self._session_started_monotonic,
            )
        except Exception as exc:  # noqa: BLE001
            self.log(f"Manual frozen-region screenshot failed: {exc}")
            return
        self.log("Manual screenshot captured from frozen region via Shift.")
        self._present_existing_instance_on_main_thread()

    def _cancel_manual_region_capture(self) -> None:
        self._region_selector = None
        self._region_capture_in_progress = False
        self.log("Frozen region screenshot selection canceled.")
        self._present_existing_instance_on_main_thread()

    def _download_selected_model(self) -> None:
        if self._is_downloading_model:
            return
        model_name = self.transcription_model_var.get().strip() or "base"
        self._is_downloading_model = True
        self.download_model_button.configure(text="Downloading...", state="disabled")
        self.transcription_model_selector.configure(state="disabled")
        self.log(f"Preparing transcription model download: {model_name}")
        Thread(target=self._download_model_worker, args=(model_name,), daemon=True).start()

    def _download_model_worker(self, model_name: str) -> None:
        try:
            model_path = download_transcription_model(model_name, logger=self.log)
        except Exception as exc:  # noqa: BLE001
            self.after(0, lambda: self._finish_model_download(error=str(exc)))
            return
        self.after(0, lambda: self._finish_model_download(model_name=model_name, model_path=model_path))

    def _finish_model_download(
        self,
        model_name: str | None = None,
        model_path: Path | None = None,
        error: str | None = None,
    ) -> None:
        self._is_downloading_model = False
        self.download_model_button.configure(text="Download Model", state="normal")
        self.transcription_model_selector.configure(state="readonly")
        if error:
            self.log(f"Model download failed: {error}")
            return
        if model_name is not None and model_path is not None:
            self.log(f"Transcription model ready: {model_name} ({model_path})")
            self._warm_transcription_model(model_name)

    def _hide_for_recording(self) -> None:
        if not self._is_recording:
            return
        self._window_hidden_for_recording = True
        self.iconify()
        self.log("StepSync hidden during recording. Restore it from the dock to stop the session.")

    def _restore_after_recording(self) -> None:
        if not self._window_hidden_for_recording:
            return
        self._window_hidden_for_recording = False
        if self.state() == "iconic":
            self.deiconify()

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

    def _on_close(self) -> None:
        if self._is_recording:
            try:
                self._audio_recorder.stop()
                self._screen_capturer.stop()
            except Exception:  # noqa: BLE001
                pass
            self._is_recording = False
        self._persist_ui_settings()
        self.destroy()

    def set_single_instance_manager(self, manager) -> None:
        self._single_instance_manager = manager

    def present_existing_instance(self) -> None:
        self.after(0, self._present_existing_instance_on_main_thread)

    def _present_existing_instance_on_main_thread(self) -> None:
        self._window_hidden_for_recording = False
        if self.state() == "iconic":
            self.deiconify()
        self.lift()
        try:
            self.focus_force()
        except Exception:  # noqa: BLE001
            pass

    def destroy(self) -> None:
        if self._settings_save_job is not None:
            self.after_cancel(self._settings_save_job)
            self._settings_save_job = None
        if self._single_instance_manager is not None:
            self._single_instance_manager.stop()
            self._single_instance_manager = None
        if self._hotkey_listener is not None:
            try:
                self._hotkey_listener.stop()
            except Exception:  # noqa: BLE001
                pass
            self._hotkey_listener = None
        super().destroy()
