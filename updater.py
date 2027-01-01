"""Проверка и установка обновлений."""
import hashlib
import json
import shutil
import time
import urllib.error
import urllib.request
from pathlib import Path

# ВПИШИТЕ СВОЙ АДРЕС ПАПКИ С ФАЙЛАМИ (только https, в конце /)
UPDATE_URL = "https://raw.githubusercontent.com/alexeisvetlov-dev/SMAZ/main/"
FOLDER = Path(__file__).resolve().parent


def current_version():
    try:
        return json.loads((FOLDER / "version.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return "0"


def fetch(name):
    if not UPDATE_URL.startswith("https://") or not UPDATE_URL.isascii():
        raise ValueError("В updater.py не указан адрес обновлений.")
    for attempt in range(3):  # медленная сеть: пробуем несколько раз
        try:
            with urllib.request.urlopen(UPDATE_URL + name, timeout=30) as response:
                return response.read()
        except urllib.error.HTTPError:
            raise  # файла нет: повторять незачем
        except OSError:
            if attempt == 2:
                raise ValueError("Сервер обновлений не отвечает. Проверьте интернет "
                                 "и попробуйте позже.") from None
            time.sleep(2)


def number(version):
    return tuple(int(part) for part in version.split("."))


def check():
    """Описание новой версии или None, если обновляться не нужно."""
    data = fetch("version.json")
    try:
        info = json.loads(data.decode("utf-8-sig"))
    except ValueError:
        start = data[:150].decode("utf-8", "replace").strip() or "(пусто)"
        raise ValueError(f"По адресу {UPDATE_URL}version.json лежит не version.json.\n\n"
                         f"Пришло:\n{start}") from None
    return info if number(info["version"]) > number(current_version()) else None


def cleanup_backups(keep=2):
    """Оставляет только последние резервные копии."""
    backups = sorted((p for p in FOLDER.glob("backup_*") if p.is_dir()),
                     key=lambda p: p.stat().st_mtime, reverse=True)
    for old in backups[keep:]:
        shutil.rmtree(old, ignore_errors=True)


def install(info):
    # сначала скачиваем и проверяем всё, потом заменяем
    files = {}
    for name, digest in info["files"].items():
        if Path(name).name != name:
            raise ValueError(f"Недопустимое имя файла: {name}")
        data = fetch(name)
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Файл {name} повреждён или ещё не обновился на сайте.")
        files[name] = data
    files["version.json"] = json.dumps(info, ensure_ascii=False).encode("utf-8")
    backup = FOLDER / f"backup_{current_version()}"
    backup.mkdir(exist_ok=True)
    existed = [n for n in files if (FOLDER / n).exists()]
    for name in existed:
        shutil.copy2(FOLDER / name, backup / name)
    try:
        for name, data in files.items():
            (FOLDER / name).write_bytes(data)
    except OSError:
        for name in existed:
            shutil.copy2(backup / name, FOLDER / name)
        raise
    cleanup_backups()
