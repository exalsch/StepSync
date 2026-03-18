# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for Windows (.exe build)

from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules


PROJECT_ROOT = Path.cwd()
ENTRY_SCRIPT = PROJECT_ROOT / "main.py"

datas = []
binaries = []
hiddenimports = []

for package_name in [
    "customtkinter",
    "darkdetect",
    "docx",
    "mss",
    "PIL",
    "pynput",
    "faster_whisper",
    "onnxruntime",
    "ctranslate2",
    "sounddevice",
    "soundfile",
    "tokenizers",
    "av",
    "huggingface_hub",
    "win32api",
    "win32gui",
    "win32process",
    "win32pipe",
    "win32file",
    "win32con",
    "pywintypes",
    "psutil",
]:
    try:
        hiddenimports += collect_submodules(package_name)
        datas += collect_data_files(package_name)
        binaries += collect_dynamic_libs(package_name)
    except Exception:
        pass

a = Analysis(
    [str(ENTRY_SCRIPT)],
    pathex=[str(PROJECT_ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Exclude macOS-only frameworks — they do not exist on Windows
        "AppKit",
        "Foundation",
        "Quartz",
        "ApplicationServices",
    ],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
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
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="StepSync",
)
