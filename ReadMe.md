# StepSync

StepSync is a local desktop app for creating AI-ready software walkthroughs. It records microphone narration, lets you capture annotated screenshots while you work, transcribes the session with Faster-Whisper, and produces a time-ordered instruction package you can send to another LLM for polishing.

Runs on **macOS** and **Windows**.

## What the app does

StepSync is designed for this workflow:

1. Start recording.
2. Narrate what you are doing.
3. Press `Shift` whenever you want to capture a screenshot.
4. Drag the region you want, annotate it, and confirm the capture.
5. Stop recording.
6. Review the generated `instructions.md` and `instructions.json` in the session folder.

The app does not try to build a final polished client-facing manual by itself. Its output is an ordered instruction package intended for review or for further enhancement in a larger AI chat.

## Platform support

| Feature | macOS | Windows |
|---|---|---|
| Audio recording | ✅ | ✅ |
| Screenshot capture (full screen) | ✅ | ✅ |
| Screenshot annotation editor | ✅ | ✅ |
| Shift hotkey during recording | ✅ | ✅ |
| Transcription (Faster-Whisper) | ✅ | ✅ |
| Instructions output | ✅ | ✅ |
| Single-instance enforcement | ✅ | ✅ |
| Selected-window capture | ✅ | ✅ (via pywin32) |
| Cursor highlight overlay | ✅ | ✅ |

## Main components

### GUI

The desktop UI is implemented in `stepsync/gui.py`. It is responsible for:

- starting and stopping sessions
- selecting the output folder
- choosing the transcription model
- selecting `Entire Screen` or `Selected Window`
- opening system privacy settings shortcuts
- persisting UI state between launches

### Platform abstraction layer

All platform-specific functionality lives under `stepsync/platform/`. The correct backend is selected automatically at startup:

```
stepsync/platform/
├── base.py           # abstract interfaces
├── macos/            # AppKit, ScreenCaptureKit (Swift), Unix sockets
└── windows/          # pywin32, pynput, Named Pipes
```

The rest of the app imports from `stepsync.platform` and never calls OS APIs directly.

### Audio capture

Audio recording is handled by `stepsync/capture/audio.py`. It records microphone input into `audio.wav` during the session. After successful processing, that temporary file is deleted automatically.

### Screenshot capture

Screen capture is handled by `stepsync/capture/screen.py`.

- Screenshots are manual, not interval-based.
- `Shift` triggers screenshot capture during recording.
- The screen freezes for region selection.
- The saved screenshot is written directly into the session folder.

On **macOS**, selected-window capture uses a Swift helper (`stepsync/native/macos_window_helper.swift`) built on ScreenCaptureKit.
On **Windows**, selected-window capture uses `pywin32` (`EnumWindows`) + `mss`.

### Frozen screenshot editor

The annotation editor is implemented in `stepsync/ui/region_selector.py`.

Available tools:

- freehand draw
- arrow
- rectangle
- circle
- text
- blur
- line thickness selection
- color selection

The flow is: freeze → select area → annotate → `Confirm Capture`.

### Session management

Session creation and metadata are handled by `stepsync/session.py`. Each session gets a timestamped folder and stores:

- metadata
- transcript
- screenshots
- instructions output

### Transcription

Transcription is handled by `stepsync/processing/transcriber.py`.

Supported Faster-Whisper models:

- `tiny`
- `base`
- `small`
- `medium`
- `large-v3`
- `distil-large-v3`

The selected model can be downloaded from the UI. StepSync warms the chosen model in the background so it is reused across sessions.

### Instruction package generation

The final output is built by `stepsync/processing/handoff.py` and orchestrated by `stepsync/pipeline.py`.

Current output format:

- transcript stays in chronological order
- screenshots are inserted in the timeline at their capture time
- output is not converted into numbered steps by default

This is deliberate: the generated package is meant to be passed into a larger LLM without losing the original sequence.

## What you can configure in the app

- `Project Folder`
- `Documentation Overview`
- `Transcription Model`
- `Capture Source` — `Entire Screen` or `Selected Window`
- `Target Window` (when selected-window mode is active)
- `Hide StepSync while recording`

## What is persisted

StepSync saves its UI state across launches via `stepsync/settings_store.py`.

| Platform | Settings file location |
|---|---|
| macOS | `~/Library/Application Support/StepSync/settings.json` |
| Windows | `%APPDATA%\StepSync\settings.json` |

## What the app currently does not do

- no automatic interval screenshots
- no final `.docx` export in the current pipeline
- no automatic numbered-step restructuring in the generated instructions
- no cloud sync or hosted backend
- no built-in direct LLM call in the shipped workflow

---

## Running from source

### macOS

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
python main.py
```

### Windows

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[windows,dev]"
python main.py
```

---

## Building

### macOS — StepSync.app

Requires Xcode Command Line Tools (`swiftc`) and PyInstaller.

```bash
zsh scripts/build_macos_app.sh
open -n dist/StepSync.app
```

The built `.app` has bundle identifier `com.ludekhl.stepsync`. macOS ties permission grants (Screen Recording, Microphone, Accessibility) to this identifier, so rebuilding preserves your existing grants.

#### macOS permissions

Depending on your workflow, StepSync may need:

| Permission | Why |
|---|---|
| Screen & System Audio Recording | screenshots and selected-window capture |
| Microphone | voice narration |
| Accessibility | global `Shift` hotkey works while another app is frontmost |

Grant these in **System Settings → Privacy & Security**.

### Windows — StepSync.exe

Requires Python 3.10+ and PowerShell 5.1+. No Swift or Xcode needed.

```powershell
# From the repository root
.\scripts\build_windows.ps1
```

The script installs all dependencies (including `pywin32` and `psutil`) and runs PyInstaller. The output is:

```
dist\StepSync\StepSync.exe
```

You can run `StepSync.exe` directly or copy the entire `dist\StepSync\` folder anywhere on the machine.

#### Windows permissions

Windows does not require explicit permission grants for screen capture or microphone in the same way macOS does. If Windows Defender or your antivirus flags the executable, add an exclusion for the `dist\StepSync\` folder.

---

## Installing on Windows (pre-built)

If you have a pre-built `StepSync.zip` or `StepSync\` folder:

1. Extract the folder anywhere (e.g. `C:\Program Files\StepSync\`).
2. Run `StepSync.exe`.
3. On first launch Windows may show a **SmartScreen** warning ("Windows protected your PC"). Click **More info → Run anyway**. This appears because the executable is not code-signed yet.
4. Optionally create a shortcut to `StepSync.exe` on your Desktop or Start Menu.

No installer, no admin rights, and no additional runtime (Python, .NET, etc.) are needed — everything is bundled inside the folder.

---

## Entry point

The app entry point is `stepsync/main.py`.

Single-instance behavior is enforced via `stepsync/platform` (Unix socket on macOS, Named Pipe on Windows). Relaunching the app forwards focus to the existing instance instead of opening a duplicate window.
