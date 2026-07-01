# -*- mode: python ; coding: utf-8 -*-
# Сборка лаунчера/апдейтера: RKN-Setup.exe (onefile, окно, админ).
# web/ (UI) кладём в подпапку _MEIPASS/web — launcher.py читает
# os.path.join(sys._MEIPASS, "web", "index.html").
import os
ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(ROOT, "launcher", "launcher.py")],
    pathex=[ROOT],
    binaries=[],
    datas=[
        (os.path.join(ROOT, "launcher", "web"), "web"),
    ],
    hiddenimports=[
        "cryptography.hazmat.primitives.asymmetric.ed25519",
    ],
    hookspath=[], runtime_hooks=[],
    excludes=[
        # pywebview идёт через EdgeChromium (pythonnet+WebView2). Явно выкидываем
        # Qt/GTK/CEF backend-модули pywebview и прослойку qtpy — иначе тянут Qt-DLL.
        "PyQt5", "PyQt6", "PySide2", "PySide6", "qtpy",
        "PyQtWebEngine", "PyQt5.QtWebEngineWidgets", "PyQt6.QtWebEngineWidgets",
        "webview.platforms.qt", "webview.platforms.gtk",
        "webview.platforms.cef", "webview.platforms.android",
        "gi", "numpy", "scipy", "pandas", "matplotlib", "mitmproxy",
        "IPython", "tkinter", "test", "pystray",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="RKN-Setup",
    debug=False, bootloader_ignore_signals=False, strip=False,
    upx=False, runtime_tmpdir=None, console=False,
    disable_windowed_traceback=False,
    uac_admin=True,                       # requireAdministrator
    icon=os.path.join(ROOT, "icon.ico"),
)
