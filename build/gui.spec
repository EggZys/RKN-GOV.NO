# -*- mode: python ; coding: utf-8 -*-
# Сборка основного GUI: Zapret-GUI-NEW.exe (onefile, окно, админ).
# index.html / strategies.json / иконки кладём в КОРЕНЬ _MEIPASS —
# app.py читает их как os.path.join(sys._MEIPASS, "...").
import os
ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(ROOT, "gui", "app.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[
        (os.path.join(ROOT, "gui", "index.html"), "."),
        (os.path.join(ROOT, "gui", "strategies.json"), "."),
        (os.path.join(ROOT, "icon.ico"), "."),
        (os.path.join(ROOT, "icon.png"), "."),
    ],
    hiddenimports=["pystray._win32"],
    hookspath=[], runtime_hooks=[],
    excludes=[
        # pywebview на Windows использует EdgeChromium (pythonnet+WebView2),
        # Qt-бэкенды/qtpy и научный стек не нужны — иначе +120 МБ.
        "PyQt5", "PyQt6", "PySide2", "PySide6", "qtpy",
        "PyQtWebEngine", "PyQt5.QtWebEngineWidgets", "PyQt6.QtWebEngineWidgets",
        "webview.platforms.qt", "webview.platforms.gtk",
        "webview.platforms.cef", "webview.platforms.android", "gi",
        "numpy", "scipy", "pandas", "matplotlib", "mitmproxy",
        "IPython", "tkinter", "test",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="Zapret-GUI-NEW",
    debug=False, bootloader_ignore_signals=False, strip=False,
    upx=False, runtime_tmpdir=None, console=False,
    disable_windowed_traceback=False,
    uac_admin=True,                       # requireAdministrator
    icon=os.path.join(ROOT, "icon.ico"),
)
