# -*- coding: utf-8 -*-
"""
RKN GOV.NO - VPN-style GUI (Python + pywebview / WebView2)
Порт логики из zapret.bat: стратегии, запуск winws2, тесты, диагностика.
"""
import os, sys, ctypes, threading, queue, subprocess, time, json, re

# ----------------------------------------------------------------------------
# Пути
# ----------------------------------------------------------------------------
if getattr(sys, "frozen", False):
    # PyInstaller onefile: внешние данные (bin/lua/lists/state) лежат рядом с exe,
    # GUI-ресурсы (index.html, strategies.json, иконки) вшиты внутрь (_MEIPASS).
    ROOT = os.path.dirname(sys.executable)
    GUI  = sys._MEIPASS
    ICON = os.path.join(sys._MEIPASS, "icon.ico")
else:
    GUI  = os.path.dirname(os.path.abspath(__file__))
    ROOT = os.path.dirname(GUI)
    ICON = os.path.join(ROOT, "icon.ico")
BIN   = os.path.join(ROOT, "bin")
LUA   = os.path.join(ROOT, "lua")
LISTS = os.path.join(ROOT, "lists")
STATE = os.path.join(ROOT, "state")
WINWS = os.path.join(BIN, "winws2.exe")
os.makedirs(STATE, exist_ok=True)

CREATE_NO_WINDOW = 0x08000000

APP_NAME = "RKN GOV.NO"
VERSION  = "2026.07.01"   # единый источник версии (читается tools/publish.py для манифеста)
TASK_NAME = "RKN_GOV_NO_autostart"
UPDATE_TASK_NAME = "RKN_GOV_NO_update"
CFG_PATH = os.path.join(STATE, "gui-config.json")

# ----------------------------------------------------------------------------
# Конфиг GUI (автоподключение, тема)
# ----------------------------------------------------------------------------
def load_cfg():
    cfg = {"autoconnect": False, "theme": "dark",
           "autoupdate": True, "autohostlist": False,
           "ipsources": ["flowseal"], "lastupdate": 0, "migrated_v1": False}
    try:
        with open(CFG_PATH, "r", encoding="utf-8") as f:
            cfg.update(json.load(f))
    except Exception:
        pass
    return cfg

def save_cfg(cfg):
    try:
        with open(CFG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    except Exception:
        pass

# ----------------------------------------------------------------------------
# Автозапуск с Windows — через Планировщик (RL HIGHEST = без UAC при логине)
# ----------------------------------------------------------------------------
def autostart_enabled():
    r = subprocess.run(["schtasks", "/Query", "/TN", TASK_NAME],
                       capture_output=True, text=True, creationflags=CREATE_NO_WINDOW,
                       encoding="utf-8", errors="ignore")
    return r.returncode == 0

def autostart_set(enable):
    if enable:
        if getattr(sys, "frozen", False):
            tr = '"%s"' % sys.executable  # сам exe
        else:
            tr = '"%s" "%s"' % (sys.executable, os.path.abspath(__file__))
        subprocess.run(["schtasks", "/Create", "/TN", TASK_NAME, "/TR", tr,
                        "/SC", "ONLOGON", "/RL", "HIGHEST", "/F"],
                       capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
    else:
        subprocess.run(["schtasks", "/Delete", "/TN", TASK_NAME, "/F"],
                       capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
    return autostart_enabled()

# ----------------------------------------------------------------------------
# Авто-обновление списков по расписанию — отдельная задача Планировщика,
# которая запускает exe в headless-режиме (--update) раз в сутки.
# ----------------------------------------------------------------------------
def autoupdate_enabled():
    r = subprocess.run(["schtasks", "/Query", "/TN", UPDATE_TASK_NAME],
                       capture_output=True, text=True, creationflags=CREATE_NO_WINDOW,
                       encoding="utf-8", errors="ignore")
    return r.returncode == 0

def autoupdate_set(enable):
    if enable:
        if getattr(sys, "frozen", False):
            tr = '"%s" --update' % sys.executable
        else:
            tr = '"%s" "%s" --update' % (sys.executable, os.path.abspath(__file__))
        subprocess.run(["schtasks", "/Create", "/TN", UPDATE_TASK_NAME, "/TR", tr,
                        "/SC", "DAILY", "/ST", "12:00", "/RL", "HIGHEST", "/F"],
                       capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
    else:
        subprocess.run(["schtasks", "/Delete", "/TN", UPDATE_TASK_NAME, "/F"],
                       capture_output=True, text=True, creationflags=CREATE_NO_WINDOW)
    return autoupdate_enabled()

# ----------------------------------------------------------------------------
# Самоповышение прав (нужно для winws2 / WinDivert / sc / taskkill)
# ----------------------------------------------------------------------------
def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except Exception:
        return False

def elevate():
    if getattr(sys, "frozen", False):
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, None, None, 1)
    else:
        params = '"%s"' % os.path.abspath(__file__)
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)
    sys.exit(0)

# ----------------------------------------------------------------------------
# Хелперы запуска процессов (всё скрыто, без мелькающих окон)
# ----------------------------------------------------------------------------
def run(cmd, timeout=None, capture=True):
    try:
        return subprocess.run(cmd, capture_output=capture, text=True,
                              timeout=timeout, creationflags=CREATE_NO_WINDOW,
                              encoding="utf-8", errors="ignore")
    except Exception:
        return None

def run_ok(cmd, timeout=None):
    r = run(cmd, timeout=timeout)
    return bool(r) and r.returncode == 0

# ----------------------------------------------------------------------------
# Стратегии — единый источник правды: gui/strategies.json
# (код больше НЕ содержит таблицу; правка стратегий — только в JSON)
# ----------------------------------------------------------------------------
STRAT_PATH = os.path.join(GUI, "strategies.json")
DQ = "--lua-desync=fake:blob=quic_google:repeats=6"
QL = "--filter-l7=quic"
STRAT = {}
PRIORITY = []
RECOMMENDED = "bc"
STRAT_ERROR = ""

def load_strategies():
    global STRAT, PRIORITY, RECOMMENDED, DQ, QL, STRAT_ERROR
    try:
        with open(STRAT_PATH, "r", encoding="utf-8") as f:
            j = json.load(f)
        STRAT = j["strategies"]
        d = j.get("defaults", {})
        DQ = d.get("dquic", DQ)
        QL = d.get("ql7", QL)
        PRIORITY = [k for k in j.get("priority", list(STRAT.keys())) if k in STRAT]
        RECOMMENDED = j.get("recommended") or next(iter(STRAT), "bc")
        STRAT_ERROR = ""
    except Exception as e:
        STRAT, PRIORITY, STRAT_ERROR = {}, [], str(e)

load_strategies()

def get_def(key):
    if key not in STRAT:
        return None
    d = dict(STRAT[key])
    d.setdefault("dquic", DQ)
    d.setdefault("ql7", QL)
    d["key"] = key
    return d

# ----------------------------------------------------------------------------
# Источники списков (data-driven — новые источники добавляются записью в dict)
# ----------------------------------------------------------------------------
_FS_RAW = "https://raw.githubusercontent.com/Flowseal/zapret-discord-youtube/refs/heads/main"
# Базовые ДОМЕННЫЕ списки — синкаются с Flowseal /lists/. *-user.txt НЕ трогаем.
DOMAIN_SOURCES = {
    "list-general.txt": _FS_RAW + "/lists/list-general.txt",
    "list-google.txt":  _FS_RAW + "/lists/list-google.txt",
    "list-exclude.txt": _FS_RAW + "/lists/list-exclude.txt",
    "ipset-exclude.txt": _FS_RAW + "/lists/ipset-exclude.txt",
}
# IP/CIDR-источники (мультивыбор). При >1 выбранном — локальное слияние+суммаризация.
IP_SOURCES = {
    "flowseal":          {"name": "Flowseal ipset-service", "url": _FS_RAW + "/.service/ipset-service.txt", "default": True},
    "refilter_full":     {"name": "re:filter (ipsum)",      "url": "https://github.com/1andrevich/Re-filter-lists/releases/latest/download/ipsum.lst", "default": False},
    "refilter_community":{"name": "re:filter community",    "url": "https://github.com/1andrevich/Re-filter-lists/releases/latest/download/community_ips.lst", "default": False},
    "refilter_discord":  {"name": "re:filter discord",      "url": "https://github.com/1andrevich/Re-filter-lists/releases/latest/download/discord_ips.lst", "default": False},
    "krs":               {"name": "КРС (antifilter community)", "url": "https://community.antifilter.download/list/community.lst", "default": False},
}

# Поддерживает ли winws2 нативный авто-хостлист (--hostlist-auto). Определяем
# один раз по строкам в бинаре (не требует запуска exe / прав админа).
def _detect_hostlist_auto():
    try:
        with open(WINWS, "rb") as f:
            return b"hostlist-auto" in f.read()
    except Exception:
        return False

HOSTLIST_AUTO_OK = _detect_hostlist_auto()

# ----------------------------------------------------------------------------
# IP-суммаризация (stdlib ipaddress): слияние CIDR + вычитание exclude
# ----------------------------------------------------------------------------
import ipaddress

def _parse_cidrs(lines):
    for ln in lines:
        ln = ln.split("#")[0].split(";")[0].strip()
        if not ln:
            continue
        try:
            yield ipaddress.ip_network(ln, strict=False)
        except ValueError:
            pass

def summarize_ipset(all_lines, exclude_lines):
    """Сливает все CIDR из all_lines, вычитает exclude, схлопывает в минимум сетей.
       IPv4 и IPv6 обрабатываются раздельно (collapse_addresses не смешивает версии)."""
    nets = list(_parse_cidrs(all_lines))
    excl = list(_parse_cidrs(exclude_lines))
    kept4, kept6 = [], []
    for n in nets:
        pieces = [n]
        for e in excl:
            if e.version != n.version:
                continue
            np = []
            for p in pieces:
                if p.version == e.version and p.overlaps(e):
                    try:
                        np.extend(p.address_exclude(e))
                    except ValueError:
                        pass  # p целиком внутри e -> выкидываем
                else:
                    np.append(p)
            pieces = np
        (kept4 if n.version == 4 else kept6).extend(pieces)
    out = [str(c) for c in ipaddress.collapse_addresses(kept4)]
    out += [str(c) for c in ipaddress.collapse_addresses(kept6)]
    return out

TPL = ('--wf-tcp-out=80,443,2053,2083,2087,2096,8443 --wf-udp-out=443,19294-19344,50000-50100 '
 '--lua-init=@"{LUA}\\zapret-lib.lua" --lua-init=@"{LUA}\\zapret-antidpi.lua" '
 '--blob=quic_google:@"{BIN}\\quic_initial_www_google_com.bin" --blob=quic_discord:@"{BIN}\\quic_initial_dbankcloud_ru.bin" '
 '--blob=tls_google:@"{BIN}\\tls_clienthello_www_google_com.bin" --blob=tls_4pda:@"{BIN}\\tls_clienthello_4pda_to.bin" '
 '--blob=tls_max:@"{BIN}\\tls_clienthello_max_ru.bin" --blob=blob_stun:@"{BIN}\\stun.bin" '
 '--filter-udp=443 {QL7} --hostlist="{L}\\list-general.txt" --hostlist="{L}\\list-general-user.txt" '
 '--hostlist-exclude="{L}\\list-exclude.txt" --hostlist-exclude="{L}\\list-exclude-user.txt" '
 '--ipset-exclude="{L}\\ipset-exclude.txt" --ipset-exclude="{L}\\ipset-exclude-user.txt" '
 '--payload=quic_initial {DQUIC} --new '
 '--filter-udp=19294-19344,50000-50100 --filter-l7=discord,stun --payload=stun,discord_ip_discovery '
 '--lua-desync=fake:blob=quic_discord:repeats=6 --new '
 '--filter-tcp=2053,2083,2087,2096,8443 --filter-l7=tls --hostlist-domains=discord.media --payload=tls_client_hello {DG} --new '
 '--filter-tcp=443 --filter-l7=tls --hostlist="{L}\\list-google.txt" --payload=tls_client_hello {DG} --new '
 '--filter-tcp=80,443 --filter-l7=tls,http --hostlist="{L}\\list-general.txt" --hostlist="{L}\\list-general-user.txt" '
 '--hostlist-exclude="{L}\\list-exclude.txt" --hostlist-exclude="{L}\\list-exclude-user.txt" '
 '--ipset-exclude="{L}\\ipset-exclude.txt" --ipset-exclude="{L}\\ipset-exclude-user.txt" '
 '{AUTOHL}--payload=tls_client_hello,http_req {DGEN} --new '
 '--filter-udp=443 {QL7} --ipset="{L}\\ipset-all.txt" --hostlist-exclude="{L}\\list-exclude.txt" '
 '--hostlist-exclude="{L}\\list-exclude-user.txt" --ipset-exclude="{L}\\ipset-exclude.txt" '
 '--ipset-exclude="{L}\\ipset-exclude-user.txt" --payload=quic_initial {DQUIC} --new '
 '--filter-tcp=80,443,8443 --filter-l7=tls,http --ipset="{L}\\ipset-all.txt" '
 '--hostlist-exclude="{L}\\list-exclude.txt" --hostlist-exclude="{L}\\list-exclude-user.txt" '
 '--ipset-exclude="{L}\\ipset-exclude.txt" --ipset-exclude="{L}\\ipset-exclude-user.txt" '
 '--payload=tls_client_hello,http_req {DGEN}')

def build_cmdline(d):
    s = TPL.replace("{LUA}", LUA).replace("{BIN}", BIN).replace("{L}", LISTS)
    s = (s.replace("{QL7}", d["ql7"]).replace("{DQUIC}", d["dquic"])
          .replace("{DG}", d["dg"]).replace("{DGEN}", d["dgen"]))
    # Авто-хостлист: домены, которые DPI режет, winws сам добавляет в list-auto.txt.
    # Только если поддерживается бинарём и включено в настройках.
    if HOSTLIST_AUTO_OK and load_cfg().get("autohostlist", True):
        autohl = ('--hostlist-auto="%s\\list-auto.txt" --hostlist-auto-fail-threshold=3 '
                  '--hostlist-auto-fail-time=60 --hostlist-auto-retrans-threshold=3 ' % LISTS)
    else:
        autohl = ""
    s = s.replace("{AUTOHL}", autohl)
    return s

# ----------------------------------------------------------------------------
# Состояние
# ----------------------------------------------------------------------------
class St:
    def __init__(self):
        self.lock = threading.Lock()
        self.lines = []                 # [{t,k}]
        self.busy = False
        self.task = ""
        self.q = queue.Queue()
        self.status = {"current":"(не запущено)", "running":False, "ip":"ВКЛ", "last":"-"}
        self.cancel = False
        self.progress = None            # {"cur":int,"total":int,"label":str} во время перебора
        self.issues = []                # структурные проблемы диагностики с кнопками "починить"
        self.run = True

S = St()

def set_issues(lst):
    with S.lock:
        S.issues = list(lst)

def log(t, k=""):
    with S.lock:
        S.lines.append({"t":str(t), "k":k})
        if len(S.lines) > 4000:
            del S.lines[:1000]

def hr():  log("-"*48, "dim")
def clr():
    with S.lock:
        S.lines.clear()

def read_first_line(path):
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.readline().strip()
    except Exception:
        return ""

def write_text(path, text):
    try:
        with open(path, "w", encoding="ascii", errors="ignore") as f:
            f.write(text)
    except Exception:
        pass

# ----------------------------------------------------------------------------
# Движок (порт zapret.bat)
# ----------------------------------------------------------------------------
def winws_running():
    r = run(["tasklist", "/FI", "IMAGENAME eq winws2.exe"])
    return bool(r) and ("winws2.exe" in (r.stdout or ""))

def kill_winws():
    run(["taskkill", "/F", "/IM", "winws2.exe"])

def start_watch():
    kd = os.path.join(BIN, "_killdriver.cmd")
    if os.path.exists(kd):
        try:
            subprocess.Popen([kd], cwd=BIN, creationflags=CREATE_NO_WINDOW,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

def launch_winws(d):
    cmd = '"%s" %s' % (WINWS, build_cmdline(d))
    try:
        logf = open(os.path.join(STATE, "winws2.log"), "wb")
    except Exception:
        logf = subprocess.DEVNULL
    subprocess.Popen(cmd, cwd=BIN, creationflags=CREATE_NO_WINDOW,
                     stdout=logf, stderr=logf, stdin=subprocess.DEVNULL)
    try:
        if logf is not subprocess.DEVNULL: logf.close()
    except Exception:
        pass

def cq(url):
    # True, если получили реальный HTTP-ответ (TLS/запрос прошли = DPI не блокирует).
    # Блокировка обычно даёт код 000 / таймаут -> False.
    r = run(["curl.exe", "-s", "-o", "NUL", "-w", "%{http_code}",
             "--connect-timeout", "4", "--max-time", "7", url], timeout=9)
    if not r:
        return False
    try:
        return int((r.stdout or "").strip()) >= 200
    except Exception:
        return False

def refresh_ip():
    # Семантика: ВКЛ = полный ipset активен (норма); ВЫКЛ = свёрнут до заглушки.
    S.status["ip"] = "ВЫКЛ" if os.path.exists(os.path.join(LISTS, "ipset-all.bak")) else "ВКЛ"

def apply(key, quiet=False):
    d = get_def(key)
    if not d:
        log("Неизвестная стратегия: %s" % key, "err"); return False
    if not quiet:
        log("Применяю стратегию: %s" % d["name"], "head")
    kill_winws(); start_watch(); launch_winws(d); time.sleep(2)
    if winws_running():
        S.status["current"] = d["name"]; S.status["running"] = True
        write_text(os.path.join(STATE, "current.txt"), key)
        log("[ OK ] Подключено — %s" % d["name"], "ok")
        return True
    S.status["current"] = "(ошибка запуска)"; S.status["running"] = False
    log("[ ! ] winws2 не стартовал (%s). Попробуйте другую стратегию или Диагностику." % d["name"], "err")
    return False

def stop_all():
    log("Отключение…", "head")
    kill_winws()
    run(["sc", "stop", "WinDivert"]); run(["sc", "delete", "WinDivert"])
    write_text(os.path.join(STATE, "current.txt"), "")
    S.status["current"] = "(остановлено)"; S.status["running"] = False
    log("[ OK ] Отключено.", "ok")

def test_current():
    clr(); log("Тест текущей: %s" % S.status["current"], "head"); hr()
    sites = [("YouTube","https://www.youtube.com"),("YouTube img","https://i.ytimg.com"),
             ("Discord","https://discord.com"),("Instagram","https://www.instagram.com"),
             ("WhatsApp","https://web.whatsapp.com"),("Google","https://www.google.com")]
    ok = 0
    for n,u in sites:
        if cq(u): ok += 1; log("[  OK  ]  %s" % n, "ok")
        else: log("[ FAIL ]  %s" % n, "err")
    hr(); log("Итог: %d из %d" % (ok, len(sites)), "head")

def test_one(key):
    d = get_def(key); kill_winws(); launch_winws(d)
    for _ in range(6):                      # ~3с прогрева, отзывчиво к отмене
        if S.cancel: return 0, d
        time.sleep(0.5)
    ok = 0
    for u in ("https://www.youtube.com","https://discord.com","https://i.ytimg.com"):
        if S.cancel: break
        if cq(u): ok += 1
    return ok, d

def test_all():
    clr(); log("Тест ВСЕХ стратегий (YouTube + Discord + ytimg)", "head"); hr()
    kill_winws(); S.status["current"] = "(тест…)"; S.status["running"] = False
    best, bestn = None, -1
    total = len(PRIORITY)
    for i, v in enumerate(PRIORITY, 1):
        if S.cancel: log("Перебор отменён пользователем.", "warn"); break
        S.progress = {"cur": i, "total": total, "label": get_def(v)["name"]}
        ok, d = test_one(v)
        k = "ok" if ok >= 2 else ("warn" if ok == 1 else "err")
        log("  %-12s : %d / 3" % (d["name"], ok), k)
        if ok > bestn: bestn, best = ok, v
        kill_winws()
    S.progress = None
    hr()
    if best and bestn >= 1:
        log("Лучшая: %s  ( %d / 3 ) — применяю" % (get_def(best)["name"], bestn), "head")
        apply(best, quiet=True)
        write_text(os.path.join(STATE, "last.txt"), best)
        S.status["last"] = get_def(best)["name"]
    else:
        log("Ни одна стратегия не пробила цели. Откройте Диагностику.", "err")

def auto_pick():
    clr(); log("Авто-подбор рабочей стратегии (по приоритету)", "head"); hr()
    kill_winws()
    order = []
    lk = read_first_line(os.path.join(STATE, "last.txt"))
    if lk: order.append(lk)
    order += PRIORITY
    seen = set()
    order = [v for v in order if not (v in seen or seen.add(v))]
    found = False
    total = len(order)
    for i, v in enumerate(order, 1):
        if S.cancel: log("Перебор отменён пользователем.", "warn"); break
        S.progress = {"cur": i, "total": total, "label": get_def(v)["name"]}
        ok, d = test_one(v)
        k = "ok" if ok >= 2 else ("warn" if ok == 1 else "err")
        log("  %-12s : %d / 3" % (d["name"], ok), k)
        if ok >= 2:
            found = True
            S.status["current"] = d["name"]; S.status["running"] = True; S.status["last"] = d["name"]
            write_text(os.path.join(STATE, "last.txt"), v)
            write_text(os.path.join(STATE, "current.txt"), v)
            start_watch()
            break
        kill_winws()
    S.progress = None
    hr()
    if found: log("Подключено: %s" % S.status["current"], "ok")
    elif S.cancel: S.status["current"] = "(отменено)"
    else: log("Не нашлось рабочей стратегии. Откройте Диагностику.", "err"); S.status["current"] = "(не подобрано)"

# ----------------------------------------------------------------------------
# Тесты стратегий в стиле Flowseal (порт utils/test zapret.ps1).
#   standard — HTTP/TLS1.2/TLS1.3 + ping по списку целей;
#   dpi      — DPI TCP 16-20 freeze по suite hyperion-cs (на время теста ipset → any).
# Перебираются стратегии этого проекта (strategies.json). Вывод — в Журнал.
# ----------------------------------------------------------------------------
import concurrent.futures

# Цели для standard-теста (1:1 с Zapret/utils/targets.txt; PING:ip — только пинг).
STD_TARGETS = [
    ("DiscordMain",          "https://discord.com"),
    ("DiscordGateway",       "https://gateway.discord.gg"),
    ("DiscordCDN",           "https://cdn.discordapp.com"),
    ("DiscordUpdates",       "https://updates.discord.com"),
    ("YouTubeWeb",           "https://www.youtube.com"),
    ("YouTubeShort",         "https://youtu.be"),
    ("YouTubeImage",         "https://i.ytimg.com"),
    ("YouTubeVideoRedirect", "https://redirector.googlevideo.com"),
    ("GoogleMain",           "https://www.google.com"),
    ("GoogleGstatic",        "https://www.gstatic.com"),
    ("CloudflareWeb",        "https://www.cloudflare.com"),
    ("CloudflareCDN",        "https://cdnjs.cloudflare.com"),
    ("CloudflareDNS1111",    "PING:1.1.1.1"),
    ("CloudflareDNS1001",    "PING:1.0.0.1"),
    ("GoogleDNS8888",        "PING:8.8.8.8"),
    ("GoogleDNS8844",        "PING:8.8.4.4"),
    ("Quad9DNS9999",         "PING:9.9.9.9"),
]
TLS_TESTS = [("HTTP", ["--http1.1"]),
             ("TLS1.2", ["--tlsv1.2", "--tls-max", "1.2"]),
             ("TLS1.3", ["--tlsv1.3", "--tls-max", "1.3"])]
DPI_SUITE_URL = "https://hyperion-cs.github.io/dpi-checkers/ru/tcp-16-20/suite.v2.json"
TEST_TIMEOUT  = 5
DPI_RANGE     = 65536
WARMUP_SEC    = 5  # прогрев winws2 перед замерами
IPSET_BACKUP  = os.path.join(LISTS, "ipset-all.test-backup.txt")
IPSET_FLAG    = os.path.join(STATE, "ipset_switched.flag")

_UNSUP_PAT = ("not supported", "does not support", "unsupported protocol",
              "unrecognized option", "unknown option", "unsupported option",
              "unsupported feature", "schannel")
_SSL_PAT = ("could not resolve host", "certificate", "self-signed",
            "ssl certificate problem", "unable to get local issuer")

def _curl_head(url, tls_args, timeout=TEST_TIMEOUT):
    cmd = (["curl.exe", "-I", "-s", "-m", str(timeout), "-o", "NUL",
            "-w", "%{http_code}", "--show-error"] + tls_args + [url])
    r = run(cmd, timeout=timeout + 3)
    if not r:
        return "ERROR"
    low = ((r.stderr or "") + " " + (r.stdout or "")).lower()
    if any(s in low for s in _SSL_PAT):
        return "SSL"
    if r.returncode == 35 or any(s in low for s in _UNSUP_PAT):
        return "UNSUP"
    return "OK" if r.returncode == 0 else "ERROR"

def _ping_ms(host):
    r = run(["ping", "-n", "3", "-w", "2000", host], timeout=12)
    if not r:
        return None
    # Локаленезависимо: на рус. Windows OEM-кириллица ("время"/"мс") теряется при
    # utf-8-декоде, но число и латинский якорь TTL остаются. Берём число перед TTL.
    times = [int(x) for x in re.findall(r"=\s*(\d+)\s*(?:ms)?\s*ttl", r.stdout or "", re.I)]
    if times:
        return round(sum(times) / len(times))
    return None

def _make_payload():
    p = os.path.join(STATE, "dpi_payload.bin")
    try:
        if (not os.path.exists(p)) or os.path.getsize(p) != DPI_RANGE:
            with open(p, "wb") as f:
                f.write(os.urandom(DPI_RANGE))
    except Exception:
        pass
    return p

def _curl_dpi(host, tls_args, payload, timeout=TEST_TIMEOUT):
    rangespec = "0-%d" % (DPI_RANGE - 1)
    cmd = (["curl.exe", "--range", rangespec, "-m", str(timeout),
            "-w", "%{http_code} %{size_upload} %{size_download} %{time_total}",
            "-o", "NUL", "-X", "POST", "--data-binary", "@" + payload, "-s"]
           + tls_args + ["https://" + host])
    r = run(cmd, timeout=timeout + 4)
    if not r:
        return "FAIL"
    text = (r.stdout or "").strip()
    rc = r.returncode
    m = re.match(r"^(\d{3})\s+(\d+)\s+(\d+)\s+([\d.]+)$", text)
    if m:
        up, down, t = int(m.group(2)), int(m.group(3)), float(m.group(4))
        if up > 0 and down == 0 and t >= timeout and rc != 0:
            return "BLOCKED"          # паттерн 16-20KB-фриза
        return "OK" if rc == 0 else "FAIL"
    low = ((r.stderr or "") + " " + text).lower()
    if rc == 35 or any(s in low for s in _UNSUP_PAT):
        return "UNSUP"
    return "FAIL"

def _fetch_dpi_suite():
    r = run(["curl.exe", "-s", "--ssl-no-revoke", "-m", "8", DPI_SUITE_URL], timeout=12)
    if not r or r.returncode != 0 or not (r.stdout or "").strip():
        return []
    try:
        data = json.loads(r.stdout)
    except Exception:
        return []
    out = []
    for e in data:
        if e.get("host"):
            out.append({"id": e.get("id", ""), "provider": e.get("provider", ""),
                        "country": e.get("country", ""), "host": e["host"]})
    return out

# --- переключение ipset для DPI-теста (порт Get-IpsetStatus / Set-IpsetMode) ---
def _ipset_status():
    txt = os.path.join(LISTS, "ipset-all.txt")
    if not os.path.exists(txt):
        return "none"
    lines = [x for x in _read_lines(txt) if x.strip()]
    if not lines:
        return "any"
    if any("203.0.113.113/32" in x for x in lines):
        return "none"
    return "loaded"

def _ipset_to_any():
    txt = os.path.join(LISTS, "ipset-all.txt")
    try:
        if os.path.exists(txt):
            import shutil; shutil.copyfile(txt, IPSET_BACKUP)
        else:
            write_text(IPSET_BACKUP, "")
        write_text(txt, "")
        write_text(IPSET_FLAG, "")
    except Exception as e:
        log("[WARN] не удалось переключить ipset: %s" % e, "warn")

def _ipset_restore():
    try:
        if os.path.exists(IPSET_BACKUP):
            txt = os.path.join(LISTS, "ipset-all.txt")
            if os.path.exists(txt):
                os.remove(txt)
            os.rename(IPSET_BACKUP, txt)
        if os.path.exists(IPSET_FLAG):
            os.remove(IPSET_FLAG)
    except Exception as e:
        log("[WARN] не удалось восстановить ipset: %s" % e, "warn")

def _restore_ipset_flag():
    # Если прошлый прогон теста прервался — вернуть ipset при старте app.
    if os.path.exists(IPSET_FLAG):
        _ipset_restore()
        refresh_ip()

def _test_std_one(name, val):
    if val.startswith("PING:"):
        return name, None, _ping_ms(val[5:].strip()), False
    tokens = [(label, _curl_head(val, args)) for label, args in TLS_TESTS]
    host = val.split("://")[-1].split("/")[0]
    return name, tokens, _ping_ms(host), True

def _std_report(width):
    res = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for n, tokens, ping, isurl in ex.map(lambda nv: _test_std_one(*nv), STD_TARGETS):
            res[n] = (tokens, ping, isurl)
    okcount = 0
    for n, _ in STD_TARGETS:
        tokens, ping, isurl = res.get(n, (None, None, False))
        ping_s = ("%d ms" % ping) if ping is not None else "Timeout"
        if isurl and tokens:
            parts, worst = [], "ok"
            for label, st in tokens:
                parts.append("%s:%-5s" % (label, st))
                if st == "OK":
                    okcount += 1
                if st in ("ERROR", "SSL"):
                    worst = "err"
                elif st == "UNSUP" and worst != "err":
                    worst = "warn"
            log("  %-*s  %s | Ping: %s" % (width, n, " ".join(parts), ping_s), worst)
        else:
            log("  %-*s  Ping: %s" % (width, n, ping_s), "ok" if ping is not None else "err")
    return okcount

def _dpi_report(suite, payload):
    def one(t):
        return t, [(lb, _curl_dpi(t["host"], a, payload)) for lb, a in TLS_TESTS]
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        out = list(ex.map(one, suite))
    width = max((len("%s/%s" % (t["provider"], t["id"])) for t in suite), default=14)
    okcount, blocked = 0, False
    for t, toks in out:
        label = ("%s/%s" % (t["provider"], t["id"]))[:width]
        parts, worst = [], "ok"
        for lb, st in toks:
            parts.append("%s:%-7s" % (lb, st))
            if st == "OK":
                okcount += 1
            if st == "BLOCKED":
                worst, blocked = "err", True
            elif st == "FAIL" and worst != "err":
                worst = "err"
            elif st == "UNSUP" and worst != "err":
                worst = "warn"
        log("  %s %-*s %s" % (t.get("country", ""), width, label, " ".join(parts)), worst)
    if blocked:
        log("  [WARNING] Обнаружена DPI TCP 16-20 заморозка!", "err")
    else:
        log("  [ OK ] Паттерн 16-20KB заморозки не обнаружен.", "ok")
    return okcount

def run_tests(arg=""):
    try:
        cfg = json.loads(arg) if arg else {}
    except Exception:
        cfg = {}
    ttype = "dpi" if cfg.get("type") == "dpi" else "standard"
    keys = [k for k in (cfg.get("keys") or PRIORITY) if k in STRAT] or list(PRIORITY)
    clr()
    log("ТЕСТ СТРАТЕГИЙ — %s" % ("DPI TCP 16-20 freeze" if ttype == "dpi"
                                  else "Стандарт (HTTP/TLS/ping)"), "head")
    log("Всего конфигов: %d" % len(keys), "dim")
    hr()
    kill_winws()
    S.status["current"] = "(тест…)"; S.status["running"] = False

    suite = []
    if ttype == "dpi":
        log("Получаю DPI-suite…", "dim")
        suite = _fetch_dpi_suite()
        if not suite:
            log("[WARN] DPI-suite не загрузился (нет интернета?). Тест отменён.", "warn")
            return
        log("[INFO] Целей: %d · диапазон 0-%d · таймаут %dс" %
            (len(suite), DPI_RANGE - 1, TEST_TIMEOUT), "dim")
    payload = _make_payload() if ttype == "dpi" else None

    # На время DPI-теста ipset → any (как у Flowseal), затем восстановим.
    switched = False
    if ttype == "dpi" and _ipset_status() != "any":
        log("[INFO] ipset → any (для точного DPI-теста, восстановится после).", "dim")
        _ipset_to_any(); switched = True

    width = max((len(n) for n, _ in STD_TARGETS), default=10)
    best, bestn = None, -1
    total = len(keys)
    try:
        for i, key in enumerate(keys, 1):
            if S.cancel:
                log("Тест отменён пользователем.", "warn"); break
            d = get_def(key)
            S.progress = {"cur": i, "total": total, "label": d["name"]}
            hr(); log("  [%d/%d] %s" % (i, total, d["name"]), "head")
            log("  > Запуск стратегии…", "dim")
            kill_winws(); start_watch(); launch_winws(d)
            for _ in range(WARMUP_SEC * 2):     # отзывчивость к отмене
                if S.cancel:
                    break
                time.sleep(0.5)
            if S.cancel:
                log("Тест отменён пользователем.", "warn"); kill_winws(); break
            log("  > Тестирование…", "dim")
            score = _dpi_report(suite, payload) if ttype == "dpi" else _std_report(width)
            if score > bestn:
                bestn, best = score, key
            kill_winws()
    finally:
        S.progress = None
        if switched:
            _ipset_restore()
    hr()
    if best is not None and bestn >= 0:
        log("Лучшая стратегия: %s (%d OK) — применяю" % (get_def(best)["name"], bestn), "head")
        if not S.cancel:
            apply(best, quiet=True)
            write_text(os.path.join(STATE, "last.txt"), best)
            S.status["last"] = get_def(best)["name"]
    else:
        log("Ни одна стратегия не дала результата. Откройте Диагностику.", "err")
    refresh_ip()

def toggle_ip():
    # Семантика для пользователя: ВКЛ = обход по полному ipset (норма, нужно для Discord).
    txt = os.path.join(LISTS, "ipset-all.txt"); bak = os.path.join(LISTS, "ipset-all.bak")
    if os.path.exists(bak):
        # сейчас ВЫКЛ (заглушка) -> включаем полный список
        if os.path.exists(txt): os.remove(txt)
        os.rename(bak, txt); S.status["ip"] = "ВКЛ"
        log("Обход по IP-спискам: ВКЛ (полный ipset активен)", "ok")
    else:
        # сейчас ВКЛ -> выключаем (заглушка)
        os.rename(txt, bak); write_text(txt, "203.0.113.113/32"); S.status["ip"] = "ВЫКЛ"
        log("Обход по IP-спискам: ВЫКЛ (ipset свёрнут — у Discord может пропасть голос!)", "warn")
    if S.status["running"]:
        cur = read_first_line(os.path.join(STATE, "current.txt"))
        if cur: apply(cur, quiet=True)

def add_site(url):
    clr(); log("Добавление сайта в list-general-user.txt", "head"); hr()
    if not url: log("Пустой адрес.", "err"); return
    s = url.strip()
    for p in ("https://", "http://"):
        if s.lower().startswith(p): s = s[len(p):]
    s = s.split("/")[0].split("?")[0].split(":")[0].strip().lower()
    if s.startswith("www."): s = s[4:]
    if not re.match(r'^[a-z0-9.-]+$', s):
        log("Некорректный адрес (лишние символы): %s" % url, "err"); return
    labels = [x for x in s.split(".") if x]
    if len(labels) < 2: log("Не похоже на домен: %s" % url, "err"); return
    base = labels[-2] + "." + labels[-1]
    if not re.match(r'^[a-z0-9-]+\.[a-z]{2,}$', base):
        log("Некорректный домен: %s" % base, "err"); return
    f = os.path.join(LISTS, "list-general-user.txt")
    existing = []
    if os.path.exists(f):
        with open(f, "r", encoding="utf-8", errors="ignore") as fh:
            existing = [l.strip() for l in fh]
    if base in existing: log("Уже в списке: %s" % base, "warn"); return
    with open(f, "a", encoding="ascii", errors="ignore") as fh:
        fh.write(base + "\n")
    log("Добавлено: %s  (применится при следующем подключении)" % base, "ok")

def _download(url, dest, timeout=90):
    """Качает url в dest через curl. Возвращает True при успехе (файл непустой)."""
    tmp = dest + ".dl"
    try:
        if os.path.exists(tmp): os.remove(tmp)
    except Exception: pass
    run(["curl.exe", "--ssl-no-revoke", "-L", "-f", "-o", tmp, url], timeout=timeout)
    if os.path.exists(tmp) and os.path.getsize(tmp) > 0:
        try:
            if os.path.exists(dest): os.remove(dest)
            os.rename(tmp, dest)
            return True
        except Exception:
            return False
    try:
        if os.path.exists(tmp): os.remove(tmp)
    except Exception: pass
    return False

def _read_lines(path):
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read().splitlines()
    except Exception:
        return []

def ensure_autolist():
    p = os.path.join(LISTS, "list-auto.txt")
    if not os.path.exists(p):
        write_text(p, "")

def migrate_user_lists():
    """Однократно: уникальные локальные строки базовых списков (которых нет в
       удалённой версии) переносим в *-user.txt, чтобы синк их не затёр."""
    cfg = load_cfg()
    if cfg.get("migrated_v1"):
        return
    pairs = [("list-general.txt", "list-general-user.txt"),
             ("list-google.txt",  "list-general-user.txt"),
             ("list-exclude.txt",  "list-exclude-user.txt")]
    moved_any = False
    for base, user in pairs:
        url = DOMAIN_SOURCES.get(base)
        if not url:
            continue
        tmp = os.path.join(STATE, base + ".remote")
        if not _download(url, tmp, timeout=60):
            return  # remote недоступен — не рискуем, попробуем в следующий раз
        remote = set(x.strip().lower() for x in _read_lines(tmp) if x.strip())
        try: os.remove(tmp)
        except Exception: pass
        local = [x.strip() for x in _read_lines(os.path.join(LISTS, base)) if x.strip()]
        uniq = [x for x in local if x.lower() not in remote]
        if not uniq:
            continue
        up = os.path.join(LISTS, user)
        existing = set(x.strip().lower() for x in _read_lines(up))
        add = [x for x in uniq if x.lower() not in existing]
        if add:
            with open(up, "a", encoding="ascii", errors="ignore") as fh:
                for x in add: fh.write(x + "\n")
            moved_any = True
            log("Перенесено в %s: %d (свои правки сохранены)" % (user, len(add)), "ok")
    cfg["migrated_v1"] = True
    save_cfg(cfg)
    if not moved_any:
        log("Свои правки базовых списков не найдены — миграция не требуется.", "dim")

def do_update(reason="manual"):
    clr(); log("Обновление списков" + (" (по расписанию)" if reason != "manual" else ""), "head"); hr()
    cfg = load_cfg()
    ensure_autolist()

    # 1) Базовые доменные списки — синк с Flowseal, *-user.txt не трогаем.
    migrate_user_lists()
    log("Доменные списки:", "head")
    for fname, url in DOMAIN_SOURCES.items():
        if _download(url, os.path.join(LISTS, fname)):
            log("[ OK ] %s" % fname, "ok")
        else:
            log("[ FAIL ] %s — не скачалось" % fname, "err")

    # 2) IP-источники (мультивыбор) -> ipset-all.txt
    hr(); log("IP-списки:", "head")
    selected = [s for s in (cfg.get("ipsources") or ["flowseal"]) if s in IP_SOURCES] or ["flowseal"]
    all_lines = []
    okcnt = 0
    for sid in selected:
        src = IP_SOURCES[sid]
        tmp = os.path.join(STATE, "ip_%s.tmp" % sid)
        if _download(src["url"], tmp):
            all_lines += _read_lines(tmp)
            okcnt += 1
            log("[ OK ] %s" % src["name"], "ok")
        else:
            log("[ FAIL ] %s" % src["name"], "err")
        try: os.remove(tmp)
        except Exception: pass

    txt = os.path.join(LISTS, "ipset-all.txt")
    bak = os.path.join(LISTS, "ipset-all.bak")
    if okcnt:
        if len(selected) == 1 and selected[0] == "flowseal":
            body = "\n".join(x for x in all_lines if x.strip())  # уже суммаризовано upstream
            raw_n = body.count("\n") + 1
            kept_n = raw_n
        else:
            excl = _read_lines(os.path.join(LISTS, "ipset-exclude.txt")) + \
                   _read_lines(os.path.join(LISTS, "ipset-exclude-user.txt"))
            kept = summarize_ipset(all_lines, excl)
            raw_n = len([x for x in all_lines if x.strip()])
            kept_n = len(kept)
            body = "\n".join(kept)
        # атомарная запись + снятие заглушки toggle-IP
        try:
            new = txt + ".new"
            with open(new, "w", encoding="ascii", errors="ignore") as f:
                f.write(body + "\n")
            if os.path.exists(bak):
                try: os.remove(bak)
                except Exception: pass
            if os.path.exists(txt): os.remove(txt)
            os.rename(new, txt)
            S.status["ip"] = "ВКЛ"
            log("[ OK ] ipset-all.txt: %d → %d CIDR" % (raw_n, kept_n), "ok")
        except Exception as e:
            log("[ FAIL ] запись ipset-all.txt: %s" % e, "err")
    else:
        log("[ FAIL ] Ни один IP-источник не скачался. Проверьте интернет.", "err")

    cfg["lastupdate"] = int(time.time())
    save_cfg(cfg)
    hr(); log("Готово. Изменения применятся при следующем подключении.", "head")

def update_lists():
    do_update("manual")

def clear_cache():
    clr(); log("Очистка кэша Discord", "head"); hr()
    r = run(["tasklist", "/FI", "IMAGENAME eq Discord.exe"])
    if r and "Discord.exe" in (r.stdout or ""):
        log("Discord запущен — закрываю…", "warn"); run(["taskkill", "/IM", "Discord.exe", "/F"])
    import shutil
    appdata = os.environ.get("APPDATA", "")
    for d in ("Cache", "Code Cache", "GPUCache"):
        p = os.path.join(appdata, "discord", d)
        if os.path.exists(p):
            shutil.rmtree(p, ignore_errors=True); log("[ OK ] удалено: %s" % d, "ok")
    hr(); log("Готово.", "head")

# Имена процессов/служб для детекта (нижний регистр)
VPN_NAMES = [("wireguard", "WireGuard"), ("openvpn", "OpenVPN"), ("nordvpn", "NordVPN"),
             ("expressvpn", "ExpressVPN"), ("warp-svc", "Cloudflare WARP"),
             ("cloudflarewarp", "Cloudflare WARP"), ("tailscale", "Tailscale"),
             ("protonvpn", "ProtonVPN"), ("outline", "Outline"), ("hiddify", "Hiddify"),
             ("nekoray", "NekoRay"), ("v2ray", "v2ray"), ("xray", "Xray"),
             ("sing-box", "sing-box"), ("amneziawg", "AmneziaWG"), ("amnezia", "Amnezia")]
BYPASS_NAMES = [("goodbyedpi", "GoodbyeDPI"), ("ciadpi", "ByeDPI"), ("byedpi", "ByeDPI"),
                ("greentunnel", "Green Tunnel"), ("zapret", "другой zapret"),
                ("spoofdpi", "SpoofDPI"), ("powertunnel", "PowerTunnel")]

def _doh_enabled():
    # DoH считается включённым, если в системе зарегистрирован хоть один DoH-сервер.
    r = run(["powershell", "-NoProfile", "-Command",
             "(Get-DnsClientDohServerAddress | Measure-Object).Count"], timeout=15)
    if r and (r.stdout or "").strip().isdigit():
        return int(r.stdout.strip()) > 0
    return False

def _find(names, hay):
    hay = (hay or "").lower()
    out = []
    for key, label in names:
        if key in hay and label not in out:
            out.append(label)
    return out

def diag():
    clr(); log("ДИАГНОСТИКА", "head"); hr()
    issues = []
    def issue(id, title, state, fix=None, detail=""):
        issues.append({"id": id, "title": title, "state": state, "fix": fix, "detail": detail})

    # --- база ---
    miss = [f for f in ("winws2.exe","cygwin1.dll","WinDivert.dll","WinDivert64.sys") if not os.path.exists(os.path.join(BIN, f))]
    if miss:
        log("[ ! ] нет файлов bin: " + ", ".join(miss), "err"); issue("bin", "Нет файлов bin: " + ", ".join(miss), "err")
    else:
        log("[ OK ] ключевые файлы bin на месте.", "ok"); issue("bin", "Файлы bin на месте", "ok")
    r = run(["sc", "query", "BFE"])
    if r and "RUNNING" in (r.stdout or ""):
        log("[ OK ] BFE запущен.", "ok"); issue("bfe", "BFE (Base Filtering Engine) запущен", "ok")
    else:
        log("[ ! ] BFE не запущен — обход не сработает.", "err"); issue("bfe", "BFE не запущен — обход не сработает", "err", "fix_bfe")
    dv = run(["sc", "query", "WinDivert"]); dvs = (dv.stdout or "") if dv else ""
    if "RUNNING" in dvs or "STOPPED" in dvs:
        log("[ OK ] драйвер WinDivert установлен.", "ok"); issue("windivert", "Драйвер WinDivert установлен", "ok")
    else:
        log("[ ?? ] драйвер WinDivert не загружен (норм, если обход выключен).", "dim"); issue("windivert", "Драйвер WinDivert не загружен (стартует с обходом)", "ok")

    # --- TCP timestamps ---
    g = run(["netsh", "interface", "tcp", "show", "global"])
    gt = (g.stdout or "") if g else ""
    if "imestamp" in gt and ("enabled" in gt.lower() or "включ" in gt.lower()):
        log("[ OK ] TCP timestamps включены.", "ok"); issue("ts", "TCP timestamps включены", "ok")
    else:
        log("[ ?? ] TCP timestamps выключены — нужны некоторым стратегиям.", "warn"); issue("ts", "TCP timestamps выключены", "warn", "fix_timestamps")

    # --- системный прокси ---
    pr = run(["reg","query","HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings","/v","ProxyEnable"])
    if pr and "0x1" in (pr.stdout or ""):
        log("[ ?? ] Системный прокси ВКЛЮЧЁН — может мешать.", "warn"); issue("proxy", "Системный прокси включён — может мешать", "warn", "fix_proxy")
    else:
        log("[ OK ] Прокси выключен.", "ok"); issue("proxy", "Системный прокси выключен", "ok")

    # --- DoH должен быть ВКЛючён ---
    if _doh_enabled():
        log("[ OK ] DNS-over-HTTPS включён.", "ok"); issue("doh", "DNS-over-HTTPS (DoH) включён", "ok")
    else:
        log("[ ?? ] DoH выключен — рекомендуется включить (шифрование DNS).", "warn"); issue("doh", "DoH выключен — рекомендуется включить", "warn", "fix_doh", "Переключит DNS на Cloudflare/Google с шифрованием.")

    # --- процессы/службы ---
    tl = run(["tasklist"]); tls = (tl.stdout or "") if tl else ""
    sv = run(["sc", "query"]); svs = (sv.stdout or "") if sv else ""
    both = tls + "\n" + svs

    hr(); log("Конфликтующее ПО:", "head")
    conflicts = []
    for proc, label in (("AdguardSvc.exe","Adguard"),):
        if proc.lower() in tls.lower(): conflicts.append(label)
    for svc, label in (("Killer","Killer сетевой сервис"),("SmartByte","SmartByte"),("TracSrvWrapper","Check Point")):
        if svc.lower() in svs.lower(): conflicts.append(label)
    if conflicts:
        log("[ ! ] активно: " + ", ".join(conflicts), "err"); issue("conflict", "Конфликтующее ПО: " + ", ".join(conflicts), "warn", "stop_bypass", "")
    else:
        log("[ OK ] конфликтующее ПО не найдено.", "ok"); issue("conflict", "Конфликтующее ПО не найдено", "ok")

    # --- другие VPN должны быть ВЫКЛючены ---
    vpns = _find(VPN_NAMES, both)
    if vpns:
        log("[ ! ] запущены VPN: " + ", ".join(vpns) + " — выключите.", "err"); issue("vpn", "Запущены VPN: " + ", ".join(vpns), "err", "fix_killvpn", ",".join(vpns))
    else:
        log("[ OK ] другие VPN не запущены.", "ok"); issue("vpn", "Другие VPN не запущены", "ok")

    # --- другие средства обхода должны быть ВЫКЛючены ---
    byp = _find(BYPASS_NAMES, both)
    if byp:
        log("[ ! ] другие обходчики: " + ", ".join(byp) + " — выключите.", "err"); issue("bypass", "Другие средства обхода: " + ", ".join(byp), "err", "stop_bypass", ",".join(byp))
    else:
        log("[ OK ] другие средства обхода не найдены.", "ok"); issue("bypass", "Другие средства обхода не найдены", "ok")

    # --- hosts ---
    hr()
    hosts = os.path.join(os.environ.get("SystemRoot","C:\\Windows"), "System32\\drivers\\etc\\hosts")
    hc = ""
    try:
        with open(hosts, "r", encoding="utf-8", errors="ignore") as fh: hc = fh.read().lower()
    except Exception: pass
    if "youtube.com" in hc or "youtu.be" in hc:
        log("[ ?? ] в hosts есть youtube — может ломать.", "warn"); issue("hosts", "В hosts есть записи youtube — могут мешать", "warn")
    else:
        log("[ OK ] hosts чист.", "ok"); issue("hosts", "Файл hosts чист", "ok")

    # --- доступность ---
    hr(); log("winws2 / доступность:", "head")
    if winws_running():
        log("[ OK ] winws2 работает.", "ok")
    else:
        log("[ ?? ] winws2 не запущен.", "warn")
    for n,u in (("YouTube","https://www.youtube.com"),("Discord","https://discord.com")):
        log("[  OK  ]  %s" % n, "ok") if cq(u) else log("[ FAIL ]  %s" % n, "err")

    set_issues(issues)
    hr(); log("Диагностика завершена. Кнопки «Починить» — рядом с проблемами.", "head")

# ----------------------------------------------------------------------------
# Авто-фиксы диагностики
# ----------------------------------------------------------------------------
def fix_timestamps():
    log("Включаю TCP timestamps…", "head")
    run(["netsh","interface","tcp","set","global","timestamps=enabled"])
    log("[ OK ] Готово.", "ok"); diag()

def fix_proxy():
    log("Выключаю системный прокси…", "head")
    run(["reg","add","HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings",
         "/v","ProxyEnable","/t","REG_DWORD","/d","0","/f"])
    log("[ OK ] Прокси выключен.", "ok"); diag()

def fix_bfe():
    log("Запускаю службу BFE…", "head")
    run(["sc","config","BFE","start=","auto"]); run(["net","start","BFE"])
    log("[ OK ] Готово.", "ok"); diag()

def flushdns():
    log("Очистка кэша DNS…", "head")
    run(["ipconfig","/flushdns"])
    log("[ OK ] Кэш DNS очищен.", "ok")

def fix_doh(arg=""):
    log("Включаю DNS-over-HTTPS (Cloudflare + Google)…", "head")
    ps = (
        "$ErrorActionPreference='SilentlyContinue';"
        "Add-DnsClientDohServerAddress -ServerAddress 1.1.1.1 -DohTemplate 'https://cloudflare-dns.com/dns-query' -AllowFallbackToUdp $false -AutoUpgrade $true;"
        "Add-DnsClientDohServerAddress -ServerAddress 8.8.8.8 -DohTemplate 'https://dns.google/dns-query' -AllowFallbackToUdp $false -AutoUpgrade $true;"
        "$i=(Get-NetConnectionProfile | Select-Object -First 1).InterfaceIndex;"
        "if($i){ Set-DnsClientServerAddress -InterfaceIndex $i -ServerAddresses 1.1.1.1,8.8.8.8 }"
    )
    run(["powershell","-NoProfile","-Command",ps], timeout=30)
    log("[ OK ] DoH настроен (DNS → 1.1.1.1 / 8.8.8.8 с шифрованием).", "ok"); diag()

def fix_killvpn(arg=""):
    names = [x.strip() for x in (arg or "").split(",") if x.strip()]
    log("Останавливаю VPN: %s" % (", ".join(names) or "—"), "head")
    # arg содержит человекочитаемые метки; маппим обратно на ключи процессов/служб
    keys = []
    for k, label in VPN_NAMES:
        if any(label == n for n in names) or not names:
            keys.append(k)
    for k in keys:
        run(["taskkill","/F","/IM","%s.exe" % k]); run(["sc","stop",k])
    log("[ OK ] Команды остановки отправлены.", "ok"); diag()

def stop_bypass(arg=""):
    names = [x.strip() for x in (arg or "").split(",") if x.strip()]
    log("Останавливаю стороннее ПО: %s" % (", ".join(names) or "—"), "head")
    keys = []
    for k, label in (BYPASS_NAMES + [("adguardsvc","Adguard"),("killer","Killer"),("smartbyte","SmartByte"),("tracsrvwrapper","Check Point")]):
        if any(label == n for n in names) or not names:
            keys.append(k)
    for k in keys:
        if k in ("winws2",):  # свой движок не трогаем
            continue
        run(["taskkill","/F","/IM","%s.exe" % k]); run(["sc","stop",k])
    log("[ OK ] Команды остановки отправлены.", "ok"); diag()

# ----------------------------------------------------------------------------
# Авто-хостлист: просмотр / очистка
# ----------------------------------------------------------------------------
def view_autolist():
    ensure_autolist()
    clr(); log("Авто-список доменов (собран автоматически)", "head"); hr()
    items = [x.strip() for x in _read_lines(os.path.join(LISTS, "list-auto.txt")) if x.strip()]
    if items:
        for d in items: log("  " + d, "ok")
        hr(); log("Всего: %d" % len(items), "head")
    else:
        log("Пусто — пока ничего не определено как заблокированное.", "dim")

def clear_autolist():
    write_text(os.path.join(LISTS, "list-auto.txt"), "")
    log("[ OK ] Авто-список очищен.", "ok")
    if S.status["running"]:
        cur = read_first_line(os.path.join(STATE, "current.txt"))
        if cur: apply(cur, quiet=True)

TASKS = {"apply":apply, "stop":stop_all, "test":test_current, "testall":test_all,
         "runtests":run_tests,
         "autopick":auto_pick, "toggleip":toggle_ip, "addsite":add_site,
         "update":update_lists, "cache":clear_cache, "diag":diag,
         "fix_timestamps":fix_timestamps, "fix_proxy":fix_proxy, "fix_bfe":fix_bfe,
         "flushdns":flushdns, "fix_doh":fix_doh, "fix_killvpn":fix_killvpn,
         "stop_bypass":stop_bypass, "view_autolist":view_autolist, "clear_autolist":clear_autolist}

def worker():
    while S.run:
        try:
            action, arg = S.q.get(timeout=0.2)
        except queue.Empty:
            continue
        S.busy = True; S.task = action; S.cancel = False
        try:
            if action == "apply":   clr(); apply(arg)
            elif action == "addsite": add_site(arg)
            elif action == "stop":  clr(); stop_all()
            elif action == "toggleip": clr(); toggle_ip()
            elif action in ("fix_killvpn", "stop_bypass", "fix_doh", "runtests"): TASKS[action](arg)
            elif action in TASKS:   TASKS[action]()
        except Exception as e:
            log("Ошибка: %s" % e, "err")
        S.busy = False; S.task = ""; S.cancel = False; S.progress = None

# ----------------------------------------------------------------------------
# JS API (мост pywebview)
# ----------------------------------------------------------------------------
import webview

class Api:
    def get_state(self, since=0):
        with S.lock:
            total = len(S.lines)
            since = int(since or 0)
            new = S.lines[since:] if since < total else []
            new = list(new)
        strat = [{"key":k, "name":STRAT[k]["name"]} for k in STRAT]
        return {"busy":S.busy, "task":S.task, "seq":total, "lines":new,
                "status":dict(S.status), "strat":strat, "rec":RECOMMENDED,
                "progress":S.progress, "strat_error":STRAT_ERROR,
                "issues":list(S.issues)}

    def enqueue(self, action, arg=""):
        allowed = set(TASKS.keys())
        if action not in allowed:
            return {"ok":False, "err":"unknown"}
        if S.busy and action != "stop":
            return {"ok":False, "err":"busy"}
        S.q.put((action, arg))
        return {"ok":True}

    def cancel(self):
        # отмена идущего перебора (test all / авто-подбор)
        if S.busy and S.task in ("testall", "autopick", "runtests"):
            S.cancel = True
            return {"ok":True}
        return {"ok":False}

    def minimize(self):
        try: window.minimize()
        except Exception: pass

    def close(self):
        # крестик: свернуть в трей (обход продолжает работать)
        hide_to_tray()

    def exit_app(self):
        # выход: остановить обход и полностью закрыть
        S.q.put(("stop", ""))
        time.sleep(0.4)
        full_exit()

    # ---- настройки ----
    def get_settings(self):
        cfg = load_cfg()
        sel = [s for s in (cfg.get("ipsources") or ["flowseal"]) if s in IP_SOURCES] or ["flowseal"]
        return {"autostart": bool(autostart_enabled()),
                "autoconnect": bool(cfg.get("autoconnect", False)),
                "theme": cfg.get("theme", "dark"),
                "autoupdate": bool(autoupdate_enabled()),
                "autohostlist": bool(cfg.get("autohostlist", True)),
                "hostlist_auto_supported": bool(HOSTLIST_AUTO_OK),
                "lastupdate": int(cfg.get("lastupdate", 0)),
                "ipsources": {"available": [{"id": k, "name": v["name"]} for k, v in IP_SOURCES.items()],
                              "selected": sel}}

    def set_autostart(self, enable):
        ok = autostart_set(bool(enable))
        return {"autostart": bool(ok)}

    def set_autoupdate(self, enable):
        ok = autoupdate_set(bool(enable))
        return {"autoupdate": bool(ok)}

    def set_setting(self, key, value):
        cfg = load_cfg()
        if key in ("autoconnect", "theme", "autohostlist"):
            cfg[key] = value
            save_cfg(cfg)
        elif key == "ipsources":
            if isinstance(value, list):
                sel = [s for s in value if s in IP_SOURCES] or ["flowseal"]
                cfg["ipsources"] = sel
                save_cfg(cfg)
        return {"ok": True}

# ----------------------------------------------------------------------------
# Трей (pystray)
# ----------------------------------------------------------------------------
window = None
tray_icon = None
_exiting = False

def hide_to_tray():
    try: window.hide()
    except Exception: pass

def show_window():
    try:
        window.show()
        window.restore()
    except Exception: pass

def full_exit():
    global _exiting
    _exiting = True
    S.run = False
    try:
        if tray_icon: tray_icon.stop()
    except Exception: pass
    try: window.destroy()
    except Exception: pass

def tray_toggle():
    if S.busy: return
    if S.status["running"]:
        S.q.put(("stop", ""))
    else:
        key = read_first_line(os.path.join(STATE, "current.txt")) or read_first_line(os.path.join(STATE, "last.txt")) or RECOMMENDED
        if key not in STRAT: key = RECOMMENDED
        S.q.put(("apply", key))

def start_tray():
    global tray_icon
    try:
        import pystray
        from PIL import Image
        img = Image.open(ICON)
        def _toggle_text(item):
            return "Отключить обход" if S.status["running"] else "Подключить обход"
        menu = pystray.Menu(
            pystray.MenuItem("Открыть", lambda i: show_window(), default=True),
            pystray.MenuItem(_toggle_text, lambda i: tray_toggle()),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Выход", lambda i: full_exit()),
        )
        tray_icon = pystray.Icon(APP_NAME, img, APP_NAME, menu)
        tray_icon.run()
    except Exception:
        pass

# ----------------------------------------------------------------------------
# main
# ----------------------------------------------------------------------------
def resume():
    if winws_running():
        rk = read_first_line(os.path.join(STATE, "current.txt"))
        if rk in STRAT:
            S.status["current"] = STRAT[rk]["name"]; S.status["running"] = True
    lk = read_first_line(os.path.join(STATE, "last.txt"))
    if lk in STRAT: S.status["last"] = STRAT[lk]["name"]
    refresh_ip()

def main():
    global window
    # Headless-режим для Планировщика: обновить списки и выйти, без окна/трея.
    if "--update" in sys.argv:
        if not is_admin():
            elevate(); return
        ensure_autolist()
        do_update("scheduled")
        return
    if not is_admin():
        elevate(); return
    # Проверка целостности установки: без bin/winws2.exe работать невозможно.
    # Понятное сообщение вместо невнятной ошибки где-то в глубине.
    if not os.path.exists(WINWS):
        try:
            ctypes.windll.user32.MessageBoxW(
                None,
                "Файлы приложения повреждены или перемещены: не найден bin\\winws2.exe.\n\n"
                "Запустите установщик RKN-Setup ещё раз — он восстановит недостающие файлы.",
                APP_NAME, 0x10)  # MB_ICONERROR
        except Exception:
            pass
        return
    ensure_autolist()
    _restore_ipset_flag()   # если прошлый DPI-тест прервался — вернуть ipset
    resume()
    if STRAT_ERROR:
        log("[ ! ] Не удалось загрузить strategies.json: %s" % STRAT_ERROR, "err")
        log("Положите файл gui/strategies.json рядом с app.py.", "warn")
    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=start_tray, daemon=True).start()

    # авто-подключение при запуске
    cfg = load_cfg()
    if cfg.get("autoconnect") and not S.status["running"]:
        key = read_first_line(os.path.join(STATE, "last.txt")) or RECOMMENDED
        if key not in STRAT: key = RECOMMENDED
        S.q.put(("apply", key))

    # фоновое авто-обновление при запуске (если давно не обновлялось)
    if cfg.get("autoupdate", True) and (time.time() - cfg.get("lastupdate", 0) > 86400):
        S.q.put(("update", ""))

    api = Api()
    window = webview.create_window(
        APP_NAME,
        url=os.path.join(GUI, "index.html"),
        js_api=api,
        width=440, height=720, resizable=True, frameless=True, easy_drag=False,
        background_color="#0c0f17", min_size=(400, 600),
    )

    def on_closing():
        # перехват системного закрытия -> в трей, не выходить
        if _exiting:
            return True
        hide_to_tray()
        return False
    try: window.events.closing += on_closing
    except Exception: pass

    try:
        webview.start(icon=ICON)
    except Exception:
        webview.start()
    S.run = False
    try:
        if tray_icon: tray_icon.stop()
    except Exception: pass

if __name__ == "__main__":
    main()
