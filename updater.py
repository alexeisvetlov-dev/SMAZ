"""Проверка и установка обновлений."""
import hashlib
import json
import shutil
import urllib.request
from pathlib import Path

# ВПИШИТЕ СВОЙ АДРЕС ПАПКИ С ФАЙЛАМИ (только https, в конце /)
UPDATE_URL = "https://raw.githubusercontent.com/alexeisvetlov-dev/smaz/main/"
FOLDER = Path(__file__).resolve().parent


def current_version():
    try:
        return json.loads((FOLDER / "version.json").read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return "0"


def fetch(name):
    if not UPDATE_URL.startswith("https://") or not UPDATE_URL.isascii():
        raise ValueError("В updater.py не указан адрес обновлений.")
    with urllib.request.urlopen(UPDATE_URL + name, timeout=15) as response:
        return response.read()


def number(version):
    return tuple(int(part) for part in version.split("."))


def check():
    """Описание новой версии или None, если обновляться не нужно."""
    info = json.loads(fetch("version.json").decode("utf-8-sig"))
    return info if number(info["version"]) > number(current_version()) else None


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
