"""Современное окно для raw_sorter.py. Установка: python -m pip install PySide6"""
import csv
import hashlib
import json
import re
import subprocess
import math
import shutil
import sys
import time
import threading
import traceback
from collections import Counter
from pathlib import Path

from PySide6.QtCore import QSize, QEasingCurve, QObject, QPointF, QRectF, Qt, QVariantAnimation, Signal, QUrl
from PySide6.QtGui import QPixmap, QFontMetricsF, QLinearGradient, QIcon, QAction, QActionGroup, QDesktopServices, QColor, QPainter, QPainterPath, QPalette, QPen
from PySide6.QtWidgets import (QStyle, QToolTip, QStyledItemDelegate, QComboBox, QInputDialog, QProgressBar, QApplication, QCheckBox, QFileDialog, QFrame, QHBoxLayout,
                               QLabel, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton,
                               QScrollArea, QSlider, QVBoxLayout, QWidget)
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QListWidget, QListWidgetItem, QMenu, QTextBrowser
import i18n


class NoWheelCombo(QComboBox):
    """Список не листается колесом мыши, пока не выбран щелчком: колесо прокручивает окно."""
    def __init__(self, *a):
        super().__init__(*a)
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self, event):
        if self.hasFocus() and self.view().isVisible():
            super().wheelEvent(event)
        else:
            event.ignore()


class NoWheelSlider(QSlider):
    """Ползунок не двигается колесом мыши при прокрутке окна."""
    def __init__(self, *a):
        super().__init__(*a)
        self.setFocusPolicy(Qt.StrongFocus)

    def wheelEvent(self, event):
        event.ignore()
from i18n import tr

NAME = "SMAZ (by Alexei Svetlov)"
MAIL = "alexei.svetlov@gmail.com"
SETTINGS = Path(__file__).with_name("settings.json")
PRESETS = Path(__file__).with_name("presets.json")

STYLE = """
QWidget { font-family: 'Segoe UI', 'Noto Sans'; font-size: 13px; color: #111a3a; }
QWidget#page { background: #eaf1fb; }
QFrame#card { background: #f9fbff; border: 1px solid #dbe5f5; border-radius: 14px; }
QFrame#row { background: white; border-radius: 10px; }
QLabel#h1 { font-size: 22px; font-weight: 700; }
QLabel#h2 { font-size: 15px; font-weight: 700; }
QLabel#value { background: #f0f4fd; border: 1px solid #d5def2; border-radius: 8px; font-weight: 700; }
QLineEdit, QPlainTextEdit { background: white; border: 1px solid #cfdaf0; border-radius: 10px; padding: 8px; }
QPushButton { background: white; border: 1px solid #3552e0; border-radius: 10px; padding: 10px 26px; font-weight: 700; }
QPushButton#section, QPushButton#section:checked { background: transparent; border: none; text-align: left; padding: 2px 0; font-size: 15px; font-weight: 700; }
QPushButton#danger { border: 2px solid #ef4444; color: #ef4444; }
QPushButton#go { color: white; border: none; padding: 15px 56px; font-size: 19px; font-weight: 800;
  background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #3b72f6, stop:1 #7b45f0); }
QPushButton#undo { background: #dc2626; color: white; border: none; font-size: 18px; font-weight: 800; padding: 14px 70px; }
QPushButton#undo:pressed, QPushButton#undo[busy="true"] { background: #2f343b; }
QLabel#timer { background: white; color: #111a3a; border-radius: 6px; padding: 1px 8px; font-weight: 700; }
QLabel#timer:empty { background: transparent; }
QLabel#help { background: #3b72f6; color: white; border-radius: 11px; font-weight: 800; }
QToolTip { background: #f9fbff; color: #111a3a; border: 1px solid #cfdaf0; padding: 6px; }
QPushButton:disabled, QPushButton#undo:disabled { color: #9aa3b8; border: 1px solid #c3ccdd; background: #eef1f7; }
"""

# замены цветов для тёмной темы
DARK = {"#eaf1fb": "#14171f", "#f9fbff": "#1d212c", "#dbe5f5": "#2c3344", "background: white": "background: #262b38",
        "#111a3a": "#e8ecf6", "#f0f4fd": "#2b3142", "#d5def2": "#3a4358", "#cfdaf0": "#3a4358",
        "#eef1f7": "#232734", "#55607e": "#a9b3c9"}


def apply_theme(app, theme):
    style = STYLE + "QLabel#muted { color: #55607e; font-size: 12px; }"
    colors = {"Window": "#eaf1fb", "Base": "#ffffff", "Text": "#111a3a", "WindowText": "#111a3a",
              "Button": "#ffffff", "ButtonText": "#111a3a", "Highlight": "#3b72f6"}
    if theme == "dark":
        for light, dark in DARK.items():
            style = style.replace(light, dark)
        colors.update(Window="#14171f", Base="#262b38", Text="#e8ecf6", WindowText="#e8ecf6",
                      Button="#262b38", ButtonText="#e8ecf6")
        style += ("QMenuBar, QMenu { background: #1d212c; color: #e8ecf6; }"
                  "QMenuBar::item:selected, QMenu::item:selected { background: #3b72f6; color: white; }"
                  "QToolTip { background: #252a37; color: #e8ecf6; border: 1px solid #424a60; }")
    palette = app.style().standardPalette()
    for role, color in colors.items():
        palette.setColor(getattr(QPalette, role), QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(style)


# ключ, название, мин, макс, по умолчанию, знаков, цвет, описание, вправо, влево
SLIDERS = [
    ("wb", "Баланс белого", 4, 25, 12, 0, "#db2777", "Отличие цвета от соседних кадров съёмки",
     "Вправо: только сильный сдвиг цвета", "Влево: даже небольшое отличие"),
    ("scene-sharp", "Размытый кадр без людей", 0, 95, 70, 0, "#64748b", "Для пейзажей, предметов и архитектуры",
     "Вправо: только сильно размытые", "Влево: даже слегка мягкие"),
    ("turn", "Поворот головы", .2, 1.2, .7, 2, "#0f766e", "Насколько голова отвёрнута от камеры",
     "Вправо: только профиль, глаз не видно", "Влево: даже небольшой поворот"),
    ("exposure", "Экспозиция", 0, .9, .5, 2, "#8b6f47", "Пересвет или недосвет лица (0 = выкл.)",
     "Вправо: только сильный пере- или недосвет", "Влево: даже небольшие отклонения"),
    ("blink", "Закрытые глаза", 0, .9, .5, 2, "#e11d2e", "Насколько уверенно глаза должны быть закрыты",
     "Вправо: только полностью закрытые", "Влево: даже прикрытые и прищуренные"),
    ("face-sharp", "Размытое лицо", 0, 95, 80, 0, "#06b6d4", "Насколько размытым должно быть лицо",
     "Вправо: только сильно размытые", "Влево: даже слегка мягкие"),
    ("focus-ratio", "Кого считать резким", 0, 1, .6, 2, "#16a34a", "У кого в кадре проверять глаза",
     "Вправо: только у самых резких лиц", "Влево: также у чуть размытых лиц"),
    ("similar", "Похожесть серии", 0, 1, .9, 2, "#9333ea", "Какие соседние кадры считать серией (0 = выкл.)",
     "Вправо: только почти одинаковые кадры", "Влево: в серию попадут и менее похожие"),
    ("mouth", "Открытый рот", 0, .7, .3, 2, "#f59e0b", "Насколько открыт рот без улыбки (0 = выкл.)",
     "Вправо: только широко открытый рот", "Влево: даже слегка приоткрытый"),
    ("motion", "Смаз от движения", 0, .8, .35, 2, "#2563eb", "Размытие в одном направлении (0 = выкл.)",
     "Вправо: только явный смаз", "Влево: чаще находит смаз и чаще ошибается"),
]


def label(text, name="", parent=None):
    w = QLabel(text, parent)
    w.setObjectName(name)
    return w


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_json(path, data):
    try:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError:
        pass


PRESET_EXT = ".smazpreset"


def clean_state(raw, sliders, toggles, blocks, modes):
    """Приводит настройки из чужого файла к безопасному виду: только известные поля и допустимые значения.
    sliders: {ключ: (мин, макс)}. Всё неизвестное отбрасывается, папка не переносится."""
    if not isinstance(raw, dict):
        raise ValueError("нет настроек")
    out = {"sliders": {}, "on": {}, "blocks": {}}
    for key, (low, high) in sliders.items():
        value = (raw.get("sliders") or {}).get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            out["sliders"][key] = int(min(max(value, low), high))
    for key in toggles:
        value = (raw.get("on") or {}).get(key)
        if isinstance(value, bool):
            out["on"][key] = value
    for key in blocks:
        value = (raw.get("blocks") or {}).get(key)
        if isinstance(value, bool):
            out["blocks"][key] = value
    mode = raw.get("mode")
    if isinstance(mode, int) and not isinstance(mode, bool) and 0 <= mode < modes:
        out["mode"] = mode
    for key in ("ru_labels", "smile", "nopeople", "crop", "copy", "dry"):
        if isinstance(raw.get(key), bool):
            out[key] = raw[key]
    if not out["sliders"] and not out["on"]:
        raise ValueError("в файле нет настроек критериев")
    return out


def undo_sort(folder, only=None):
    """Откатывает переносы из журнала (only: один кадр). Возвращает (откатано, пропущено)."""
    journal = folder / "smaz_undo.json"
    done, left = 0, []
    for name, where, copied in reversed(json.loads(journal.read_text(encoding="utf-8"))):
        source, target = folder / name, folder / where
        if only and Path(name).stem != Path(only).stem:
            left.append([name, where, copied])
            continue
        try:
            if isinstance(copied, dict):  # метки Lightroom: возвращаем прежние
                if target.is_file():
                    data = target.read_bytes()
                    if copied["created"] == hashlib.sha256(data).hexdigest():
                        target.unlink()
                    else:
                        from raw_sorter import set_field
                        text = set_field(data.decode("utf-8"), "Rating", copied["rating"])
                        target.write_bytes(set_field(text, "Label", copied["label"]).encode("utf-8"))
                    done += 1
                continue
            if copied and source.is_file() and target.is_file() and source.stat().st_size == target.stat().st_size:
                target.unlink()  # удаляем только копию, оригинал на месте
            elif not copied and target.is_file() and not source.exists():
                shutil.move(str(target), str(source))
            else:
                left.append([name, where, copied])
                continue
            done += 1
            if target.parent != folder and not any(target.parent.iterdir()):
                target.parent.rmdir()
        except OSError:
            left.append([name, where, copied])
    if left:
        journal.write_text(json.dumps(left[::-1], ensure_ascii=False), encoding="utf-8")
    else:
        journal.unlink()
    return done, len(left)


def restore_one(folder, name):
    """Возвращает один кадр; True, если что-то изменилось."""
    return (folder / "smaz_undo.json").is_file() and undo_sort(folder, name)[0] > 0


def card(parent_layout):
    frame = QFrame()
    frame.setObjectName("card")
    parent_layout.addWidget(frame)
    box = QVBoxLayout(frame)
    box.setContentsMargins(16, 12, 16, 12)
    return box


class Hatch(QWidget):
    """Серая штриховка поверх выключенного критерия."""
    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(128, 134, 150, 150))
        p.setPen(QPen(QColor(90, 95, 110, 170), 1.5))
        for x in range(-self.height(), self.width(), 10):
            p.drawLine(x, self.height(), x + self.height(), 0)


class Content(QWidget):
    def __init__(self):
        super().__init__()
        self.hatch = Hatch(self)
        self.hatch.hide()

    def resizeEvent(self, event):
        self.hatch.setGeometry(self.rect())
        super().resizeEvent(event)

    def switch(self, on):
        for child in self.children():
            if isinstance(child, QWidget) and child is not self.hatch:
                child.setEnabled(on)
        self.hatch.setVisible(not on)
        self.hatch.raise_()


MEMO = [("Хороший кадр", 4, "#16a34a", "зелёная"), ("Лишний в серии", 3, "", "без метки"),
        ("Расфокус, смаз", 1, "#ef4444", "красная"), ("Закрытые глаза", 2, "#d97706", "жёлтая"),
        ("Отвернулся, открытый рот", 2, "#a855f7", "фиолетовая"), ("Экспозиция, обрезанное лицо", 2, "#3b82f6", "синяя"),
        ("Баланс белого", 2, "#3b82f6", "синяя"), ("Кадр без людей", 3, "", "без метки"),
        ("Проверить вручную", 3, "#ca8a04", "жёлтая")]


def memo():
    """Таблица оценок для всплывающей подсказки."""
    rows = "".join(
        f"<tr><td>{tr(what)}</td><td>{'★' * stars}</td>"
        f"<td><span style='{f"color:{color};font-weight:700" if color else ""}'>{'● ' if color else ''}{tr(name)}</span></td></tr>"
        for what, stars, color, name in MEMO)
    return f"<p><b>{tr('Что означают оценки и метки')}</b></p><table cellspacing='0' cellpadding='4'>{rows}</table>"


class Help(QLabel):
    """Значок «?»: памятка появляется при наведении или щелчке."""
    def __init__(self):
        super().__init__("?")
        self.setObjectName("help")
        self.setFixedSize(22, 22)
        self.setAlignment(Qt.AlignCenter)
        self.setCursor(Qt.WhatsThisCursor)

    def enterEvent(self, event):
        QToolTip.showText(self.mapToGlobal(self.rect().bottomLeft()), memo(), self, self.rect(), 60000)

    mousePressEvent = enterEvent


CAPTURE_HINT = ("Метки записываются в XMP-файлы рядом с RAW. В Capture One: Изображение → Загрузить метаданные\n"
                "(или Настройки → Изображение → «Автосинхронизация XMP»: Загрузка или Полная).")
LABEL_HINT = ("Включите, если Lightroom на русском и цветные метки в нём белые.\n"
              "Названия меток должны совпадать с набором меток в Lightroom.")


CACHE_TEXT = ("Будут удалены миниатюры и списки для окна «Просмотр результатов» по всем папкам.\n\n"
              "Ваши фотографии, XMP, отчёты, настройки и пресеты не удаляются, «ОТКАТ» продолжит работать.\n"
              "Чтобы снова открыть просмотр, папку нужно будет отсортировать заново.\n\nУдалить?")


class GlowBar(QProgressBar):
    """Оранжевая «стеклянная» полоса прогресса с таймером справа."""
    def __init__(self):
        super().__init__()
        self.clock = ""
        self.setMinimumHeight(56)
        self.shown = 0.0  # сколько полосы нарисовано сейчас
        self.motion = QVariantAnimation(self, duration=900)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)
        self.motion.valueChanged.connect(self.move_to)
        self.valueChanged.connect(self.glide)

    def move_to(self, share):
        self.shown = share
        self.update()

    def glide(self, _):
        total = self.maximum() - self.minimum()
        share = max(self.value() - self.minimum(), 0) / total if total > 0 else 0.0
        self.motion.stop()
        if share < self.shown:  # новый запуск: назад не «отъезжаем»
            self.move_to(share)
            return
        self.motion.setStartValue(float(self.shown))
        self.motion.setEndValue(float(share))
        self.motion.start()

    def setText(self, text):
        self.clock = text
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)

        def gradient(x1, x2, *colors):
            g = QLinearGradient(x1, 0, x2, 0)
            for i, color in enumerate(colors):
                g.setColorAt(i / (len(colors) - 1), QColor(color))
            return g

        outer = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        p.setPen(QPen(gradient(0, outer.width(), "#ffc4a0", "#ff7a2f"), 1.5))
        p.setBrush(QColor(120, 120, 135, 45))
        p.drawRoundedRect(outer, 16, 16)
        track = outer.adjusted(6, 6, -6, -6)
        p.setPen(QPen(QColor(150, 150, 160, 110), 1.5))
        p.setBrush(QColor(60, 60, 70, 60))
        p.drawRoundedRect(track, 11, 11)

        total, value = self.maximum() - self.minimum(), self.value() - self.minimum()
        share = self.shown if total > 0 and value > 0 else 0
        if share:
            fill = QRectF(track.left(), track.top(), max(track.width() * share, 24), track.height())
            shape = QPainterPath()
            shape.addRoundedRect(fill, 11, 11)
            p.setPen(Qt.NoPen)
            p.fillPath(shape, gradient(fill.left(), fill.right(), "#7d1206", "#e8420a", "#ff8a1f", "#ffd45a"))
            p.save()
            p.setClipPath(shape)
            p.fillRect(QRectF(fill.left(), fill.top(), fill.width(), fill.height() * .35), QColor(255, 255, 255, 35))
            p.restore()
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(gradient(fill.left(), fill.right(), "#ff5a1f", "#ffe27a"), 1.5))
            p.drawPath(shape)

        font = self.font()
        font.setPixelSize(17)
        font.setBold(True)

        def text(value, center):
            path = QPainterPath()
            metrics = QFontMetricsF(font)
            path.addText(center.x() - metrics.horizontalAdvance(value) / 2, center.y() + metrics.capHeight() / 2, font, value)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(90, 30, 0, 170), 3.5))  # обводка: читается на любом фоне
            p.drawPath(path)
            p.fillPath(path, QColor("white"))

        if value > 0:
            text(f"{self.value()} / {self.maximum()}", track.center())
        if self.clock:
            box = QRectF(track.right() - 112, track.top() + 5, 106, track.height() - 10)
            p.setPen(QPen(QColor("#ff8a3d"), 1.5))
            p.setBrush(QColor(50, 30, 25, 190))
            p.drawRoundedRect(box, 8, 8)
            c = QPointF(box.left() + 18, box.center().y())
            p.setPen(QPen(QColor("#e8b090"), 1.6))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(c, 7, 7)
            p.drawLine(c, c + QPointF(0, -4))
            p.drawLine(c, c + QPointF(3.5, 2.5))
            text(self.clock, QPointF(box.center().x() + 12, box.center().y()))


class Switch(QCheckBox):
    """Чекбокс в виде переключателя on/off."""
    def sizeHint(self):
        font = self.font()
        font.setBold(True)
        width = QFontMetricsF(font).horizontalAdvance(self.text())
        return QSize(int(width) + (62 if self.text() else 52), 28)

    minimumSizeHint = sizeHint

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(1 if self.isEnabled() else .45)
        on = self.isChecked()
        track = QRectF(1, (self.height() - 22) / 2, 48, 22)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2563eb" if on else "#b4b9c8"))
        p.drawRoundedRect(track, 11, 11)
        p.setPen(QPen(QColor(0, 0, 0, 40), 1))
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(track.right() - 20 if on else track.left() + 2, track.top() + 2, 18, 18))
        bold = self.font()
        bold.setBold(True)
        p.setFont(bold)
        p.setPen(self.palette().windowText().color())
        p.drawText(self.rect().adjusted(58, 0, 0, 0), Qt.AlignVCenter, self.text())


def make_icon(kind, color):
    """Значки кнопок: рисуем сами, чтобы были видны в обеих темах."""
    picture = QPixmap(32, 32)
    picture.fill(Qt.transparent)
    p = QPainter(picture)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(color), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    shapes = {"down": [[(6, 11), (16, 22), (26, 11)]], "right": [[(11, 6), (22, 16), (11, 26)]],
              "save": [[(5, 5), (22, 5), (27, 10), (27, 27), (5, 27), (5, 5)], [(10, 5), (10, 12), (20, 12), (20, 5)],
                       [(9, 27), (9, 18), (23, 18), (23, 27)]],
              "bars": [[(6, 9), (26, 9)], [(6, 16), (26, 16)], [(6, 23), (26, 23)]],
              "trash": [[(5, 9), (27, 9)], [(12, 9), (13, 4), (19, 4), (20, 9)], [(8, 9), (10, 28), (22, 28), (24, 9)],
                        [(13, 14), (13, 23)], [(19, 14), (19, 23)]]}
    for line in shapes[kind]:
        p.drawPolyline([QPointF(*point) for point in line])
    p.end()
    return QIcon(picture)


PRESET_MENU_HINT = "Экспорт и импорт пресетов"
VIEW_HINT = "Отбракованные кадры с причиной отбора. Любой кадр можно вернуть или убрать обратно."
UNDO_HINT = "Возвращает фото из подпапок на прежнее место, а при копировании удаляет копии. Действует для выбранной папки."


def put(widget, text):
    """Ставит переведённый текст и запоминает русский оригинал."""
    widget.setProperty("ru", text)
    widget.setText(tr(text))


class Icon(QWidget):
    """Маленькая картинка справа от ползунка."""
    def __init__(self, kind, color):
        super().__init__()
        self.kind, self.color = kind, QColor(color)
        self.setFixedSize(116, 46)
        self.level = 0.0  # положение ползунка 0..1
        self.anim = QVariantAnimation(self, duration=180)
        self.anim.valueChanged.connect(self.redraw)

    def redraw(self, level):
        self.level = level
        self.update()

    def animate(self, level):
        self.anim.stop()
        self.anim.setStartValue(float(self.level))
        self.anim.setEndValue(float(level))
        self.anim.start()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        soft = QColor(self.color)
        soft.setAlpha(28)
        p.setPen(Qt.NoPen)
        p.setBrush(soft)
        p.drawRoundedRect(self.rect(), 10, 10)
        pen = QPen(self.color, 3, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        k = self.kind
        if k == "blink":  # чем выше порог, тем сильнее закрыт глаз
            opened = 1 - self.level
            top, bottom = 23 - 17 * opened + 7 * (1 - opened), 23 + 17 * opened + 7 * (1 - opened)
            eye = QPainterPath(QPointF(32, 23))
            eye.quadTo(58, top, 84, 23)
            eye.quadTo(58, bottom, 32, 23)
            p.drawPath(eye)
            if opened > 0.15:  # зрачок прячется под веком
                p.save()
                p.setClipPath(eye)
                p.setBrush(self.color)
                p.drawEllipse(QPointF(58, 23), 6, 6)
                p.restore()
            else:  # ресницы у закрытого глаза
                for x, y in ((44, 28), (58, 30), (72, 28)):
                    p.drawLine(x, y, x + (x - 58) // 4, y + 6)
        elif k == "mouth":
            gap = 2 + 30 * self.level
            lips = QPainterPath(QPointF(36, 20))
            lips.quadTo(58, 20 - gap * 0.35, 80, 20)
            lips.quadTo(58, 20 + gap, 36, 20)
            p.setBrush(self.color)
            p.drawPath(lips)
        elif k == "face-sharp":  # вправо: значок размытее
            radius = 6 * self.level
            if radius < 0.3:
                self.face(p, 0, 0, 255)
            else:  # несколько полупрозрачных копий дают размытие
                for r in (radius, radius / 2):
                    for i in range(8):
                        angle = math.tau * i / 8
                        self.face(p, r * math.cos(angle), r * math.sin(angle), 30)
        elif k == "focus-ratio":  # вправо: второй человек размывается и не проверяется
            self.person(p, 42, 0, 255)
            radius = 5 * self.level
            if radius < 0.3:
                self.person(p, 76, 0, 255)
            else:
                for i in range(8):
                    angle = math.tau * i / 8
                    self.person(p, 76 + radius * math.cos(angle), radius * math.sin(angle),
                                int(70 - 45 * self.level))
        elif k == "scene-sharp":  # горы: вправо размытее
            r = 5 * self.level
            for i in range(8 if r > 0.3 else 1):
                dx, dy = (r * math.cos(math.tau * i / 8), r * math.sin(math.tau * i / 8)) if r > 0.3 else (0, 0)
                tone = QColor(self.color)
                tone.setAlpha(60 if r > 0.3 else 255)
                p.setPen(QPen(tone, 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPolyline([QPointF(x + dx, y + dy) for x, y in
                                ((30, 36), (48, 14), (60, 28), (68, 20), (86, 36), (30, 36))])
        elif k == "wb":  # тёплая и холодная половины, граница смещается
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#f59e0b"))
            p.drawEllipse(QPointF(58, 23), 17, 17)
            p.setBrush(QColor("#3b82f6"))
            p.drawChord(QRectF(41, 6, 34, 34), int((-30 - 60 * self.level) * 16), int((60 + 120 * self.level) * 16))
        elif k == "turn":  # вправо: нос уходит в сторону, дальний глаз прячется
            p.drawEllipse(QPointF(58, 23), 17, 17)
            shift = 14 * self.level
            p.drawLine(QPointF(58 + shift, 20), QPointF(61 + shift * 1.3, 27))
            p.drawPoint(QPointF(52 + shift, 18))
            if self.level < 0.7:
                p.drawPoint(QPointF(64 + shift, 18))
        elif k == "exposure":  # вправо: солнце ярче, лучи длиннее
            sun = QPointF(58, 23)
            p.setBrush(self.color)
            p.drawEllipse(sun, 4 + 5 * self.level, 4 + 5 * self.level)
            for i in range(8):
                x, y = math.cos(math.tau * i / 8), math.sin(math.tau * i / 8)
                p.drawLine(sun + QPointF(13 * x, 13 * y), sun + QPointF((14 + 7 * self.level) * x, (14 + 7 * self.level) * y))
        elif k == "similar":
            for i in range(3):
                p.drawRoundedRect(QRectF(34 + i * 14, 8 + i * 3, 24, 26), 5, 5)
        else:  # смаз: чем правее ползунок, тем длиннее след
            shift = 34 * self.level
            for i in range(6, 0, -1):
                self.face(p, shift / 2 - shift * i / 6, 0, int(90 - i * 11))
            self.face(p, shift / 2, 0, 255)

    def person(self, p, x, dy, alpha):
        color = QColor(self.color)
        color.setAlpha(alpha)
        p.setPen(QPen(color, 3, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(x, 16 + dy), 7, 7)
        p.drawArc(QRectF(x - 13, 27 + dy, 26, 24), 20 * 16, 140 * 16)

    def face(self, p, dx, dy, alpha):
        color = QColor(self.color)
        color.setAlpha(alpha)
        p.setPen(QPen(color, 2.5, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(58 + dx, 23 + dy), 16, 16)
        p.drawArc(QRectF(50 + dx, 19 + dy, 16, 13), 210 * 16, 120 * 16)
        p.drawPoint(QPointF(52 + dx, 19 + dy))
        p.drawPoint(QPointF(64 + dx, 19 + dy))


class Signals(QObject):
    log = Signal(str)
    done = Signal(str)


class Writer:
    def __init__(self, signal):
        self.signal = signal

    def write(self, text):
        self.signal.emit(text)

    def flush(self):
        pass


class Window(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(NAME)
        self.resize(900, 940)
        self.setWidgetResizable(True)
        page = QWidget()
        page.setObjectName("page")
        self.setWidget(page)
        root = QVBoxLayout(page)
        self.signals, self.stop_event, self.running = Signals(), threading.Event(), False
        self.pause_event = threading.Event()

        box = card(root)
        box.addWidget(label("Папка с фото", "h2"))
        box.addWidget(label("Выберите папку с фотографиями для анализа и сортировки."))
        line = QHBoxLayout()
        self.folder = QLineEdit()
        self.folder.setPlaceholderText("D:\\Фото\\Съёмка")
        browse = QPushButton("📁 Обзор...")
        browse.clicked.connect(self.browse)
        line.addWidget(self.folder)
        line.addWidget(browse)
        box.addLayout(line)

        box = card(root)
        head = QHBoxLayout()
        head.addWidget(label("Пресеты", "h2"))
        self.presets_menu = QPushButton()  # три горизонтальные черты: меню экспорта и импорта пресетов
        self.presets_menu.setFlat(True)
        self.presets_menu.setIcon(make_icon("bars", "#64748b"))
        self.presets_menu.setIconSize(QSize(18, 18))
        self.presets_menu.setFixedSize(30, 30)
        self.presets_menu.setCursor(Qt.PointingHandCursor)
        self.presets_menu.setToolTip(tr(PRESET_MENU_HINT))
        self.presets_menu.clicked.connect(self.show_presets_menu)
        head.addWidget(self.presets_menu)
        head.addStretch()
        box.addLayout(head)
        box.addWidget(label("Сохраните свои настройки под именем и выбирайте их одним щелчком."))
        line = QHBoxLayout()
        self.presets = NoWheelCombo()
        self.presets.setItemDelegate(QStyledItemDelegate(self.presets))  # иначе цвет текста берётся от поля
        self.presets.addItems(sorted(read_json(PRESETS)))
        self.presets.currentIndexChanged.connect(lambda i: self.presets.setStyleSheet(
            "QComboBox{background:#3b72f6;color:white;font-weight:700;border-radius:8px;padding:8px}"
            "QComboBox QAbstractItemView{background:white;color:#111a3a;"
            "selection-background-color:#3b72f6;selection-color:white}" if i >= 0 else ""))
        self.presets.setCurrentIndex(-1)
        self.presets.textActivated.connect(lambda n: self.apply_state(read_json(PRESETS).get(n, {})))
        line.addWidget(self.presets, 1)
        for text, action, icon, color in (("Сохранить пресет", self.save_preset, "save", "#3b82f6"),
                                          ("Удалить", self.delete_preset, "trash", "#ef4444")):
            button = QPushButton(text)
            button.setIcon(make_icon(icon, color))
            if icon == "trash":
                button.setObjectName("danger")
            button.clicked.connect(action)
            line.addWidget(button)
        box.addLayout(line)

        self.sliders = {}
        self.shutdown_after = False
        self.toggles = {}
        self.contents = {}
        self.blocks = {}
        self.values = {}
        specs = {spec[0]: spec for spec in SLIDERS}
        box = card(root)
        box.addWidget(label("Кадр и серии", "h2"))
        sharp_box = box
        box.addWidget(label("Проверки кадра целиком и повторов в сериях. Значения применяются при запуске."))
        for key in ("motion", "scene-sharp", "focus-ratio", "similar", "wb"):
            box.addWidget(self.slider_row(*specs[key]))
        pair = QHBoxLayout()  # два переключателя в одной строке, между ними широкий промежуток
        left, right = QVBoxLayout(), QVBoxLayout()
        pair.addLayout(left, 1)
        pair.addSpacing(48)
        pair.addLayout(right, 1)
        box.addLayout(pair)
        self.smile = self.check(left, "Лучший кадр серии: улыбка и взгляд в камеру", "Иначе выбирается самый резкий.", True)
        self.nopeople = self.check(right, "Отбирать кадры без людей", "Переносить кадры, где не найдено ни одного лица.")
        self.collapsible(sharp_box, "sharp", ("motion", "scene-sharp", "focus-ratio", "similar", "wb"))

        box = card(root)
        box.addWidget(label("Лицо и мимика", "h2"))
        box.addWidget(label("Резкость, глаза, рот и положение лица в кадре."))
        for key in ("face-sharp", "exposure", "turn", "blink", "mouth"):
            box.addWidget(self.slider_row(*specs[key]))
        self.crop = self.check(box, "Отбирать обрезанные лица", "Переносить кадры, где лицо обрезано краем кадра.", True)
        self.collapsible(box, "face", ("face-sharp", "exposure", "turn", "blink", "mouth"))

        box = card(root)
        box.addWidget(label("Дополнительно", "h2"))
        line = QHBoxLayout()
        box.addLayout(line)
        self.mode = NoWheelCombo()
        self.mode.addItems(["Переносить в папки", "Оценки и метки для Lightroom (файлы на месте)",
                            "Оценки и метки для Capture One (файлы на месте)"])
        self.ru_labels = Switch("Русские названия меток")
        line.addWidget(self.mode, 1)
        line.addWidget(self.ru_labels)
        self.help = Help()
        line.addWidget(self.help)
        line = QHBoxLayout()
        box.addLayout(line)
        columns = QVBoxLayout(), QVBoxLayout()
        for column in columns:
            line.addLayout(column, 1)
        self.copy = self.check(columns[0], "Копировать (оригиналы остаются на месте)", "Создавать копии файлов вместо перемещения.")
        self.dry = self.check(columns[1], "Только отчёт (ничего не раскладывать)", "Показать результаты без изменения файлов.")

        actions = card(root)
        line = QHBoxLayout()
        actions.addLayout(line)
        self.go = QPushButton("✨ ОТСОРТИРОВАТЬ")
        self.go.setObjectName("go")
        self.go.clicked.connect(self.start)
        self.pause = QPushButton("❚❚ Пауза")
        self.pause.setEnabled(False)
        self.pause.setVisible(False)  # появляется после старта
        self.pause.clicked.connect(self.toggle_pause)
        self.stop = QPushButton("■ Остановить")
        self.stop.setEnabled(False)
        self.stop.setVisible(False)
        self.stop.clicked.connect(self.request_stop)
        line.addWidget(self.go)
        line.addStretch()
        line.addWidget(self.pause)
        line.addWidget(self.stop)
        self.bar = GlowBar()
        self.bar.setFormat("%v / %m")
        self.bar.setValue(0)
        self.left = self.bar  # таймер рисуется на самой полосе
        actions.addWidget(self.bar)
        self.view = QPushButton("🖼 Просмотр результатов")
        self.view.clicked.connect(self.show_results)
        actions.addSpacing(18)
        buttons = QHBoxLayout()
        actions.addLayout(buttons)
        buttons.addWidget(self.view)
        buttons.addStretch()
        self.undo = QPushButton("↶ ОТКАТ")
        self.undo.setObjectName("undo")
        self.undo.clicked.connect(self.rollback)
        buttons.addWidget(self.undo)
        self.undo.setToolTip(tr(UNDO_HINT))
        self.view.setToolTip(tr(VIEW_HINT))

        box = card(root)
        line = QHBoxLayout()
        self.status = label("● Готово к запуску")
        line.addWidget(label("Журнал", "h2"))
        line.addStretch()
        line.addWidget(self.status)
        box.addLayout(line)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMinimumHeight(110)
        self.log.setPlaceholderText("Здесь появится ход сортировки.\nВыберите папку и нажмите «Отсортировать».")
        box.addWidget(self.log)

        self.signals.log.connect(self.add_log)
        self.signals.done.connect(self.finished)
        self.mode.currentIndexChanged.connect(self.mode_changed)
        self.apply_state(read_json(SETTINGS).get("last", {}))
        self.mode_changed(self.mode.currentIndex())

    def is_on(self, key):
        return self.toggles[key].isChecked() and all(
            switch.isChecked() for switch, keys in self.blocks.values() if key in keys)

    def collapsible(self, box, name, keys):
        """Заголовок блока становится кнопкой, которая сворачивает всё под ним."""
        title = box.itemAt(0).widget()
        head = QPushButton(title.text())
        head.setObjectName("section")
        head.setCursor(Qt.PointingHandCursor)
        head.setIcon(make_icon("down", "#3b82f6"))
        box.removeWidget(title)
        header = QHBoxLayout()
        header.addWidget(head)
        header.addStretch()
        switch = Switch()
        switch.setChecked(True)
        header.addWidget(switch)
        box.insertLayout(0, header)
        title.hide()
        title.deleteLater()
        def widgets_of(item):
            """Виджеты элемента; у вложенной раскладки (две колонки) берём все виджеты внутри."""
            if item.widget():
                return [item.widget()]
            if item.layout():
                return [w for i in range(item.layout().count()) for w in widgets_of(item.layout().itemAt(i))]
            return []  # пустой промежуток

        body = [w for i in range(1, box.count()) for w in widgets_of(box.itemAt(i))]
        head.setCheckable(True)

        def fold(closed):
            for widget in body:
                widget.setVisible(not closed)
            head.setIcon(make_icon("right" if closed else "down", "#3b82f6"))

        def power(on):
            for widget in body[1:]:  # пояснение под заголовком не трогаем
                widget.setEnabled(on)
            for key in keys:
                self.contents[key].switch(on and self.toggles[key].isChecked())

        head.toggled.connect(fold)
        switch.toggled.connect(power)
        self.blocks[name] = switch, keys

    def slider_row(self, key, title, low, high, start, digits, color, about, right, left):
        row = QFrame()
        row.setObjectName("row")
        outer = QHBoxLayout(row)
        toggle = Switch()
        content = Content()
        line = QHBoxLayout(content)
        line.setContentsMargins(4, 2, 4, 2)
        outer.addWidget(toggle)
        outer.addWidget(content, 1)
        toggle.toggled.connect(content.switch)
        toggle.setChecked(True)
        toggle.setChecked(key != "wb")  # новый критерий по умолчанию выключен
        self.contents[key] = content
        self.toggles[key] = toggle
        name = label(title)
        name.setFixedWidth(170)
        scale = 10 ** digits
        fmt = lambda v: f"{v / scale:.{digits}f}".replace(".", ",")
        value = label(fmt(start * scale), "value")
        value.setFixedSize(60, 34)
        value.setAlignment(Qt.AlignCenter)
        slider = NoWheelSlider(Qt.Horizontal)
        slider.setRange(round(low * scale), round(high * scale))
        slider.setValue(round(start * scale))
        slider.setStyleSheet(
            "QSlider::groove:horizontal{height:18px;border-radius:9px;background:#e3e9f4}"
            f"QSlider::sub-page:horizontal{{border-radius:9px;background:{color}}}"
            f"QSlider::handle:horizontal{{width:16px;margin:-3px 0;border-radius:12px;background:white;border:4px solid {color}}}")
        hint = label(about)
        hint.setObjectName("muted")
        last = [slider.value()]

        def moved(v):
            value.setText(fmt(v))
            put(hint, right if v > last[0] else left)
            if v == 0 and "выкл" in about:
                put(hint, "0: критерий выключен")
            last[0] = v

        icon = Icon(key, color)
        icon.level = start / high
        slider.valueChanged.connect(moved)
        slider.valueChanged.connect(lambda v: icon.animate(v / (high * scale)))
        self.sliders[key] = slider
        self.values[key] = lambda: (100 - slider.value() if key in ("face-sharp", "scene-sharp")
                                    else slider.value() / scale)
        middle = QVBoxLayout()
        middle.addWidget(slider)
        middle.addWidget(hint)
        line.addWidget(name)
        line.addWidget(value)
        line.addLayout(middle, 1)
        line.addWidget(icon)
        content.switch(toggle.isChecked())
        return row

    def check(self, box, title, about, on=False):
        item = Switch(title)
        item.setChecked(on)
        item.setStyleSheet("font-weight:700")
        note = label(about)
        note.setObjectName("muted")
        note.setContentsMargins(58, 0, 0, 0)
        box.addWidget(item)
        box.addWidget(note)
        return item

    def show_sessions(self):
        if self.running:
            QMessageBox.information(self, "SMAZ", tr("Дождитесь окончания сортировки или остановите её."))
            return
        from viewer import Sessions
        Sessions(self).exec()

    def show_results(self):
        if not self.folder.text().strip():
            return self.show_sessions()
        folder = Path(self.folder.text().strip())
        from raw_sorter import preview_dir
        if not self.folder.text().strip() or not (preview_dir(folder) / "results.json").is_file():
            QMessageBox.information(self, "SMAZ", tr("Сначала отсортируйте эту папку."))
            return
        from viewer import Viewer
        try:
            Viewer(self, folder).exec()
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "SMAZ", str(e))

    def mode_changed(self, index):
        self.copy.setEnabled(index == 0)
        self.ru_labels.setVisible(index == 1)
        self.ru_labels.setToolTip(tr(LABEL_HINT))
        self.help.setVisible(index in (1, 2))
        self.mode.setToolTip(tr(CAPTURE_HINT) if index == 2 else "")

    def state(self):
        return {"sliders": {k: s.value() for k, s in self.sliders.items()},
                "on": {k: t.isChecked() for k, t in self.toggles.items()},
                "blocks": {k: b[0].isChecked() for k, b in self.blocks.items()},
                "mode": self.mode.currentIndex(), "ru_labels": self.ru_labels.isChecked(), "smile": self.smile.isChecked(), "nopeople": self.nopeople.isChecked(),
                "crop": self.crop.isChecked(), "copy": self.copy.isChecked(),
                "dry": self.dry.isChecked(), "folder": self.folder.text()}

    def apply_state(self, state):
        for key, value in state.get("sliders", {}).items():
            if key in self.sliders:
                self.sliders[key].setValue(value)
        for key, toggle in self.toggles.items():
            toggle.setChecked(state.get("on", {}).get(key, key != "wb"))
        for key, (switch, _) in self.blocks.items():
            switch.setChecked(state.get("blocks", {}).get(key, True))
        self.mode.setCurrentIndex(state.get("mode", 0))
        self.ru_labels.setChecked(state.get("ru_labels", False))
        self.smile.setChecked(state.get("smile", True))
        self.nopeople.setChecked(state.get("nopeople", False))
        for key in ("crop", "copy", "dry"):
            if key in state:
                getattr(self, key).setChecked(state[key])
        if "folder" in state:
            self.folder.setText(state["folder"])

    def remember_state(self):
        write_json(SETTINGS, {**read_json(SETTINGS), "last": self.state()})

    def confirm(self, text):
        box = QMessageBox(QMessageBox.Question, "SMAZ", text, parent=self)
        yes = box.addButton(tr("Да"), QMessageBox.AcceptRole)
        box.addButton(tr("Отмена"), QMessageBox.RejectRole)
        box.exec()
        return box.clickedButton() is yes

    def save_preset(self):
        name, ok = QInputDialog.getText(self, "SMAZ", tr("Название пресета:"), text=self.presets.currentText())
        name = name.strip()
        if not ok or not name:
            return
        all_presets = read_json(PRESETS)
        if name in all_presets and not self.confirm(tr("Заменить пресет с таким названием?")):
            return
        state = self.state()
        del state["folder"]  # пресет не привязан к папке
        all_presets[name] = state
        write_json(PRESETS, all_presets)
        self.presets.clear()
        self.presets.addItems(sorted(all_presets))
        self.presets.setCurrentText(name)

    def show_presets_menu(self):
        menu = QMenu(self)
        menu.addAction(tr("Экспорт пресета..."), self.export_preset)
        menu.addAction(tr("Импорт пресета..."), lambda: self.import_preset())
        menu.exec(self.presets_menu.mapToGlobal(self.presets_menu.rect().bottomLeft()))

    def export_preset(self):
        """Сохраняет выбранный пресет в файл, который можно отправить другому человеку."""
        name = self.presets.currentText()
        preset = read_json(PRESETS).get(name)
        if not name or not preset:
            QMessageBox.information(self, "SMAZ", tr("Сначала выберите пресет в списке."))
            return
        path, _ = QFileDialog.getSaveFileName(
            self, tr("Экспорт пресета"), str(Path.home() / f"{name}{PRESET_EXT}"),
            f"{tr('Пресет SMAZ')} (*{PRESET_EXT})")
        if not path:
            return
        try:
            import updater
            version = updater.current_version()
        except Exception:
            version = ""
        data = {"smaz_preset": 1, "name": name, "program_version": version, "settings": preset}
        try:
            Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        except OSError as e:
            QMessageBox.warning(self, "SMAZ", str(e))
            return
        QMessageBox.information(self, "SMAZ", f"{tr('Пресет сохранён в файл. Отправьте его другому человеку: он откроет его двойным щелчком или через меню Файл → Импорт пресета.')}\n\n{path}")

    def import_preset(self, paths=None):
        """Добавляет пресеты из файлов .smazpreset и применяет последний из них."""
        if not paths:
            paths, _ = QFileDialog.getOpenFileNames(
                self, tr("Импорт пресета"), str(Path.home()), f"{tr('Пресет SMAZ')} (*{PRESET_EXT});;*")
        if not paths:
            return
        ranges = {k: (s.minimum(), s.maximum()) for k, s in self.sliders.items()}
        added, failed, last = [], [], None
        for path in paths:
            try:
                data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
                if not isinstance(data, dict) or data.get("smaz_preset") != 1:
                    raise ValueError("это не файл пресета SMAZ")
                state = clean_state(data.get("settings"), ranges, self.toggles, self.blocks, self.mode.count())
                name = re.sub(r"\s+", " ", str(data.get("name") or Path(path).stem)).strip()[:60] or Path(path).stem
            except (OSError, ValueError) as e:
                failed.append(f"{Path(path).name}: {e}")
                continue
            all_presets = read_json(PRESETS)
            if name in all_presets and not self.confirm(f"{tr('Пресет с таким названием уже есть. Заменить?')} {name}"):
                base, n = f"{name} ({tr('импорт')})", 2
                name = base
                while name in all_presets:
                    name, n = f"{base} {n}", n + 1
            all_presets[name] = state
            write_json(PRESETS, all_presets)
            added.append(name)
            last = name
        if added:
            all_presets = read_json(PRESETS)
            self.presets.clear()
            self.presets.addItems(sorted(all_presets))
            self.presets.setCurrentText(last)
            self.apply_state({**all_presets[last], "folder": self.folder.text()})
        lines = []
        if added:
            lines.append(f"{tr('Добавлено пресетов')}: {len(added)} ({', '.join(added)}).")
            lines.append(f"{tr('Применён пресет')} «{last}».")
        if failed:
            lines.append(tr("Не удалось прочитать:") + "\n" + "\n".join(failed))
        QMessageBox.information(self, "SMAZ", "\n".join(lines))

    def delete_preset(self):
        name = self.presets.currentText()
        if not name or not self.confirm(f"{tr('Удалить пресет?')} {name}"):
            return
        all_presets = read_json(PRESETS)
        all_presets.pop(name, None)
        write_json(PRESETS, all_presets)
        self.presets.removeItem(self.presets.currentIndex())
        self.presets.setCurrentIndex(-1)

    def paint_undo(self, busy):
        self.undo.setProperty("busy", busy)
        self.undo.style().unpolish(self.undo)
        self.undo.style().polish(self.undo)

    def rollback(self):
        self.paint_undo(True)
        try:
            self.run_rollback()
        finally:
            self.paint_undo(False)

    def run_rollback(self):
        folder = Path(self.folder.text().strip())
        if not self.folder.text().strip() or not (folder / "smaz_undo.json").is_file():
            QMessageBox.information(self, "SMAZ", tr("Для этой папки откатывать нечего."))
            return
        if not self.confirm(tr("Откатить сортировку в выбранной папке?")):
            return
        try:
            done, skipped = undo_sort(folder)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "SMAZ", str(e))
            return
        QMessageBox.information(self, "SMAZ", f"{tr('Откатано файлов:')} {done}\n{tr('Пропущено:')} {skipped}")

    def browse(self):
        chosen = QFileDialog.getExistingDirectory(self, tr("Папка с RAW"))
        if chosen:
            self.folder.setText(chosen)

    def start(self):
        folder = self.folder.text().strip()
        if not folder or not Path(folder).is_dir():
            QMessageBox.warning(self, tr("Нет папки"), tr("Выберите папку с фотографиями."))
            return
        args = [folder]
        for key, get in self.values.items():
            value = get()
            if not self.is_on(key):
                if key == "face-sharp":
                    args.append("--no-blur")  # порог остаётся: он нужен поиску смаза
                else:
                    value = 1.01 if key == "blink" else 0
            args += [f"--{key}", str(value)]
        for on, flag in ((self.mode.currentIndex() in (1, 2), "--marks"), (self.ru_labels.isChecked() and self.mode.currentIndex() == 1, "--ru-labels"),
                         (not (self.crop.isChecked() and self.blocks["face"][0].isChecked()), "--no-crop"), (not self.smile.isChecked(), "--no-smile"),
                         (self.nopeople.isChecked() and self.blocks["sharp"][0].isChecked(), "--no-people"),
                         (self.copy.isChecked(), "--copy"), (self.dry.isChecked(), "--dry-run")):
            if on:
                args.append(flag)
        self.running = True
        self.completed = False
        self.remember_state()
        self.undo.setEnabled(False)
        self.view.setEnabled(False)
        self.bar.setRange(0, 1)
        self.bar.setValue(0)
        self.left.setText("")
        self.first, self.last_tick, self.spent = None, time.monotonic(), 0.0
        self.stop_event.clear()
        self.pause_event.clear()
        put(self.pause, "❚❚ Пауза")
        self.pause.setEnabled(True)
        self.pause.setVisible(True)
        self.go.setEnabled(False)
        self.stop.setEnabled(True)
        self.stop.setVisible(True)
        put(self.status, "● Идёт сортировка...")
        self.log.setPlainText("Загружаю библиотеки...\n")
        threading.Thread(target=self.work, args=(args, folder), daemon=True).start()

    def work(self, args, folder):
        try:
            import raw_sorter
            raw_sorter.STOP = self.stop_event
            raw_sorter.PAUSE = self.pause_event
            sys.argv = ["raw_sorter.py", *args]
            raw_sorter.main()
            self.completed = not self.stop_event.is_set()
            with open(Path(folder) / "sort_report.csv", encoding="utf-8-sig") as f:
                total = Counter("ошибка" if r["решение"].startswith("ошибка") else r["решение"]
                                for r in csv.DictReader(f, delimiter=";"))
            text = "\n".join(f"{k}: {v}" for k, v in total.items())
            if self.stop_event.is_set():
                text = "Остановлено. Проверенные файлы:\n" + text
            if "--dry-run" in args:
                text += "\n\nРежим «только отчёт»: файлы не раскладывались."
            self.signals.done.emit(text)
        except SystemExit as e:
            self.signals.done.emit(str(e))
        except Exception:
            self.signals.log.emit(traceback.format_exc())
            self.signals.done.emit("Ошибка, подробности в журнале.")

    def show_progress(self, text):
        found = re.match(r"\[(\d+)/(\d+)\]", text)
        if not found:
            return
        done, total = int(found[1]), int(found[2])
        now = time.monotonic()
        if self.first is None:
            self.first = done
        elif now - self.last_tick < 60:  # долгие паузы в расчёт не берём
            self.spent += now - self.last_tick
        self.last_tick = now
        self.bar.setRange(0, total)
        self.bar.setValue(done)
        if done > self.first:
            seconds = int(self.spent / (done - self.first) * (total - done))
            hours, rest = divmod(seconds, 3600)
            clock = f"{rest // 60}:{rest % 60:02d}"
            self.left.setText(f"{hours}:{clock:0>5}" if hours else clock)

    def add_log(self, text):
        self.show_progress(text)
        self.log.moveCursor(self.log.textCursor().MoveOperation.End)
        self.log.insertPlainText(text)
        self.log.ensureCursorVisible()

    def toggle_pause(self):
        if self.pause_event.is_set():
            self.pause_event.clear()
            put(self.pause, "❚❚ Пауза")
            put(self.status, "● Идёт сортировка...")
        else:
            self.pause_event.set()
            put(self.pause, "▶ Продолжить")
            put(self.status, "● Пауза (текущий снимок будет закончен)")

    def request_stop(self):
        self.stop_event.set()
        self.pause.setEnabled(False)
        self.stop.setEnabled(False)
        put(self.status, "● Останавливаю...")

    def finished(self, text):
        self.running = False
        self.undo.setEnabled(True)
        self.view.setEnabled(True)
        self.left.setText("")
        self.pause.setEnabled(False)
        put(self.pause, "❚❚ Пауза")
        self.go.setEnabled(True)
        self.stop.setEnabled(False)
        self.pause.setVisible(False)
        self.stop.setVisible(False)
        put(self.status, "● Готово к запуску")
        # выключаем только после полностью законченной сортировки
        if self.shutdown_after and getattr(self, "completed", False):
            self.completed = False
            self.log.appendPlainText(text)
            self.countdown()
        else:
            QMessageBox.information(self, tr("Готово"), text)

    def countdown(self):
        """30 секунд на отмену, затем выключение компьютера."""
        box = QMessageBox(QMessageBox.Warning, "SMAZ", "", parent=self)
        cancel = box.addButton(tr("Отменить выключение"), QMessageBox.RejectRole)
        left = [30]

        def tick():
            box.setText(f"{tr('Сортировка закончена. Компьютер выключится через')} {left[0]} s")
            if left[0] == 0:
                box.done(1)
            left[0] -= 1

        timer = QTimer(box, interval=1000)
        timer.timeout.connect(tick)
        tick()
        timer.start()
        box.setEscapeButton(cancel)
        result = box.exec()
        timer.stop()
        if result != 1 or box.clickedButton() is cancel or left[0] >= 0:
            return
        self.remember_state()
        self.power_off()

    def power_off(self):
        if sys.platform != "win32":
            return
        # без /f: программы с несохранёнными документами не закрываются принудительно
        subprocess.run(["shutdown", "/s", "/t", "0"], creationflags=subprocess.CREATE_NO_WINDOW)

    def closeEvent(self, event):
        if self.running:  # не даём оборвать перенос файлов
            self.request_stop()
            QMessageBox.information(self, tr("Подождите"), tr("Останавливаю сортировку. Закройте окно после сообщения «Готово»."))
            event.ignore()


def show_version_in_windows(version):
    """Чтобы в «Установленных приложениях» был номер после обновлений из программы."""
    if sys.platform != "win32":
        return
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall\SMAZ_is1",
                            0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, version)
    except OSError:
        pass  # программа запущена не из установленной копии


class ReleaseNotes(QDialog):
    """Окно «Примечания к выпуску»: версия, логотип, список версий и что в них изменилось."""
    STYLE = (
        "QDialog{background:#262626}"
        "QLabel#title{color:white;font-size:24px;font-weight:700}"
        "QLabel#sub{color:#e6e6e6;font-size:13px}"
        "QListWidget{background:transparent;border:none;outline:none;color:white;font-size:14px;font-weight:700}"
        "QListWidget::item{padding:10px 14px;border-radius:10px;margin:2px 0}"
        "QListWidget::item:selected{background:#4a4a4a;border-left:4px solid #3b82f6;color:white}"
        "QTextBrowser{background:#1c1c1c;border:none;border-radius:12px;padding:14px;color:white;font-size:14px}"
        "QScrollBar:vertical{background:transparent;width:10px}"
        "QScrollBar::handle:vertical{background:#555;border-radius:5px;min-height:30px}"
        "QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0}"
        "QPushButton{background:#0a74ff;color:white;border:none;border-radius:10px;font-size:18px;"
        "font-weight:700;padding:14px 44px}"
        "QPushButton:hover{background:#2b86ff}")

    def __init__(self, parent, version, changes):
        super().__init__(parent)
        self.changes = changes
        self.setWindowTitle(tr("Примечания к выпуску"))
        self.setStyleSheet(self.STYLE)
        self.setModal(True)
        self.resize(720, 560)
        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 22)
        title = QLabel(tr("Примечания к выпуску"))
        title.setObjectName("title")
        root.addWidget(title)
        sub = QLabel(f"{tr('Установленная версия')}: {version}")
        sub.setObjectName("sub")
        root.addWidget(sub)
        body = QHBoxLayout()
        body.setSpacing(16)
        side = QVBoxLayout()
        logo = QLabel()
        logo.setAlignment(Qt.AlignCenter)
        icon = QIcon(str(Path(__file__).with_name("smaz.ico")))
        if not icon.isNull():
            logo.setPixmap(icon.pixmap(QSize(112, 112)))
        side.addWidget(logo)
        self.versions = QListWidget()
        self.versions.setFixedWidth(200)
        for number, _ in changes:
            self.versions.addItem(QListWidgetItem(f"{tr('Версия')} {number}"))
        side.addWidget(self.versions, 1)
        body.addLayout(side)
        self.text = QTextBrowser()
        body.addWidget(self.text, 1)
        root.addLayout(body, 1)
        ok = QPushButton("OK")
        ok.setDefault(True)
        ok.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(ok)
        root.addLayout(row)
        self.versions.currentRowChanged.connect(self.show_version)
        start = next((i for i, (n, _) in enumerate(changes) if n == version), 0)
        self.versions.setCurrentRow(start)

    def show_version(self, row):
        if row < 0:
            return
        notes = self.changes[row][1]
        items = notes.get(i18n.LANG) or notes["ru"]
        html = "".join(
            f"<p style='margin:0 0 3px 0'><b>&bull;&nbsp;&nbsp;{title}</b></p>"
            f"<p style='margin:0 0 16px 20px;color:#d8d8d8;line-height:140%'>{text}</p>"
            for title, text in items)
        self.text.setHtml(html)

    def showEvent(self, event):
        super().showEvent(event)
        parent = self.parentWidget()
        if parent:  # по центру окна программы
            self.move(parent.geometry().center() - self.rect().center())


class Main(QMainWindow):
    """Главное окно с верхним меню."""
    def __init__(self):
        super().__init__()
        import updater
        self.updater = updater
        self.page = Window()
        self.setCentralWidget(self.page)
        self.setWindowTitle(self.page.windowTitle())
        self.resize(900, 940)
        menu = self.menuBar().addMenu("Файл")
        menu.addAction("Выбрать папку...", self.page.browse)
        menu.addAction("Мои съёмки...", self.page.show_sessions)
        menu.addAction("Экспорт пресета...", self.page.export_preset)
        menu.addAction("Импорт пресета...", lambda: self.page.import_preset())
        menu.addAction("Выход", self.close)
        settings = self.menuBar().addMenu("Настройки")
        off = settings.addAction("Выключить компьютер после сортировки")
        off.setCheckable(True)  # не сохраняется: после перезапуска снова выключено
        off.toggled.connect(lambda on: setattr(self.page, "shutdown_after", on))
        settings.addAction("Очистить кеш...", self.clear_cache)
        menu = settings.addMenu("Язык")
        group = QActionGroup(self)
        for code, title in (("ru", "Русский"), ("be", "Беларуская"), ("en", "English")):
            item = menu.addAction(title)
            item.setCheckable(True)
            item.setChecked(code == i18n.LANG)
            item.triggered.connect(lambda _=False, c=code: self.set_language(c))
            group.addAction(item)
        menu = settings.addMenu("Тема")
        themes = QActionGroup(self)
        current = read_json(SETTINGS).get("theme", "light")
        for code, title in (("light", "Светлая"), ("dark", "Тёмная")):
            item = menu.addAction(title)
            item.setCheckable(True)
            item.setChecked(code == current)
            item.triggered.connect(lambda _=False, c=code: self.set_theme(c))
            themes.addAction(item)
        menu = self.menuBar().addMenu("Справка")
        menu.addAction("Проверить обновления", self.update_program)
        menu.addSeparator()
        menu.addAction("О программе", lambda: self.info(
            "О программе", f"{NAME}\n{tr('Версия')} {updater.current_version()}\n\n" + tr("Сортирует фотографии по резкости, глазам, мимике и похожести.")))
        menu.addAction("Что нового", lambda: self.show_release_notes(True))
        menu.addAction("Автор", self.author)
        self.new_version = QPushButton("Есть новая версия. Обновить")
        self.new_version.setStyleSheet("background:#2563eb;color:white;border:none;border-radius:6px;padding:3px 12px")
        self.new_version.clicked.connect(self.update_program)
        self.new_version.hide()
        self.menuBar().setCornerWidget(self.new_version, Qt.TopRightCorner)
        self.found = Signals()
        self.found.done.connect(self.show_new_version)
        self.retranslate()
        threading.Thread(target=self.quiet_check, daemon=True).start()

    def clear_cache(self):
        if self.page.running:
            self.info("Очистить кеш...", "Дождитесь окончания сортировки или остановите её.")
            return
        from raw_sorter import preview_dir
        base = preview_dir(".").parent
        files = [p for p in base.rglob("*") if p.is_file()] if base.is_dir() else []
        if not files:
            self.info("Очистить кеш...", "Кеш пуст.")
            return
        size = sum(p.stat().st_size for p in files) / 1024 / 1024
        text = (tr(CACHE_TEXT) + f"\n\n{tr('Файлов:')} {len(files)}, {size:.1f} MB\n{base}")
        if not self.page.confirm(text):
            return
        shutil.rmtree(base, ignore_errors=True)
        left = sum(p.is_file() for p in base.rglob("*")) if base.is_dir() else 0
        self.info("Очистить кеш...", f"{tr('Удалено файлов:')} {len(files) - left}")

    def quiet_check(self):
        try:
            new = self.updater.check()
            if new:
                self.found.done.emit(new["version"])
        except Exception:
            pass  # нет сети или сайта: при запуске не мешаем

    def show_new_version(self, _):
        # угловой виджет пересчитывает ширину, только если поставить его заново
        self.menuBar().setCornerWidget(self.new_version, Qt.TopRightCorner)
        self.new_version.show()

    def set_theme(self, code):
        write_json(SETTINGS, {**read_json(SETTINGS), "theme": code})
        apply_theme(QApplication.instance(), code)

    def set_language(self, code):
        i18n.LANG = code
        write_json(SETTINGS, {**read_json(SETTINGS), "lang": code})
        self.retranslate()

    def retranslate(self):
        for w in self.findChildren(QWidget):
            if isinstance(w, (QLabel, QPushButton, QCheckBox)):
                original = w.property("ru") or w.text()
                if original in i18n.T:
                    put(w, original)
            elif isinstance(w, (QLineEdit, QPlainTextEdit)):
                original = w.property("ru") or w.placeholderText()
                if original in i18n.T:
                    w.setProperty("ru", original)
                    w.setPlaceholderText(tr(original))
        for i, text in enumerate(("Переносить в папки", "Оценки и метки для Lightroom (файлы на месте)",
                                  "Оценки и метки для Capture One (файлы на месте)")):
            self.page.mode.setItemText(i, tr(text))
        self.page.ru_labels.setToolTip(tr(LABEL_HINT))
        self.page.presets_menu.setToolTip(tr(PRESET_MENU_HINT))
        self.page.undo.setToolTip(tr(UNDO_HINT))
        self.page.view.setToolTip(tr(VIEW_HINT))
        for action in self.findChildren(QAction):
            original = action.property("ru") or action.text()
            if original in i18n.T:
                action.setProperty("ru", original)
                action.setText(tr(original))

    def info(self, title, text):
        QMessageBox.information(self, tr(title), tr(text))

    def author(self):
        QApplication.clipboard().setText(MAIL)
        box = QMessageBox(self)
        box.setWindowTitle(tr("Автор"))
        box.setText(f"Alexei Svetlov\n\n{tr('Адрес для отзывов (скопирован в буфер обмена):')}\n{MAIL}")
        write = box.addButton(tr("Написать отзыв"), QMessageBox.ActionRole)
        box.addButton(tr("Закрыть"), QMessageBox.RejectRole)
        box.exec()
        if box.clickedButton() is write:
            subject = bytes(QUrl.toPercentEncoding("SMAZ. Замечания по работе")).decode()
            QDesktopServices.openUrl(QUrl(f"mailto:{MAIL}?subject={subject}"))

    def show_release_notes(self, manual=False):
        """После обновления (и при первом запуске новой версии) показывает список изменений."""
        try:
            from changelog import CHANGES
        except ImportError:
            return
        version = self.updater.current_version()
        if not CHANGES or (not manual and read_json(SETTINGS).get("seen_version") == version):
            return
        ReleaseNotes(self, version, CHANGES).exec()
        write_json(SETTINGS, {**read_json(SETTINGS), "seen_version": version})

    def update_program(self):
        if self.page.running:
            self.info("Обновление", "Дождитесь окончания сортировки или остановите её.")
            return
        try:
            new = self.updater.check()
            if not new:
                self.info("Обновление", f"{tr('У вас актуальная версия')} {self.updater.current_version()}")
                return
            box = QMessageBox(QMessageBox.Question, tr("Обновление"),
                              f"{tr('Доступна новая версия. Установить и перезапустить?')} ({new['version']})", parent=self)
            yes = box.addButton(tr("Установить"), QMessageBox.AcceptRole)
            box.addButton(tr("Отмена"), QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is not yes:
                return
            self.updater.install(new)
        except Exception as e:
            self.info("Не удалось обновить", str(e))
            return
        self.page.remember_state()
        subprocess.Popen([sys.executable, str(Path(__file__).resolve())])
        QApplication.quit()

    def closeEvent(self, event):
        self.page.remember_state()
        if self.page.running:
            self.page.closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    if sys.platform == "win32":  # чтобы на панели задач был значок SMAZ, а не Python
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Svetlov.SMAZ")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("smaz.ico"))))
    apply_theme(app, read_json(SETTINGS).get("theme", "light"))
    try:
        i18n.LANG = json.loads(SETTINGS.read_text(encoding="utf-8"))["lang"]
    except (OSError, ValueError, KeyError):
        pass  # по умолчанию русский
    window = Main()
    getattr(window.updater, "cleanup_backups", lambda: None)()  # в старом updater.py её нет
    if Path(__file__).resolve().parent.name.upper() == "SMAZ":  # только установленная копия
        show_version_in_windows(window.updater.current_version())
    sys.stdout = sys.stderr = Writer(window.page.signals.log)
    window.show()
    presets = [a for a in sys.argv[1:] if a.lower().endswith(PRESET_EXT)]
    if presets:  # программу открыли двойным щелчком по файлу пресета
        def open_presets():
            window.page.import_preset(presets)
            window.show_release_notes()
        QTimer.singleShot(300, open_presets)
    else:
        QTimer.singleShot(400, window.show_release_notes)  # окно уже на экране: диалог встаёт по центру
    sys.exit(app.exec())


if __name__ == "__main__":
    try:
        main()
    except Exception:  # у .pyw нет консоли: показываем ошибку окном и пишем в файл
        error = traceback.format_exc()
        try:
            Path(__file__).with_name("error.log").write_text(error, encoding="utf-8")
        except OSError:
            pass
        app = QApplication.instance() or QApplication(sys.argv)
        QMessageBox.critical(None, "SMAZ: ошибка запуска", error[-1500:])
        sys.exit(1)
