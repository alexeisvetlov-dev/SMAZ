"""Окно «Просмотр результатов»: миниатюры отбракованных кадров с причиной."""
import json

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QVBoxLayout)

from i18n import tr

PREVIEW_DIR = "_smaz_превью"
REASONS = {"_смаз": "Смаз от движения", "_расфокус": "Размытое лицо", "_экспозиция": "Экспозиция",
           "_отвернулся": "Поворот головы", "_закрытые_глаза": "Закрытые глаза",
           "_открытый_рот": "Открытый рот", "_обрезанное_лицо": "Обрезанное лицо",
           "_похожие": "Лишний в серии"}


class Viewer(QDialog):
    def __init__(self, parent, folder, restore):
        super().__init__(parent)
        self.folder, self.restore = folder, restore
        self.data = json.loads((folder / PREVIEW_DIR / "results.json").read_text(encoding="utf-8"))
        self.setWindowTitle(tr("Просмотр результатов"))
        self.resize(1100, 720)
        line = QHBoxLayout(self)
        self.list = QListWidget()
        self.list.setViewMode(QListWidget.IconMode)
        self.list.setIconSize(QSize(180, 180))
        self.list.setGridSize(QSize(200, 220))
        self.list.setResizeMode(QListWidget.Adjust)
        self.list.setMovement(QListWidget.Static)
        for row in self.data:
            if row["target"]:
                item = QListWidgetItem(QIcon(self.picture(row, "")), self.caption(row))
                item.setData(Qt.UserRole, row)
                self.list.addItem(item)
        line.addWidget(self.list, 3)
        side = QVBoxLayout()
        line.addLayout(side, 2)
        self.big, self.face, self.info = QLabel(), QLabel(), QLabel()
        for widget in (self.big, self.face, self.info):
            widget.setAlignment(Qt.AlignCenter)
            widget.setWordWrap(True)
            side.addWidget(widget)
        side.addStretch()
        back = QPushButton(tr("Вернуть кадр (Пробел)"))
        keep = QPushButton(tr("Согласен, дальше (Enter)"))
        for button, keys, action in ((back, "Space", self.give_back), (keep, "Return", self.next)):
            button.setAutoDefault(False)
            button.setFocusPolicy(Qt.NoFocus)
            button.clicked.connect(action)
            QShortcut(QKeySequence(keys), self, action)
            side.addWidget(button)
        self.list.currentItemChanged.connect(self.show_item)
        if self.list.count():
            self.list.setCurrentRow(0)
        else:
            self.info.setText(tr("Отбракованных кадров нет."))

    def picture(self, row, suffix):
        return QPixmap(str(self.folder / PREVIEW_DIR / f"{row['name']}{suffix}.jpg"))

    def caption(self, row):
        state = tr("возвращён") if row.get("returned") else tr(REASONS.get(row["target"], row["target"]))
        return f"{row['name']}\n{state}"

    def show_item(self, item, _=None):
        if not item:
            return
        row = item.data(Qt.UserRole)
        self.big.setPixmap(self.picture(row, "").scaled(400, 340, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.face.setPixmap(self.picture(row, "_face"))
        self.info.setText(self.caption(row))

    def next(self):
        self.list.setCurrentRow(min(self.list.currentRow() + 1, self.list.count() - 1))

    def give_back(self):
        item = self.list.currentItem()
        if not item:
            return
        row = item.data(Qt.UserRole)
        if row.get("returned"):
            return self.next()
        try:
            done = self.restore(self.folder, row["name"])
        except (OSError, ValueError) as e:
            self.info.setText(str(e))
            return
        if not done:
            self.info.setText(tr("Для этого кадра откатывать нечего."))
            return
        row["returned"] = True
        item.setData(Qt.UserRole, row)
        item.setText(self.caption(row))
        self.data = [row if r["name"] == row["name"] else r for r in self.data]
        (self.folder / PREVIEW_DIR / "results.json").write_text(
            json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        self.next()
