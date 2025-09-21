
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
