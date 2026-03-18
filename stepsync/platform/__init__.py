"""Platform abstraction layer.

Import all platform-specific classes from here.  The correct backend is
selected automatically based on the current operating system.

Usage::

    from stepsync.platform import WindowManager, CursorOverlay, HotkeyListener, SingleInstance
"""
from __future__ import annotations

import platform as _platform

_system = _platform.system()

if _system == "Darwin":
    from stepsync.platform.macos import (  # noqa: F401
        CursorOverlay,
        HotkeyListener,
        SingleInstance,
        WindowManager,
    )
elif _system == "Windows":
    from stepsync.platform.windows import (  # noqa: F401
        CursorOverlay,
        HotkeyListener,
        SingleInstance,
        WindowManager,
    )
else:
    # Fallback: expose the base ABCs so the app at least imports cleanly.
    # Features that require a real backend will be non-functional.
    from stepsync.platform.base import (  # noqa: F401
        BaseCursorOverlay as CursorOverlay,
        BaseHotkeyListener as HotkeyListener,
        BaseSingleInstance as SingleInstance,
        BaseWindowManager as WindowManager,
    )

from stepsync.platform.base import WindowInfo  # noqa: F401 — always re-exported

__all__ = ["CursorOverlay", "HotkeyListener", "SingleInstance", "WindowInfo", "WindowManager"]
