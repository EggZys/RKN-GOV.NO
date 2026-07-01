# Сервер обновлений RKN GOV.NO (VPS Linux + Caddy)

## ТЕКУЩЕЕ СОСТОЯНИЕ (интерим, уже развёрнуто)

Сервер **31.57.44.246** (Ubuntu 22.04) настроен и работает по **HTTP** (без домена):
- Caddy (бинарь `/usr/bin/caddy`, сервис `caddy.service`), сайт `:80`, корень `/srv/rkn/public`.
- Ссылка для пользователей: **http://31.57.44.246/launcher/RKN-Setup.exe**
- Манифест: http://31.57.44.246/manifest.json (+ `.sig`), файлы: `/files/...`
- Порт 80 открыт (ufw allow 80).
- Целостность гарантируется Ed25519-подписью манифеста, поэтому HTTP безопасен от подмены.

Публикация новой версии с build-ПК:
```powershell
python tools\publish.py            # собирает dist\public с новым манифестом+подписью
# затем залить (см. скрипт заливки или rsync/scp/sftp) в /srv/rkn/public/
```

## ПЕРЕХОД НА ДОМЕН + HTTPS (когда будет домен)

Ниже — как перевести на домен с авто-HTTPS. После смены адреса нужно:
1) В `tools/config.json` и `launcher/launcher.py` заменить `http://31.57.44.246` на `https://<домен>`.
2) Пересобрать лаунчер (`build/build.bat`) и заново `python tools/publish.py`, перезалить.
3) На сервере в `/etc/caddy/Caddyfile` заменить блок `:80 { ... }` на `<домен> { ... }` (Caddy сам возьмёт сертификат) и `systemctl reload caddy`.

Caddy сам получает и продлевает сертификат Let's Encrypt.

## 0. Предпосылки
- Домен, чья **A-запись указывает на IP VPS** (нужно для авто-HTTPS).
- Порты **80 и 443** открыты в фаерволе/облаке.

## 1. Установка Caddy (Debian/Ubuntu)
```bash
sudo apt update
sudo apt install -y debian-keyring debian-archive-keyring apt-transport-https curl
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt update && sudo apt install -y caddy
```

## 2. Каталоги
```bash
sudo mkdir -p /srv/rkn/public
sudo mkdir -p /var/log/caddy
sudo chown -R caddy:caddy /srv/rkn /var/log/caddy
```

## 3. Конфиг
Скопируй `deploy/Caddyfile` в `/etc/caddy/Caddyfile`, заменив `CHANGE_ME.example.com` на свой домен:
```bash
sudo nano /etc/caddy/Caddyfile      # вставить содержимое, поправить домен
sudo systemctl reload caddy
sudo systemctl enable caddy
```
Проверка: `https://<домен>/manifest.json` должен отдавать файл (после первой публикации).

## 4. Публикация релиза (с build-ПК, Windows)
```powershell
# 1) собрать exe и релиз
python tools\publish.py --build
# 2) залить (files первыми, manifest последним)
scp -r dist\public\files dist\public\launcher root@<IP>:/srv/rkn/public/
scp dist\public\manifest.json dist\public\manifest.json.sig root@<IP>:/srv/rkn/public/
```
Через SSH-ключ удобнее `rsync`:
```bash
rsync -avz dist/public/files/    root@<IP>:/srv/rkn/public/files/
rsync -avz dist/public/launcher/ root@<IP>:/srv/rkn/public/launcher/
rsync -avz dist/public/manifest.json dist/public/manifest.json.sig root@<IP>:/srv/rkn/public/
```

## 5. Ссылка на скачивание для пользователей
```
https://<домен>/launcher/RKN-Setup.exe
```

## Безопасность
- **Смени root-пароль** и перейди на вход по SSH-ключу:
  ```bash
  ssh-copy-id root@<IP>            # с build-ПК, добавит твой публичный ключ
  # затем в /etc/ssh/sshd_config: PasswordAuthentication no ; systemctl restart ssh
  ```
- Приватный ключ подписи манифеста (`tools/keys/manifest_ed25519`) **никогда** не кладём на VPS.
- Взлом сервера сам по себе не даёт раздать малварь: лаунчер проверяет Ed25519-подпись
  манифеста вшитым публичным ключом; без приватного ключа подпись подделать нельзя.
