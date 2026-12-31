"""Для автора: python make_release.py 1.1  (создаёт version.json)"""
import hashlib
import json
import sys
from pathlib import Path

folder = Path(__file__).resolve().parent
files = ["raw_sorter.py", "raw_sorter_app.pyw", "updater.py", "i18n.py", "smaz.ico", "viewer.py"]
if len(sys.argv) != 2 or not all(p.isdigit() for p in sys.argv[1].split(".")):
    sys.exit("Укажите номер версии, например: python make_release.py 1.1")
info = {"version": sys.argv[1],
        "files": {n: hashlib.sha256((folder / n).read_bytes()).hexdigest() for n in files}}
(folder / "version.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
print("Готово. Загрузите на сайт:", ", ".join(files + ["version.json"]))
