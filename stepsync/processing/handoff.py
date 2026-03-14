from __future__ import annotations

import json
from pathlib import Path

from stepsync.models import ScreenshotRecord, SessionMetadata, TranscriptSegment


def _format_seconds(seconds: float) -> str:
    minutes = int(seconds // 60)
    remaining_seconds = seconds - (minutes * 60)
    return f"{minutes:02d}:{remaining_seconds:05.2f}"


def _build_instruction_timeline(
    transcript_segments: list[TranscriptSegment],
    screenshots: list[ScreenshotRecord],
) -> list[dict[str, object]]:
    timeline: list[dict[str, object]] = []
    ordered_screenshots = sorted(screenshots, key=lambda shot: shot.elapsed_ms)
    screenshot_index = 0

    for segment_index, segment in enumerate(transcript_segments, start=1):
        timeline.append(
            {
                "type": "transcript",
                "segment_index": segment_index,
                "start_seconds": segment.start,
                "end_seconds": segment.end,
                "text": segment.text.strip(),
            }
        )

        segment_end_ms = int(segment.end * 1000)
        while screenshot_index < len(ordered_screenshots):
            screenshot = ordered_screenshots[screenshot_index]
            if screenshot.elapsed_ms > segment_end_ms:
                break
            timeline.append(
                {
                    "type": "screenshot",
                    "filename": screenshot.filename,
                    "relative_path": screenshot.relative_path,
                    "captured_at_iso": screenshot.captured_at_iso,
                    "elapsed_ms": screenshot.elapsed_ms,
                    "elapsed_seconds": round(screenshot.elapsed_ms / 1000, 3),
                    "after_segment_index": segment_index,
                }
            )
            screenshot_index += 1

    while screenshot_index < len(ordered_screenshots):
        screenshot = ordered_screenshots[screenshot_index]
        timeline.append(
            {
                "type": "screenshot",
                "filename": screenshot.filename,
                "relative_path": screenshot.relative_path,
                "captured_at_iso": screenshot.captured_at_iso,
                "elapsed_ms": screenshot.elapsed_ms,
                "elapsed_seconds": round(screenshot.elapsed_ms / 1000, 3),
                "after_segment_index": None,
            }
        )
        screenshot_index += 1

    return timeline


def write_instructions_package(
    *,
    metadata: SessionMetadata,
    transcript_segments: list[TranscriptSegment],
    markdown_output_path: Path,
    json_output_path: Path,
    logger: callable | None = None,
) -> None:
    active_logger = logger or (lambda _message: None)
    instruction_timeline = _build_instruction_timeline(transcript_segments, metadata.screenshots)
    payload = {
        "session_name": metadata.session_name,
        "created_at_iso": metadata.created_at_iso,
        "documentation_overview": metadata.documentation_overview,
        "transcription_model": metadata.transcription_model,
        "screenshots": [record.to_dict() for record in metadata.screenshots],
        "transcript_segments": [segment.to_dict() for segment in transcript_segments],
        "instruction_timeline": instruction_timeline,
        "recommended_prompt": (
            "Turn this ordered transcript-and-screenshot timeline into polished instructions. "
            "Keep the chronology intact, preserve UI terminology, and place each screenshot reference "
            "where its timeline marker appears instead of converting the session into numbered steps."
        ),
    }
    json_output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    markdown_lines = [
        f"# Instructions for {metadata.session_name}",
        "",
        "Use this package with a larger LLM to enhance the instructions without changing the original order.",
        "",
        "## Recommended Prompt",
        payload["recommended_prompt"],
        "",
        "## Overview",
        metadata.documentation_overview or "No overview provided.",
        "",
        "## Ordered Instructions",
    ]

    if instruction_timeline:
        for item in instruction_timeline:
            if item["type"] == "transcript":
                markdown_lines.extend(
                    [
                        f"### Transcript [{_format_seconds(item['start_seconds'])} - {_format_seconds(item['end_seconds'])}]",
                        str(item["text"]),
                        "",
                    ]
                )
                continue

            markdown_lines.extend(
                [
                    f"### Screenshot [{_format_seconds(item['elapsed_seconds'])}]",
                    f"`{item['relative_path']}`",
                    "",
                ]
            )
    else:
        markdown_lines.extend(["No transcript or screenshot items were available.", ""])

    markdown_lines.extend(["## Screenshots"])
    if metadata.screenshots:
        for screenshot in metadata.screenshots:
            markdown_lines.extend(
                [
                    f"- `{screenshot.relative_path}`",
                    f"  Captured at: {screenshot.captured_at_iso}",
                    f"  Elapsed: {screenshot.elapsed_ms} ms",
                ]
            )
    else:
        markdown_lines.append("- No screenshots were captured.")

    markdown_lines.extend(["", "## Transcript Segments"])
    if transcript_segments:
        for segment in transcript_segments:
            markdown_lines.append(f"- [{segment.start:.2f}s - {segment.end:.2f}s] {segment.text}")
    else:
        markdown_lines.append("- No transcript segments were generated.")

    markdown_output_path.write_text("\n".join(markdown_lines) + "\n", encoding="utf-8")
    active_logger(
        f"Instructions saved: {markdown_output_path.name}, {json_output_path.name}"
    )
