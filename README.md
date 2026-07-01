<div align="center">

<img src="icon.png" width="96" alt="RKN GOV.NO"/>

# RKN GOV.NO

**Обход блокировок YouTube и Discord на Windows — красивый GUI, установщик в один клик и авто-обновление.**

[![Release](https://img.shields.io/github/v/release/EggZys/RKN-GOV.NO?label=версия&style=flat-square)](https://github.com/EggZys/RKN-GOV.NO/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/EggZys/RKN-GOV.NO/total?label=скачиваний&style=flat-square)](https://github.com/EggZys/RKN-GOV.NO/releases)
![Platform](https://img.shields.io/badge/Windows-10%20%7C%2011%20x64-0078D6?style=flat-square&logo=windows)

### [⬇ Скачать установщик](https://github.com/EggZys/RKN-GOV.NO/releases/latest/download/RKN-Setup.exe)

</div>

---

## Что это

Инструмент обхода DPI-блокировок (YouTube, Discord и другие сайты) на базе движка **zapret / winws2** с десинхронизацией трафика через lua. Отличия от «папки с bat-файлами»:

- 🖥️ **Удобный GUI** — выбор стратегии, тесты и диагностика в одном окне, работа из трея.
- 📦 **Установщик в один клик** — скачал `RKN-Setup.exe`, выбрал папку, готово. Есть галочки «запустить после установки» и «значок на рабочем столе».
- 🔄 **Авто-обновление** — стратегии и списки обновляются с сервера; целостность файлов защищена цифровой подписью **Ed25519**.
- 🎯 **Авто-подбор стратегии** — приложение само перебирает варианты и выбирает рабочий для твоего провайдера.

## Установка

1. Скачай **[RKN-Setup.exe](https://github.com/EggZys/RKN-GOV.NO/releases/latest/download/RKN-Setup.exe)**.
2. Запусти, подтверди права администратора, выбери папку.
3. Установщик скачает файлы, поставит ярлык и запустит приложение.

> ⚠️ Сборки без цифровой подписи — SmartScreen может предупредить: **«Подробнее» → «Выполнить в любом случае»**. Антивирус может реагировать на драйвер `WinDivert` — это нормально для DPI-обхода, добавьте папку в исключения.

## Как пользоваться

| Действие | Что делает |
|---|---|
| **Подключить / Отключить** | Запуск/остановка обхода выбранной стратегией |
| **Выбор стратегии** | ~20 вариантов десинка (ALT, SIMPLE, AUTO и др.) |
| **Авто-подбор** | Перебирает стратегии и включает первую рабочую |
| **Тест текущей / Тест всех** | Проверка доступности сайтов; DPI-тест меряет через winws2 |
| **Обход по IP** | Вкл/выкл фильтрацию по ipset (нужно для голоса Discord) |
| **Добавить сайт** | Свой домен в `list-general-user.txt` прямо из GUI |
| **Обновить списки** | Тянет свежие домены/IP с GitHub (Flowseal) |
| **Диагностика** | BFE, TCP-timestamps, прокси, конфликты ПО, hosts + авто-фиксы |

Приложение сворачивается в трей и продолжает работать; поддерживает автозапуск с Windows и авто-обновление списков.

## Как это работает

Движок **winws2** перехватывает трафик через `WinDivert` и применяет десинхронизацию (fake, split/disorder, seqovl с реальным ClientHello, wssize и др.) только к доменам из ваших списков (`lists/`) и подсетям `ipset`. DPI видит «правильный» хост и пропускает соединение, а сервер собирает пакеты корректно. Логика стратегий — в lua-скриптах (`lua/`), сами стратегии — в `gui/strategies.json`.

## Обновления и сервер

Установщик `RKN-Setup.exe` — он же апдейтер: при каждом запуске сверяет `manifest.json` с сервером и до-качивает изменившееся.

```
build-ПК ──(publish.py: сборка + SHA256 + подпись Ed25519)──▶ VPS (Caddy) ──▶ пользователи
```

Приватный ключ подписи хранится только на build-ПК и **не попадает ни в репозиторий, ни на сервер** — поэтому даже компрометация сервера не позволит подсунуть пользователям поддельные файлы.

## Для разработчиков

```
gui/         приложение (pywebview + winws2/lua), strategies.json
launcher/    установщик-апдейтер (Ed25519 + SHA256), web/ — UI
build/       спеки PyInstaller + build.bat
tools/       publish.py (релиз + подпись манифеста), config.json
deploy/      Caddyfile + инструкция по серверу
bin/ lua/ lists/   движок winws2, lua-десинк, списки доменов/IP
```

**Сборка** (нужен Python 3.11 + `pip install pyinstaller pywebview cryptography pystray pillow`):

```bat
build\build.bat            :: соберёт dist\Zapret-GUI-NEW.exe и dist\RKN-Setup.exe
```

**Публикация релиза на сервер:**

```bat
python tools\publish.py    :: собирает dist\public с манифестом и подписью
:: затем заливка на VPS (см. deploy\README-server.md)
```

## Благодарности

- [**zapret**](https://github.com/bol-van/zapret) (bol-van) — движок и идеи десинка DPI.
- [**zapret-discord-youtube**](https://github.com/Flowseal/zapret-discord-youtube) (Flowseal) — стратегии и списки доменов/IP.
- [**dpi-checkers**](https://hyperion-cs.github.io/dpi-checkers/) (hyperion-cs) — тесты DPI (в т.ч. TCP 16-20 freeze).

## Дисклеймер

Проект предназначен для восстановления доступа к легальным ресурсам и в образовательных целях. Вы используете его на свой страх и риск; ответственность за соблюдение законодательства своей страны лежит на вас.
