# StepSync

StepSync is a local Python desktop app that records microphone audio, captures timed screenshots, transcribes the session with Faster-Whisper, and produces a Markdown software manual.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .[dev]
python main.py
```

## macOS note

The GUI needs `tkinter`. If `python main.py` fails with a Tk-related import error, use a Python build that includes Tk support.

## Optional LLM configuration

If you want AI-assisted manual synthesis instead of the built-in rule-based formatter, set:

```bash
export OPENAI_API_KEY=...
export OPENAI_MODEL=gpt-4.1-mini
export OPENAI_BASE_URL=https://api.openai.com/v1
```

If no API credentials are provided, StepSync still generates `manual.md` using transcript ordering plus nearest screenshots.

## Output structure

Each session creates:

- `session_YYYYMMDD_HHMMSS/audio.wav`
- `session_YYYYMMDD_HHMMSS/screenshots/*.png`
- `session_YYYYMMDD_HHMMSS/metadata.json`
- `session_YYYYMMDD_HHMMSS/transcript.json`
- `session_YYYYMMDD_HHMMSS/manual.md`
