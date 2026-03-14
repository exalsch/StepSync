#!/bin/zsh
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT_DIR"

if [[ "$OSTYPE" != darwin* ]]; then
  echo "This build script is for macOS only."
  exit 1
fi

mkdir -p build

echo "Compiling macOS window helper..."
swiftc -parse-as-library stepsync/native/macos_window_helper.swift -o build/macos_window_helper_bin

echo "Building StepSync.app with PyInstaller..."
./.venv/bin/pyinstaller --noconfirm --clean packaging/stepsync.spec

echo "Build complete:"
echo "  dist/StepSync.app"
