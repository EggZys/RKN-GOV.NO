# -*- coding: utf-8 -*-
"""
publish.py — собирает релиз для раздачи с сервера.

Шаги:
  1) (опц. --build) собрать exe через build/build.bat;
  2) разложить dist/public/files/ (GUI-exe + bin + lua + базовые lists);
  3) посчитать SHA256 + size каждого файла -> manifest.json;
  4) подписать manifest.json ключом Ed25519 -> manifest.json.sig;
  5) положить RKN-Setup.exe в dist/public/launcher/;
  6) (опц. --deploy) показать/выполнить команду заливки на VPS.

Версия берётся из gui/app.py (VERSION). baseUrl/домен — из tools/config.json.
Приватный ключ — tools/keys/manifest_ed25519 (git-ignored, НЕ на сервере).

Порядок заливки на сервер: сначала files/ и launcher/, В КОНЦЕ manifest.json(+.sig)
— чтобы клиенты не увидели новый манифест раньше самих файлов.
"""
import os, sys, re, json, hashlib, shutil, subprocess, datetime, argparse

ROOT     = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DIST     = os.path.join(ROOT, "dist")
PUBLIC   = os.path.join(DIST, "public")
FILESDIR = os.path.join(PUBLIC, "files")
CFG      = json.load(open(os.path.join(ROOT, "tools", "config.json"), encoding="utf-8"))
PRIV_KEY = os.path.join(ROOT, "tools", "keys", "manifest_ed25519")

# Что раздаём. Списки: всё из lists/, КРОМЕ транзитных (генерятся на клиенте).
LISTS_EXCLUDE = {"list-auto.txt", "ipset-all.bak"}

def read_version():
    txt = open(os.path.join(ROOT, "gui", "app.py"), encoding="utf-8").read()
    m = re.search(r'^VERSION\s*=\s*"([^"]+)"', txt, re.M)
    return m.group(1) if m else "0.0.0"

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for c in iter(lambda: f.read(65536), b""):
            h.update(c)
    return h.hexdigest()

def copytree_into(src, dst):
    for r, _d, names in os.walk(src):
        rel = os.path.relpath(r, src)
        for n in names:
            out_dir = os.path.join(dst, rel) if rel != "." else dst
            os.makedirs(out_dir, exist_ok=True)
            shutil.copy2(os.path.join(r, n), os.path.join(out_dir, n))

def stage():
    if os.path.exists(PUBLIC):
        shutil.rmtree(PUBLIC)
    os.makedirs(FILESDIR)

    gui_exe = os.path.join(DIST, "Zapret-GUI-NEW.exe")
    if not os.path.exists(gui_exe):
        sys.exit("Нет %s — собери сперва (build/build.bat или --build)." % gui_exe)
    shutil.copy2(gui_exe, os.path.join(FILESDIR, "Zapret-GUI-NEW.exe"))

    copytree_into(os.path.join(ROOT, "bin"), os.path.join(FILESDIR, "bin"))
    copytree_into(os.path.join(ROOT, "lua"), os.path.join(FILESDIR, "lua"))

    lists_dst = os.path.join(FILESDIR, "lists")
    os.makedirs(lists_dst, exist_ok=True)
    for n in os.listdir(os.path.join(ROOT, "lists")):
        if n in LISTS_EXCLUDE:
            continue
        src = os.path.join(ROOT, "lists", n)
        if os.path.isfile(src):
            shutil.copy2(src, os.path.join(lists_dst, n))

    # лаунчер для скачивания пользователями
    setup = os.path.join(DIST, "RKN-Setup.exe")
    if os.path.exists(setup):
        os.makedirs(os.path.join(PUBLIC, "launcher"), exist_ok=True)
        shutil.copy2(setup, os.path.join(PUBLIC, "launcher", "RKN-Setup.exe"))
    else:
        print("[!] RKN-Setup.exe не найден в dist/ — лаунчер не попадёт в релиз.")

def build_manifest():
    files = []
    for r, _d, names in os.walk(FILESDIR):
        for n in sorted(names):
            full = os.path.join(r, n)
            rel = os.path.relpath(full, FILESDIR).replace(os.sep, "/")
            files.append({"path": rel, "url": rel,
                          "sha256": sha256(full), "size": os.path.getsize(full)})
    files.sort(key=lambda f: f["path"])
    manifest = {
        "version": read_version(),
        "generated": datetime.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "baseUrl": CFG["base_url"],
        "app_exe": "Zapret-GUI-NEW.exe",
        "files": files,
    }
    data = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
    open(os.path.join(PUBLIC, "manifest.json"), "wb").write(data)
    return data, manifest

def sign(manifest_bytes):
    if not os.path.exists(PRIV_KEY):
        sys.exit("Нет приватного ключа %s — сгенерируй пару Ed25519." % PRIV_KEY)
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    key = Ed25519PrivateKey.from_private_bytes(open(PRIV_KEY, "rb").read())
    sig = key.sign(manifest_bytes)
    open(os.path.join(PUBLIC, "manifest.json.sig"), "wb").write(sig)

def deploy_hint():
    vps = CFG.get("vps", {})
    host, user, rd = vps.get("host"), vps.get("user"), vps.get("remote_dir")
    print("\n--- Заливка на сервер (files первыми, manifest последним) ---")
    print('scp -r "%s/files" "%s/launcher" %s@%s:%s/' % (PUBLIC, PUBLIC, user, host, rd))
    print('scp "%s/manifest.json" "%s/manifest.json.sig" %s@%s:%s/'
          % (PUBLIC, PUBLIC, user, host, rd))
    print("(или rsync -avz с SSH-ключом — см. deploy/README-server.md)")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true", help="сначала собрать exe")
    ap.add_argument("--deploy", action="store_true", help="показать команду заливки")
    args = ap.parse_args()

    if args.build:
        rc = subprocess.call([os.path.join(ROOT, "build", "build.bat")], shell=True)
        if rc != 0:
            sys.exit("Сборка упала.")

    print("Версия релиза:", read_version())
    stage()
    data, manifest = build_manifest()
    sign(data)
    print("Файлов в манифесте:", len(manifest["files"]))
    print("Готово:", PUBLIC)
    if CFG["domain"].startswith("CHANGE_ME"):
        print("\n[!] Домен в tools/config.json ещё не задан (CHANGE_ME...).")
        print("    Заполни domain/base_url и вшей домен в launcher/launcher.py перед сборкой лаунчера.")
    if args.deploy:
        deploy_hint()

if __name__ == "__main__":
    main()
