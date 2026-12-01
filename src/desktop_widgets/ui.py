"""Independent Qt widget windows and their tray management panel."""

from __future__ import annotations

import html
import os
import sys
import threading
from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import QObject, QPoint, QRect, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QIcon,
    QImage,
    QPainter,
    QPen,
    QPixmap,
    QTextCursor,
    QTextDocument,
    QTextImageFormat,
)
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizeGrip,
    QSlider,
    QSpinBox,
    QSystemTrayIcon,
    QTabWidget,
    QTextBrowser,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from . import windows
from .model import Store, StoreError, next_occurrence, progress, rollover, uid
from .outlook import Outlook

FONT = "Microsoft YaHei UI"
PALETTE = ["#E4EAE3", "#F1E1E7", "#E3E8F3", "#F4E8CF", "#E3E1F1", "#DFECEB"]
STYLE = """
QWidget { font-family: 'Microsoft YaHei UI'; font-size: 13px; color: #263936; }
QToolTip { background: #fcfcf8; border: 1px solid #d6ded8; padding: 5px; }
QPushButton { background: rgba(255,255,255,135); border: 1px solid rgba(80,105,94,28);
 border-radius: 7px; padding: 7px 11px; }
QPushButton:hover { background: rgba(255,255,255,215); }
QPushButton:pressed { background: #d3dfd6; }
QLineEdit, QSpinBox, QComboBox { background: rgba(255,255,255,160);
 border: 1px solid rgba(80,105,94,45); border-radius: 7px; padding: 7px; }
QListWidget { background: transparent; border: none; outline: none; }
QListWidget::item { padding: 9px 4px; border-radius: 6px; }
QListWidget::item:selected { background: rgba(255,255,255,130); color: #263936; }
QListWidget::item:hover { background: rgba(255,255,255,70); }
QTextEdit, QTextBrowser, QScrollArea { background: transparent; border: none; }
QProgressBar { background: rgba(255,255,255,105); border: none; border-radius: 3px; }
QProgressBar::chunk { background: #5b806d; border-radius: 3px; }
QScrollBar:vertical { width: 6px; background: transparent; }
QScrollBar::handle:vertical { background: #b5c3ba; border-radius: 3px; min-height: 20px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QMenu { background: #f5f7f2; border: 1px solid #d3ddd3; padding: 5px; }
QMenu::item { padding: 8px 22px; border-radius: 4px; }
QMenu::item:selected { background: #e0e8dd; }
QDialog, QMainWindow { background: #f3f5ef; }
QTabWidget::pane { border: none; }
QTabBar::tab { padding: 10px 18px; background: #e9eee5; }
QTabBar::tab:selected { background: #dbe5d5; }
"""


def button(text, callback, tooltip=""):
    item = QPushButton(text)
    item.setCursor(Qt.CursorShape.PointingHandCursor)
    item.clicked.connect(callback)
    if tooltip:
        item.setToolTip(tooltip)
    return item


def muted(text=""):
    item = QLabel(text)
    item.setStyleSheet("color: #64776d; font-size: 11px;")
    return item


class Job(QObject):
    done = Signal(object)
    failed = Signal(str)
    message = Signal(str)

    def start(self, function):
        def run():
            try:
                self.done.emit(function())
            except Exception as exc:
                # No access tokens, server response bodies, or URLs in UI error text.
                from .outlook import ConnectionRequired

                message = (
                    str(exc)
                    if isinstance(exc, ConnectionRequired)
                    else ("连接未完成，请检查网络后重试。已有内容会保留。")
                )
                self.failed.emit(message)

        threading.Thread(target=run, daemon=True).start()


class DragHeader(QWidget):
    def __init__(self, card):
        super().__init__(card)
        self.card, self.origin = card, None
        self.setCursor(Qt.CursorShape.SizeAllCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self.card.record["locked"]:
            self.origin = event.globalPosition().toPoint() - self.card.pos()

    def mouseMoveEvent(self, event):
        if self.origin is not None:
            self.card.move(event.globalPosition().toPoint() - self.origin)

    def mouseReleaseEvent(self, event):
        self.origin = None
        self.card.remember_geometry()


class Card(QWidget):
    def __init__(self, controller, record):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.controller, self.record = controller, record
        self.native_blur = False
        self.ready = False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumSize(280, 230)
        self.setWindowTitle(record["title"])
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(20, 16, 20, 10)
        self.body.setSpacing(12)
        header = DragHeader(self)
        head = QHBoxLayout(header)
        head.setContentsMargins(0, 0, 0, 0)
        words = QVBoxLayout()
        words.setSpacing(4)
        category = {"todo": "TASKS", "note": "NOTES", "agenda": "TODAY"}[record["kind"]]
        self.category = muted(category)
        self.heading = QLabel(record["title"])
        self.heading.setStyleSheet("font-size: 20px; font-weight: 600;")
        for label in (self.category, self.heading):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            words.addWidget(label)
        head.addLayout(words, 1)
        more = button("···", self.menu, "组件设置")
        close = button("×", self.close, "收起，保留内容")
        for item in (more, close):
            item.setFixedSize(29, 29)
            item.setStyleSheet("QPushButton {border: none; background: transparent; padding: 0;}")
            head.addWidget(item, 0, Qt.AlignmentFlag.AlignTop)
        self.body.addWidget(header)
        self.footer = QHBoxLayout()
        self.hint = muted()
        self.footer.addWidget(self.hint, 1)
        self.grip = QSizeGrip(self)
        self.grip.setFixedSize(14, 14)
        self.footer.addWidget(self.grip)
        self.geometry_timer = QTimer(self)
        self.geometry_timer.setSingleShot(True)
        self.geometry_timer.setInterval(400)
        self.geometry_timer.timeout.connect(self.remember_geometry)
        self.restore_geometry()

    def finish(self):
        self.body.addLayout(self.footer)
        self.ready = True
        self.grip.setVisible(not self.record["locked"])

    def restore_geometry(self):
        x, y, width, height = self.record["geometry"]
        screens = QApplication.screens()
        desired = QRect(int(x), int(y), max(280, int(width)), max(230, int(height)))
        if not any(
            screen.availableGeometry().intersects(desired.adjusted(0, 0, -150, -100))
            for screen in screens
        ):
            desired.moveTopLeft(screens[0].availableGeometry().topLeft() + QPoint(60, 70))
        self.setGeometry(desired)

    def remember_geometry(self):
        if self.ready:
            rect = self.geometry()
            self.record["geometry"] = [rect.x(), rect.y(), rect.width(), rect.height()]
            self.controller.save()

    def moveEvent(self, event):
        if self.ready:
            self.geometry_timer.start()
        super().moveEvent(event)

    def resizeEvent(self, event):
        if self.ready:
            self.geometry_timer.start()
        super().resizeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(self.record["color"])
        # Preserve foreground opacity; only the painted background is translucent.
        color.setAlpha(round(self.record["opacity"] * 2.55) if self.native_blur else 255)
        painter.setBrush(color)
        painter.setPen(QPen(QColor(255, 255, 255, 125), 1))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 16, 16)

    def apply_layer(self):
        hwnd = int(self.winId())
        self.controller.desktop.detach(hwnd)
        # Changing flags recreates the native window; always obtain its new handle.
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.record["topmost"])
        self.show()
        hwnd = int(self.winId())
        self.native_blur = windows.backdrop(hwnd, self.record["blur"])
        attached = True
        if not self.record["topmost"]:
            attached = self.controller.desktop.attach(hwnd)
        if not attached:
            self.hint.setText("桌面层未连接 · 可在菜单切换置顶")
        elif self.record["locked"]:
            self.hint.setText("位置已锁定")
        else:
            self.hint.setText("置顶显示" if self.record["topmost"] else "桌面组件")
        self.grip.setVisible(not self.record["locked"])
        self.update()

    def menu(self):
        menu = QMenu(self)
        rename = menu.addAction("重命名")
        rename.triggered.connect(self.rename)
        top = menu.addAction("始终置顶")
        top.setCheckable(True)
        top.setChecked(self.record["topmost"])
        top.triggered.connect(lambda value: self.setting("topmost", value))
        lock = menu.addAction("锁定位置和大小")
        lock.setCheckable(True)
        lock.setChecked(self.record["locked"])
        lock.triggered.connect(lambda value: self.setting("locked", value))
        menu.addAction("底色、透明度与毛玻璃…", self.appearance)
        menu.addSeparator()
        menu.addAction("打开组件管理", self.controller.show_manager)
        menu.addAction("收起组件", self.close)
        menu.addAction("删除到回收站", self.delete)
        menu.exec(self.mapToGlobal(QPoint(self.width() - 55, 52)))

    def setting(self, name, value):
        self.record[name] = value
        self.apply_layer()
        self.controller.save()

    def rename(self):
        text, okay = QInputDialog.getText(self, "组件名称", "名称", text=self.record["title"])
        if okay and text.strip():
            self.record["title"] = text.strip()
            self.heading.setText(text.strip())
            self.setWindowTitle(text.strip())
            self.controller.save()

    def appearance(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("组件外观")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("底色会保留在半透明毛玻璃中"))
        row = QHBoxLayout()
        for color in PALETTE:
            item = button("", lambda checked=False, c=color: self.change_color(c))
            item.setFixedSize(32, 32)
            item.setStyleSheet(
                f"background: {color}; border: 1px solid #a8b4a9; border-radius: 16px;"
            )
            row.addWidget(item)
        row.addWidget(button("自选", self.choose_color))
        layout.addLayout(row)
        glass = QCheckBox("启用毛玻璃")
        glass.setChecked(self.record["blur"])
        glass.toggled.connect(lambda value: self.setting("blur", value))
        layout.addWidget(glass)
        label = QLabel()
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(20, 100)
        slider.setValue(self.record["opacity"])

        def opacity(value):
            label.setText(f"背景不透明度：{value}%")
            self.record["opacity"] = value
            self.update()
            self.controller.save()

        opacity(slider.value())
        slider.valueChanged.connect(opacity)
        layout.addWidget(label)
        layout.addWidget(slider)
        info = QLabel("系统未支持或关闭透明效果时，使用实色背景。\n文字与图片始终保持清晰。")
        info.setWordWrap(True)
        layout.addWidget(info)
        layout.addWidget(button("完成", dialog.accept))
        dialog.exec()

    def choose_color(self):
        color = QColorDialog.getColor(QColor(self.record["color"]), self, "底色")
        if color.isValid():
            self.change_color(color.name())

    def change_color(self, color):
        self.record["color"] = color
        self.update()
        self.controller.save()

    def delete(self):
        self.flush()
        self.record["deleted"] = True
        self.record["visible"] = False
        self.hide()
        self.controller.save()

    def flush(self):
        self.remember_geometry()

    def closeEvent(self, event):
        self.flush()
        self.record["visible"] = False
        self.controller.save()
        self.hide()
        event.ignore()


class TaskDialog(QDialog):
    def __init__(self, task=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("编辑任务" if task else "添加任务")
        self.setMinimumWidth(380)
        self.task = task or {}
        form = QFormLayout(self)
        self.title = QLineEdit(self.task.get("text", ""))
        self.title.setMaxLength(500)
        form.addRow("任务", self.title)
        self.kind = QComboBox()
        for name, value in [
            ("不循环", "none"),
            ("按天循环", "daily"),
            ("按周循环", "weekly"),
            ("按月循环", "monthly"),
        ]:
            self.kind.addItem(name, value)
        rule = self.task.get("rule", {})
        self.kind.setCurrentIndex(max(0, self.kind.findData(rule.get("kind", "none"))))
        form.addRow("循环", self.kind)
        self.interval = QSpinBox()
        self.interval.setRange(1, 365)
        self.interval.setValue(rule.get("interval", 1))
        form.addRow("每隔几天／周／月", self.interval)
        self.week_box = QWidget()
        week_layout = QHBoxLayout(self.week_box)
        week_layout.setContentsMargins(0, 0, 0, 0)
        self.days = []
        for i, name in enumerate("一二三四五六日"):
            box = QCheckBox(name)
            box.setChecked(i in rule.get("weekdays", [date.today().weekday()]))
            self.days.append(box)
            week_layout.addWidget(box)
        form.addRow("星期", self.week_box)
        self.monthday = QSpinBox()
        self.monthday.setRange(1, 31)
        self.monthday.setValue(rule.get("monthday", date.today().day))
        form.addRow("每月几号", self.monthday)
        note = QLabel(
            "新周期只保留一条，重置为未完成。\n每月指定日期不存在时，在该月最后一天重置。"
        )
        note.setWordWrap(True)
        form.addRow(note)
        controls = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        controls.accepted.connect(self.validate)
        controls.rejected.connect(self.reject)
        form.addRow(controls)
        self.kind.currentIndexChanged.connect(self.visibility)
        self.visibility()

    def visibility(self):
        kind = self.kind.currentData()
        self.interval.setEnabled(kind != "none")
        self.week_box.setEnabled(kind == "weekly")
        self.monthday.setEnabled(kind == "monthly")

    def validate(self):
        if not self.title.text().strip():
            self.title.setFocus()
            return
        if self.kind.currentData() == "weekly" and not any(day.isChecked() for day in self.days):
            QMessageBox.information(self, "选择星期", "请至少选择一周中的一天。")
            return
        self.accept()

    def result_task(self):
        today = date.today()
        result = dict(self.task) if self.task else {"id": uid(), "done": False}
        previous = result.get("rule", {})
        rule = {
            "kind": self.kind.currentData(),
            "interval": self.interval.value(),
            "weekdays": [i for i, day in enumerate(self.days) if day.isChecked()],
            "monthday": self.monthday.value(),
            "anchor": previous.get("anchor", today.isoformat()),
        }
        result.update(text=self.title.text().strip(), rule=rule)
        if rule != previous and rule["kind"] != "none":
            rule["anchor"] = today.isoformat()
            result["next_reset"] = next_occurrence(rule, today).isoformat()
        return result


class TodoCard(Card):
    def __init__(self, controller, record):
        super().__init__(controller, record)
        self.summary = muted()
        self.body.addWidget(self.summary)
        self.bar = QProgressBar()
        self.bar.setFixedHeight(6)
        self.bar.setTextVisible(False)
        self.body.addWidget(self.bar)
        self.tasks = QListWidget()
        self.tasks.setWordWrap(True)
        self.tasks.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.tasks.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.tasks.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.tasks.itemChanged.connect(self.checked)
        self.tasks.itemDoubleClicked.connect(self.edit_task)
        self.tasks.model().rowsMoved.connect(self.reorder)
        self.tasks.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tasks.customContextMenuRequested.connect(self.task_menu)
        self.body.addWidget(self.tasks, 1)
        row = QHBoxLayout()
        self.entry = QLineEdit()
        self.entry.setPlaceholderText("添加一件要做的事…")
        self.entry.returnPressed.connect(self.quick_add)
        row.addWidget(self.entry, 1)
        row.addWidget(button("＋", self.quick_add, "添加任务"))
        row.addWidget(button("↻", self.add_recurring, "添加循环任务"))
        self.body.addLayout(row)
        self.finish()
        self.reload()

    def reload(self):
        self.tasks.blockSignals(True)
        self.tasks.clear()
        for task in self.record["tasks"]:
            item = QListWidgetItem(task["text"])
            item.setData(Qt.ItemDataRole.UserRole, task["id"])
            item.setFlags(
                item.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsDragEnabled
            )
            item.setCheckState(Qt.CheckState.Checked if task["done"] else Qt.CheckState.Unchecked)
            recurring = task.get("rule", {}).get("kind", "none") != "none"
            item.setToolTip(
                (f"循环任务 · 下次重置 {task.get('next_reset', '')}\n" if recurring else "")
                + "双击编辑；右键设置循环或删除；拖动排序"
            )
            self.decorate(item, task["done"])
            self.tasks.addItem(item)
        self.tasks.blockSignals(False)
        self.update_progress()

    def decorate(self, item, done):
        font = QFont(FONT, 10)
        font.setStrikeOut(done)
        item.setFont(font)
        item.setForeground(QColor("#7b8b80" if done else "#263936"))

    def update_progress(self):
        done, total, percentage = progress(self.record["tasks"])
        self.summary.setText(f"已完成 {done} / {total} 项                         {percentage}%")
        self.bar.setValue(percentage)

    def task_for(self, item):
        return next(
            task
            for task in self.record["tasks"]
            if task["id"] == item.data(Qt.ItemDataRole.UserRole)
        )

    def checked(self, item):
        task = self.task_for(item)
        task["done"] = item.checkState() == Qt.CheckState.Checked
        self.tasks.blockSignals(True)
        self.decorate(item, task["done"])
        self.tasks.blockSignals(False)
        self.update_progress()
        self.controller.save()

    def quick_add(self):
        text = self.entry.text().strip()
        if text:
            self.record["tasks"].append(
                {"id": uid(), "text": text, "done": False, "rule": {"kind": "none"}}
            )
            self.entry.clear()
            self.reload()
            self.controller.save()

    def add_recurring(self):
        dialog = TaskDialog(parent=self)
        dialog.kind.setCurrentIndex(1)
        if dialog.exec():
            self.record["tasks"].append(dialog.result_task())
            self.reload()
            self.controller.save()

    def edit_task(self, item):
        task = self.task_for(item)
        dialog = TaskDialog(task, self)
        if dialog.exec():
            self.record["tasks"][self.record["tasks"].index(task)] = dialog.result_task()
            self.reload()
            self.controller.save()

    def reorder(self, *args):
        by_id = {task["id"]: task for task in self.record["tasks"]}
        self.record["tasks"] = [
            by_id[self.tasks.item(i).data(Qt.ItemDataRole.UserRole)]
            for i in range(self.tasks.count())
        ]
        self.controller.save()

    def task_menu(self, point):
        item = self.tasks.itemAt(point)
        if not item:
            return
        menu = QMenu(self)
        menu.addAction("编辑任务与循环", lambda: self.edit_task(item))

        def delete():
            if (
                QMessageBox.question(self, "删除任务", "删除这条任务？")
                == QMessageBox.StandardButton.Yes
            ):
                self.record["tasks"].remove(self.task_for(item))
                self.reload()
                self.controller.save()

        menu.addAction("删除任务", delete)
        menu.exec(self.tasks.mapToGlobal(point))


class LocalDocument(QTextDocument):
    def __init__(self, assets, parent):
        super().__init__(parent)
        self.assets = assets

    def loadResource(self, kind, url):
        # No remote image requests or arbitrary local-file reads from pasted HTML.
        if url.scheme() == "asset" and url.host() == "image":
            name = url.path().lstrip("/")
            if Path(name).name == name and name.endswith(".png"):
                return QImage(str(self.assets / name))
        return None


class NoteEdit(QTextEdit):
    def __init__(self, assets, parent):
        super().__init__(parent)
        self.assets = assets
        self.setDocument(LocalDocument(assets, self))
        self.setPlaceholderText("写下想法，或直接粘贴图片…")
        self.setAcceptRichText(False)
        self.setStyleSheet("QTextEdit {font-size: 15px; background: transparent; border: none;}")

    def insert_image(self, image):
        if image.isNull():
            return
        if image.width() * image.height() > 40_000_000:
            raise ValueError("图片过大，请先缩小到 4000 万像素以内。")
        name = uid() + ".png"
        temp = self.assets / (name + ".tmp")
        if not image.save(str(temp), "PNG"):
            raise OSError("图片保存失败。")
        os.replace(temp, self.assets / name)
        image_format = QTextImageFormat()
        image_format.setName("asset://image/" + name)
        width = min(image.width(), max(180, self.viewport().width() - 20))
        image_format.setWidth(width)
        image_format.setHeight(width * image.height() / image.width())
        self.textCursor().insertImage(image_format)

    def insertFromMimeData(self, source):
        try:
            if source.hasImage():
                image = source.imageData()
                self.insert_image(image.toImage() if isinstance(image, QPixmap) else QImage(image))
            elif source.hasUrls() and any(url.isLocalFile() for url in source.urls()):
                for url in source.urls():
                    if url.isLocalFile():
                        self.insert_image(QImage(url.toLocalFile()))
            elif source.hasText():
                self.insertPlainText(source.text())
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "图片未插入", str(exc))

    def resize_image(self):
        cursor = self.textCursor()
        if not cursor.charFormat().isImageFormat():
            cursor.movePosition(
                QTextCursor.MoveOperation.NextCharacter, QTextCursor.MoveMode.KeepAnchor
            )
        if not cursor.charFormat().isImageFormat():
            QMessageBox.information(self, "图片尺寸", "先点击图片或将光标放在图片旁边。")
            return
        fmt = cursor.charFormat().toImageFormat()
        width, okay = QInputDialog.getInt(
            self, "图片尺寸", "宽度（像素，等比例缩放）", round(fmt.width()) or 240, 30, 2000
        )
        if okay:
            ratio = fmt.height() / fmt.width() if fmt.width() else 1
            fmt.setWidth(width)
            fmt.setHeight(width * ratio)
            if not cursor.hasSelection():
                cursor.movePosition(
                    QTextCursor.MoveOperation.PreviousCharacter, QTextCursor.MoveMode.KeepAnchor
                )
            cursor.setCharFormat(fmt)


class NoteCard(Card):
    def __init__(self, controller, record):
        super().__init__(controller, record)
        self.editor = NoteEdit(controller.store.assets, self)
        self.editor.setHtml(record["html"])
        self.body.addWidget(self.editor, 1)
        row = QHBoxLayout()
        row.addWidget(button("＋ 图片", self.open_image))
        row.addWidget(button("图片尺寸", self.editor.resize_image))
        row.addStretch()
        self.body.addLayout(row)
        self.note_timer = QTimer(self)
        self.note_timer.setSingleShot(True)
        self.note_timer.setInterval(450)
        self.note_timer.timeout.connect(self.flush_text)
        self.editor.textChanged.connect(self.changed)
        self.finish()

    def changed(self):
        self.hint.setText("正在保存…")
        self.note_timer.start()

    def flush_text(self):
        self.record["html"] = self.editor.toHtml()
        if self.controller.save():
            self.hint.setText("已自动保存")

    def flush(self):
        self.note_timer.stop()
        self.record["html"] = self.editor.toHtml()
        super().flush()

    def open_image(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "插入图片", "", "图片 (*.png *.jpg *.jpeg *.webp *.bmp)"
        )
        if path:
            try:
                image = QImage(path)
                if image.isNull():
                    raise ValueError("无法读取这张图片。")
                self.editor.insert_image(image)
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "图片未插入", str(exc))


class AgendaCard(Card):
    def __init__(self, controller, record):
        super().__init__(controller, record)
        self.date_label = muted()
        self.body.addWidget(self.date_label)
        self.content = QTextBrowser()
        self.content.setOpenExternalLinks(False)
        self.body.addWidget(self.content, 1)
        self.status = muted("尚未连接 Outlook")
        self.status.setWordWrap(True)
        self.body.addWidget(self.status)
        row = QHBoxLayout()
        self.refresh_button = button("刷新", controller.refresh_agenda)
        row.addWidget(self.refresh_button)
        row.addWidget(button("连接设置", lambda: controller.show_manager(2)))
        row.addStretch()
        self.body.addLayout(row)
        self.finish()
        self.render()

    def render(self):
        today = date.today()
        self.date_label.setText(f"{today:%m 月 %d 日} · 星期{'一二三四五六日'[today.weekday()]}")
        events = self.record["events"] if self.record.get("synced_day") == today.isoformat() else []
        chunks = []
        now = datetime.now().astimezone()
        for event in events:
            start = datetime.fromisoformat(event["start"])
            end = datetime.fromisoformat(event["end"])
            current = not event["all_day"] and start <= now < end
            label = "全天" if event["all_day"] else f"{start:%H:%M} — {end:%H:%M}"
            if current:
                label += " · 正在进行"
            chunks.append(
                f'<p style="margin-top:15px; color:#62756a; font-size:11px">{label}</p>'
                '<p style="margin-top:4px; font-size:15px"><b>'
                f"{html.escape(event['title'])}</b></p>"
                f'<p style="color:#64776d; font-size:12px">{html.escape(event["location"])}</p>'
            )
        if not chunks:
            text = (
                "今天没有日程"
                if self.record.get("synced_day") == today.isoformat()
                else "连接 Outlook，查看今天的安排"
            )
            chunks = [f'<p style="color:#64776d; margin-top:35px">{text}</p>']
        self.content.setHtml("".join(chunks))
        if self.record.get("synced_at"):
            self.status.setText("上次更新：" + self.record["synced_at"])


class Manager(QMainWindow):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self.setWindowTitle("桌面组件 · 管理")
        self.resize(660, 540)
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(28, 24, 28, 24)
        heading = QLabel("让桌面，留住重要的事")
        heading.setStyleSheet("font-size: 24px; font-weight: 600;")
        layout.addWidget(heading)
        layout.addWidget(muted("DESKTOP WIDGETS   /   待办 · 便签 · 当天日程"))
        create = QHBoxLayout()
        for title, kind in [("＋ 待办清单", "todo"), ("＋ 便签", "note"), ("当天日程", "agenda")]:
            create.addWidget(button(title, lambda checked=False, k=kind: controller.create(k)))
        create.addWidget(button("隐藏 / 恢复全部", controller.toggle_all))
        layout.addLayout(create)
        self.tabs = QTabWidget()
        self.active = QListWidget()
        self.active.itemDoubleClicked.connect(self.open_selected)
        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.addWidget(self.active)
        row = QHBoxLayout()
        row.addWidget(button("显示所选", self.open_selected))
        row.addWidget(button("收起所选", self.hide_selected))
        row.addStretch()
        page_layout.addLayout(row)
        self.tabs.addTab(page, "组件")
        self.deleted = QListWidget()
        trash = QWidget()
        trash_layout = QVBoxLayout(trash)
        trash_layout.addWidget(self.deleted)
        trash_layout.addWidget(button("恢复所选组件", self.restore_selected))
        self.tabs.addTab(trash, "回收站")
        self.tabs.addTab(self.outlook_page(), "Outlook")
        self.tabs.addTab(self.settings_page(), "设置")
        layout.addWidget(self.tabs, 1)
        self.notice = muted("关闭此窗口后，组件继续运行；托盘图标可重新打开管理。")
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        self.refresh()

    def refresh(self):
        selected = self.active.currentItem()
        selected_id = selected.data(Qt.ItemDataRole.UserRole) if selected else None
        self.active.clear()
        self.deleted.clear()
        for record in self.controller.store.data["widgets"]:
            kind = {"todo": "待办", "note": "便签", "agenda": "日程"}[record["kind"]]
            state = "显示中" if record["visible"] else "已收起"
            item = QListWidgetItem(f"{record['title']}     ·     {kind}     ·     {state}")
            item.setData(Qt.ItemDataRole.UserRole, record["id"])
            target = self.deleted if record["deleted"] else self.active
            target.addItem(item)
            if selected_id == record["id"]:
                target.setCurrentItem(item)

    def open_selected(self, *args):
        item = self.active.currentItem()
        if item:
            self.controller.show_card(item.data(Qt.ItemDataRole.UserRole))

    def hide_selected(self):
        item = self.active.currentItem()
        if item:
            self.controller.cards[item.data(Qt.ItemDataRole.UserRole)].close()

    def restore_selected(self):
        item = self.deleted.currentItem()
        if item:
            card = self.controller.cards[item.data(Qt.ItemDataRole.UserRole)]
            card.record["deleted"] = False
            self.controller.show_card(card.record["id"])

    def outlook_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        text = QLabel(
            "使用微软官方登录，只读取日历。\n首次连接需要为这个独立桌面应用配置 Microsoft 应用 ID。"
        )
        text.setWordWrap(True)
        layout.addWidget(text)
        self.client_id = QLineEdit(self.controller.store.data["outlook"].get("client_id", ""))
        self.client_id.setPlaceholderText("应用（客户端）ID，不是邮箱或密码")
        layout.addWidget(self.client_id)
        row = QHBoxLayout()
        self.connect_button = button("保存并连接微软账户", self.controller.login)
        row.addWidget(self.connect_button)
        row.addWidget(button("断开连接", self.controller.disconnect))
        layout.addLayout(row)
        self.auth_status = QLabel("尚未连接。请先阅读项目中的 Outlook 连接说明。")
        self.auth_status.setWordWrap(True)
        self.auth_status.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.auth_status)
        layout.addWidget(button("查看 Outlook 连接说明", self.controller.open_outlook_help))
        layout.addWidget(QLabel("显示的日历"))
        self.calendar = QComboBox()
        self.calendar.addItem("默认日历", "")
        self.calendar.currentIndexChanged.connect(self.select_calendar)
        layout.addWidget(self.calendar)
        layout.addWidget(button("读取日历列表", self.controller.load_calendars))
        layout.addStretch()
        return page

    def select_calendar(self):
        self.controller.store.data["outlook"]["calendar_id"] = self.calendar.currentData() or ""
        self.controller.save()
        self.controller.refresh_agenda()

    def settings_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        startup = QCheckBox("开机自动显示组件")
        startup.setChecked(windows.startup_enabled())

        def toggle(value):
            try:
                windows.set_startup(value, self.controller.store.directory)
            except OSError:
                startup.blockSignals(True)
                startup.setChecked(windows.startup_enabled())
                startup.blockSignals(False)
                QMessageBox.warning(self, "设置未完成", "无法更新开机启动设置。")

        startup.toggled.connect(toggle)
        layout.addWidget(startup)
        layout.addWidget(QLabel("开机启动使用当前项目的 Python 环境；移动项目后请重新设置。"))
        layout.addWidget(QLabel("全局快捷键：Ctrl + Alt + W 隐藏／恢复组件"))
        layout.addWidget(button("打开本地数据目录", self.controller.open_data))
        layout.addWidget(button("彻底退出", self.controller.quit))
        layout.addStretch()
        return page

    def closeEvent(self, event):
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.hide()
            event.ignore()
        else:
            QMessageBox.information(
                self, "托盘不可用", "当前托盘不可用，请使用设置中的“彻底退出”。"
            )
            event.ignore()


class Controller(QObject):
    def __init__(self, app, store: Store, background=False, native=True):
        super().__init__()
        self.app, self.store = app, store
        self.desktop = windows.DesktopLayer()
        self.native = native
        self.cards = {}
        self.hidden_ids = None
        self.jobs = []
        self.flow = None
        self.auth_generation = 0
        self.refreshing = False
        self.save_error_shown = False
        self.day = date.today()
        self.manager = None
        for record in store.data["widgets"]:
            self.build(record)
        self.manager = Manager(self)
        self.setup_tray()
        self.setup_hotkey()
        if not store.data["widgets"]:
            todo = self.create("todo")
            todo.record["geometry"] = [80, 110, 350, 430]
            todo.setGeometry(*todo.record["geometry"])
            note = self.create("note")
            note.record["geometry"] = [460, 110, 350, 430]
            note.setGeometry(*note.record["geometry"])
            agenda = self.create("agenda")
            agenda.record["geometry"] = [840, 110, 350, 430]
            agenda.setGeometry(*agenda.record["geometry"])
        else:
            for card in self.cards.values():
                if card.record["visible"] and not card.record["deleted"]:
                    self.present(card)
        self.timer = QTimer(self)
        self.timer.setInterval(30_000)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.sync_timer = QTimer(self)
        self.sync_timer.setInterval(300_000)
        self.sync_timer.timeout.connect(self.refresh_agenda)
        self.sync_timer.start()
        self.tick()
        if not background or not QSystemTrayIcon.isSystemTrayAvailable():
            self.show_manager()
        if store.recovered:
            QMessageBox.warning(self.manager, "已恢复备份", "上次数据文件异常，已加载上一份备份。")
        if store.data["outlook"].get("client_id"):
            QTimer.singleShot(1000, self.refresh_agenda)

    def build(self, record):
        cls = {"todo": TodoCard, "note": NoteCard, "agenda": AgendaCard}[record["kind"]]
        card = cls(self, record)
        self.cards[record["id"]] = card
        return card

    def create(self, kind):
        if kind == "agenda":
            for card in self.cards.values():
                if card.record["kind"] == kind and not card.record["deleted"]:
                    self.show_card(card.record["id"])
                    return card
        card = self.build(self.store.add(kind))
        self.present(card)
        self.save()
        return card

    def present(self, card):
        if self.native:
            card.apply_layer()
        else:
            card.show()

    def show_card(self, identity):
        card = self.cards[identity]
        card.record["visible"] = True
        if self.hidden_ids is not None:
            self.hidden_ids.add(identity)
            self.hidden_ids = None
            for value in self.cards.values():
                if value.record["visible"] and not value.record["deleted"]:
                    self.present(value)
        self.present(card)
        self.save()

    def save(self):
        try:
            self.store.save()
            self.save_error_shown = False
            if self.manager:
                self.manager.refresh()
            return True
        except StoreError as exc:
            if not self.save_error_shown:
                self.save_error_shown = True
                QMessageBox.warning(self.manager, "保存未完成", str(exc))
            return False

    def toggle_all(self):
        if self.hidden_ids is None:
            self.hidden_ids = {
                identity
                for identity, card in self.cards.items()
                if card.isVisible() and not card.record["deleted"]
            }
            for identity in self.hidden_ids:
                self.cards[identity].flush()
                self.cards[identity].hide()
        else:
            previous, self.hidden_ids = self.hidden_ids, None
            for identity in previous:
                card = self.cards[identity]
                if card.record["visible"] and not card.record["deleted"]:
                    self.present(card)

    def show_manager(self, tab=0):
        if self.manager:
            self.manager.refresh()
            self.manager.tabs.setCurrentIndex(tab if isinstance(tab, int) else 0)
            self.manager.show()
            self.manager.raise_()
            self.manager.activateWindow()

    def setup_tray(self):
        pixmap = QPixmap(64, 64)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        for x, y, color in [
            (5, 5, "#74937b"),
            (34, 5, "#c4a5b7"),
            (5, 34, "#a0b1d0"),
            (34, 34, "#e0c68f"),
        ]:
            painter.setBrush(QColor(color))
            painter.drawRoundedRect(x, y, 25, 25, 6, 6)
        painter.end()
        self.app.setWindowIcon(QIcon(pixmap))
        self.tray = QSystemTrayIcon(QIcon(pixmap), self)
        self.tray.setToolTip("桌面组件")
        menu = QMenu()
        menu.addAction("组件管理", self.show_manager)
        menu.addAction("新建待办", lambda: self.create("todo"))
        menu.addAction("新建便签", lambda: self.create("note"))
        menu.addAction("隐藏 / 恢复全部", self.toggle_all)
        menu.addSeparator()
        menu.addAction("彻底退出", self.quit)
        self.tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: (
                self.show_manager()
                if reason == QSystemTrayIcon.ActivationReason.DoubleClick
                else None
            )
        )
        self.tray.show()

    def setup_hotkey(self):
        self.hotkey_filter = None
        if sys.platform != "win32" or not self.native:
            return
        import ctypes
        from ctypes import wintypes

        from PySide6.QtCore import QAbstractNativeEventFilter

        controller = self

        class Filter(QAbstractNativeEventFilter):
            def nativeEventFilter(self, event_type, message):
                msg = wintypes.MSG.from_address(int(message))
                if msg.message == 0x0312 and msg.wParam == 0x4D57:
                    QTimer.singleShot(0, controller.toggle_all)
                    return True, 0
                return False, 0

        if ctypes.windll.user32.RegisterHotKey(None, 0x4D57, 0x4003, ord("W")):
            self.hotkey_filter = Filter()
            self.app.installNativeEventFilter(self.hotkey_filter)
        else:
            self.manager.notice.setText("Ctrl+Alt+W 已被占用，请使用托盘菜单隐藏／恢复。")

    def tick(self):
        today, changed = date.today(), False
        for card in self.cards.values():
            if card.record["deleted"]:
                continue
            if isinstance(card, TodoCard):
                reset = False
                for task in card.record["tasks"]:
                    reset = rollover(task, today) or reset
                if reset:
                    card.reload()
                    changed = True
            elif isinstance(card, AgendaCard):
                card.render()
        if changed:
            self.save()
        if today != self.day:
            self.day = today
            self.refresh_agenda()

    def provider(self):
        return Outlook(self.store.directory, self.store.data["outlook"].get("client_id", ""))

    def launch_job(self, function, done, failed=None):
        job = Job(self)
        self.jobs.append(job)
        job.done.connect(done)
        job.failed.connect(failed or self.outlook_error)
        job.start(function)
        return job

    def outlook_error(self, message):
        self.manager.auth_status.setText(message)
        for card in self.cards.values():
            if isinstance(card, AgendaCard):
                card.status.setText(
                    message
                    + (
                        "\n上次更新：" + card.record["synced_at"]
                        if card.record["synced_at"]
                        else ""
                    )
                )
                card.refresh_button.setEnabled(True)
        self.refreshing = False

    def login(self):
        import uuid

        identity = self.manager.client_id.text().strip()
        try:
            uuid.UUID(identity)
        except ValueError:
            QMessageBox.information(
                self.manager, "需要应用 ID", "请输入微软应用注册中的应用（客户端）ID。"
            )
            return
        self.cancel_auth()
        generation = self.auth_generation
        self.store.data["outlook"]["client_id"] = identity
        self.save()
        self.manager.connect_button.setEnabled(False)
        self.manager.auth_status.setText("正在请求微软登录…")

        def begin():
            provider = self.provider()
            return provider, provider.begin_login()

        def begun(result):
            if generation != self.auth_generation:
                return
            provider, flow = result
            self.flow = flow
            self.manager.auth_status.setText(
                f"请打开 https://microsoft.com/devicelogin\n输入代码：{flow['user_code']}\n"
                "在微软页面完成登录和只读日历授权。"
            )

            def logged_in(_):
                if generation != self.auth_generation:
                    return
                self.flow = None
                self.manager.connect_button.setEnabled(True)
                self.manager.auth_status.setText("账户已连接，正在读取当天日程。")
                self.load_calendars()
                self.refresh_agenda()

            def failed(message):
                if generation == self.auth_generation:
                    self.manager.connect_button.setEnabled(True)
                    self.outlook_error(message)

            self.launch_job(lambda: provider.finish_login(flow), logged_in, failed)

        def failed(message):
            if generation == self.auth_generation:
                self.manager.connect_button.setEnabled(True)
                self.outlook_error(message)

        self.launch_job(begin, begun, failed)

    def cancel_auth(self):
        self.auth_generation += 1
        if self.flow:
            self.flow["expires_at"] = 0
            self.flow = None

    def disconnect(self):
        self.cancel_auth()
        self.manager.connect_button.setEnabled(True)
        try:
            if self.store.data["outlook"].get("client_id"):
                self.provider().disconnect()
        except Exception:
            self.outlook_error("无法完成本地退出，请检查登录存储后重试。")
            return
        for card in self.cards.values():
            if isinstance(card, AgendaCard):
                card.record.update(events=[], synced_at="", synced_day="")
                card.render()
                card.status.setText("已断开连接")
        self.save()
        self.manager.auth_status.setText("已断开连接并清除日程缓存。")

    def load_calendars(self):
        generation = self.auth_generation

        def loaded(calendars):
            if generation != self.auth_generation:
                return
            combo = self.manager.calendar
            selected = self.store.data["outlook"].get("calendar_id", "")
            combo.blockSignals(True)
            combo.clear()
            combo.addItem("默认日历", "")
            for calendar in calendars:
                combo.addItem(calendar["name"], calendar["id"])
            combo.setCurrentIndex(max(0, combo.findData(selected)))
            combo.blockSignals(False)

        self.launch_job(lambda: self.provider().calendars(), loaded)

    def refresh_agenda(self):
        if self.refreshing:
            return
        if not self.store.data["outlook"].get("client_id"):
            self.outlook_error("尚未连接 Outlook · 打开连接设置以登录")
            return
        self.refreshing = True
        generation = self.auth_generation
        requested_day = date.today()
        calendar_id = self.store.data["outlook"].get("calendar_id", "")
        for card in self.cards.values():
            if isinstance(card, AgendaCard):
                card.status.setText("正在刷新…")
                card.refresh_button.setEnabled(False)

        def done(events):
            self.refreshing = False
            if generation != self.auth_generation or requested_day != date.today():
                return
            for card in self.cards.values():
                if isinstance(card, AgendaCard) and not card.record["deleted"]:
                    card.record.update(
                        events=events,
                        synced_at=datetime.now().strftime("%m-%d %H:%M"),
                        synced_day=requested_day.isoformat(),
                    )
                    card.render()
                    card.refresh_button.setEnabled(True)
            self.save()
            self.manager.auth_status.setText("已连接 · 当天日程已更新")

        def failed(message):
            self.refreshing = False
            if generation == self.auth_generation:
                self.outlook_error(message)

        self.launch_job(lambda: self.provider().today(calendar_id, requested_day), done, failed)

    def open_outlook_help(self):
        from PySide6.QtGui import QDesktopServices

        path = Path(__file__).resolve().parents[2] / "docs" / "outlook.md"
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def open_data(self):
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.directory)))

    def quit(self):
        for card in self.cards.values():
            card.flush()
        if not self.save():
            return
        self.cancel_auth()
        if self.hotkey_filter is not None:
            import ctypes

            ctypes.windll.user32.UnregisterHotKey(None, 0x4D57)
            self.app.removeNativeEventFilter(self.hotkey_filter)
        self.tray.hide()
        self.app.quit()


def run(data_dir: Path, background=False, native=True) -> int:
    from PySide6.QtCore import QLockFile

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Desktop Widgets")
    app.setOrganizationName("DesktopWidgets")
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(STYLE)
    app.setFont(QFont(FONT, 10))
    data_dir.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(data_dir / "application.lock"))
    if not lock.tryLock(100):
        QMessageBox.information(None, "已经运行", "桌面组件已在运行，请从系统托盘打开管理窗口。")
        return 0
    try:
        store = Store(data_dir)
    except StoreError as exc:
        QMessageBox.critical(None, "无法读取数据", str(exc))
        return 1
    controller = Controller(app, store, background, native)
    app.aboutToQuit.connect(lock.unlock)
    app.aboutToQuit.connect(lambda: controller.store.save())
    return app.exec()
