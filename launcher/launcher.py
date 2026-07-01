# -*- coding: utf-8 -*-
"""
RKN GOV.NO — установщик / апдейтер / точка входа.

Один exe, который качают пользователи. При запуске:
  1) элевейт до админа (манифест PyInstaller requireAdministrator);
  2) первый запуск — выбор папки, установка; повторный — авто-обновление;
  3) качает manifest.json + подпись с сервера, ПРОВЕРЯЕТ Ed25519-подпись
     вшитым публичным ключом ДО любого скачивания;
  4) сверяет SHA256, докачивает изменённые файлы (включая сам GUI-exe);
  5) ставит ярлыки (на ЭТОТ лаунчер) и запускает GUI.

UI — pywebview (web/index.html), мост js_api. Логика скачивания — stdlib
(urllib + hashlib), без зависимости от curl. Проверка подписи — cryptography.
"""
import os, sys, json, ssl, time, threading, hashlib, shutil, subprocess, ctypes
import urllib.request

# ============================================================================
# ВШИТЫЕ НАСТРОЙКИ. Сейчас HTTP-интерим по IP. При переходе на домен:
# заменить SERVER на "https://<домен>" и пересобрать лаунчер.
# Целостность файлов не зависит от HTTP/HTTPS — она гарантируется Ed25519-
# подписью манифеста (публичный ключ ниже; приватный — только на build-ПК).
# ============================================================================
SERVER       = "http://31.57.44.246"
MANIFEST_URL = SERVER + "/manifest.json"
SIG_URL      = SERVER + "/manifest.json.sig"
BASE_URL     = SERVER + "/files/"                    # запасной, если в манифесте нет baseUrl
PUBKEY_HEX   = "d4d7043cffdcb5dc13dc85e16b123264cca4bd1d182760f9b3ad0ac308e1e16d"

APP_NAME          = "RKN GOV.NO"
APP_SUBDIR        = "RKN GOV.NO"        # подпапка внутри выбранной пользователем папки
APP_EXE           = "Zapret-GUI-NEW.exe"
LAUNCHER_EXE_NAME = "RKN-Setup.exe"     # копия лаунчера в папке установки (цель ярлыка)

CREATE_NO_WINDOW = 0x08000000

# Пути, которые НИКОГДА не трогаем при обновлении (пользовательские/рантайм).
# Сверяем по префиксу (со слэшами как в манифесте).
PROTECT_PREFIXES = ("state/",)
PROTECT_EXACT = {
    "lists/list-general-user.txt", "lists/list-exclude-user.txt",
    "lists/ipset-exclude-user.txt", "lists/list-auto.txt",
    "lists/ipset-all.txt", "lists/ipset-all.bak",
}

# ---- ресурсы UI (web/index.html) ----
if getattr(sys, "frozen", False):
    RES_WEB  = os.path.join(sys._MEIPASS, "web")
    SELF_EXE = sys.executable
else:
    RES_WEB  = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
    SELF_EXE = os.path.abspath(__file__)

PROGDATA = os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), APP_NAME)
CFG_PATH = os.path.join(PROGDATA, "launcher.json")

# ============================================================================
# Права администратора
# ============================================================================
def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False

def elevate():
    if getattr(sys, "frozen", False):
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, None, None, 1)
    else:
        params = '"%s"' % os.path.abspath(__file__)
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)
    sys.exit(0)

# ============================================================================
# Состояние (читается из UI через get_state)
# ============================================================================
class St:
    def __init__(self):
        self.lock = threading.Lock()
        self.mode = "install"          # install | update
        self.phase = "idle"            # idle | checking | downloading | done | error
        self.progress = {"cur": 0, "total": 0, "file": "", "pct": 0}
        self.log = []
        self.error = ""
        self.parent = os.environ.get("ProgramFiles", r"C:\Program Files")
        self.finished = False

S = St()

def log(msg):
    with S.lock:
        S.log.append(str(msg))
        if len(S.log) > 500:
            del S.log[:200]

def set_phase(p):
    with S.lock: S.phase = p

def set_error(msg):
    with S.lock:
        S.phase = "error"; S.error = str(msg)
    log("[ОШИБКА] " + str(msg))

def set_progress(cur, total, fname):
    with S.lock:
        S.progress = {"cur": cur, "total": total, "file": fname, "pct": 0}

def set_pct(done, total_bytes):
    pct = int(done * 100 / total_bytes) if total_bytes else 0
    with S.lock:
        S.progress["pct"] = max(0, min(100, pct))

# ============================================================================
# Конфиг лаунчера (ProgramData) и локальный манифест установки
# ============================================================================
def load_cfg():
    try:
        with open(CFG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def save_cfg(cfg):
    try:
        os.makedirs(PROGDATA, exist_ok=True)
        with open(CFG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

def load_installed(install_dir):
    try:
        with open(os.path.join(install_dir, "installed.json"), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}

def save_installed(install_dir, manifest):
    try:
        with open(os.path.join(install_dir, "installed.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

# ============================================================================
# Сеть и целостность
# ============================================================================
_SSL = ssl.create_default_context()   # системный доверенный store Windows

def http_get(url, timeout=30, retries=3):
    last = None
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "RKN-Setup"})
            with urllib.request.urlopen(req, timeout=timeout, context=_SSL) as r:
                return r.read()
        except Exception as e:
            last = e
            time.sleep(1.5 * (i + 1))
    raise last

def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def verify_signature(manifest_bytes, sig_bytes):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    pk = Ed25519PublicKey.from_public_bytes(bytes.fromhex(PUBKEY_HEX))
    pk.verify(sig_bytes, manifest_bytes)   # бросает InvalidSignature при провале

def download_file(url, dest, expect_sha):
    """Качает url в dest.part, проверяет SHA256, атомарно применяет.
       Для запущенного .exe делает fallback через переименование старого в .old."""
    tmp = dest + ".part"
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    h = hashlib.sha256()
    req = urllib.request.Request(url, headers={"User-Agent": "RKN-Setup"})
    with urllib.request.urlopen(req, timeout=90, context=_SSL) as r:
        total = int(r.headers.get("Content-Length", 0))
        done = 0
        with open(tmp, "wb") as f:
            while True:
                chunk = r.read(65536)
                if not chunk:
                    break
                f.write(chunk); h.update(chunk); done += len(chunk)
                set_pct(done, total)
    if expect_sha and h.hexdigest().lower() != expect_sha.lower():
        try: os.remove(tmp)
        except Exception: pass
        raise ValueError("SHA256 не совпал: %s" % os.path.basename(dest))
    _apply_file(tmp, dest)

def _apply_file(tmp, dest):
    try:
        os.replace(tmp, dest)
        return
    except PermissionError:
        pass  # файл занят (напр., запущенный exe) — попробуем через .old
    old = dest + ".old"
    try:
        if os.path.exists(old):
            os.remove(old)
    except Exception:
        pass
    try:
        os.replace(dest, old)     # переименование занятого exe на Windows разрешено
        os.replace(tmp, dest)
    except Exception as e:
        try: os.remove(tmp)
        except Exception: pass
        raise e

def _is_protected(path):
    p = path.replace("\\", "/")
    if p in PROTECT_EXACT:
        return True
    return any(p.startswith(pre) for pre in PROTECT_PREFIXES)

# ============================================================================
# Установка / обновление
# ============================================================================
def run_install(install_dir, desktop=True):
    set_phase("checking")
    log("Загружаю манифест обновления…")
    mani_b = http_get(MANIFEST_URL)
    sig_b  = http_get(SIG_URL)

    log("Проверяю подпись манифеста…")
    verify_signature(mani_b, sig_b)          # провал → исключение → стоп
    mani = json.loads(mani_b.decode("utf-8"))
    base = mani.get("baseUrl") or BASE_URL
    files = mani.get("files", [])
    log("Версия на сервере: %s" % mani.get("version", "?"))

    installed = load_installed(install_dir)
    inst_map = {f["path"]: f.get("sha256", "") for f in installed.get("files", [])}

    todo = []
    for f in files:
        rel = f["path"]
        dest = os.path.join(install_dir, rel.replace("/", os.sep))
        if _is_protected(rel) and os.path.exists(dest):
            continue  # не перезаписываем пользовательские файлы, если уже есть
        need = (not os.path.exists(dest)) or inst_map.get(rel) != f.get("sha256")
        if not need and os.path.exists(dest):
            # глубокая проверка на случай побитого файла на диске
            try:
                if sha256_file(dest).lower() != f.get("sha256", "").lower():
                    need = True
            except Exception:
                need = True
        if need:
            todo.append(f)

    total = len(todo)
    if total == 0:
        log("Всё актуально — обновление не требуется.")
    else:
        set_phase("downloading")
        log("К загрузке файлов: %d" % total)
        skipped = []
        for i, f in enumerate(todo, 1):
            rel = f["path"]
            dest = os.path.join(install_dir, rel.replace("/", os.sep))
            url = base + (f.get("url") or rel)
            set_progress(i, total, rel)
            try:
                download_file(url, dest, f.get("sha256"))
                log("[OK] %s" % rel)
            except Exception as e:
                # запущенный GUI-exe и т.п. — пропускаем, обновится в следующий раз
                skipped.append(rel)
                log("[пропуск] %s (%s)" % (rel, e))
        if skipped:
            log("Пропущено (файлы заняты, обновятся позже): %d" % len(skipped))

    save_installed(install_dir, mani)
    _cleanup_old(install_dir)
    make_shortcuts(install_dir, desktop=desktop)
    log("Готово.")

def _cleanup_old(install_dir):
    for root, _dirs, names in os.walk(install_dir):
        for n in names:
            if n.endswith(".old") or n.endswith(".part"):
                try: os.remove(os.path.join(root, n))
                except Exception: pass

# ============================================================================
# Ярлыки
# ============================================================================
def _make_lnk(lnk_path, target, workdir, icon):
    ps = ("$s=New-Object -ComObject WScript.Shell;"
          "$l=$s.CreateShortcut('%s');"
          "$l.TargetPath='%s';"
          "$l.WorkingDirectory='%s';"
          "$l.IconLocation='%s,0';"
          "$l.Description='%s';"
          "$l.Save()") % (lnk_path, target, workdir, icon, APP_NAME)
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
                   creationflags=CREATE_NO_WINDOW)

def make_shortcuts(install_dir, desktop=True):
    # Копию лаунчера кладём рядом (как "RKN-Setup.exe") — чтобы можно было
    # переустановить/обновить вручную. Но ЯРЛЫКИ указывают на само приложение,
    # а не на лаунчер: клик по иконке = сразу программа, без окна установщика.
    launcher_dst = os.path.join(install_dir, LAUNCHER_EXE_NAME)
    try:
        if os.path.abspath(SELF_EXE).lower() != launcher_dst.lower() and getattr(sys, "frozen", False):
            shutil.copy2(SELF_EXE, launcher_dst)
    except Exception:
        pass
    app_exe = os.path.join(install_dir, APP_EXE)     # цель ярлыков и иконка

    # Ярлык в меню Пуск создаём всегда.
    startmenu = os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"),
                             r"Microsoft\Windows\Start Menu\Programs")
    sm_lnk = os.path.join(startmenu, APP_NAME + ".lnk")
    try:
        os.makedirs(os.path.dirname(sm_lnk), exist_ok=True)
        _make_lnk(sm_lnk, app_exe, install_dir, app_exe)
    except Exception as e:
        log("[ярлык] Пуск: не удалось (%s)" % e)

    # Ярлык на рабочем столе — по галочке. Если снята — убираем существующий.
    up = os.environ.get("USERPROFILE", "")
    if up:
        d_lnk = os.path.join(up, "Desktop", APP_NAME + ".lnk")
        if desktop:
            try:
                _make_lnk(d_lnk, app_exe, install_dir, app_exe)
            except Exception as e:
                log("[ярлык] рабочий стол: не удалось (%s)" % e)
        else:
            try:
                if os.path.exists(d_lnk):
                    os.remove(d_lnk)
            except Exception:
                pass

def launch_gui(install_dir):
    app = os.path.join(install_dir, APP_EXE)
    if os.path.exists(app):
        subprocess.Popen([app], cwd=install_dir)

# ============================================================================
# Worker
# ============================================================================
def worker_install(parent, run_after=True, desktop=True):
    try:
        install_dir = os.path.join(parent, APP_SUBDIR)
        os.makedirs(install_dir, exist_ok=True)
        save_cfg({"install_dir": install_dir, "desktop": bool(desktop)})
        run_install(install_dir, desktop=desktop)
        set_phase("done")
        with S.lock: S.finished = True
        time.sleep(1.0)
        if run_after:
            launch_gui(install_dir)
        time.sleep(0.4)
        try: window.destroy()
        except Exception: pass
    except Exception as e:
        set_error(e)

# ============================================================================
# JS API (мост pywebview)
# ============================================================================
import webview
window = None

class Api:
    def get_state(self):
        with S.lock:
            return {"mode": S.mode, "phase": S.phase, "progress": dict(S.progress),
                    "log": list(S.log[-120:]), "error": S.error, "finished": S.finished,
                    "parent": S.parent, "subdir": APP_SUBDIR, "app": APP_NAME}

    def browse(self):
        try:
            folder = getattr(webview, "FileDialog", None)
            dtype = folder.FOLDER if folder else webview.FOLDER_DIALOG
        except Exception:
            dtype = webview.FOLDER_DIALOG
        try:
            res = window.create_file_dialog(dtype)
        except Exception:
            res = None
        if res:
            with S.lock:
                S.parent = res[0]
            return {"parent": res[0]}
        return {"parent": S.parent}

    def install(self, parent="", run_after=True, desktop=True):
        p = parent or S.parent
        with S.lock:
            S.parent = p
        threading.Thread(target=worker_install,
                         args=(p, bool(run_after), bool(desktop)), daemon=True).start()
        return {"ok": True}

    def close(self):
        try: window.destroy()
        except Exception: pass

# ============================================================================
# main
# ============================================================================
def main():
    global window
    if not is_admin():
        elevate(); return

    cfg = load_cfg()
    prev = cfg.get("install_dir")
    if prev and os.path.exists(os.path.join(prev, APP_EXE)):
        # уже установлено → режим авто-обновления, запускаем сразу.
        # Предпочтение по ярлыку на рабочем столе берём из сохранённого конфига.
        S.mode = "update"
        S.parent = os.path.dirname(prev)
        threading.Thread(target=worker_install,
                         args=(S.parent, True, cfg.get("desktop", True)), daemon=True).start()
    else:
        S.mode = "install"
        S.parent = os.environ.get("ProgramFiles", r"C:\Program Files")

    api = Api()
    window = webview.create_window(
        "%s — установка" % APP_NAME,
        url=os.path.join(RES_WEB, "index.html"),
        js_api=api,
        width=560, height=540, resizable=False,
        background_color="#0c0f17",
    )
    webview.start()

if __name__ == "__main__":
    main()
