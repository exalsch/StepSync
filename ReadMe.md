# StepSync

StepSync is a local macOS desktop app for recording spoken workflow notes and capturing annotated screenshots while you work through a task. After the recording stops, StepSync transcribes the audio with Faster-Whisper and produces an AI-ready instruction package in time order.

## Current workflow

- Record microphone audio while demonstrating a task.
- Press `Shift` during recording to freeze the screen.
- Drag the exact region you want to capture.
- Annotate the frozen image with arrows, rectangles, circles, text, freehand drawing, and blur.
- Confirm the capture to save the screenshot into the current session.
- Stop recording to generate `transcript.json`, `instructions.md`, and `instructions.json`.

## Main features

- `Entire Screen` or `Selected Window` capture mode
- Editable `Documentation Overview` field that guides the generated instructions
- Selectable Faster-Whisper transcription model, including `large-v3` and `distil-large-v3`
- Background model warmup so the chosen transcription model can be prepared before processing starts
- Persistent UI settings, including window size and position
- Session output kept in one flat folder so the full package can be sent to another AI tool easily

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
python main.py
```

## Build the macOS app

```bash
zsh scripts/build_macos_app.sh
open -n dist/StepSync.app
```

## macOS permissions

StepSync may require these permissions depending on your capture mode:

- `Screen & System Audio Recording` for screenshots and selected-window capture
- `Microphone` for audio transcription
- `Accessibility` so the global `Shift` screenshot trigger works while another app is in front

## Session output

Each session folder now stays flat and typically contains:

- `session_YYYYMMDD_HHMMSS/*.png`
- `session_YYYYMMDD_HHMMSS/metadata.json`
- `session_YYYYMMDD_HHMMSS/transcript.json`
- `session_YYYYMMDD_HHMMSS/instructions.md`
- `session_YYYYMMDD_HHMMSS/instructions.json`

The temporary `audio.wav` file is deleted automatically after successful processing.
