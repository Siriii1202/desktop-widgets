"""Independent Qt widget windows and their tray management panel."""

from __future__ import annotations

import logging
import os
import sys
import threading
from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QColor,
    QCursor,
    QFont,
    QFontMetrics,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRegion,
    QWindow,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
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
    QScrollArea,
    QSizeGrip,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QSystemTrayIcon,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import windows
from .glass import create_rounded_glass
from .images import NoteEdit, read_image, save_image
from .model import Store, StoreError, next_occurrence, progress, rollover, uid
from .outlook import OutlookSubscription, SubscriptionError, subscription_url

FONT = "Microsoft YaHei UI"
CARD_RADIUS = 16
TASK_ACCENT_ROLE = Qt.ItemDataRole.UserRole + 1
PALETTE = ["#E4EAE3", "#F1E1E7", "#E3E8F3", "#F4E8CF", "#E3E1F1", "#DFECEB"]
STYLE = """
QWidget { font-family: 'Microsoft YaHei UI'; font-size: 13px; color: #2f3c35; }
QToolTip { background: #fff; border: 1px solid #e0e6e0; padding: 5px; }
QPushButton { background: rgba(255,255,255,160); border: 1px solid rgba(100,120,105,24);
 border-radius: 8px; padding: 7px 14px; }
QPushButton:hover { background: #eef2eb; border-color: #cdd7cd; }
QPushButton:pressed { background: #e2e9de; }
QPushButton:disabled { color: #b8bfb8; border-color: transparent; }
QPushButton#primaryButton { background: #5f7965; color: white; border: none; }
QPushButton#primaryButton:hover { background: #4f6956; }
QPushButton#deleteButton { color: #a86862; }
QPushButton#windowControl { border: none; background: transparent; padding: 0; font-size: 18px; }
QPushButton#windowControl:hover { background: #e7ece5; }
QLineEdit, QSpinBox, QComboBox { background: rgba(255,255,255,150);
 border: 1px solid rgba(100,120,105,28); border-radius: 7px; padding: 7px; }
QLineEdit:focus, QSpinBox:focus, QComboBox:focus { border-color: #9db09f; }
QListWidget { background: transparent; border: none; outline: none; }
QListWidget::item { padding: 9px 4px; border-radius: 7px; margin-bottom: 4px; }
QListWidget::item:selected { background: rgba(255,255,255,150); color: #2f3c35; }
QListWidget::item:hover { background: rgba(255,255,255,85); }
QTreeWidget { background: #fff; border: none; border-radius: 9px; outline: none; }
QTreeWidget::item { padding: 12px 8px; border: none; }
QTreeWidget::item:selected { background: #edf2e9; color: #2f3c35; }
QTreeWidget::item:hover { background: #f5f7f3; }
QHeaderView::section { background: #f7f8f5; border: none; color: #8b958d;
 font-size: 11px; padding: 9px 8px; text-align: left; }
QTextEdit, QTextBrowser, QScrollArea { background: transparent; border: none; }
QProgressBar { background: rgba(255,255,255,120); border: none; border-radius: 2px; }
QProgressBar::chunk { background: #75927a; border-radius: 2px; }
QScrollBar:vertical { width: 5px; background: transparent; }
QScrollBar::handle:vertical { background: #c8d2c6; border-radius: 2px; min-height: 20px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QMenu { background: #fff; border: 1px solid #e0e6dc; padding: 5px; }
QMenu::item { padding: 8px 20px; border-radius: 5px; }
QMenu::item:selected { background: #edf2e9; }
QDialog, QMainWindow { background: #f7f8f5; }
#managerRoot { background: #f7f8f5; border: 1px solid #dce3d8; border-radius: 18px; }
QListWidget#panelNav { background: transparent; }
QListWidget#panelNav::item {
    padding: 11px 8px; margin-bottom: 5px; border-radius: 9px; color: #8a958c;
}
QListWidget#panelNav::item:selected { background: #e6eee2; color: #36563d; }
QTabWidget::pane { border: none; }
QTabBar::tab { padding: 8px 17px; margin-right: 4px; color: #879387;
 border: none; background: transparent; }
QTabBar::tab:selected { color: #304a36; background: #e9efe4; border-radius: 7px; }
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


def rounded_path(rect, radius=CARD_RADIUS):
    path = QPainterPath()
    path.addRoundedRect(QRectF(rect), radius, radius)
    return path


def round_window(widget, radius=CARD_RADIUS):
    widget.setMask(QRegion(rounded_path(widget.rect(), radius).toFillPolygon().toPolygon()))


def accent_color(color):
    base = QColor(color)
    hue = base.hslHue()
    if hue < 0:
        return QColor("#7b8580")
    return QColor.fromHsl(hue, max(45, min(110, base.hslSaturation())), 110)


class CreateDialog(QDialog):
    def __init__(self, parent, title, color):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.color = color
        self.swatches = []
        layout = QFormLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(14)
        self.name = QLineEdit()
        self.name.setMaxLength(80)
        layout.addRow("名称", self.name)
        colors = QWidget()
        row = QHBoxLayout(colors)
        row.setContentsMargins(0, 0, 0, 0)
        for value in PALETTE:
            swatch = button("", lambda checked=False, c=value: self.select_color(c))
            swatch.setFixedSize(30, 30)
            swatch.setAccessibleName(value)
            self.swatches.append((value, swatch))
            row.addWidget(swatch)
        layout.addRow("底色", colors)
        self.controls = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self.controls.button(QDialogButtonBox.StandardButton.Ok).setText("创建")
        self.controls.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self.controls.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        self.name.textChanged.connect(
            lambda text: self.controls.button(QDialogButtonBox.StandardButton.Ok).setEnabled(
                bool(text.strip())
            )
        )
        self.controls.accepted.connect(self.accept)
        self.controls.rejected.connect(self.reject)
        layout.addRow(self.controls)
        self.select_color(color)

    def select_color(self, color):
        self.color = color
        for value, swatch in self.swatches:
            border = accent_color(value).name() if value.lower() == color.lower() else "transparent"
            swatch.setStyleSheet(
                f"background:{value};border:2px solid {border};border-radius:15px;"
            )


def ask_widget(parent, title, color):
    dialog = CreateDialog(parent, title, color)
    accepted = bool(dialog.exec())
    result = dialog.name.text().strip(), dialog.color, accepted
    dialog.deleteLater()
    return result


def choose_picture(parent):
    dialog = QFileDialog(parent, "选择照片")
    dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    dialog.setOption(QFileDialog.Option.DontUseNativeDialog)
    dialog.setNameFilter("图片 (*.png *.jpg *.jpeg *.webp *.bmp)")
    dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
    accepted = bool(dialog.exec())
    selected = dialog.selectedFiles()
    dialog.deleteLater()
    if not accepted or not selected:
        return None, ""
    try:
        return read_image(selected[0]), Path(selected[0]).stem[:80]
    except (OSError, ValueError) as exc:
        QMessageBox.warning(parent, "照片未打开", str(exc))
        return None, ""


def ask_name(parent, title, value=""):
    dialog = QInputDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
    dialog.setLabelText("名称")
    dialog.setTextValue(value)
    dialog.setOkButtonText("确定")
    dialog.setCancelButtonText("取消")
    controls = dialog.findChild(QDialogButtonBox)
    if controls:
        confirm = controls.button(QDialogButtonBox.StandardButton.Ok)
        confirm.setEnabled(bool(value.strip()))
        dialog.textValueChanged.connect(lambda text: confirm.setEnabled(bool(text.strip())))
    accepted = bool(dialog.exec())
    value = dialog.textValue().strip()[:80]
    dialog.deleteLater()
    return value, accepted


class WindowBar(QWidget):
    """A quiet draggable area around the manager's window controls."""

    def __init__(self, parent):
        super().__init__(parent)
        self.origin = None

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.origin = event.globalPosition().toPoint() - self.window().pos()

    def mouseMoveEvent(self, event):
        if self.origin is not None:
            self.window().move(event.globalPosition().toPoint() - self.origin)

    def mouseReleaseEvent(self, event):
        self.origin = None


class LockButton(QPushButton):
    def __init__(self, card):
        super().__init__(card)
        self.setCheckable(True)
        self.setChecked(card.record["locked"])
        self.setFixedSize(28, 28)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName("锁定位置")
        self.setToolTip("解锁位置" if self.isChecked() else "锁定位置")
        self.setStyleSheet("border: none; background: transparent;")
        self.toggled.connect(lambda value: card.setting("locked", value))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#52685d"), 1.5))
        painter.setBrush(QColor("#d4dfd6") if self.isChecked() else Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(8, 13, 13, 10, 2, 2)
        painter.drawArc(10 if self.isChecked() else 14, 6, 9, 14, 0, 180 * 16)


def repeat_icon():
    pixmap = QPixmap(24, 24)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#52685d"), 1.5))
    painter.drawArc(4, 4, 16, 16, 45 * 16, 285 * 16)
    painter.drawLine(19, 3, 19, 9)
    painter.drawLine(19, 9, 13, 8)
    painter.end()
    return QIcon(pixmap)


class TaskDelegate(QStyledItemDelegate):
    def check_rect(self, option):
        return QRect(option.rect.left() + 6, option.rect.center().y() - 8, 16, 16)

    def paint(self, painter, option, index):
        styled = QStyleOptionViewItem(option)
        self.initStyleOption(styled, index)
        checked = Qt.CheckState(index.data(Qt.ItemDataRole.CheckStateRole)) == Qt.CheckState.Checked
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = self.check_rect(option)
        accent = QColor(index.data(TASK_ACCENT_ROLE))
        painter.setPen(QPen(accent if checked else accent.lighter(145), 1.2))
        painter.setBrush(accent if checked else QColor(255, 255, 255, 70))
        painter.drawRoundedRect(box, 4, 4)
        if checked:
            painter.setPen(QPen(QColor("white"), 1.7))
            painter.drawLine(box.left() + 4, box.top() + 8, box.left() + 7, box.top() + 11)
            painter.drawLine(box.left() + 7, box.top() + 11, box.left() + 12, box.top() + 5)
        painter.setFont(styled.font)
        painter.setPen(index.data(Qt.ItemDataRole.ForegroundRole).color())
        painter.drawText(
            option.rect.adjusted(32, 0, -6, 0),
            Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap,
            str(index.data(Qt.ItemDataRole.DisplayRole)),
        )
        painter.restore()

    def sizeHint(self, option, index):
        styled = QStyleOptionViewItem(option)
        self.initStyleOption(styled, index)
        width = max(100, self.parent().viewport().width() - 38)
        rect = QFontMetrics(styled.font).boundingRect(
            QRect(0, 0, width, 10000), Qt.TextFlag.TextWordWrap, str(index.data())
        )
        return QSize(width + 38, max(42, rect.height() + 14))

    def updateEditorGeometry(self, editor, option, index):
        editor.setGeometry(option.rect.adjusted(30, 2, -4, -2))

    def editorEvent(self, event, model, option, index):
        if event.type() in (QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick):
            if event.button() == Qt.MouseButton.LeftButton and self.check_rect(option).contains(
                event.position().toPoint()
            ):
                if event.type() == QEvent.Type.MouseButtonRelease:
                    checked = Qt.CheckState(index.data(Qt.ItemDataRole.CheckStateRole))
                    value = (
                        Qt.CheckState.Unchecked
                        if checked == Qt.CheckState.Checked
                        else Qt.CheckState.Checked
                    )
                    return model.setData(index, value.value, Qt.ItemDataRole.CheckStateRole)
                return True
        return super().editorEvent(event, model, option, index)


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
                message = (
                    str(exc)
                    if isinstance(exc, SubscriptionError)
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
        if self.origin is not None and not self.card.record["locked"]:
            self.card.move(event.globalPosition().toPoint() - self.origin)

    def mouseReleaseEvent(self, event):
        self.origin = None
        self.card.remember_geometry()


class BlurPlane(QWindow):
    """Full-size native visual with the same rounded geometry as the card."""

    def __init__(self):
        super().__init__()
        self.setFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus,
        )
        self.enabled = False
        self.effect = None
        QApplication.instance().aboutToQuit.connect(self.close_effect)

    def windowHandle(self):
        return self

    def nativeEvent(self, event_type, message):
        if sys.platform == "win32":
            from ctypes import wintypes

            native = wintypes.MSG.from_address(int(message))
            if native.message == 0x0084:  # WM_NCHITTEST
                return True, -1  # HTTRANSPARENT
            if native.message == 0x0021:  # WM_MOUSEACTIVATE
                return True, 3  # MA_NOACTIVATE
        return super().nativeEvent(event_type, message)

    def configure(self):
        self.create()
        if self.effect is None:
            self.effect = create_rounded_glass(int(self.winId()))
        self.enabled = self.effect is not None
        self.resize_effect()
        return self.enabled

    def resize_effect(self):
        if self.effect is not None:
            self.effect.resize(self.width(), self.height(), self.devicePixelRatio(), CARD_RADIUS)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.resize_effect()

    def event(self, event):
        if event.type() == QEvent.Type.DeferredDelete:
            self.close_effect()
        result = super().event(event)
        if event.type() == QEvent.Type.DevicePixelRatioChange:
            self.resize_effect()
        return result

    def close_effect(self):
        if self.effect is not None:
            self.effect.close()
            self.effect = None
        self.enabled = False


class Card(QWidget):
    def __init__(self, controller, record):
        super().__init__(
            None,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.controller, self.record = controller, record
        self.native_blur = False
        self.blur_plane = None
        self.appearance_dialog = None
        self.ready = False
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumSize(*((90, 90) if record["kind"] == "photo" else (280, 230)))
        self.setWindowTitle(record["title"])
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 12, 16, 8)
        self.body.setSpacing(10)
        header = DragHeader(self)
        self.header = header
        header.setCursor(
            Qt.CursorShape.ArrowCursor if record["locked"] else Qt.CursorShape.SizeAllCursor
        )
        head = QHBoxLayout(header)
        head.setContentsMargins(0, 0, 0, 0)
        self.lock_button = LockButton(self)
        head.addWidget(self.lock_button)
        self.heading = QLabel(record["title"])
        self.heading.setStyleSheet("font-size: 17px; font-weight: 600;")
        self.heading.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        head.addWidget(self.heading, 1)
        more = button("···", self.menu, "组件设置")
        close = button("×", self.close, "收起，保留内容")
        for item in (more, close):
            item.setFixedSize(29, 29)
            item.setStyleSheet("QPushButton {border: none; background: transparent; padding: 0;}")
            head.addWidget(item, 0, Qt.AlignmentFlag.AlignTop)
        self.body.addWidget(header)
        self.footer = QHBoxLayout()
        self.footer.addStretch()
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
        desired = QRect(
            int(x),
            int(y),
            max(self.minimumWidth(), int(width)),
            max(self.minimumHeight(), int(height)),
        )
        if not any(
            screen.availableGeometry().intersected(desired).width() >= min(60, desired.width())
            and screen.availableGeometry().intersected(desired).height()
            >= min(40, desired.height())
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
        if self.ready:
            self.sync_blur_plane()

    def resizeEvent(self, event):
        round_window(self)
        if self.ready:
            self.geometry_timer.start()
        super().resizeEvent(event)
        if self.ready:
            self.sync_blur_plane()

    def hideEvent(self, event):
        if self.blur_plane is not None:
            self.controller.desktop.detach(self.blur_plane.windowHandle())
            self.blur_plane.hide()
        super().hideEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        if self.ready:
            self.sync_blur_plane()

    def sync_blur_plane(self):
        wanted = (
            self.controller.native
            and self.isVisible()
            and self.record["blur"]
            and self.record["kind"] != "photo"
        )
        if not wanted:
            if self.blur_plane is not None:
                self.controller.desktop.detach(self.blur_plane.windowHandle())
                self.blur_plane.hide()
            self.native_blur = False
            return
        if self.blur_plane is None:
            self.blur_plane = BlurPlane()
            self.destroyed.connect(self.blur_plane.deleteLater)
        plane = self.blur_plane
        plane.setGeometry(self.geometry())
        self.native_blur = plane.configure()
        if not self.native_blur:
            plane.hide()
            return
        plane.show()
        if not self.record["topmost"]:
            self.controller.desktop.attach(self.windowHandle())
            self.controller.desktop.attach(plane.windowHandle())
        windows.stack_behind(int(plane.winId()), int(self.winId()))

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor(self.record["color"])
        # Preserve foreground opacity; only the painted background is translucent.
        color.setAlpha(round(self.record["opacity"] * 2.55))
        painter.setBrush(color)
        painter.setPen(QPen(QColor(255, 255, 255, 125), 1))
        painter.drawPath(rounded_path(self.rect()))

    def apply_layer(self):
        self.winId()
        self.controller.desktop.detach(self.windowHandle())
        # Changing flags recreates the native window; always obtain its new handle.
        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.NoDropShadowWindowHint
        )
        if self.record["topmost"]:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        if self.windowFlags() != flags:
            self.setWindowFlags(flags)
        self.show()
        attached = True
        if not self.record["topmost"]:
            attached = self.controller.desktop.attach(self.windowHandle())
        hwnd = int(self.winId())
        # The interactive surface never receives native blur: Windows can paint
        # outside its rounded mask. The separate visual clips the brush itself.
        windows.backdrop(hwnd, False)
        self.sync_blur_plane()
        if not attached:
            logging.getLogger("desktop_widgets").warning("Desktop band update failed")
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
        menu.addAction("外观…", self.appearance)
        menu.addSeparator()
        menu.addAction("打开组件管理", self.controller.show_manager)
        menu.addAction("收起组件", self.close)
        menu.addAction("删除到回收站", self.delete)
        menu.exec(self.mapToGlobal(QPoint(self.width() - 55, 52)))

    def setting(self, name, value):
        self.record[name] = value
        if name == "topmost":
            self.apply_layer()
        elif name == "blur" and self.controller.native:
            windows.backdrop(int(self.winId()), False)
            self.sync_blur_plane()
            self.update()
        elif name == "locked":
            self.grip.setVisible(not value)
            self.lock_button.blockSignals(True)
            self.lock_button.setChecked(value)
            self.lock_button.blockSignals(False)
            self.lock_button.setToolTip("解锁位置" if value else "锁定位置")
            self.header.setCursor(
                Qt.CursorShape.ArrowCursor if value else Qt.CursorShape.SizeAllCursor
            )
        self.controller.save()

    def rename(self):
        text, okay = ask_name(self.controller.manager, "重命名", self.record["title"])
        if okay and text.strip():
            self.record["title"] = text.strip()
            self.heading.setText(text.strip())
            self.setWindowTitle(text.strip())
            self.controller.save()

    def prepare_dialog(self, dialog):
        dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        for box in dialog.findChildren(QDialogButtonBox):
            for role, text in [
                (QDialogButtonBox.StandardButton.Ok, "确定"),
                (QDialogButtonBox.StandardButton.Cancel, "取消"),
                (QDialogButtonBox.StandardButton.Open, "打开"),
                (QDialogButtonBox.StandardButton.Save, "保存"),
            ]:
                if box.button(role):
                    box.button(role).setText(text)
        dialog.adjustSize()
        area = self.screen().availableGeometry()
        position = self.frameGeometry().center() - dialog.rect().center()
        dialog.move(
            max(area.left(), min(position.x(), area.right() - dialog.width())),
            max(area.top(), min(position.y(), area.bottom() - dialog.height())),
        )
        return dialog

    def appearance(self):
        if self.appearance_dialog is not None:
            self.appearance_dialog.showNormal()
            self.appearance_dialog.raise_()
            self.appearance_dialog.activateWindow()
            return
        # An Explorer-parented card is not a safe owner for a modal Qt dialog:
        # the dialog can stay behind the shell while blocking the entire app.
        dialog = QDialog(self.controller.manager)
        self.appearance_dialog = dialog
        dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        dialog.setWindowModality(Qt.WindowModality.NonModal)
        dialog.setWindowTitle("组件外观")
        save_timer = QTimer(dialog)
        save_timer.setSingleShot(True)
        save_timer.setInterval(250)
        save_timer.timeout.connect(self.controller.save)
        layout = QVBoxLayout(dialog)
        row = QHBoxLayout()
        for color in PALETTE:
            item = button("", lambda checked=False, c=color: self.change_color(c))
            item.setFixedSize(32, 32)
            item.setStyleSheet(
                f"background: {color}; border: 1px solid #a8b4a9; border-radius: 16px;"
            )
            row.addWidget(item)
        row.addWidget(button("自选", lambda: self.choose_color(dialog)))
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
            save_timer.start()

        label.setText(f"背景不透明度：{slider.value()}%")
        slider.valueChanged.connect(opacity)
        layout.addWidget(label)
        layout.addWidget(slider)
        glass.setToolTip("毛玻璃取决于 Windows 的透明效果设置；背景透明度可独立调整。")
        layout.addWidget(button("完成", dialog.accept))

        def finished(_result):
            save_timer.stop()
            self.controller.save()
            self.appearance_dialog = None
            dialog.deleteLater()

        dialog.finished.connect(finished)
        self.prepare_dialog(dialog)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def choose_color(self, parent):
        dialog = QColorDialog(QColor(self.record["color"]), parent)
        dialog.setWindowTitle("底色")
        dialog.setOption(QColorDialog.ColorDialogOption.DontUseNativeDialog)
        dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialog.colorSelected.connect(lambda color: self.change_color(color.name()))
        dialog.show()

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
        if self.controller.quitting:
            event.accept()
            return
        self.flush()
        self.record["visible"] = False
        self.controller.save()
        self.hide()
        event.ignore()


class TaskDialog(QDialog):
    def __init__(self, task=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("任务设置" if task else "添加循环任务")
        self.setMinimumWidth(380)
        self.task = task or {}
        self.delete_requested = False
        form = QFormLayout(self)
        self.form = form
        form.setContentsMargins(20, 18, 20, 18)
        form.setSpacing(12)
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
        self.monthday.setToolTip("当月没有该日期时，在月末重置。")
        controls = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        controls.accepted.connect(self.validate)
        controls.rejected.connect(self.reject)
        controls.button(QDialogButtonBox.StandardButton.Save).setText("保存")
        controls.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        if task:
            remove = controls.addButton("删除", QDialogButtonBox.ButtonRole.DestructiveRole)
            remove.clicked.connect(self.request_delete)
        form.addRow(controls)
        self.kind.currentIndexChanged.connect(self.visibility)
        self.visibility()

    def visibility(self):
        kind = self.kind.currentData()
        self.form.setRowVisible(self.interval, kind != "none")
        self.form.setRowVisible(self.week_box, kind == "weekly")
        self.form.setRowVisible(self.monthday, kind == "monthly")
        unit = {"none": "天", "daily": "天", "weekly": "周", "monthly": "月"}[kind]
        self.form.labelForField(self.interval).setText(f"每隔（{unit}）")

    def request_delete(self):
        self.delete_requested = True
        self.accept()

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
        self.bar.setFixedHeight(4)
        self.bar.setTextVisible(False)
        self.body.addWidget(self.bar)
        self.tasks = QListWidget()
        self.tasks.setItemDelegate(TaskDelegate(self.tasks))
        self.tasks.setWordWrap(True)
        self.tasks.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.tasks.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.tasks.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.tasks.itemChanged.connect(self.checked)
        self.tasks.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked
            | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self.tasks.model().rowsMoved.connect(self.reorder)
        self.tasks.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tasks.customContextMenuRequested.connect(self.task_menu)
        self.body.addWidget(self.tasks, 1)
        row = QHBoxLayout()
        self.entry = QLineEdit()
        self.entry.setPlaceholderText("添加任务")
        self.entry.returnPressed.connect(self.quick_add)
        row.addWidget(self.entry, 1)
        row.addWidget(button("＋", self.quick_add, "添加任务"))
        recurring = button("", self.add_recurring, "添加循环任务")
        recurring.setIcon(repeat_icon())
        recurring.setIconSize(QSize(18, 18))
        recurring.setFixedSize(34, 32)
        row.addWidget(recurring)
        self.body.addLayout(row)
        self.finish()
        self.reload()

    def reload(self):
        self.tasks.blockSignals(True)
        self.tasks.clear()
        for task in sorted(self.record["tasks"], key=lambda task: task["done"]):
            item = QListWidgetItem(task["text"])
            item.setData(Qt.ItemDataRole.UserRole, task["id"])
            item.setFlags(
                item.flags()
                | Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsDragEnabled
                | Qt.ItemFlag.ItemIsEditable
            )
            item.setCheckState(Qt.CheckState.Checked if task["done"] else Qt.CheckState.Unchecked)
            recurring = task.get("rule", {}).get("kind", "none") != "none"
            item.setToolTip(f"下次重置 {task.get('next_reset', '')}" if recurring else "")
            self.decorate(item, task["done"])
            self.tasks.addItem(item)
        self.tasks.blockSignals(False)
        self.update_progress()

    def sort_tasks(self):
        order = {task["id"]: index for index, task in enumerate(self.record["tasks"])}
        items = [self.tasks.item(index) for index in range(self.tasks.count())]
        items.sort(
            key=lambda item: (
                item.checkState() == Qt.CheckState.Checked,
                order[item.data(Qt.ItemDataRole.UserRole)],
            )
        )
        current = self.tasks.currentItem()
        blocked = self.tasks.blockSignals(True)
        for index, item in enumerate(items):
            row = self.tasks.row(item)
            if row != index:
                self.tasks.insertItem(index, self.tasks.takeItem(row))
        if current is not None:
            self.tasks.setCurrentItem(current)
        self.tasks.blockSignals(blocked)

    def decorate(self, item, done):
        font = QFont(FONT, 12)
        font.setStrikeOut(done)
        item.setFont(font)
        accent = accent_color(self.record["color"])
        item.setData(TASK_ACCENT_ROLE, accent)
        item.setForeground(accent.lighter(120) if done else QColor("#263936"))

    def update_progress(self):
        done, total, percentage = progress(self.record["tasks"])
        self.summary.setText(f"{done} / {total}")
        self.bar.setValue(percentage)
        self.bar.setStyleSheet(
            f"QProgressBar::chunk {{background: {accent_color(self.record['color']).name()};"
            "border-radius:2px;}"
        )

    def change_color(self, color):
        super().change_color(color)
        self.tasks.blockSignals(True)
        for row in range(self.tasks.count()):
            item = self.tasks.item(row)
            self.decorate(item, item.checkState() == Qt.CheckState.Checked)
        self.tasks.blockSignals(False)
        self.tasks.viewport().update()
        self.update_progress()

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
        text = item.text().strip()[:500]
        if text:
            task["text"] = text
        item.setText(task["text"])
        self.decorate(item, task["done"])
        self.tasks.blockSignals(False)
        self.sort_tasks()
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
        dialog = self.prepare_dialog(TaskDialog(parent=self.controller.manager))
        dialog.kind.setCurrentIndex(1)
        if dialog.exec():
            self.record["tasks"].append(dialog.result_task())
            self.reload()
            self.controller.save()
        dialog.deleteLater()

    def edit_task(self, item):
        task = self.task_for(item)
        dialog = self.prepare_dialog(TaskDialog(task, self.controller.manager))
        if dialog.exec():
            if dialog.delete_requested:
                self.record["tasks"].remove(task)
            else:
                self.record["tasks"][self.record["tasks"].index(task)] = dialog.result_task()
            self.reload()
            self.controller.save()
        dialog.deleteLater()

    def reorder(self, *args):
        by_id = {task["id"]: task for task in self.record["tasks"]}
        self.record["tasks"] = [
            by_id[self.tasks.item(i).data(Qt.ItemDataRole.UserRole)]
            for i in range(self.tasks.count())
        ]
        # Finish the drag operation before moving rows back into their status groups.
        QTimer.singleShot(0, self.sort_tasks)
        self.controller.save()

    def task_menu(self, point):
        item = self.tasks.itemAt(point)
        if item:
            self.edit_task(item)


class NoteCard(Card):
    def __init__(self, controller, record):
        super().__init__(controller, record)
        self.editor = NoteEdit(controller.store.assets, self)
        self.editor.setHtml(record["html"])
        self.body.addWidget(self.editor, 1)
        self.editor.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.editor.customContextMenuRequested.connect(self.image_menu)
        self.note_timer = QTimer(self)
        self.note_timer.setSingleShot(True)
        self.note_timer.setInterval(450)
        self.note_timer.timeout.connect(self.flush_text)
        self.editor.textChanged.connect(self.changed)
        self.finish()

    def changed(self):
        self.note_timer.start()

    def flush_text(self):
        self.record["html"] = self.editor.toHtml()
        self.controller.save()

    def flush(self):
        self.note_timer.stop()
        self.record["html"] = self.editor.toHtml()
        super().flush()

    def image_menu(self, position):
        menu = self.editor.createStandardContextMenu()
        menu.addSeparator()
        menu.addAction("Insert Image…", self.open_image)
        menu.exec(self.editor.viewport().mapToGlobal(position))
        menu.deleteLater()

    def open_image(self):
        dialog = QFileDialog(self.controller.manager, "Insert Image")
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog)
        dialog.setNameFilter("图片 (*.png *.jpg *.jpeg *.webp *.bmp)")
        dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        self.prepare_dialog(dialog)
        accepted = bool(dialog.exec())
        selected = dialog.selectedFiles()
        path = selected[0] if accepted and selected else ""
        dialog.deleteLater()
        if path:
            try:
                image = read_image(path)
                self.editor.insert_image(image)
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self, "图片未插入", str(exc))


class PhotoCard(Card):
    """An image-only surface with controls revealed at its corners."""

    def __init__(self, controller, record):
        super().__init__(controller, record)
        self.body.removeWidget(self.header)
        self.header.hide()
        self.lock_button.setParent(self)
        self.lock_button.move(8, 8)
        self.lock_button.hide()
        self.footer.removeWidget(self.grip)
        self.grip.setParent(self)
        self.grip.hide()
        self.body.setContentsMargins(0, 0, 0, 0)
        self.drag_origin = None
        self.pixmap = QPixmap()
        name = record.get("photo", "")
        if name and Path(name).name == name and name.endswith(".png"):
            self.pixmap.load(str(controller.store.assets / name))
        self._scaled_key = None
        self._scaled = QPixmap()
        self.ready = True
        self.setMouseTracking(True)
        self.setCursor(
            Qt.CursorShape.ArrowCursor if record["locked"] else Qt.CursorShape.OpenHandCursor
        )

    def paintEvent(self, event):
        if self.pixmap.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), 16, 16)
        painter.setClipPath(path)
        ratio = self.devicePixelRatioF()
        key = (self.width(), self.height(), ratio, self.pixmap.cacheKey())
        if self._scaled_key != key:
            self._scaled = self.pixmap.scaled(
                round(self.width() * ratio),
                round(self.height() * ratio),
                Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                Qt.TransformationMode.SmoothTransformation,
            )
            self._scaled.setDevicePixelRatio(ratio)
            self._scaled_key = key
        width = self._scaled.width() / ratio
        height = self._scaled.height() / ratio
        painter.drawPixmap(
            round((self.width() - width) / 2), round((self.height() - height) / 2), self._scaled
        )
        if self.lock_button.isVisible():
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 225))
            painter.drawRoundedRect(QRectF(8, 8, 28, 28), 7, 7)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "grip"):
            self.grip.move(self.width() - 22, self.height() - 22)

    def apply_layer(self):
        self.record["opacity"], self.record["blur"] = 100, False
        super().apply_layer()
        self.show_tools(self.mapFromGlobal(QCursor.pos()) if self.underMouse() else QPoint(-1, -1))

    def show_tools(self, point):
        self.lock_button.setVisible(QRect(0, 0, 44, 44).contains(point))
        self.grip.setVisible(
            not self.record["locked"]
            and QRect(self.width() - 30, self.height() - 30, 30, 30).contains(point)
        )
        self.update()

    def enterEvent(self, event):
        self.show_tools(event.position().toPoint())
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.lock_button.hide()
        self.grip.hide()
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self.record["locked"]:
            self.drag_origin = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if self.drag_origin is not None and not self.record["locked"]:
            self.move(event.globalPosition().toPoint() - self.drag_origin)
        self.show_tools(event.position().toPoint())

    def mouseReleaseEvent(self, event):
        self.drag_origin = None
        self.remember_geometry()

    def setting(self, name, value):
        super().setting(name, value)
        if name == "locked":
            self.drag_origin = None
            self.setCursor(Qt.CursorShape.ArrowCursor if value else Qt.CursorShape.OpenHandCursor)
            self.show_tools(self.mapFromGlobal(QCursor.pos()))

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.addAction("更换照片", self.replace_photo)
        menu.addAction("收起", self.close)
        menu.addAction("删除", self.delete)
        menu.exec(event.globalPos())

    def replace_photo(self):
        image, _ = choose_picture(self.controller.manager)
        if image is not None:
            try:
                name = save_image(image, self.controller.store.assets)
            except (OSError, ValueError) as exc:
                QMessageBox.warning(self.controller.manager, "照片未更换", str(exc))
                return
            self.record["photo"] = name
            self.pixmap = QPixmap.fromImage(image)
            self._scaled_key = None
            self.controller.save()
            self.update()


class AgendaList(QScrollArea):
    def __init__(self):
        super().__init__()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.panel = QWidget()
        self.rows = QVBoxLayout(self.panel)
        self.rows.setContentsMargins(0, 0, 0, 0)
        self.rows.setSpacing(0)
        self.setWidget(self.panel)
        # QScrollArea.setWidget enables auto-fill on its child by default.
        # Keep both layers transparent so the card's glass remains visible.
        self.panel.setAutoFillBackground(False)
        self.viewport().setAutoFillBackground(False)
        self.render_key = None

    def show_events(self, events, empty_text):
        now = datetime.now().astimezone()
        entries = []
        for event in events:
            start, end = (
                datetime.fromisoformat(event["start"]),
                datetime.fromisoformat(event["end"]),
            )
            current = not event["all_day"] and start <= now < end
            times = "全天" if event["all_day"] else f"{start:%H:%M}\n{end:%H:%M}"
            entries.append((times, event["title"], event["location"], current))
        key = (tuple(entries), empty_text if not entries else "")
        if key == self.render_key:
            return
        self.render_key = key
        scroll = self.verticalScrollBar().value()
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        if not entries:
            label = QLabel(empty_text)
            label.setWordWrap(True)
            label.setStyleSheet("color:#526259; padding-top:20px;")
            self.rows.addWidget(label)
        for index, (times, title, location, current) in enumerate(entries):
            if index:
                line = QFrame()
                line.setObjectName("agendaDivider")
                line.setFixedHeight(1)
                line.setStyleSheet("background:rgba(58,72,62,50);border:none;")
                self.rows.addWidget(line)
            row = QWidget()
            row.setObjectName("agendaRow")
            layout = QHBoxLayout(row)
            layout.setContentsMargins(2, 14, 4, 14)
            layout.setSpacing(16)
            clock = QLabel(times)
            clock.setObjectName("agendaTime")
            clock.setTextFormat(Qt.TextFormat.PlainText)
            clock.setFixedWidth(62)
            clock.setStyleSheet("font-size:16px;font-weight:600;color:#34473c;")
            layout.addWidget(clock, 0, Qt.AlignmentFlag.AlignTop)
            details = QVBoxLayout()
            details.setSpacing(5)
            name = QLabel(title)
            name.setObjectName("agendaTitle")
            name.setTextFormat(Qt.TextFormat.PlainText)
            name.setWordWrap(True)
            name.setStyleSheet("font-size:15px;font-weight:600;color:#2f3c35;")
            details.addWidget(name)
            if location:
                place = QLabel(location)
                place.setTextFormat(Qt.TextFormat.PlainText)
                place.setWordWrap(True)
                place.setStyleSheet("font-size:13px;color:#4e5d53;")
                details.addWidget(place)
            if current:
                details.addWidget(muted("正在进行"))
            details.addStretch()
            layout.addLayout(details, 1)
            self.rows.addWidget(row)
        self.rows.addStretch()
        self.rows.activate()
        self.verticalScrollBar().setValue(scroll)


class AgendaCard(Card):
    def __init__(self, controller, record):
        super().__init__(controller, record)
        self.date_label = muted()
        self.body.addWidget(self.date_label)
        self.content = AgendaList()
        self.body.addWidget(self.content, 1)
        self.status = muted("尚未订阅")
        if record.get("synced_at"):
            self.status.setText("上次更新：" + record["synced_at"])
        self.status.setWordWrap(True)
        row = QHBoxLayout()
        self.refresh_button = button("⟳", controller.refresh_agenda)
        self.refresh_button.setToolTip("刷新日程")
        self.refresh_button.setFixedSize(32, 32)
        self.refresh_button.setStyleSheet(
            "QPushButton, QPushButton:hover, QPushButton:pressed {"
            "background: transparent; border: none; padding: 0; color: #2f3c35;"
            "font-family: 'Segoe UI Symbol'; font-size: 22px;}"
        )
        row.addWidget(self.refresh_button)
        row.addWidget(self.status, 1)
        self.body.addLayout(row)
        self.finish()
        self.render()

    def render(self):
        today = date.today()
        self.date_label.setText(
            f"{today.month:02d} 月 {today.day:02d} 日 · 星期{'一二三四五六日'[today.weekday()]}"
        )
        events = self.record["events"] if self.record.get("synced_day") == today.isoformat() else []
        text = (
            "今天没有日程"
            if self.record.get("synced_day") == today.isoformat()
            else "添加订阅，查看今天的安排"
        )
        self.content.show_events(events, text)


class Manager(QMainWindow):
    def __init__(self, controller):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.controller = controller
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setStyleSheet("QMainWindow { background: transparent; }")
        self.setWindowTitle("桌面组件")
        self.resize(650, 430)
        self.setMinimumSize(560, 340)
        root = QWidget()
        root.setObjectName("managerRoot")
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(20, 12, 20, 10)
        layout.setSpacing(14)
        bar = WindowBar(root)
        toolbar = QHBoxLayout(bar)
        toolbar.setContentsMargins(0, 0, 0, 0)
        new_button = button("＋ 新建", lambda: None)
        new_button.setObjectName("primaryButton")
        new_menu = QMenu(new_button)
        for title, kind in [
            ("待办清单", "todo"),
            ("便签", "note"),
            ("照片", "photo"),
            ("当天日程", "agenda"),
        ]:
            new_menu.addAction(title, lambda checked=False, k=kind: controller.ask_create(k))
        new_button.setMenu(new_menu)
        toolbar.addWidget(new_button)
        self.toggle_button = button("隐藏全部", controller.toggle_all)
        toolbar.addWidget(self.toggle_button)
        toolbar.addStretch()
        for title, callback, tooltip in [
            ("−", self.showMinimized, "最小化"),
            ("×", self.close, "关闭管理面板"),
        ]:
            control = button(title, callback, tooltip)
            control.setFixedSize(30, 30)
            control.setObjectName("windowControl")
            toolbar.addWidget(control)
        layout.addWidget(bar)
        self.tabs = QStackedWidget()
        self.active = QTreeWidget()
        self.active.setRootIsDecorated(False)
        self.active.setIndentation(0)
        self.active.setHeaderLabels(["名称", "类型", "状态"])
        self.active.header().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft)
        self.active.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2):
            self.active.header().setSectionResizeMode(column, QHeaderView.ResizeMode.Fixed)
            self.active.setColumnWidth(column, 80)
        self.active.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.active.itemDoubleClicked.connect(self.open_selected)
        page = QWidget()
        page_layout = QVBoxLayout(page)
        page_layout.setContentsMargins(0, 8, 0, 0)
        page_layout.addWidget(self.active)
        row = QHBoxLayout()
        self.show_button = button("显示", self.open_selected)
        self.hide_button = button("收起", self.hide_selected)
        self.delete_button = button("删除", self.delete_selected)
        self.delete_button.setObjectName("deleteButton")
        row.addWidget(self.show_button)
        row.addWidget(self.hide_button)
        row.addStretch()
        row.addWidget(self.delete_button)
        page_layout.addLayout(row)
        self.active.itemSelectionChanged.connect(self.update_actions)
        self.tabs.addWidget(page)
        self.deleted = QListWidget()
        trash = QWidget()
        trash_layout = QVBoxLayout(trash)
        trash_layout.addWidget(self.deleted)
        trash_layout.addWidget(button("恢复", self.restore_selected))
        self.tabs.addWidget(trash)
        self.tabs.addWidget(self.outlook_page())
        self.tabs.addWidget(self.settings_page())
        self.nav = QListWidget()
        self.nav.setObjectName("panelNav")
        self.nav.setFixedWidth(86)
        self.nav.addItems(["组件", "回收站", "Outlook", "设置"])
        self.nav.setCurrentRow(0)
        self.nav.currentRowChanged.connect(self.tabs.setCurrentIndex)
        self.tabs.currentChanged.connect(self.nav.setCurrentRow)
        content = QHBoxLayout()
        content.setSpacing(16)
        content.addWidget(self.nav)
        content.addWidget(self.tabs, 1)
        layout.addLayout(content, 1)
        grip = QSizeGrip(root)
        grip.setFixedSize(12, 12)
        layout.addWidget(grip, 0, Qt.AlignmentFlag.AlignRight)
        self.refresh()

    def resizeEvent(self, event):
        round_window(self, 18)
        super().resizeEvent(event)

    def update_actions(self):
        enabled = bool(self.active.selectedItems())
        for action in (self.show_button, self.hide_button, self.delete_button):
            action.setEnabled(enabled)

    def refresh(self):
        self.toggle_button.setText("隐藏全部" if self.controller.hidden_ids is None else "恢复全部")
        selected_ids = {
            item.data(0, Qt.ItemDataRole.UserRole) for item in self.active.selectedItems()
        }
        self.active.blockSignals(True)
        self.active.clear()
        self.deleted.clear()
        for record in self.controller.store.data["widgets"]:
            kind = {"todo": "待办", "note": "便签", "agenda": "日程", "photo": "照片"}[
                record["kind"]
            ]
            if record["deleted"]:
                item = QListWidgetItem(record["title"])
                item.setData(Qt.ItemDataRole.UserRole, record["id"])
                self.deleted.addItem(item)
                continue
            state = "显示" if record["visible"] else "收起"
            if record["visible"] and self.controller.hidden_ids is not None:
                state = "隐藏"
            item = QTreeWidgetItem([record["title"], kind, state])
            item.setForeground(1, QColor("#8c968e"))
            item.setForeground(2, QColor("#8c968e"))
            item.setData(0, Qt.ItemDataRole.UserRole, record["id"])
            self.active.addTopLevelItem(item)
            if record["id"] in selected_ids:
                item.setSelected(True)
        self.active.blockSignals(False)
        self.update_actions()

    def selected_ids(self):
        return [item.data(0, Qt.ItemDataRole.UserRole) for item in self.active.selectedItems()]

    def open_selected(self, *args):
        for identity in self.selected_ids():
            self.controller.show_card(identity)

    def hide_selected(self):
        for identity in self.selected_ids():
            self.controller.cards[identity].close()

    def delete_selected(self):
        for identity in self.selected_ids():
            self.controller.cards[identity].delete()

    def restore_selected(self):
        item = self.deleted.currentItem()
        if item:
            card = self.controller.cards[item.data(Qt.ItemDataRole.UserRole)]
            card.record["deleted"] = False
            self.controller.show_card(card.record["id"])

    def outlook_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(QLabel("日历订阅"))
        self.subscription = QLineEdit(self.controller.store.data["outlook"].get("ics_url", ""))
        self.subscription.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        self.subscription.setPlaceholderText("粘贴 Outlook 的 ICS 链接")
        self.subscription.setAccessibleName("ICS 订阅链接")
        layout.addWidget(self.subscription)
        row = QHBoxLayout()
        row.addWidget(button("保存并订阅", self.controller.subscribe))
        row.addWidget(button("断开订阅", self.controller.disconnect))
        layout.addLayout(row)
        self.subscription_status = QLabel("已保存订阅" if self.subscription.text() else "尚未订阅")
        self.subscription_status.setWordWrap(True)
        layout.addWidget(self.subscription_status)
        hint = muted("每 5 分钟刷新，也可在日程组件中手动刷新。")
        hint.setWordWrap(True)
        layout.addWidget(hint)
        layout.addWidget(button("订阅设置说明", self.controller.open_outlook_help))
        layout.addStretch()
        return page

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
        startup.setToolTip("移动程序文件夹后，请重新设置。")
        layout.addWidget(muted("快捷键  Ctrl + Alt + W"))
        layout.addWidget(button("打开本地数据目录", self.controller.open_data))
        layout.addWidget(button("彻底退出", self.controller.quit))
        layout.addStretch()
        return page

    def closeEvent(self, event):
        if self.controller.quitting:
            event.accept()
            return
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
        self.quitting = False
        self.cards = {}
        self.hidden_ids = None
        self.jobs = []
        self.subscription_generation = 0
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
        self.desktop_timer = QTimer(self)
        self.desktop_timer.setInterval(100)
        self.desktop_timer.timeout.connect(self.refresh_desktop)
        if native:
            self.desktop_timer.start()
        self.tick()
        if not background or not QSystemTrayIcon.isSystemTrayAvailable():
            self.show_manager()
        if store.recovered:
            QMessageBox.warning(self.manager, "已恢复备份", "上次数据文件异常，已加载上一份备份。")
        if store.data["outlook"].get("ics_url"):
            QTimer.singleShot(1000, self.refresh_agenda)

    def build(self, record):
        cls = {"todo": TodoCard, "note": NoteCard, "agenda": AgendaCard, "photo": PhotoCard}[
            record["kind"]
        ]
        card = cls(self, record)
        self.cards[record["id"]] = card
        return card

    def ask_create(self, kind):
        if kind == "photo":
            return self.new_photo()
        if kind == "agenda":
            for card in self.cards.values():
                if card.record["kind"] == "agenda" and not card.record["deleted"]:
                    self.show_card(card.record["id"])
                    return card
        title = {"todo": "新建待办清单", "note": "新建便签", "agenda": "新建日程"}[kind]
        color = {"todo": PALETTE[0], "note": PALETTE[1], "agenda": PALETTE[2]}[kind]
        name, color, accepted = ask_widget(self.manager, title, color)
        if accepted and name:
            return self.create(kind, name, color)
        return None

    def new_photo(self):
        image, title = choose_picture(self.manager)
        if image is None:
            return None
        try:
            asset = save_image(image, self.store.assets)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self.manager, "照片未添加", str(exc))
            return None
        record = self.store.add("photo")
        record.update(title=title or "照片", photo=asset, opacity=100, blur=False)
        scale = min(300 / image.width(), 400 / image.height(), 1)
        record["geometry"][2:] = [
            max(90, round(image.width() * scale)),
            max(90, round(image.height() * scale)),
        ]
        card = self.build(record)
        self.present(card)
        self.save()
        return card

    def create(self, kind, title=None, color=None):
        if kind == "agenda":
            for card in self.cards.values():
                if card.record["kind"] == kind and not card.record["deleted"]:
                    self.show_card(card.record["id"])
                    return card
        record = self.store.add(kind)
        if title:
            record["title"] = title
        if color:
            record["color"] = color
        card = self.build(record)
        self.present(card)
        self.save()
        return card

    def present(self, card):
        if self.native:
            card.apply_layer()
        else:
            card.show()

    def refresh_desktop(self):
        if self.quitting or not self.native:
            return
        active = []
        if self.hidden_ids is None:
            for card in self.cards.values():
                if (
                    card.record["visible"]
                    and not card.record["deleted"]
                    and not card.record["topmost"]
                    and card.windowHandle() is not None
                ):
                    active.append(card.windowHandle())
                    if card.blur_plane is not None and card.blur_plane.isVisible():
                        active.append(card.blur_plane.windowHandle())
        self.desktop.sync(active)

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
        if self.manager:
            self.manager.refresh()

    def show_manager(self, tab=0):
        if self.manager:
            self.manager.refresh()
            self.manager.tabs.setCurrentIndex(tab if isinstance(tab, int) else 0)
            self.manager.showNormal()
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
        menu.addAction("新建待办", lambda: self.ask_create("todo"))
        menu.addAction("新建便签", lambda: self.ask_create("note"))
        menu.addAction("新建照片", lambda: self.ask_create("photo"))
        menu.addAction("隐藏 / 恢复全部", self.toggle_all)
        menu.addSeparator()
        menu.addAction("彻底退出", self.quit)
        self.tray_menu = menu
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(
            lambda reason: (
                self.show_manager()
                if reason
                in (
                    QSystemTrayIcon.ActivationReason.Trigger,
                    QSystemTrayIcon.ActivationReason.DoubleClick,
                )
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
            logging.getLogger("desktop_widgets").info("Global shortcut unavailable")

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

    def launch_job(self, function, done, failed=None):
        job = Job(self)
        self.jobs.append(job)
        job.done.connect(done)
        job.failed.connect(failed or self.outlook_error)
        job.start(function)
        return job

    def outlook_error(self, message):
        self.manager.subscription_status.setText(message)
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

    def subscribe(self):
        try:
            url = subscription_url(self.manager.subscription.text())
        except SubscriptionError as exc:
            self.manager.subscription_status.setText(str(exc))
            return
        self.cancel_subscription()
        changed = self.store.data["outlook"].get("ics_url") != url
        self.store.data["outlook"] = {"ics_url": url}
        self.manager.subscription.setText(url)
        if changed:
            self.clear_agenda()
        if self.save():
            self.refresh_agenda()

    def cancel_subscription(self):
        self.subscription_generation += 1
        self.refreshing = False
        for card in self.cards.values():
            if isinstance(card, AgendaCard):
                card.refresh_button.setEnabled(True)

    def clear_agenda(self):
        for card in self.cards.values():
            if isinstance(card, AgendaCard):
                card.record.update(events=[], synced_at="", synced_day="")
                card.render()
                card.status.setText("尚未订阅")

    def disconnect(self):
        self.cancel_subscription()
        self.store.data["outlook"] = {"ics_url": ""}
        self.manager.subscription.clear()
        self.clear_agenda()
        self.save()
        self.manager.subscription_status.setText("已断开订阅并清除日程缓存")

    def refresh_agenda(self):
        if self.refreshing:
            return
        if not self.store.data["outlook"].get("ics_url"):
            self.outlook_error("尚未订阅 · 在设置中粘贴 ICS 链接")
            return
        self.refreshing = True
        generation = self.subscription_generation
        requested_day = date.today()
        url = self.store.data["outlook"]["ics_url"]
        for card in self.cards.values():
            if isinstance(card, AgendaCard):
                card.status.setText("正在刷新…")
                card.refresh_button.setEnabled(False)

        def done(events):
            if generation != self.subscription_generation:
                return
            self.refreshing = False
            if requested_day != date.today():
                self.refresh_agenda()
                return
            for card in self.cards.values():
                if isinstance(card, AgendaCard) and not card.record["deleted"]:
                    card.record.update(
                        events=events,
                        synced_at=datetime.now().strftime("%m-%d %H:%M"),
                        synced_day=requested_day.isoformat(),
                    )
                    card.render()
                    card.status.setText("上次更新：" + card.record["synced_at"])
                    card.refresh_button.setEnabled(True)
            self.save()
            self.manager.subscription_status.setText("已订阅 · 当天日程已更新")

        def failed(message):
            if generation == self.subscription_generation:
                self.outlook_error(message)

        self.launch_job(lambda: OutlookSubscription(url).today(requested_day), done, failed)

    def open_outlook_help(self):
        from PySide6.QtGui import QDesktopServices

        path = Path(__file__).resolve().parents[2] / "docs" / "outlook.md"
        if not path.is_file():
            path = Path(__file__).parent / "resources" / "outlook.md"
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def open_data(self):
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.directory)))

    def quit(self):
        for card in self.cards.values():
            card.flush()
        if not self.save():
            return
        self.quitting = True
        self.desktop_timer.stop()
        for card in self.cards.values():
            if card.appearance_dialog is not None:
                card.appearance_dialog.accept()
        self.cancel_subscription()
        if self.hotkey_filter is not None:
            import ctypes

            ctypes.windll.user32.UnregisterHotKey(None, 0x4D57)
            self.app.removeNativeEventFilter(self.hotkey_filter)
        self.tray.hide()
        self.app.quit()


def run(data_dir: Path, background=False, native=True) -> int:
    from logging.handlers import RotatingFileHandler

    from PySide6.QtCore import QLockFile, qInstallMessageHandler

    from .instance import ActivationServer, activate_existing

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("Desktop Widgets")
    app.setOrganizationName("DesktopWidgets")
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(STYLE)
    app.setFont(QFont(FONT, 10))
    data_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("desktop_widgets")
    logger.setLevel(logging.INFO)
    handler = RotatingFileHandler(
        data_dir / "runtime.log", maxBytes=500_000, backupCount=1, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    previous_handler = qInstallMessageHandler(
        lambda kind, context, message: logger.warning("Qt %s: %s", kind, message)
    )
    logger.info("Starting pid=%s; native=%s; independent desktop band", os.getpid(), native)
    app.aboutToQuit.connect(lambda: qInstallMessageHandler(previous_handler))
    lock = QLockFile(str(data_dir / "application.lock"))
    if not lock.tryLock(100):
        if activate_existing(data_dir):
            return 0
        QMessageBox.warning(
            None,
            "暂时无法打开管理窗口",
            "已有实例未响应，可能仍在启动或运行的是旧版本。\n"
            "请稍后重试；若仍无法打开，请退出旧实例后重新启动。已有数据会保留。",
        )
        return 1
    activation = ActivationServer(data_dir, app)
    try:
        activation.listen()
    except OSError as exc:
        lock.unlock()
        QMessageBox.critical(None, "启动未完成", f"无法建立窗口唤起通道：{exc}")
        return 1
    try:
        store = Store(data_dir)
    except StoreError as exc:
        activation.close()
        lock.unlock()
        QMessageBox.critical(None, "无法读取数据", str(exc))
        return 1
    controller = Controller(app, store, background, native)
    activation.requested.connect(controller.show_manager)
    app.aboutToQuit.connect(activation.close)
    app.aboutToQuit.connect(lock.unlock)
    app.aboutToQuit.connect(lambda: controller.store.save())

    # Detach before QApplication destroys foreign-host wrappers and widgets.
    def detach_cards():
        for card in controller.cards.values():
            controller.desktop.detach(card.windowHandle())

    app.aboutToQuit.connect(detach_cards)
    return app.exec()
