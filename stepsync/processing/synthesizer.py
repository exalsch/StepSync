from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

import requests

from stepsync.models import ScreenshotRecord, TranscriptSegment


def _nearest_screenshot(
    segment_start_seconds: float,
    screenshots: list[ScreenshotRecord],
) -> ScreenshotRecord | None:
    if not screenshots:
        return None
    target_ms = int(segment_start_seconds * 1000)
    return min(screenshots, key=lambda shot: abs(shot.elapsed_ms - target_ms))


class RuleBasedManualSynthesizer:
    def __init__(self, logger: callable | None = None) -> None:
        self._logger = logger or (lambda message: None)

    def generate(
        self,
        session_name: str,
        transcript_segments: list[TranscriptSegment],
        screenshots: list[ScreenshotRecord],
        output_path: Path,
    ) -> str:
        self._logger("Generating manual with rule-based synthesis.")
        lines = [
            f"# {session_name} Manual",
            "",
            "## Overview",
            "",
            f"This document was generated from {len(transcript_segments)} transcript segments and {len(screenshots)} screenshots.",
            "",
            "## Steps",
            "",
        ]

        for index, segment in enumerate(transcript_segments, start=1):
            lines.append(f"### Step {index}")
            lines.append("")
            lines.append(segment.text)
            lines.append("")
            shot = _nearest_screenshot(segment.start, screenshots)
            if shot:
                lines.append(f"![Step {index}]({shot.relative_path})")
                lines.append("")

        if not transcript_segments:
            lines.extend(
                [
                    "No transcript content was produced. Check microphone configuration and rerun the session.",
                    "",
                ]
            )

        manual = "\n".join(lines).strip() + "\n"
        output_path.write_text(manual, encoding="utf-8")
        self._logger(f"Manual saved: {output_path.name}")
        return manual


@dataclass(slots=True)
class LLMSettings:
    api_key: str
    model: str
    base_url: str

    @classmethod
    def from_env(cls) -> "LLMSettings | None":
        api_key = os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY")
        if not api_key:
            return None
        model = os.getenv("OPENAI_MODEL") or os.getenv("LLM_MODEL") or "gpt-4.1-mini"
        base_url = os.getenv("OPENAI_BASE_URL") or os.getenv("LLM_BASE_URL") or "https://api.openai.com/v1"
        return cls(api_key=api_key, model=model, base_url=base_url.rstrip("/"))


class LLMManualSynthesizer:
    def __init__(self, settings: LLMSettings, logger: callable | None = None) -> None:
        self._settings = settings
        self._logger = logger or (lambda message: None)

    def generate(
        self,
        session_name: str,
        transcript_segments: list[TranscriptSegment],
        screenshots: list[ScreenshotRecord],
        output_path: Path,
    ) -> str:
        self._logger(f"Generating manual with LLM model: {self._settings.model}")
        prompt = self._build_prompt(session_name, transcript_segments, screenshots)
        response = requests.post(
            f"{self._settings.base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {self._settings.api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self._settings.model,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "You create concise Markdown software manuals from transcript segments and screenshot metadata. "
                            "Use only screenshot paths that are provided."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.2,
            },
            timeout=120,
        )
        response.raise_for_status()
        payload = response.json()
        manual = payload["choices"][0]["message"]["content"].strip() + "\n"
        output_path.write_text(manual, encoding="utf-8")
        self._logger(f"Manual saved: {output_path.name}")
        return manual

    def _build_prompt(
        self,
        session_name: str,
        transcript_segments: list[TranscriptSegment],
        screenshots: list[ScreenshotRecord],
    ) -> str:
        transcript_payload = [
            {"start": segment.start, "end": segment.end, "text": segment.text}
            for segment in transcript_segments
        ]
        screenshot_payload = [record.to_dict() for record in screenshots]
        return (
            f"Create a step-by-step software manual for the session '{session_name}'.\n"
            "Requirements:\n"
            "- Output Markdown only.\n"
            "- Use headings and numbered steps when it improves readability.\n"
            "- Insert screenshot references in Markdown image syntax exactly as provided in relative_path.\n"
            "- Only include screenshots when they are contextually relevant.\n"
            "- Preserve important terminology from the transcript.\n\n"
            f"Transcript JSON:\n{json.dumps(transcript_payload, indent=2)}\n\n"
            f"Screenshot JSON:\n{json.dumps(screenshot_payload, indent=2)}"
        )


def synthesize_manual(
    session_name: str,
    transcript_segments: list[TranscriptSegment],
    screenshots: list[ScreenshotRecord],
    output_path: Path,
    logger: callable | None = None,
) -> str:
    settings = LLMSettings.from_env()
    if settings is not None:
        try:
            return LLMManualSynthesizer(settings, logger=logger).generate(
                session_name,
                transcript_segments,
                screenshots,
                output_path,
            )
        except requests.RequestException as exc:
            if logger:
                logger(f"LLM synthesis failed, falling back to rule-based manual generation: {exc}")

    return RuleBasedManualSynthesizer(logger=logger).generate(
        session_name,
        transcript_segments,
        screenshots,
        output_path,
    )
