"""Собирает папку dist для установщика. Запуск на Windows 64-bit: python build.py"""
import io
import json
import shutil
import subprocess
import urllib.request
import zipfile
from pathlib import Path

PYTHON = "3.14.11"
root = Path(__file__).resolve().parent
dist = root / "dist"
python = dist / "python"


def get(url):
    print("Скачиваю", url)
    with urllib.request.urlopen(url, timeout=120) as response:
        return response.read()


shutil.rmtree(dist, ignore_errors=True)
python.mkdir(parents=True)
zipfile.ZipFile(io.BytesIO(get(
    f"https://www.python.org/ftp/python/{PYTHON}/python-{PYTHON}-embed-amd64.zip"))).extractall(python)

# включаем библиотеки и разрешаем импорт файлов программы из папки выше
pth = next(python.glob("python*._pth"))
pth.write_text(pth.read_text().replace("#import site", "import site") + "\n..\n")

(python / "get-pip.py").write_bytes(get("https://bootstrap.pypa.io/get-pip.py"))
exe = str(python / "python.exe")
subprocess.run([exe, str(python / "get-pip.py"), "--no-warn-script-location"], check=True)
subprocess.run([exe, "-m", "pip", "install", "--no-warn-script-location", "rawpy", "mediapipe",
                "opencv-contrib-python", "pillow", "numpy", "PySide6-Essentials"], check=True)

for name in ("raw_sorter.py", "raw_sorter_app.pyw", "updater.py", "i18n.py", "smaz.ico", "viewer.py", "changelog.py", "version.json"):
    shutil.copy2(root / name, dist / name)

(dist / "face_landmarker.task").write_bytes(get(
    "https://storage.googleapis.com/mediapipe-models/face_landmarker/"
    "face_landmarker/float16/1/face_landmarker.task"))
(dist / "face_detection_yunet.onnx").write_bytes(get(
    "https://github.com/opencv/opencv_zoo/raw/main/models/"
    "face_detection_yunet/face_detection_yunet_2023mar.onnx"))
(dist / "vc_redist.x64.exe").write_bytes(get("https://aka.ms/vs/17/release/vc_redist.x64.exe"))
# номер версии для установщика берётся из version.json
version = json.loads((root / "version.json").read_text(encoding="utf-8"))["version"]
(root / "version.iss").write_text(f'#define AppVersion "{version}"\n', encoding="utf-8-sig")
print(f"Версия установщика: {version}")
print("Готово. Теперь откройте installer.iss в Inno Setup и нажмите Compile.")
