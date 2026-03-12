from pathlib import Path

from stepsync.models import ScreenshotRecord, TranscriptSegment
from stepsync.processing.synthesizer import RuleBasedManualSynthesizer


def test_rule_based_synthesizer_matches_nearest_screenshot(tmp_path: Path) -> None:
    screenshots = [
        ScreenshotRecord(
            filename="0000001000.png",
            relative_path="screenshots/0000001000.png",
            captured_at_iso="2026-03-12T08:00:01.000",
            elapsed_ms=1000,
        ),
        ScreenshotRecord(
            filename="0000004000.png",
            relative_path="screenshots/0000004000.png",
            captured_at_iso="2026-03-12T08:00:04.000",
            elapsed_ms=4000,
        ),
    ]
    segments = [
        TranscriptSegment(start=0.8, end=1.4, text="Open the dashboard."),
        TranscriptSegment(start=3.7, end=4.4, text="Click the settings button."),
    ]

    output_path = tmp_path / "manual.md"
    manual = RuleBasedManualSynthesizer().generate("session_20260312_080000", segments, screenshots, output_path)

    assert "![Step 1](screenshots/0000001000.png)" in manual
    assert "![Step 2](screenshots/0000004000.png)" in manual
    assert output_path.read_text(encoding="utf-8") == manual
