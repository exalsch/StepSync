from pathlib import Path

from docx import Document
from PIL import Image

from stepsync.models import ScreenshotRecord, TranscriptSegment
from stepsync.processing.synthesizer import RuleBasedManualSynthesizer


def test_rule_based_synthesizer_matches_nearest_screenshot(tmp_path: Path) -> None:
    screenshots_dir = tmp_path
    Image.new("RGB", (120, 80), "white").save(screenshots_dir / "0000001000.png")
    Image.new("RGB", (120, 80), "white").save(screenshots_dir / "0000004000.png")
    Image.new("RGB", (120, 80), "white").save(screenshots_dir / "0000007000.png")

    screenshots = [
        ScreenshotRecord(
            filename="0000001000.png",
            relative_path="0000001000.png",
            captured_at_iso="2026-03-12T08:00:01.000",
            elapsed_ms=1000,
        ),
        ScreenshotRecord(
            filename="0000004000.png",
            relative_path="0000004000.png",
            captured_at_iso="2026-03-12T08:00:04.000",
            elapsed_ms=4000,
        ),
        ScreenshotRecord(
            filename="0000007000.png",
            relative_path="0000007000.png",
            captured_at_iso="2026-03-12T08:00:07.000",
            elapsed_ms=7000,
        ),
    ]
    segments = [
        TranscriptSegment(start=0.8, end=1.4, text="Open the dashboard."),
        TranscriptSegment(start=3.7, end=4.4, text="Click the settings button."),
    ]

    output_path = tmp_path / "manual.docx"
    manual = RuleBasedManualSynthesizer().generate(
        "session_20260312_080000",
        "Create a polished dashboard walkthrough for a new team member.",
        segments,
        screenshots,
        output_path,
    )
    document = Document(str(output_path))
    paragraph_text = "\n".join(paragraph.text for paragraph in document.paragraphs)

    assert manual.title == "session_20260312_080000 How-To Manual"
    assert "Create a polished dashboard walkthrough for a new team member." in paragraph_text
    assert "Open the dashboard" in paragraph_text
    assert "Click the settings button" in paragraph_text
    assert "Additional Screenshots" in paragraph_text
    assert len(document.inline_shapes) == 3
