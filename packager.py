# build.py - Build Windows executable with PyInstaller
import os
import sys
import subprocess
from pathlib import Path
import argparse
import json

def _read_api_key_from_env(env_path: Path) -> str:
    key = ""
    try:
        if env_path.exists():
            for line in env_path.read_text(encoding="utf-8").splitlines():
                if line.strip().startswith("SPEECHMATICS_API_KEY"):
                    parts = line.split("=", 1)
                    if len(parts) == 2:
                        key = parts[1].strip().strip('"').strip("'")
                        break
    except Exception:
        pass
    return key

def _find_built_exe() -> Path:
    dist_dir = Path.cwd() / "dist"
    candidates = list(dist_dir.rglob("SpeechDictation.exe"))
    return candidates[0] if candidates else None

def _write_config_json(exe_path: Path, api_key: str, hotkey: str):
    if not exe_path:
        return
    cfg = {
        "api_key": api_key or "",
        "hotkey": hotkey or "ctrl+`"
    }
    cfg_path = exe_path.parent / "config.json"
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote config.json to: {cfg_path}")

def build_exe(hotkey: str = "ctrl+`"):
    """Build executable using PyInstaller"""
    
    # Install PyInstaller if needed
    try:
        import PyInstaller
    except ImportError:
        print("Installing PyInstaller...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "pyinstaller"])
    
    # Create spec file content
    spec_content = '''
# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ['ui.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('backend.py', '.'),
    ],
    hiddenimports=[
        'pystray',
        'PIL',
        'pyautogui',
        'keyboard',
        'websocket',
        'dotenv',
        'speechmatics',
        'pyaudio',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=None)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='SpeechDictation',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # No console window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='mic.ico' if os.path.exists('mic.ico') else None,
)
'''
    
    # Write spec file
    with open('SpeechDictation.spec', 'w') as f:
        f.write(spec_content)
    
    # Build the executable
    print("Building executable...")
    subprocess.check_call([sys.executable, "-m", "PyInstaller", "SpeechDictation.spec", "--clean"])

    # Post-build: locate exe and write config.json
    exe_path = _find_built_exe()
    api_key = _read_api_key_from_env(Path(".") / ".env")
    _write_config_json(exe_path, api_key, hotkey)

    print("\n✅ Build complete!")
    if exe_path:
        print(f"Executable location: {exe_path}")
    else:
        print(f"Executable not found in dist/. Please check the build output.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Build SpeechDictation exe and generate config.json")
    parser.add_argument("--hotkey", default="ctrl+`", help="Preferred hotkey to toggle recording (e.g., ctrl+alt+space)")
    args = parser.parse_args()
    build_exe(hotkey=args.hotkey)
