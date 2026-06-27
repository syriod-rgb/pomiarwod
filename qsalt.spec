# -*- mode: python ; coding: utf-8 -*-
"""
Specyfikacja PyInstaller dla Q-Salt (tryb --onedir).
Buduj:  pyinstaller --clean --noconfirm qsalt.spec
Wynik:  dist/Q-Salt/Q-Salt.exe  (folder samodzielny, bez instalacji Pythona)

Tryb --onedir (a nie --onefile): szybszy start i mniej fałszywych alarmów
antywirusów niż pojedynczy plik samorozpakowujący.
"""

block_cipher = None

hidden = [
    "matplotlib.backends.backend_tkagg",
    "openpyxl",
    "xlrd",
    "pandas",
    "numpy",
]

a = Analysis(
    ["Q-Salt.pyw"],
    pathex=[],
    binaries=[],
    datas=[("qsalt.ico", ".")],
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest", "PyInstaller", "_pytest"],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Q-Salt",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,            # aplikacja okienkowa (bez czarnej konsoli)
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="qsalt.ico",
    version="version_info.txt",
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Q-Salt",
)
