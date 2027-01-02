#!/usr/bin/env python3
"""Сортировка RAW: закрытые глаза и расфокус.

Установка:  pip install rawpy mediapipe opencv-contrib-python pillow numpy
Запуск:     python raw_sorter.py                  (откроется выбор папки)
            python raw_sorter.py ПАПКА --dry-run  (только отчёт)
"""
import argparse
import csv
import hashlib
import io
import os
import queue
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import re
import json
import shutil
import sys
import threading
import urllib.request
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
import rawpy
from PIL import Image, ImageOps

RAW_EXT = {".cr2", ".cr3", ".crw", ".nef", ".nrw", ".arw", ".sr2", ".raf", ".orf",
           ".rw2", ".pef", ".dng", ".srw", ".3fr", ".iiq", ".rwl"}
FOCUS_RATIO = 0.6  # лицо "в резкости", если не хуже 60% от самого резкого
CLOSED_DIR, BLUR_DIR = "_закрытые_глаза", "_расфокус"
SIMILAR_DIR = "_похожие"
NOPEOPLE_DIR, WB_DIR = "_без_людей", "_баланс_белого"
PAUSE = threading.Event()  # кнопка «Пауза»
STOP = threading.Event()  # окно включает его кнопкой «Остановить»
EXPOSURE_DIR = "_экспозиция"
TURN_DIR = "_отвернулся"
MOTION_DIR, MOUTH_DIR, CROP_DIR = "_смаз", "_открытый_рот", "_обрезанное_лицо"
CHECK_DIR = "_проверить"  # неоднозначные кадры: в брак не отправляются
MODEL_URL = ("https://storage.googleapis.com/mediapipe-models/face_landmarker/"
             "face_landmarker/float16/1/face_landmarker.task")
MODEL_PATH = Path(__file__).with_name("face_landmarker.task")
FINDER_URL = ("https://github.com/opencv/opencv_zoo/raw/main/models/"
              "face_detection_yunet/face_detection_yunet_2023mar.onnx")
FINDER_PATH = Path(__file__).with_name("face_detection_yunet.onnx")


def embedded_jpeg(path):
    """Запасной способ: самый большой JPEG внутри RAW, без библиотеки rawpy."""
    data = path.read_bytes()
    best, best_size, pos = None, 0, data.find(b"\xff\xd8\xff")
    while pos != -1:
        try:
            with Image.open(io.BytesIO(data[pos:pos + 262_144])) as img:
                if img.width * img.height > best_size:
                    best, best_size = pos, img.width * img.height
        except Exception:
            pass  # случайное совпадение байтов или неподдерживаемый JPEG
        pos = data.find(b"\xff\xd8\xff", pos + 3)
    if best is None or best_size < 1_000_000:
        raise ValueError(f"нет пригодного превью, размер файла {len(data)} байт, "
                         f"начало {data[:4].hex()}")
    img = Image.open(io.BytesIO(data[best:best + 40_000_000]))
    img.load()
    angle = {3: 180, 6: 270, 8: 90}.get(tiff_orientation(data))
    if angle:
        img = img.rotate(angle, expand=True)
    elif data[:2] not in (b"II", b"MM"):
        img = ImageOps.exif_transpose(img)
    img = img.convert("RGB")
    return np.array(img)


def tiff_orientation(data):
    """Поворот кадра из заголовка TIFF (ARW, NEF, DNG и т. п.)."""
    order = {b"II": "little", b"MM": "big"}.get(data[:2])
    if not order:
        return 1
    num = lambda at, n: int.from_bytes(data[at:at + n], order)
    ifd = num(4, 4)
    for i in range(num(ifd, 2)):
        entry = ifd + 2 + i * 12
        if num(entry, 2) == 274:
            return num(entry + 8, 2)
    return 1


JPEG_EXT = {".jpg", ".jpeg"}


def capture_time(path):
    """Время съёмки из заголовка файла (секунды) или None."""
    try:
        with open(path, "rb") as f:
            head = f.read(262_144)
        found = re.search(rb"(20\d\d):(\d\d):(\d\d) (\d\d):(\d\d):(\d\d)\x00", head)
        return time.mktime((*map(int, found.groups()), 0, 0, -1)) if found else None
    except (OSError, ValueError, OverflowError):
        return None


def list_photos(folder):
    """RAW и отдельные JPEG. JPEG в паре с RAW отдельно не проверяется: он переносится вместе с ним."""
    photos = [p for p in folder.iterdir() if p.is_file()]
    raws = [p for p in photos if p.suffix.lower() in RAW_EXT]
    paired = {p.stem.lower() for p in raws}
    jpegs = [p for p in photos if p.suffix.lower() in JPEG_EXT and p.stem.lower() not in paired]
    return sorted(raws + jpegs)


def load_image(path):
    if path.suffix.lower() in JPEG_EXT:
        with Image.open(path) as img:
            return np.array(ImageOps.exif_transpose(img).convert("RGB"))
    try:
        return load_with_rawpy(path)
    except rawpy.LibRawError:
        return embedded_jpeg(path)


def load_with_rawpy(path):
    """Берёт встроенное превью из RAW, а если оно мелкое или его нет, проявляет RAW."""
    with rawpy.imread(str(path)) as raw:
        flip = raw.sizes.flip
        try:
            thumb = raw.extract_thumb()
            if thumb.format == rawpy.ThumbFormat.JPEG:
                img = Image.open(io.BytesIO(thumb.data))
                if max(img.size) >= 1500:
                    if img.getexif().get(274, 1) != 1:
                        img = ImageOps.exif_transpose(img)
                    elif flip in (3, 5, 6) and img.width > img.height:
                        img = img.rotate({3: 180, 5: 90, 6: 270}[flip], expand=True)
                    img = img.convert("RGB")
                    return np.array(img)
        except (rawpy.LibRawNoThumbnailError, rawpy.LibRawUnsupportedThumbnailError):
            pass
        img = Image.fromarray(raw.postprocess(use_camera_wb=True))
        return np.array(img)


def download(url, path):
    if not path.exists():
        print(f"Скачиваю модель (один раз): {path.name}")
        tmp = path.with_suffix(".part")
        urllib.request.urlretrieve(url, tmp)
        tmp.rename(path)


def make_detector():
    """Два шага: поиск лиц на всём кадре и разбор глаз на крупном вырезе.
    Ошибка говорит, какая именно модель не загрузилась."""
    try:
        download(FINDER_URL, FINDER_PATH)
        download(MODEL_URL, MODEL_PATH)
    except Exception as e:
        raise RuntimeError(f"не удалось скачать модель ({e})") from None
    try:
        finder = cv2.FaceDetectorYN.create(str(FINDER_PATH), "", (320, 320), 0.7)
    except Exception as e:
        raise RuntimeError(f"модель YuNet (поиск лиц) не запустилась ({e})") from None
    try:
        vision = mp.tasks.vision
        options = vision.FaceLandmarkerOptions(
            # буфер вместо пути: не ломается на русских именах папок в Windows
            base_options=mp.tasks.BaseOptions(model_asset_buffer=MODEL_PATH.read_bytes()),
            num_faces=1,
            output_face_blendshapes=True)
        return finder, vision.FaceLandmarker.create_from_options(options)
    except Exception as e:
        raise RuntimeError(f"модель MediaPipe FaceLandmarker (мимика) не запустилась ({e})") from None


def laplacian(gray):
    return cv2.Laplacian(gray, cv2.CV_64F).var()


class Face(list):
    """Рамка лица [x, y, ширина, высота] и поворот головы."""
    turn = 0.0
    how = "основной проход"  # каким проходом найдено лицо (для отчёта)


def make_face(found, scale):
    face = Face(v / scale for v in found[:4])
    if len(found) >= 10:  # точки: правый глаз, левый глаз, нос
        right, left, nose = (np.array(found[i:i + 2], dtype=float) for i in (4, 6, 8))
        eyes = left - right
        offset = abs(float(np.dot(nose - (left + right) / 2, eyes))) / (float(np.dot(eyes, eyes)) + 1e-6)
        face.turn = min(offset, 2.0)  # 0 анфас, около 1 и больше в профиль
    return face


def _detect(finder, img, threshold):
    """Сырые находки YuNet на изображении img (RGB) с заданным порогом."""
    finder.setScoreThreshold(threshold)
    finder.setInputSize((img.shape[1], img.shape[0]))
    _, found = finder.detect(cv2.cvtColor(img, cv2.COLOR_RGB2BGR))
    return [] if found is None else list(found)


def _box_only(found, scale=1.0, dx=0.0, dy=0.0):
    """Рамка без точек (для запасных проходов: поворот головы там не оценивается)."""
    face = Face([(found[0] - dx) / scale, (found[1] - dy) / scale, found[2] / scale, found[3] / scale])
    return face


def _tag(faces, how):
    for face in faces:
        face.how = how
    return faces


def _mediapipe_faces(rgb, landmarker):
    """Последняя попытка: MediaPipe на всём кадре (прямо и на боку). Находит одно лицо."""
    h, w = rgb.shape[:2]
    scale = min(1.0, 1024 / max(h, w))
    small = np.ascontiguousarray(cv2.resize(rgb, (max(int(w * scale), 8), max(int(h * scale), 8)),
                                            interpolation=cv2.INTER_AREA))
    sh, sw = small.shape[:2]
    for turn in (None, cv2.ROTATE_90_CLOCKWISE, cv2.ROTATE_90_COUNTERCLOCKWISE):
        image = small if turn is None else np.ascontiguousarray(cv2.rotate(small, turn))
        result = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=image))
        if not result.face_landmarks:
            continue
        rh, rw = image.shape[:2]
        points = [(p.x * rw, p.y * rh) for p in result.face_landmarks[0]]
        if turn == cv2.ROTATE_90_CLOCKWISE:
            points = [(y, sh - x) for x, y in points]
        elif turn == cv2.ROTATE_90_COUNTERCLOCKWISE:
            points = [(sw - y, x) for x, y in points]
        xs, ys = [p[0] for p in points], [p[1] for p in points]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        if x1 - x0 < 8 or y1 - y0 < 8:
            continue
        return [_tag([Face([x0 / scale, y0 / scale, (x1 - x0) / scale, (y1 - y0) / scale])],
                     "MediaPipe" + ("" if turn is None else ", кадр на боку"))[0]]
    return []


def find_faces(rgb, finder, landmarker=None):
    """Рамки лиц (x, y, ширина, высота) в координатах полного кадра.

    Сначала обычный проход. Если лиц нет, запасные: мягкий порог, крупное лицо
    (кадр уменьшен и с полями), кадр повёрнут на 90 и 270 градусов.
    Кадр считается «без лиц», только если не помогло ничего.
    """
    h, w = rgb.shape[:2]
    scale = min(1.0, 2000 / max(h, w))
    small = cv2.resize(rgb, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    found = _detect(finder, small, 0.7)
    if found:
        finder.setScoreThreshold(0.7)
        return _tag([make_face(f, scale) for f in found], "основной проход")

    # 1) мягкий порог
    found = _detect(finder, small, 0.4)
    if found:
        finder.setScoreThreshold(0.7)
        return _tag([make_face(f, scale) for f in found], "мягкий порог")

    # 2) крупное лицо: уменьшаем кадр и добавляем поля
    s2 = 640 / max(h, w)
    tiny = cv2.resize(rgb, (max(int(w * s2), 8), max(int(h * s2), 8)), interpolation=cv2.INTER_AREA)
    pad = int(max(tiny.shape[:2]) * 0.5)
    padded = cv2.copyMakeBorder(tiny, pad, pad, pad, pad, cv2.BORDER_REFLECT)
    found = [f for f in _detect(finder, padded, 0.5)
             if f[2] * f[3] > 0 and f[0] + f[2] / 2 > 0 and f[1] + f[3] / 2 > 0]
    if found:
        finder.setScoreThreshold(0.7)
        return _tag([_box_only(f, s2, pad, pad) for f in found], "крупное лицо")

    # 3) кадр лежит на боку
    for code, back in ((cv2.ROTATE_90_CLOCKWISE, "cw"), (cv2.ROTATE_90_COUNTERCLOCKWISE, "ccw")):
        turned = cv2.rotate(small, code)
        found = _detect(finder, turned, 0.5)
        if found:
            finder.setScoreThreshold(0.7)
            sh, sw = small.shape[:2]
            faces = []
            for rx, ry, rw, rh in (f[:4] for f in found):
                if back == "cw":
                    x, y = ry, sh - rx - rw
                else:
                    x, y = sw - ry - rh, rx
                faces.append(Face([x / scale, y / scale, rh / scale, rw / scale]))
            return _tag(faces, "кадр на боку")
    finder.setScoreThreshold(0.7)
    # YuNet не нашёл ничего: проверяем вторым детектором, прежде чем признать кадр пустым
    if landmarker is not None:
        try:
            return _mediapipe_faces(rgb, landmarker)
        except Exception as e:
            print(f"  MediaPipe не смог проверить кадр: {e}")
    return []


def face_state(rgb, box, landmarker):
    """Оценки мимики лица или None, если разобрать его не удалось."""
    x, y, bw, bh = box
    cx, cy, half = x + bw / 2, y + bh / 2, max(bw, bh)
    crop = rgb[max(int(cy - half), 0):int(cy + half), max(int(cx - half), 0):int(cx + half)]
    crop = np.ascontiguousarray(cv2.resize(crop, (512, 512), interpolation=cv2.INTER_CUBIC))
    result = landmarker.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=crop))
    if not result.face_blendshapes:
        return None
    return {s.category_name: s.score for s in result.face_blendshapes[0]}


def eye_margin(s, limit):
    """Насколько оценка моргания выше порога (минус: глаза открыты). Порог повышается там,
    где модель склонна ошибаться: при широкой улыбке и при взгляде вниз."""
    if limit > 1:
        return -1.0  # проверка выключена
    blink = min(s["eyeBlinkLeft"], s["eyeBlinkRight"])
    smile = (s.get("mouthSmileLeft", 0) + s.get("mouthSmileRight", 0)) / 2
    down = (s.get("eyeLookDownLeft", 0) + s.get("eyeLookDownRight", 0)) / 2
    bonus = 0.15 * min(max(smile - 0.4, 0) / 0.4, 1) + 0.15 * min(max(down - 0.4, 0) / 0.4, 1)
    return blink - min(limit + bonus, 0.97)


def eyes_closed(s, limit):
    return eye_margin(s, limit) > 0


def eye_zone_sharpness(gray, box):
    """Резкость средней части лица (глаза, нос): без волос и фона по краям рамки.
    Лёгкое сглаживание убирает влияние шума высокого ISO. Пока только для отчёта."""
    x, y, bw, bh = box
    x0, x1 = int(x + 0.15 * bw), int(x + 0.85 * bw)
    y0, y1 = int(y + 0.20 * bh), int(y + 0.75 * bh)
    zone = gray[max(y0, 0):max(y1, 1), max(x0, 0):max(x1, 1)]
    if zone.size < 64:
        return 0.0
    zone = cv2.resize(zone, (192, 192), interpolation=cv2.INTER_AREA)
    return laplacian(cv2.GaussianBlur(zone, (3, 3), 0))


def is_cropped(box, width, height):
    """Лицо касается края кадра."""
    x, y, bw, bh = box
    margin = bw * 0.05
    return x <= margin or y <= margin or x + bw >= width - margin or y + bh >= height - margin


def exposure_score(gray):
    """0..1: насколько участок пересвечен или слишком тёмный."""
    mean = float(gray.mean())
    return float(min(1.0, max((mean - 145) / 100, (95 - mean) / 90,
                              np.mean(gray >= 250) * 2, np.mean(gray <= 5) * 1.2, 0)))


def motion_score(gray, box):
    """0..1: насколько контуры вокруг лица вытянуты в одном направлении."""
    x, y, bw, bh = box
    area = gray[max(int(y - bh), 0):int(y + 3 * bh), max(int(x - bw), 0):int(x + 2 * bw)]
    area = cv2.resize(area, (384, 512), interpolation=cv2.INTER_AREA).astype(np.float32)
    gx, gy = cv2.Sobel(area, cv2.CV_32F, 1, 0), cv2.Sobel(area, cv2.CV_32F, 0, 1)
    xx, yy, xy = float(np.sum(gx * gx)), float(np.sum(gy * gy)), float(np.sum(gx * gy))
    return float(np.hypot(xx - yy, 2 * xy) / (xx + yy + 1e-6))


def analyze(rgb, detector, blink_limit):
    """Возвращает (глаза_закрыты, резкость, число_лиц, ширина_лица, глаза_проверены)."""
    finder, landmarker = detector
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    h, w = gray.shape
    t0 = time.perf_counter()
    faces = find_faces(rgb, finder, landmarker)
    t_find = time.perf_counter() - t0

    if faces:
        biggest = max(f[2] for f in faces)
        measured = []
        for box in [f for f in faces if f[2] >= biggest * 0.25]:  # совсем мелкий фон не нужен
            x, y, bw, bh = box
            face = gray[max(int(y), 0):int(y + bh), max(int(x), 0):int(x + bw)]
            value = laplacian(cv2.resize(face, (256, 256), interpolation=cv2.INTER_AREA))
            measured.append((value, box))
        sharp = max(v for v, _ in measured)
        # глаза проверяем только у тех, кто в резкости
        in_focus = [box for v, box in measured if v >= sharp * FOCUS_RATIO]
        t0 = time.perf_counter()
        states = [s for s in (face_state(rgb, b, landmarker) for b in in_focus) if s]
        t_state = time.perf_counter() - t0
        margins = [eye_margin(s, blink_limit) for s in states]
        closed = any(m > 0 for m in margins)
        eye_worst = max(margins, default=-1.0)
        # открытый рот без улыбки: смех не считаем браком
        mouth = max((s["jawOpen"] for s in states
                     if (s["mouthSmileLeft"] + s["mouthSmileRight"]) / 2 < 0.4), default=0.0)
        best_box = max(measured, key=lambda m: m[0])[1]
        x, y, bw, bh = (max(int(v), 0) for v in best_box)
        gaze, smile = look_and_smile(states, max(getattr(b, "turn", 0.0) for b in in_focus))
        extra = dict(t_find=t_find, t_state=t_state, eye_margin=eye_worst, found_by=max(faces, key=lambda f: f[2]).how, sharp_eye=eye_zone_sharpness(gray, best_box), gaze=gaze, smile=smile, turn=max(getattr(b, "turn", 0.0) for b in in_focus), exposure=exposure_score(gray[y:y + bh, x:x + bw]), mouth=mouth, motion=motion_score(gray, best_box),
                     cropped=any(is_cropped(b, w, h) for b in in_focus))
        extra["faces"] = faces  # чтобы не искать лица второй раз
        return closed, float(sharp), len(faces), int(biggest), len(states), extra

    # без лиц: оцениваем самые резкие участки кадра
    small = cv2.resize(gray, (1600, max(int(1600 * h / w), 8)), interpolation=cv2.INTER_AREA)
    tiles = [laplacian(t) for row in np.array_split(small, 8)
             for t in np.array_split(row, 8, axis=1)]
    return False, float(np.percentile(tiles, 95)), 0, 0, 0, dict(t_find=t_find, t_state=0.0, eye_margin=-1.0, found_by="лиц нет", sharp_eye=0.0, gaze=0.0, smile=0.0, turn=0.0, exposure=exposure_score(gray), mouth=0.0, motion=0.0, cropped=False)


def look_and_smile(states, turn):
    """Средние по лицам: взгляд в камеру 0..1 и улыбка 0..1."""
    if not states:
        return 0.0, 0.0
    pairs = (("eyeLookOutLeft", "eyeLookInRight"), ("eyeLookInLeft", "eyeLookOutRight"),
             ("eyeLookUpLeft", "eyeLookUpRight"), ("eyeLookDownLeft", "eyeLookDownRight"))
    gaze = np.mean([1 - max((s.get(a, 0) + s.get(b, 0)) / 2 for a, b in pairs) for s in states])
    smile = np.mean([(s.get("mouthSmileLeft", 0) + s.get("mouthSmileRight", 0)) / 2 for s in states])
    return float(gaze * (1 - min(turn, 1.0))), float(smile)


def judge(f, a):
    """Решение по кадру: (папка, причина сомнения).

    Явный брак уходит в свою папку. Если показатель лишь чуть хуже порога, или лицо найдено
    только запасным способом, кадр идёт в «Проверить»: хороший снимок в брак не попадает.
    """
    count, sharp = f["count"], f["sharp"]
    rules = []  # (папка, 2 явно, 1 на грани, 0 нет; пояснение) в порядке важности

    def level(value, limit, sure, text):
        return 2 if value > sure else 1 if value > limit else 0, text

    # смаз ищем только среди мягких кадров, иначе мешают полосы на фоне и одежде
    if a.motion and count and sharp < a.face_sharp * 3:
        rules.append((MOTION_DIR, *level(f["motion"], a.motion, a.motion * 1.15,
                                         f"смаз {f['motion']:.2f} при пороге {a.motion:.2f}")))
    if not (count and a.no_blur):  # порог для кадров без людей действует отдельно
        limit = a.face_sharp if count else a.scene_sharp
        rules.append((BLUR_DIR, *level(-sharp, -limit, -limit * 0.8,
                                       f"резкость {sharp:.0f} при пороге {limit:.0f}")))
    if a.exposure:
        rules.append((EXPOSURE_DIR, *level(f["exposure"], a.exposure, a.exposure + 0.1,
                                           f"экспозиция {f['exposure']:.2f} при пороге {a.exposure:.2f}")))
    if a.turn:
        rules.append((TURN_DIR, *level(f["turn"], a.turn, a.turn + 0.15,
                                       f"поворот головы {f['turn']:.2f} при пороге {a.turn:.2f}")))
    rules.append((CLOSED_DIR, *level(f["eye_margin"], 0, 0.1,
                                     f"глаза: запас над порогом {f['eye_margin']:.2f}")))
    if a.mouth:
        rules.append((MOUTH_DIR, *level(f["mouth"], a.mouth, a.mouth + 0.1,
                                        f"рот {f['mouth']:.2f} при пороге {a.mouth:.2f}")))
    if f["cropped"] and not a.no_crop:
        rules.append((CROP_DIR, 2, "лицо обрезано"))

    sure = [r for r in rules if r[1] == 2]
    weak = [r[2] for r in rules if r[1] == 1]
    by = f.get("found_by", "основной проход")
    if sure:
        if by not in ("основной проход", "лиц нет"):
            return CHECK_DIR, f"лицо найдено запасным способом ({by}): {sure[0][2]}"
        return sure[0][0], ""
    if weak:
        return CHECK_DIR, "на грани: " + "; ".join(weak)
    return "", ""


def report_diagnostics(folder, frames, ok_frames, spent_read, spent_move, workers):
    """Что и сколько делала программа: этапы, модели, повторные проверки, кадры «Проверить»."""
    n = len(ok_frames)
    if not n:
        return
    find = sum(f["t_find"] for f in ok_frames)
    state = sum(f["t_state"] for f in ok_frames)
    total = spent_read  # чтение уже посчитано в main; анализ берём из кадров
    how = {}
    for f in ok_frames:
        how[f["found_by"]] = how.get(f["found_by"], 0) + 1
    rechecked = sum(1 for f in ok_frames if f["found_by"] != "основной проход")
    rescued = sum(1 for f in ok_frames if f["found_by"] not in ("основной проход", "лиц нет"))
    checked_eyes = sum(1 for f in ok_frames if f["checked"])
    to_check = [f for f in ok_frames if f["target"] == CHECK_DIR]
    errors = sum(1 for f in frames if "error" in f)
    lines = [
        "— Диагностика —",
        f"Кадров: проверено {n}, ошибок {errors}. Потоков: {workers}.",
        f"Время по этапам (сумма по потокам, с): чтение {total:.0f}, поиск лиц {find:.0f}, "
        f"разбор мимики {state:.0f}, раскладка {spent_move:.0f}.",
        "Модели: YuNet (поиск лиц) работает, MediaPipe FaceLandmarker (мимика) работает; "
        "не загрузились: нет.",
        "Как найдены лица: " + ", ".join(f"{k} — {v}" for k, v in sorted(how.items(), key=lambda x: -x[1])) + ".",
        f"Повторно проверено запасными проходами: {rechecked} кадров, лицо нашлось в {rescued}.",
        f"Мимика (глаза, рот) разобрана на {checked_eyes} кадрах.",
        f"Отправлено в «Проверить»: {len(to_check)}.",
    ]
    reasons = {}
    for f in to_check:
        key = "запасной способ поиска лица" if f["doubt"].startswith("лицо найдено") else "показатель на грани порога"
        reasons[key] = reasons.get(key, 0) + 1
    if reasons:
        lines.append("Причины: " + ", ".join(f"{k} — {v}" for k, v in reasons.items()) + ".")
    text = "\n".join(lines)
    print(text)
    try:
        (folder / "smaz_diagnostics.txt").write_text(text + "\n", encoding="utf-8")
    except OSError:
        pass


def preview_dir(folder):
    """Миниатюры хранятся в служебной папке пользователя, а не рядом с фотографиями."""
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".cache") / "SMAZ" / "previews"
    return base / hashlib.sha256(str(Path(folder).resolve()).lower().encode()).hexdigest()[:16]


def cleanup_previews(folder):
    """Убирает старую подпапку из прошлых версий и миниатюры старше 30 дней."""
    shutil.rmtree(folder / "_smaz_превью", ignore_errors=True)
    base = preview_dir(folder).parent
    if base.is_dir():
        for old in base.iterdir():
            if (old != preview_dir(folder) and read_info(old).get("reviewed", True)
                    and time.time() - old.stat().st_mtime > 30 * 86400):
                shutil.rmtree(old, ignore_errors=True)


def save_results(folder, frames, mode, russian):
    path = preview_dir(folder) / "results.json"
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        old = []
    best = {f["series"]: f["path"].name for f in frames if "error" not in f and not f["target"]}
    rows = [dict(name=f["path"].name, target=f["target"], mode=mode, ru=russian, note=f.get("doubt", ""),
                 best=best.get(f["series"]) if f["target"] == SIMILAR_DIR else None)
            for f in frames if "error" not in f]
    names = {r["name"] for r in rows}
    # кадры прошлых запусков, которые всё ещё лежат в папках отбора
    rows += [r for r in old if r["name"] not in names and r["target"]
             and (folder / r["target"] / r["name"]).is_file()]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    info = dict(folder=str(Path(folder).resolve()), date=time.time(), reviewed=False)
    (path.parent / "info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")


def read_info(directory):
    try:
        return json.loads((directory / "info.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_preview(folder, path, rgb, faces):
    """Миниатюра кадра и крупное лицо для окна «Просмотр результатов»."""
    directory = preview_dir(folder)
    directory.mkdir(parents=True, exist_ok=True)
    small = Image.fromarray(rgb)
    small.thumbnail((480, 480))
    small.save(directory / f"{path.name}.jpg", quality=80)
    (directory / f"{path.name}_face.jpg").unlink(missing_ok=True)
    if faces:
        x, y, w, h = max(faces, key=lambda f: f[2])
        face = Image.fromarray(rgb[max(int(y), 0):int(y + h), max(int(x), 0):int(x + w)])
        face.thumbnail((220, 220))
        face.save(directory / f"{path.name}_face.jpg", quality=85)


def color_of(rgb):
    """Цветовой оттенок кадра (оси a, b в LAB) без пересветов и чёрного."""
    small = cv2.resize(rgb, (200, 134), interpolation=cv2.INTER_AREA)
    lab = cv2.cvtColor(small, cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(float)
    middle = lab[(lab[:, 0] > 40) & (lab[:, 0] < 230)]
    return (middle if len(middle) > 100 else lab)[:, 1:].mean(axis=0)


def color_shifts(colors, window=15):
    """Насколько каждый кадр отличается по цвету от соседних по съёмке."""
    if len(colors) < 5:
        return [0.0] * len(colors)
    return [float(np.linalg.norm(c - np.median(colors[max(i - window, 0):i + window + 1], axis=0)))
            for i, c in enumerate(colors)]


def signature(rgb):
    """Уменьшенный отпечаток кадра для сравнения соседних снимков."""
    small = cv2.resize(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), (64, 64),
                       interpolation=cv2.INTER_AREA).astype(np.float32)
    return (small - small.mean()) / (small.std() + 1e-6)


# решение -> (звёзды, цвет метки)
MARKS = {"": (4, "Green"), SIMILAR_DIR: (3, None), MOTION_DIR: (1, "Red"), BLUR_DIR: (1, "Red"),
         CLOSED_DIR: (2, "Yellow"), TURN_DIR: (2, "Purple"), MOUTH_DIR: (2, "Purple"),
         EXPOSURE_DIR: (2, "Blue"), CROP_DIR: (2, "Blue"),
         "_без_людей": (3, None), "_баланс_белого": (2, "Blue"), CHECK_DIR: (3, "Yellow")}
RU_LABELS = {"Red": "Красный", "Yellow": "Желтый", "Green": "Зеленый", "Blue": "Синий", "Purple": "Фиолетовый"}
EMPTY_XMP = """<x:xmpmeta xmlns:x="adobe:ns:meta/">
 <rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">
  <rdf:Description rdf:about="" xmlns:xmp="http://ns.adobe.com/xap/1.0/">
  </rdf:Description>
 </rdf:RDF>
</x:xmpmeta>
"""


def get_field(text, name):
    found = re.search(rf'xmp:{name}="([^"]*)"|<xmp:{name}>([^<]*)</xmp:{name}>', text)
    return None if not found else found[1] if found[1] is not None else found[2]


def set_field(text, name, value):
    """Меняет только одно поле XMP, остальное (настройки обработки) не трогает."""
    attribute, element = rf'\s+xmp:{name}="[^"]*"', rf'\s*<xmp:{name}>[^<]*</xmp:{name}>'
    text = re.sub(element, "", re.sub(attribute, "", text))
    if value is None:
        return text
    found = re.search(r"<rdf:Description\b[^>]*?(?=/?>)", text)
    if not found:
        raise ValueError("непонятный XMP, файл не изменён")
    space = "" if "xmlns:xmp=" in found[0] else ' xmlns:xmp="http://ns.adobe.com/xap/1.0/"'
    return f'{text[:found.end()]}{space} xmp:{name}="{value}"{text[found.end():]}'


def write_marks(path, target, russian):
    xmp = path.with_suffix(".xmp")
    existed = xmp.is_file()
    text = xmp.read_bytes().decode("utf-8") if existed else EMPTY_XMP
    before = {"rating": get_field(text, "Rating"), "label": get_field(text, "Label")}
    rating, color = MARKS[target]
    text = set_field(text, "Rating", rating)
    text = set_field(text, "Label", RU_LABELS[color] if color and russian else color)
    data = text.encode("utf-8")
    xmp.write_bytes(data)
    before["created"] = None if existed else hashlib.sha256(data).hexdigest()
    add_to_journal(path.parent, [path.name, xmp.name, before])


def add_to_journal(folder, entry):
    journal = folder / "smaz_undo.json"
    try:
        items = json.loads(journal.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        items = []
    items.append(entry)
    journal.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")


PENDING = None  # пока идёт раскладка, записи журнала копятся здесь и пишутся пачками


def write_journal(folder, new_items):
    journal = folder / "smaz_undo.json"
    try:
        items = json.loads(journal.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        items = []
    items += new_items
    tmp = journal.with_suffix(".tmp")
    tmp.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    tmp.replace(journal)


def flush_journal(folder):
    global PENDING
    if PENDING:
        write_journal(folder, PENDING)
        PENDING.clear()


def remember(folder, source, target, copy):
    """Записывает перенос в журнал, по которому работает кнопка «Откат»."""
    item = [source.name, target.relative_to(folder).as_posix(), copy]
    if PENDING is None:
        write_journal(folder, [item])
    else:
        PENDING.append(item)
        if len(PENDING) >= 50:
            flush_journal(folder)


def move_with_sidecars(path, target_dir, copy, index=None):
    """Переносит RAW вместе с одноимёнными XMP и JPEG, ничего не перезаписывая.

    index: заранее собранный словарь «имя без расширения -> файлы» (быстрее на больших папках).
    """
    if index is not None:
        related = [p for p in index.get(path.stem, []) if p != path]
    else:
        related = [p for p in path.parent.iterdir()
                   if p.is_file() and p != path and p.stem == path.stem
                   and p.suffix.lower() in {".xmp", ".jpg", ".jpeg"}]
    target_dir.mkdir(exist_ok=True)
    for src in [path, *related]:
        dst = target_dir / src.name
        if dst.exists():
            print(f"  уже есть, пропускаю: {dst.name}")
            continue
        (shutil.copy2 if copy else shutil.move)(str(src), str(dst))
        remember(path.parent, src, dst, copy)


def pick_folder():
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    folder = filedialog.askdirectory(title="Папка с RAW")
    root.destroy()
    return folder


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", nargs="?")
    ap.add_argument("--blink", type=float, default=0.5, help="порог закрытых глаз, 0..1")
    ap.add_argument("--face-sharp", type=float, default=20, help="порог резкости лица")
    ap.add_argument("--scene-sharp", type=float, default=30, help="порог резкости без лиц")
    ap.add_argument("--copy", action="store_true", help="копировать, а не перемещать")
    ap.add_argument("--dry-run", action="store_true", help="только отчёт")
    ap.add_argument("--focus-ratio", type=float, default=FOCUS_RATIO,
                    help="кого считать резким, 0..1 от самого резкого лица")
    ap.add_argument("--similar", type=float, default=0.9,
                    help="порог похожести соседних кадров 0..1, 0 = не искать серии")
    ap.add_argument("--mouth", type=float, default=0.3, help="порог открытого рта, 0 = выкл.")
    ap.add_argument("--motion", type=float, default=0.35, help="порог смаза, 0 = выкл.")
    ap.add_argument("--marks", action="store_true", help="оценки и метки в XMP вместо переноса")
    ap.add_argument("--ru-labels", action="store_true", help="русские названия цветных меток")
    ap.add_argument("--workers", type=int, default=0, help="сколько фото сразу, 0 = авто")
    ap.add_argument("--series-gap", type=float, default=10, help="пауза в секундах, начинающая новую серию, 0 = выкл.")
    ap.add_argument("--no-smile", action="store_true", help="лучший в серии только по резкости")
    ap.add_argument("--wb", type=float, default=0, help="порог отличия баланса белого, 0 = выкл.")
    ap.add_argument("--no-people", action="store_true", help="отбирать кадры без лиц")
    ap.add_argument("--turn", type=float, default=0.7, help="порог поворота головы, 0 = выкл.")
    ap.add_argument("--no-blur", action="store_true", help="не отбирать размытые")
    ap.add_argument("--exposure", type=float, default=0.5, help="порог экспозиции, 0 = выкл.")
    ap.add_argument("--no-crop", action="store_true", help="не искать обрезанные лица")
    args = ap.parse_args()
    globals()["FOCUS_RATIO"] = args.focus_ratio

    chosen = args.folder or pick_folder()
    if not chosen or not Path(chosen).is_dir():
        sys.exit("Папка не выбрана или не существует.")
    folder = Path(chosen)
    files = list_photos(folder)
    if not files:
        sys.exit("Фотографии (RAW или JPEG) не найдены.")

    workers = args.workers or max(1, min(6, (os.cpu_count() or 2) // 2))
    cv2.setNumThreads(1)  # параллелим по фотографиям, а не внутри одной
    cleanup_previews(folder)
    detectors = queue.Queue()  # у каждого потока свой набор моделей
    loading = time.perf_counter()
    try:
        for _ in range(workers):
            detectors.put(make_detector())
        print(f"Модели загружены за {time.perf_counter() - loading:.1f} с: "
              "YuNet (поиск лиц), MediaPipe FaceLandmarker (мимика).")
    except Exception as e:
        sys.exit("Не удалось загрузить модели поиска лиц: "
                 f"{e}\nПроверьте интернет (модели скачиваются один раз) и запустите снова. "
                 "Кадры при этом не трогались и «без людей» не отмечались.")
    print(f"Одновременно обрабатывается фото: {workers}")

    def process(path):
        detector = detectors.get()
        try:
            start = time.perf_counter()
            rgb = load_image(path)
            read = time.perf_counter()
            current = signature(rgb)
            closed, sharp, count, width, checked, extra = analyze(rgb, detector, args.blink)
            save_preview(folder, path, rgb, extra.pop("faces", []))
            extra["color"] = color_of(rgb)
            values = dict(closed=closed, sharp=sharp, count=count, width=width, checked=checked, **extra)
            return current, values, read - start, time.perf_counter() - read
        finally:
            detectors.put(detector)

    frames, previous, series = [], None, 0
    previous_time = None
    ok_frames = []  # кадры без ошибок по порядку съёмки
    settled = 0  # сколько из них уже окончательно решено и разложено
    lag = 15  # баланс белого сравнивает кадр с соседями: нужно подождать ещё 15 кадров
    index = {}
    for p in folder.iterdir():
        if p.is_file() and p.suffix.lower() in {".xmp", ".jpg", ".jpeg"}:
            index.setdefault(p.stem, []).append(p)
    moved_count = 0
    spent_move = 0.0

    def place_frame(f):
        """Раскладывает один решённый кадр (или ставит метку)."""
        nonlocal moved_count
        if args.dry_run or not f["target"] and not args.marks:
            return
        if args.marks:
            if f["path"].suffix.lower() in JPEG_EXT:
                print(f"{f['path'].name}: для отдельных JPEG метки не ставятся")
            else:
                try:
                    write_marks(f["path"], f["target"], args.ru_labels)
                except (OSError, ValueError) as e:
                    print(f"{f['path'].name}: метка не поставлена: {e}")
            return
        move_with_sidecars(f["path"], folder / f["target"], args.copy, index)
        moved_count += 1

    def settle(final):
        """Решает судьбу кадров, как только она определена, и сразу раскладывает их.

        Серию можно решать, когда она закончилась и после неё есть ещё 15 кадров
        (для баланса белого). В конце анализа решается всё, что осталось.
        """
        nonlocal settled, spent_move
        total = len(ok_frames)
        while settled < total:
            end = settled
            while end < total and ok_frames[end]["series"] == ok_frames[settled]["series"]:
                end += 1
            if not final and (end >= total or total < end + lag):
                break
            for i in range(settled, end):
                f = ok_frames[i]
                if total < 5:
                    shift = 0.0
                else:
                    window = ok_frames[max(i - lag, 0):i + lag + 1]
                    shift = float(np.linalg.norm(f["color"] - np.median([w["color"] for w in window], axis=0)))
                f["shift"] = shift
                if f["target"] == "" and args.no_people and not f["count"]:
                    f["target"] = NOPEOPLE_DIR
                elif f["target"] == "" and args.wb and shift > args.wb:
                    f["target"] = WB_DIR
            group = [f for f in ok_frames[settled:end] if f["target"] == ""]
            if args.similar and group:
                top = max(f["sharp"] for f in group) or 1
                if args.no_smile:
                    score = lambda f: (f["checked"], f["sharp"])
                else:  # взгляд важнее улыбки, резкость тоже учитывается
                    score = lambda f: (f["checked"], 0.5 * f["gaze"] + 0.3 * f["smile"] + 0.4 * f["sharp"] / top)
                best = max(group, key=score)
                for f in group:
                    if f is not best:
                        f["target"] = SIMILAR_DIR
            for f in ok_frames[settled:end]:
                began = time.perf_counter()
                try:
                    place_frame(f)
                except OSError as e:
                    print(f"{f['path'].name}: не удалось разложить: {e}")
                spent_move += time.perf_counter() - began
            settled = end
            if moved_count and moved_count % 100 == 0:
                print(f"Разложено {moved_count}...")

    PENDING = []
    waiting, todo, paused = deque(), iter(files), False
    spent_read = spent_analyze = 0.0
    started = time.perf_counter()
    with ThreadPoolExecutor(workers) as pool:
        while True:
            while len(waiting) < workers and not PAUSE.is_set() and not STOP.is_set():
                path = next(todo, None)
                if path is None:
                    break
                waiting.append((path, pool.submit(process, path)))
            if not waiting:
                if PAUSE.is_set() and not STOP.is_set() and len(frames) < len(files):
                    if not paused:
                        print(f"Пауза: проверено {len(frames)} из {len(files)}.")
                        paused = True
                    STOP.wait(0.3)  # ждём, не нагружая процессор
                    continue
                break
            paused = False
            path, future = waiting.popleft()  # по порядку: важно для серий
            i = len(frames) + 1
            try:
                current, f, read, analysis = future.result()
                spent_read += read
                spent_analyze += analysis
                alike = float(np.mean(previous * current)) if previous is not None else 0.0
                previous = current
                shot = capture_time(path)
                apart = (args.series_gap and shot is not None and previous_time is not None
                         and abs(shot - previous_time) > args.series_gap)
                previous_time = shot
                if apart or not (args.similar and alike >= args.similar):
                    series += 1
                count, sharp = f["count"], f["sharp"]
                # размытое лицо важнее глаз: по нему они определяются ненадёжно
                target, doubt = judge(f, args)
                frames.append(dict(path=path, series=series, alike=alike, target=target, doubt=doubt, **f))
                ok_frames.append(frames[-1])
                print(f"[{i}/{len(files)}] {path.name}: серия {series}, лиц {count}, резкость {sharp:.0f}")
            except Exception as e:
                previous = None
                frames.append(dict(path=path, error=str(e)))
                print(f"[{i}/{len(files)}] {path.name}: ошибка: {e}")
            settle(False)
    if STOP.is_set() and len(frames) < len(files):
        print(f"Остановлено: проверено {len(frames)} из {len(files)}. Раскладываю проверенное...")
    good = sum("error" not in f for f in frames)
    if good:
        print(f"Анализ занял {time.perf_counter() - started:.0f} с. В среднем на фото: "
              f"чтение {spent_read / good:.2f} с, анализ {spent_analyze / good:.2f} с.")

    if args.no_people and len(ok_frames) >= 20:
        empty = sum(1 for f in ok_frames if not f["count"])
        if empty > 0.8 * len(ok_frames):
            print(f"ВНИМАНИЕ: лиц не найдено на {empty} из {len(ok_frames)} кадров. "
                  "Если в съёмке должны быть люди, проверьте ориентацию кадров и результат в отчёте "
                  "(колонка «как найдено лицо»).")
    print("Анализ закончен. Раскладываю остаток...")
    try:
        settle(True)
    finally:
        flush_journal(folder)
        PENDING = None
    print(f"Разложено файлов: {moved_count}.")

    number = lambda value: f"{value:.2f}".replace(".", ",")
    if frames:
        save_results(folder, frames, "dry" if args.dry_run else "marks" if args.marks else
                     "copy" if args.copy else "move", args.ru_labels)
    with open(folder / "sort_report.csv", "w", newline="", encoding="utf-8-sig") as out:
        report = csv.writer(out, delimiter=";")
        report.writerow(["файл", "серия", "похожесть", "лиц", "ширина лица",
                         "глаза проверены", "глаза закрыты", "резкость", "рот", "смаз",
                         "лицо обрезано", "экспозиция", "поворот", "взгляд", "улыбка", "сдвиг цвета", "решение", "резкость глаз", "как найдено лицо", "причина сомнения"])
        for f in frames:
            if "error" in f:
                report.writerow([f["path"].name, *[""] * 15, "ошибка: " + f["error"], "", "", ""])
                continue
            report.writerow([f["path"].name, f["series"], number(f["alike"]), f["count"],
                             f["width"], f["checked"], f["closed"], number(f["sharp"]),
                             number(f["mouth"]), number(f["motion"]), f["cropped"], number(f["exposure"]), number(f["turn"]), number(f["gaze"]), number(f["smile"]), number(f["shift"]),
                             f["target"] or "оставлено", number(f["sharp_eye"]), f["found_by"], f["doubt"]])
    report_diagnostics(folder, frames, ok_frames, spent_read, spent_move, workers)
    print("Готово: сортировка завершена.")


if __name__ == "__main__":
    main()
