from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

import requests
from docx import Document
from docx.shared import Inches

from stepsync.models import ScreenshotRecord, TranscriptSegment


def _nearest_screenshot(
    segment_start_seconds: float,
    screenshots: list[ScreenshotRecord],
) -> ScreenshotRecord | None:
    if not screenshots:
        return None
    target_ms = int(segment_start_seconds * 1000)
    return min(screenshots, key=lambda shot: abs(shot.elapsed_ms - target_ms))


@dataclass(slots=True)
class ManualStep:
    title: str
    body: str
    screenshot_relative_path: str | None = None


@dataclass(slots=True)
class ManualDocument:
    title: str
    overview: str
    steps: list[ManualStep]


def _add_screenshot_to_doc(
    doc: Document,
    screenshots_root: Path,
    screenshot_relative_path: str,
    caption_text: str,
) -> bool:
    screenshot_path = screenshots_root / screenshot_relative_path
    if screenshot_path.exists():
        doc.add_picture(str(screenshot_path), width=Inches(6.4))
        caption = doc.add_paragraph(caption_text)
        caption.style = "Caption"
        return True
    doc.add_paragraph(f"Screenshot referenced for this section was not found: {screenshot_relative_path}")
    return False


def _write_docx_manual(
    document_content: ManualDocument,
    screenshots: list[ScreenshotRecord],
    output_path: Path,
) -> None:
    doc = Document()
    doc.add_heading(document_content.title, level=0)
    doc.add_heading("Overview", level=1)
    doc.add_paragraph(document_content.overview)
    doc.add_heading("How-To Steps", level=1)

    screenshots_root = output_path.parent
    used_screenshot_paths: set[str] = set()
    for index, step in enumerate(document_content.steps, start=1):
        doc.add_heading(f"Step {index}: {step.title}", level=2)
        doc.add_paragraph(step.body)
        if step.screenshot_relative_path:
            if _add_screenshot_to_doc(
                doc,
                screenshots_root,
                step.screenshot_relative_path,
                f"Figure {index}. {step.title}",
            ):
                used_screenshot_paths.add(step.screenshot_relative_path)

    if not document_content.steps:
        doc.add_paragraph(
            "No usable transcript steps were generated. Check the microphone input, rerun the recording, and try again."
        )

    remaining_screenshots = [
        screenshot for screenshot in screenshots if screenshot.relative_path not in used_screenshot_paths
    ]
    if remaining_screenshots:
        doc.add_heading("Additional Screenshots", level=1)
        for index, screenshot in enumerate(remaining_screenshots, start=1):
            doc.add_paragraph(
                "Additional visual capture from the recorded session. Review it alongside the documented steps."
            )
            _add_screenshot_to_doc(
                doc,
                screenshots_root,
                screenshot.relative_path,
                f"Additional Figure {index}. Captured at {screenshot.captured_at_iso}",
            )

    doc.save(str(output_path))


class RuleBasedManualSynthesizer:
    def __init__(self, logger: callable | None = None) -> None:
        self._logger = logger or (lambda message: None)

    def generate(
        self,
        session_name: str,
        documentation_overview: str,
        transcript_segments: list[TranscriptSegment],
        screenshots: list[ScreenshotRecord],
        output_path: Path,
    ) -> ManualDocument:
        self._logger("Generating manual with rule-based synthesis.")
        steps: list[ManualStep] = []
        for index, segment in enumerate(transcript_segments, start=1):
            step_title = segment.text.strip().rstrip(".") or f"Recorded action {index}"
            screenshot = _nearest_screenshot(segment.start, screenshots)
            steps.append(
                ManualStep(
                    title=step_title,
                    body=(
                        f"Perform the following action: {segment.text.strip()}\n\n"
                        "Document the outcome clearly and keep terminology consistent with the application UI."
                    ),
                    screenshot_relative_path=screenshot.relative_path if screenshot else None,
                )
            )

        document_content = ManualDocument(
            title=f"{session_name} How-To Manual",
            overview=documentation_overview
            or (
                "This professional how-to manual documents the recorded workflow based on the spoken guidance "
                f"and {len(screenshots)} captured screenshot(s). Follow the steps in order."
            ),
            steps=steps,
        )
        _write_docx_manual(document_content, screenshots, output_path)
        self._logger(f"Manual saved: {output_path.name}")
        return document_content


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
        documentation_overview: str,
        transcript_segments: list[TranscriptSegment],
        screenshots: list[ScreenshotRecord],
        output_path: Path,
    ) -> ManualDocument:
        self._logger(f"Generating manual with LLM model: {self._settings.model}")
        prompt = self._build_prompt(session_name, documentation_overview, transcript_segments, screenshots)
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
                            "Create professional software how-to documentation from the spoken steps and screenshot metadata. "
                            "Always structure the result as a clear manual that explains what the user is doing, why it matters, "
                            "and what outcome to expect. Return valid JSON only."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
            },
            timeout=120,
        )
        response.raise_for_status()
        payload = response.json()
        content = payload["choices"][0]["message"]["content"].strip()
        document_content = self._parse_document(content, screenshots)
        _write_docx_manual(document_content, screenshots, output_path)
        self._logger(f"Manual saved: {output_path.name}")
        return document_content

    def _parse_document(self, content: str, screenshots: list[ScreenshotRecord]) -> ManualDocument:
        data = json.loads(content)
        valid_paths = {shot.relative_path for shot in screenshots}
        steps: list[ManualStep] = []
        for item in data.get("steps", []):
            screenshot_relative_path = item.get("screenshot_relative_path")
            if screenshot_relative_path not in valid_paths:
                screenshot_relative_path = None
            steps.append(
                ManualStep(
                    title=str(item.get("title") or "Recorded step"),
                    body=str(item.get("body") or "").strip(),
                    screenshot_relative_path=screenshot_relative_path,
                )
            )

        return ManualDocument(
            title=str(data.get("title") or "How-To Manual"),
            overview=str(data.get("overview") or "Professional how-to documentation generated from the recording."),
            steps=steps,
        )

    def _build_prompt(
        self,
        session_name: str,
        documentation_overview: str,
        transcript_segments: list[TranscriptSegment],
        screenshots: list[ScreenshotRecord],
    ) -> str:
        transcript_payload = [
            {"start": segment.start, "end": segment.end, "text": segment.text}
            for segment in transcript_segments
        ]
        screenshot_payload = [record.to_dict() for record in screenshots]
        return (
            f"Create a professional how-to manual for the session '{session_name}'.\n"
            "We want documentation built from the spoken steps in the recording.\n"
            f"Overview to use or adapt in the manual:\n{documentation_overview}\n\n"
            "Return JSON with this exact shape:\n"
            '{\n'
            '  "title": "string",\n'
            '  "overview": "string",\n'
            '  "steps": [\n'
            '    {"title": "string", "body": "string", "screenshot_relative_path": "string or null"}\n'
            "  ]\n"
            "}\n"
            "Requirements:\n"
            "- Write in a professional, concise, instructional tone.\n"
            "- Make it read like a polished how-to manual.\n"
            "- Preserve important terminology from the transcript.\n"
            "- Use only screenshot_relative_path values that appear in the screenshot JSON.\n"
            "- Order the steps chronologically.\n"
            "- Prefer one actionable step per transcript segment unless combining adjacent segments improves clarity.\n\n"
            f"Transcript JSON:\n{json.dumps(transcript_payload, indent=2)}\n\n"
            f"Screenshot JSON:\n{json.dumps(screenshot_payload, indent=2)}"
        )


def synthesize_manual(
    session_name: str,
    documentation_overview: str,
    transcript_segments: list[TranscriptSegment],
    screenshots: list[ScreenshotRecord],
    output_path: Path,
    logger: callable | None = None,
) -> ManualDocument:
    settings = LLMSettings.from_env()
    if settings is not None:
        try:
            return LLMManualSynthesizer(settings, logger=logger).generate(
                session_name,
                documentation_overview,
                transcript_segments,
                screenshots,
                output_path,
            )
        except (requests.RequestException, json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
            if logger:
                logger(f"LLM synthesis failed, falling back to rule-based manual generation: {exc}")

    return RuleBasedManualSynthesizer(logger=logger).generate(
        session_name,
        documentation_overview,
        transcript_segments,
        screenshots,
        output_path,
    )
