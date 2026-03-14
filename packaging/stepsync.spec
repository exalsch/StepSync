# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules


PROJECT_ROOT = Path.cwd()
ENTRY_SCRIPT = PROJECT_ROOT / "main.py"
HELPER_BINARY = PROJECT_ROOT / "build" / "macos_window_helper_bin"

datas = [
    (str(PROJECT_ROOT / "stepsync" / "native" / "macos_window_helper.swift"), "stepsync/native"),
]
binaries = []
hiddenimports = []

for package_name in [
    "ApplicationServices",
    "customtkinter",
    "darkdetect",
    "docx",
    "mss",
    "PIL",
    "pynput",
    "Quartz",
    "faster_whisper",
    "onnxruntime",
    "ctranslate2",
    "sounddevice",
    "soundfile",
    "tokenizers",
    "av",
    "huggingface_hub",
]:
    hiddenimports += collect_submodules(package_name)
    datas += collect_data_files(package_name)
    binaries += collect_dynamic_libs(package_name)

if HELPER_BINARY.exists():
    binaries.append((str(HELPER_BINARY), "stepsync/native"))


a = Analysis(
    [str(ENTRY_SCRIPT)],
    pathex=[str(PROJECT_ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

coll = COLLECT(
    EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="StepSync",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
    ),
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="StepSync",
)

app = BUNDLE(
    coll,
    name="StepSync.app",
    icon=None,
    bundle_identifier="com.ludekhl.stepsync",
    info_plist={
        "NSMicrophoneUsageDescription": "StepSync records your microphone audio to transcribe and generate software manuals.",
        "NSScreenCaptureUsageDescription": "StepSync captures your screen or a selected window to include screenshots in generated manuals.",
    },
)
