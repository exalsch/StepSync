from stepsync.capture.window_target import WindowInfo


def test_window_display_name_includes_owner_title_size_and_id() -> None:
    window = WindowInfo(
        window_id=42,
        owner_name="Google Chrome",
        title="Project Dashboard",
        bundle_identifier="com.google.Chrome",
        left=100,
        top=120,
        width=1440,
        height=900,
    )

    assert window.display_name == "Google Chrome - Project Dashboard (1440x900) [#42]"
