"""Окно «Просмотр результатов»: фильтр по критериям и перенос кадров туда и обратно."""
import json
import time
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QVBoxLayout)

import raw_sorter
from i18n import tr

REASONS = {"_смаз": "Смаз от движения", "_расфокус": "Размытое лицо", "_экспозиция": "Экспозиция",
           "_отвернулся": "Поворот головы", "_закрытые_глаза": "Закрытые глаза",
           "_открытый_рот": "Открытый рот", "_обрезанное_лицо": "Обрезанное лицо",
           "_похожие": "Лишний в серии",
           "_без_людей": "Кадр без людей", "_баланс_белого": "Баланс белого",
           "_проверить": "Проверить вручную"}


def place(folder, row, rejected):
    """Ставит кадр на место: в папку отбора (rejected) или обратно. Ошибка: OSError."""
    name, target, mode = row["name"], row["target"], row.get("mode", "move")
    main, sorted_dir = folder / name, folder / target
    if mode == "marks":
        raw_sorter.write_marks(main, target if rejected else "", row.get("ru", False))
        return
    if rejected:
        if not main.is_file():
            raise OSError(tr("Файл не найден."))
        raw_sorter.move_with_sidecars(main, sorted_dir, mode == "copy")
        if not (sorted_dir / name).is_file():
            raise OSError(tr("Файл не найден."))
        return
    if not (sorted_dir / name).is_file():
        if main.is_file():
            return  # уже на месте
        raise OSError(tr("Файл не найден."))
    stem = Path(name).stem
    moved = []
    for src in [p for p in sorted_dir.iterdir() if p.is_file() and p.stem == stem
                and (p.name == name or p.suffix.lower() in (".xmp", ".jpg", ".jpeg"))]:
        back = folder / src.name
        if not back.exists():
            src.rename(back)
        elif back.stat().st_size == src.stat().st_size:
            src.unlink()  # это копия, оригинал на месте
        elif src.name == name:
            raise OSError(tr("В общей папке уже есть другой файл с таким именем."))
        else:
            continue
        moved.append(f"{target}/{src.name}")
    journal = folder / "smaz_undo.json"
    if journal.is_file():  # чтобы «Откат» не считал эти файлы перенесёнными
        items = json.loads(journal.read_text(encoding="utf-8"))
        items = [i for i in items if isinstance(i[2], dict) or i[1] not in moved]
        journal.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    if not any(sorted_dir.iterdir()):
        sorted_dir.rmdir()


class Viewer(QDialog):
    def __init__(self, parent, folder, done_text="Съёмка просмотрена"):
        super().__init__(parent)
        self.folder, self.cache, self.filter = folder, raw_sorter.preview_dir(folder), ""
        self.data = json.loads((self.cache / "results.json").read_text(encoding="utf-8"))
        self.setWindowTitle(f"{tr('Просмотр результатов')}: {folder}")
        self.resize(1100, 720)
        root = QVBoxLayout(self)
        tags = QHBoxLayout()
        root.addLayout(tags)
        rejected = [r for r in self.data if r["target"]]
        for key in ["", *[k for k in REASONS if any(r["target"] == k for r in rejected)]]:
            count = sum(not key or r["target"] == key for r in rejected)
            tag = self.button(f"{tr(REASONS[key]) if key else tr('Все')} ({count})",
                              lambda _=False, k=key: self.apply_filter(k))
            tag.setCheckable(True)
            tag.setAutoExclusive(True)
            tag.setChecked(not key)
            tag.setStyleSheet("QPushButton{padding:6px 12px}"
                              "QPushButton:checked{background:#3b72f6;color:white}")
            tags.addWidget(tag)
        tags.addStretch()
        line = QHBoxLayout()
        root.addLayout(line)
        self.list = QListWidget()
        self.list.setViewMode(QListWidget.IconMode)
        self.list.setIconSize(QSize(180, 180))
        self.list.setGridSize(QSize(200, 220))
        self.list.setResizeMode(QListWidget.Adjust)
        self.list.setMovement(QListWidget.Static)
        for row in rejected:
            item = QListWidgetItem(QIcon(self.picture(row, "")), self.caption(row))
            item.setData(Qt.UserRole, row)
            self.list.addItem(item)
        line.addWidget(self.list, 3)
        side = QVBoxLayout()
        line.addLayout(side, 2)
        self.big, self.face, self.info, self.error = QLabel(), QLabel(), QLabel(), QLabel()
        for widget in (self.big, self.face, self.info, self.error):
            widget.setAlignment(Qt.AlignCenter)
            widget.setWordWrap(True)
            side.addWidget(widget)
        self.error.setStyleSheet("color:#ef4444")
        self.best_title, self.best = QLabel(), QLabel()  # лучший кадр той же серии
        for widget in (self.best_title, self.best):
            widget.setAlignment(Qt.AlignCenter)
            side.addWidget(widget)
        side.addStretch()
        self.swap = self.button("", self.toggle)
        keep = self.button(tr("Дальше (Enter)"), self.next)
        side.addWidget(self.swap)
        side.addWidget(keep)
        side.addWidget(self.button(tr("Вернуть всё в этой вкладке"), self.give_back_all))
        side.addWidget(self.button(tr(done_text), self.finish))
        QShortcut(QKeySequence("Space"), self, self.toggle)
        QShortcut(QKeySequence("Return"), self, self.next)
        self.list.currentRowChanged.connect(self.show_item)
        self.apply_filter("")

    def button(self, text, action):
        button = QPushButton(text)
        button.setAutoDefault(False)
        button.setFocusPolicy(Qt.NoFocus)
        button.clicked.connect(action)
        return button

    def finish(self):
        """Отмечает съёмку просмотренной и закрывает окно."""
        info = raw_sorter.read_info(self.cache) or dict(folder=str(self.folder.resolve()), date=time.time())
        info["reviewed"] = True
        (self.cache / "info.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
        self.accept()

    def apply_filter(self, key):
        visible = []
        for i in range(self.list.count()):
            item = self.list.item(i)
            item.setHidden(bool(key) and item.data(Qt.UserRole)["target"] != key)
            if not item.isHidden():
                visible.append(i)
        self.list.setCurrentRow(visible[0] if visible else -1)
        self.show_item()

    def picture(self, row, suffix):
        return QPixmap(str(self.cache / f"{row['name']}{suffix}.jpg"))

    def caption(self, row):
        state = tr("возвращён") if row.get("returned") else tr(REASONS.get(row["target"], row["target"]))
        note = row.get("note") if row.get("target") == "_проверить" and not row.get("returned") else ""
        return f"{row['name']}\n{state}" + (f"\n{note}" if note else "")

    def show_item(self, _=None):
        item = self.list.currentItem()
        self.error.setText("")
        self.swap.setEnabled(bool(item))
        self.best.clear()
        self.best_title.clear()
        if not item:
            self.info.setText(tr("Отбракованных кадров нет."))
            return
        row = item.data(Qt.UserRole)
        self.big.setPixmap(self.picture(row, "").scaled(400, 320, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.face.setPixmap(self.picture(row, "_face"))
        if row.get("best"):
            self.best_title.setText(f"{tr('Лучший кадр серии')}: {row['best']}")
            shot = self.picture({"name": row["best"]}, "")
            if not shot.isNull():
                self.best.setPixmap(shot.scaled(260, 180, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.info.setText(self.caption(row))
        self.swap.setText(tr("Убрать в отбор (Пробел)") if row.get("returned") else tr("Вернуть кадр (Пробел)"))
        if row.get("mode") == "dry":
            self.swap.setEnabled(False)
            self.error.setText(tr("Это был только отчёт: файлы не раскладывались."))

    def next(self):
        for i in range(self.list.currentRow() + 1, self.list.count()):
            if not self.list.item(i).isHidden():
                self.list.setCurrentRow(i)
                return

    def give_back_all(self):
        """Возвращает все кадры выбранной вкладки."""
        items = [self.list.item(i) for i in range(self.list.count())]
        items = [i for i in items if not i.isHidden() and not i.data(Qt.UserRole).get("returned")
                 and i.data(Qt.UserRole).get("mode") != "dry"]
        if not items:
            return
        question = f"{tr('Вернуть все кадры этой вкладки?')} ({len(items)})"
        if QMessageBox.question(self, "SMAZ", question) != QMessageBox.Yes:
            return
        failed = 0
        for item in items:
            row = item.data(Qt.UserRole)
            try:
                place(self.folder, row, rejected=False)
            except (OSError, ValueError):
                failed += 1
                continue
            row["returned"] = True
            item.setData(Qt.UserRole, row)
            item.setText(self.caption(row))
            self.data = [row if r["name"] == row["name"] else r for r in self.data]
        (self.cache / "results.json").write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        self.show_item()
        if failed:
            self.error.setText(f"{tr('Не удалось вернуть:')} {failed}")

    def toggle(self):
        item = self.list.currentItem()
        if not item or not self.swap.isEnabled():
            return
        row = item.data(Qt.UserRole)
        returned = bool(row.get("returned"))
        try:
            place(self.folder, row, rejected=returned)
        except (OSError, ValueError) as e:
            self.error.setText(str(e))
            return
        row["returned"] = not returned
        item.setData(Qt.UserRole, row)
        item.setText(self.caption(row))
        self.data = [row if r["name"] == row["name"] else r for r in self.data]
        (self.cache / "results.json").write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        self.show_item()  # остаёмся на кадре: сразу видно результат


def sessions():
    """Все отсортированные съёмки, сначала самые старые."""
    base = raw_sorter.preview_dir(".").parent
    found = []
    for directory in base.iterdir() if base.is_dir() else []:
        info = raw_sorter.read_info(directory)
        if info.get("folder") and (directory / "results.json").is_file():
            rows = json.loads((directory / "results.json").read_text(encoding="utf-8"))
            info["rejected"] = sum(bool(r["target"]) for r in rows)
            found.append(info)
    return sorted(found, key=lambda i: i.get("date", 0))


class Sessions(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(tr("Мои съёмки"))
        self.resize(780, 440)
        box = QVBoxLayout(self)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _: self.open_one())
        box.addWidget(self.list)
        line = QHBoxLayout()
        box.addLayout(line)
        for text, action in (("Открыть выбранную", self.open_one),
                             ("Смотреть непросмотренные по очереди", self.open_queue),
                             ("Закрыть", self.accept)):
            button = QPushButton(tr(text))
            button.setAutoDefault(False)
            button.clicked.connect(action)
            line.addWidget(button)
        self.fill()

    def fill(self):
        current = self.list.currentRow()
        self.list.clear()
        for info in sessions():
            if not Path(info["folder"]).is_dir():
                state = tr("папка недоступна (диск не подключён?)")
            else:
                state = tr("просмотрено ✓") if info.get("reviewed") else tr("не просмотрено")
            day = time.strftime("%d.%m.%Y %H:%M", time.localtime(info.get("date", 0)))
            item = QListWidgetItem(f"{day}   {info['folder']}\n{tr('Отбраковано:')} {info['rejected']}   ·   {state}")
            item.setData(Qt.UserRole, info)
            self.list.addItem(item)
        if not self.list.count():
            self.list.addItem(tr("Пока нет отсортированных съёмок."))
        self.list.setCurrentRow(max(current, 0))

    def show_folder(self, folder, done_text):
        """True, если пользователь отметил съёмку просмотренной."""
        try:
            return Viewer(self, Path(folder), done_text).exec() == QDialog.Accepted
        except (OSError, ValueError) as e:
            self.list.currentItem().setText(str(e))
            return False

    def open_one(self):
        info = self.list.currentItem() and self.list.currentItem().data(Qt.UserRole)
        if info and Path(info["folder"]).is_dir():
            self.show_folder(info["folder"], "Съёмка просмотрена")
            self.fill()

    def open_queue(self):
        queue = [i for i in sessions() if not i.get("reviewed") and Path(i["folder"]).is_dir()]
        for number, info in enumerate(queue, 1):
            last = number == len(queue)
            if not self.show_folder(info["folder"], "Готово" if last else "Готово, следующая съёмка →"):
                break  # окно закрыли крестиком: очередь останавливаем
        self.fill()
