from __future__ import annotations

import json
import platform
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(slots=True)
class WindowInfo:
    window_id: int
    owner_name: str
    title: str
    bundle_identifier: str
    left: int
    top: int
    width: int
    height: int

    @property
    def display_name(self) -> str:
        title = self.title.strip() or "Untitled Window"
        return f"{self.owner_name} - {title} ({self.width}x{self.height}) [#{self.window_id}]"


class MacOSWindowManager:
    def __init__(self, logger=None) -> None:
        self._logger = logger or (lambda message: None)
        self._candidate_package_roots = self._build_candidate_package_roots()
        self._source_path = self._resolve_existing_path("native/macos_window_helper.swift")
        self._bundled_binary_path = self._resolve_existing_path("native/macos_window_helper_bin")
        self._binary_path = self._user_cache_dir() / "macos_window_helper"

    @staticmethod
    def is_supported() -> bool:
        return platform.system() == "Darwin"

    def list_windows(self) -> list[WindowInfo]:
        payload = self._run_helper("list-windows")
        windows = [
            WindowInfo(
                window_id=item["id"],
                owner_name=item["owner_name"],
                title=item["title"],
                bundle_identifier=item["bundle_identifier"],
                left=item["left"],
                top=item["top"],
                width=item["width"],
                height=item["height"],
            )
            for item in payload
        ]
        return sorted(windows, key=lambda item: (item.owner_name.lower(), item.title.lower(), item.window_id))

    def has_screen_recording_permission(self) -> bool:
        payload = self._run_helper("preflight-permission")
        return bool(payload and payload.get("granted"))

    def request_screen_recording_permission(self) -> bool:
        payload = self._run_helper("request-permission")
        return bool(payload and payload.get("granted"))

    def capture_window(self, window_id: int, output_path: Path) -> None:
        self._ensure_supported()
        result = subprocess.run(
            ["screencapture", "-x", "-o", "-l", str(window_id), str(output_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            error = result.stderr.strip() or result.stdout.strip() or "Failed to capture the selected window."
            raise RuntimeError(error)
        if not output_path.exists():
            raise RuntimeError("Failed to capture the selected window.")

    def get_window(self, window_id: int) -> WindowInfo | None:
        for window in self.list_windows():
            if window.window_id == window_id:
                return window
        return None

    def _run_helper(self, *args: str) -> list[dict] | dict | None:
        self._ensure_supported()
        self._ensure_helper_binary()
        result = subprocess.run(
            [str(self._binary_path), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            error = result.stderr.strip() or result.stdout.strip() or "Unknown macOS helper failure."
            raise RuntimeError(error)

        if args[0] == "list-windows":
            return json.loads(result.stdout)
        if args[0] in {"preflight-permission", "request-permission"}:
            return json.loads(result.stdout)
        return None

    def _ensure_supported(self) -> None:
        if not self.is_supported():
            raise RuntimeError("Targeted window capture is only supported on macOS.")

    def _ensure_helper_binary(self) -> None:
        if self._bundled_binary_path.exists():
            self._binary_path = self._bundled_binary_path
            return

        binary_dir = self._binary_path.parent
        binary_dir.mkdir(parents=True, exist_ok=True)

        if self._binary_path.exists() and self._binary_path.stat().st_mtime >= self._source_path.stat().st_mtime:
            return

        self._logger("Building macOS window capture helper.")
        result = subprocess.run(
            ["swiftc", "-parse-as-library", str(self._source_path), "-o", str(self._binary_path)],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            error = result.stderr.strip() or result.stdout.strip() or "Failed to build macOS helper."
            raise RuntimeError(error)

    def _build_candidate_package_roots(self) -> list[Path]:
        roots: list[Path] = []
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            base = Path(meipass)
            roots.extend(
                [
                    base / "stepsync",
                    base,
                    base / "Contents" / "Resources" / "stepsync",
                    base / "Contents" / "Frameworks" / "stepsync",
                ]
            )

        roots.append(Path(__file__).resolve().parents[1])

        unique_roots: list[Path] = []
        for root in roots:
            if root not in unique_roots:
                unique_roots.append(root)
        return unique_roots

    def _resolve_existing_path(self, relative_path: str) -> Path:
        for root in self._candidate_package_roots:
            candidate = root / relative_path
            if candidate.exists():
                return candidate
        return self._candidate_package_roots[0] / relative_path

    def _user_cache_dir(self) -> Path:
        return Path.home() / "Library" / "Caches" / "StepSync"
