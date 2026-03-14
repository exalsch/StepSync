from __future__ import annotations

import sys

from stepsync.single_instance import SingleInstanceManager


def main() -> int:
    instance_manager = SingleInstanceManager()
    if instance_manager.notify_existing_instance():
        return 0

    try:
        from stepsync.gui import StepSyncApp, ensure_gui_available
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    try:
        ensure_gui_available()
        app = StepSyncApp()
        app.set_single_instance_manager(instance_manager)
        instance_manager.start(app.present_existing_instance)
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    app.mainloop()
    return 0
