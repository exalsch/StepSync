"""Abstract base classes defining the platform capability contract.

Each platform backend (macos/, windows/) must implement all classes here.
The rest of the application imports from stepsync.platform, never from a
specific backend directly.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path


# ---------------------------------------------------------------------------
# Shared data types
# ---------------------------------------------------------------------------

class WindowInfo:
    """Platform-agnostic window descriptor."""
    __slots__ = ("window_id", "owner_name", "title", "bundle_identifier", "left", "top", "width", "height")

    def __init__(
        self,
        window_id: int,
        owner_name: str,
        title: str,
        bundle_identifier: str,
        left: int,
        top: int,
        width: int,
        height: int,
    ) -> None:
        self.window_id = window_id
        self.owner_name = owner_name
        self.title = title
        self.bundle_identifier = bundle_identifier
        self.left = left
        self.top = top
        self.width = width
        self.height = height

    @property
    def display_name(self) -> str:
        title = self.title.strip() or "Untitled Window"
        return f"{self.owner_name} - {title} ({self.width}x{self.height}) [#{self.window_id}]"


# ---------------------------------------------------------------------------
# Abstract backends
# ---------------------------------------------------------------------------

class BaseWindowManager(ABC):
    """Lists and captures application windows."""

    @staticmethod
    @abstractmethod
    def is_supported() -> bool:
        """Return True when this backend can run on the current OS / hardware."""

    @abstractmethod
    def list_windows(self) -> list[WindowInfo]:
        """Return all visible application windows, sorted by name."""

    @abstractmethod
    def has_screen_recording_permission(self) -> bool:
        """Return True when the app holds the required screen-recording permission."""

    @abstractmethod
    def request_screen_recording_permission(self) -> bool:
        """Prompt the user for screen-recording permission; return granted state."""

    @abstractmethod
    def capture_window(self, window_id: int, output_path: Path) -> None:
        """Save a screenshot of *window_id* to *output_path* (PNG)."""

    @abstractmethod
    def get_window(self, window_id: int) -> WindowInfo | None:
        """Return the WindowInfo for *window_id*, or None if not found."""

    def get_window_at_point(self, x: int, y: int) -> WindowInfo | None:
        """Return the top-level window under screen coordinates (*x*, *y*)."""
        return None


class BaseCursorOverlay(ABC):
    """Floating highlight ring that follows the mouse cursor."""

    @staticmethod
    @abstractmethod
    def is_supported() -> bool:
        """Return True when this backend can display the overlay."""

    @abstractmethod
    def show(self) -> None:
        """Make the overlay visible and begin tracking the cursor."""

    @abstractmethod
    def hide(self) -> None:
        """Hide the overlay."""

    @abstractmethod
    def update_position(self) -> None:
        """Move the overlay to the current cursor position."""


class BaseHotkeyListener(ABC):
    """Global keyboard monitor for in-recording shortcuts."""

    @staticmethod
    @abstractmethod
    def is_supported() -> bool:
        """Return True when this backend can register global hotkeys."""

    @abstractmethod
    def start(self, on_shift_capture: callable) -> None:
        """Start listening; call *on_shift_capture* when the trigger is pressed."""

    @abstractmethod
    def stop(self) -> None:
        """Remove all monitors and release resources."""


class BaseSingleInstance(ABC):
    """Ensures only one process runs at a time and can signal an existing one."""

    @abstractmethod
    def notify_existing_instance(self) -> bool:
        """Send a 'show' signal to an already-running instance.

        Returns True if a running instance was found and notified.
        """

    @abstractmethod
    def start(self, on_show_requested: callable) -> None:
        """Acquire the instance lock and listen for 'show' signals."""

    @abstractmethod
    def stop(self) -> None:
        """Release the instance lock and clean up resources."""
