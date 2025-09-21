# build.py - Build Windows executable with PyInstaller
import os
import sys
import subprocess
from pathlib import Path

def build_exe():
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
        ('.env', '.'),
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
    
    print("\n✅ Build complete!")
    print(f"Executable location: {Path.cwd() / 'dist' / 'SpeechDictation.exe'}")

if __name__ == "__main__":
    build_exe()