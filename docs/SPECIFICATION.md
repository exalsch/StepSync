# StepSync Project Specification

## 1. Project Overview

StepSync is a local Python application designed to automate the creation of software manuals. It records a user's voice while simultaneously capturing periodic screenshots of their desktop. By using AI to transcribe the audio and correlate it with the images, the app generates a structured, step-by-step guide in Markdown format.

## 2. Naming Options

- StepSync (Primary)
- VisionScribe
- FlowCapture
- GuideGhost

## 3. Functional Requirements

### 3.1 User Interface (GUI)

The interface should be built using CustomTkinter for a modern look.

- Folder Selection: A field to define the project directory where all raw assets and the final manual will reside.
- Control Center: A prominent Toggle Button (Start/Stop) to manage the session.
- Interval Setting: A slider or input to define screenshot frequency (for example, every 5, 10, or 30 seconds).
- Status Display: A live timer and a visual indicator showing recording status.
- Log View: A small text area showing real-time actions (for example, "Screenshot captured", "Audio buffering").

### 3.2 Capture Engine

- Audio Recording: Capture microphone input and save it as a high-quality `.wav` file.
- Screen Capture: Use the MSS library to take snapshots of the primary monitor.
- Timestamping: Every screenshot must be saved with a filename that includes a precise Unix timestamp or relative session time.
- Metadata Logging: Maintain a local JSON file that maps screenshot filenames to the exact millisecond of the audio track.

### 3.3 Processing Pipeline

- Transcription: Use the Faster-Whisper library locally to convert the `.wav` file into text with start/end timestamps for every segment.
- AI Synthesis: Construct a prompt for a Large Language Model (LLM) that includes the full transcript and the list of available screenshots.
- Manual Generation: The AI formats the text into a logical sequence, inserting image references (`![Step](path/to/image.png)`) exactly where the spoken context matches the visual.

## 4. Technical Stack

- Language: Python 3.10 or higher.
- GUI: CustomTkinter.
- Audio: PyAudio or sounddevice.
- Transcription: Faster-Whisper (Model size: `base` or `small` for local performance).
- Screenshots: MSS (Multi-System Support).
- Threading: Python's `threading` module to prevent UI hanging during heavy I/O operations.

## 5. File Structure and Data Management

All files for a specific session should be stored in a sub-folder named by date and time (for example, `session_20240520_1430`).

- `audio.wav`: The raw voice recording.
- `screenshots/`: A folder containing all `.png` files.
- `metadata.json`: The sync map between audio time and image files.
- `transcript.json`: The raw output from Whisper.
- `manual.md`: The final generated document.

## 6. Logic Flow

1. User selects a target folder and sets the screenshot interval.
2. User clicks Start.
3. Thread A begins recording audio.
4. Thread B begins taking screenshots at the set interval.
5. User clicks Stop.
6. Recording and capturing cease immediately.
7. The app runs the Whisper model on the saved audio.
8. The app sends the transcript and image metadata to the AI API.
9. The resulting Markdown is saved to the project folder and the screenshots folder is opened for the user.
