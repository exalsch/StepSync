from __future__ import annotations

import sys


def main() -> int:
    try:
        from stepsync.gui import StepSyncApp, ensure_gui_available
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    try:
        ensure_gui_available()
        app = StepSyncApp()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    app.mainloop()
    return 0
