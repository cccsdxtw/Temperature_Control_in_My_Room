# -*- mode: python ; coding: utf-8 -*-
"""Windows tray program. Build on Windows: pyinstaller packaging/roomfan.spec"""

import os

from PyInstaller.utils.hooks import collect_all

root = os.path.abspath(os.path.join(SPECPATH, ".."))
datas = [(os.path.join(root, "roomfan", "web"), "web")]
binaries = []
hidden = [
    "roomfan.tray_app",
    "pystray._win32",
    "PIL.Image",
    "PIL.ImageDraw",
    "webview",
    "clr",
]
for package in ("miio", "micloud", "webview", "pythonnet"):
    try:
        package_datas, package_binaries, package_hidden = collect_all(package)
    except Exception:
        continue
    datas += package_datas
    binaries += package_binaries
    hidden += package_hidden

a = Analysis(
    [os.path.join(root, "roomfan", "__main__.py")],
    pathex=[root],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="RoomFan",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    uac_admin=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
