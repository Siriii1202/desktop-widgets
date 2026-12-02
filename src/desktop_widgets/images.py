"""Local image storage and direct manipulation of images in a note."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, Qt, QUrl
from PySide6.QtGui import (
    QColor,
    QImage,
    QImageReader,
    QPainter,
    QPen,
    QPixmap,
    QTextCursor,
    QTextDocument,
    QTextImageFormat,
)
from PySide6.QtWidgets import QMessageBox, QTextEdit

from .model import uid


def read_image(path):
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if size.width() * size.height() > 40_000_000:
        raise ValueError("图片过大，请先缩小到 4000 万像素以内。")
    image = reader.read()
    if image.isNull():
        raise ValueError("无法读取这张图片。")
    return image


def save_image(image, assets):
    if image.isNull():
        raise ValueError("无法读取这张图片。")
    if image.width() * image.height() > 40_000_000:
        raise ValueError("图片过大，请先缩小到 4000 万像素以内。")
    name = uid() + ".png"
    temp = assets / (name + ".tmp")
    if not image.save(str(temp), "PNG"):
        raise OSError("图片保存失败。")
    os.replace(temp, assets / name)
    return name


class LocalDocument(QTextDocument):
    def __init__(self, assets, parent):
        super().__init__(parent)
        self.assets = assets

    def loadResource(self, kind, url):
        if url.scheme() == "asset" and url.host() == "image":
            name = url.path().lstrip("/")
            if Path(name).name == name and name.endswith(".png"):
                return QImage(str(self.assets / name))
        return None


class NoteEdit(QTextEdit):
    def __init__(self, assets, parent):
        super().__init__(parent)
        self.assets = assets
        self.image_cursor = None
        self.image_drag = None
        self.setDocument(LocalDocument(assets, self))
        self.setPlaceholderText("写点什么…")
        self.setAcceptRichText(False)
        self.setMouseTracking(True)
        self.setStyleSheet("QTextEdit {font-size: 15px; background: transparent; border: none;}")
        self.verticalScrollBar().valueChanged.connect(lambda: self.viewport().update())
        self.horizontalScrollBar().valueChanged.connect(lambda: self.viewport().update())

    def insert_image(self, image):
        if image.isNull():
            return
        name = save_image(image, self.assets)
        image_format = QTextImageFormat()
        image_format.setName("asset://image/" + name)
        width = min(image.width(), max(60, self.viewport().width() - 16))
        image_format.setWidth(width)
        image_format.setHeight(width * image.height() / image.width())
        cursor = self.textCursor()
        position = cursor.selectionStart()
        cursor.insertImage(image_format)
        self.setTextCursor(cursor)
        self.select_image(position)

    def insertFromMimeData(self, source):
        try:
            if source.hasImage():
                image = source.imageData()
                self.insert_image(image.toImage() if isinstance(image, QPixmap) else QImage(image))
            elif source.hasUrls() and any(url.isLocalFile() for url in source.urls()):
                for url in source.urls():
                    if url.isLocalFile():
                        self.insert_image(read_image(url.toLocalFile()))
            elif source.hasText():
                self.insertPlainText(source.text())
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "图片未插入", str(exc))

    def select_image(self, position):
        cursor = QTextCursor(self.document())
        cursor.setPosition(position)
        cursor.movePosition(
            QTextCursor.MoveOperation.NextCharacter, QTextCursor.MoveMode.KeepAnchor
        )
        self.image_cursor = cursor if cursor.charFormat().isImageFormat() else None
        self.viewport().update()

    def image_rect(self, cursor):
        if cursor is None or not cursor.charFormat().isImageFormat():
            return QRect()
        position = cursor.selectionStart()
        fmt = cursor.charFormat().toImageFormat()
        image = self.document().resource(QTextDocument.ResourceType.ImageResource, QUrl(fmt.name()))
        width = fmt.width() or (image.width() if image is not None else 0)
        height = fmt.height() or (image.height() if image is not None else 0)
        block = self.document().findBlock(position)
        line = block.layout().lineForTextPosition(position - block.position())
        if not line.isValid():
            return QRect()
        before = QTextCursor(self.document())
        before.setPosition(position)
        left = self.cursorRect(before).left()
        top = self.document().documentLayout().blockBoundingRect(block).top()
        top += line.y() + line.ascent() - height - self.verticalScrollBar().value()
        return QRect(round(left), round(top), round(width), round(height))

    def image_at(self, point):
        block = self.document().begin()
        while block.isValid():
            iterator = block.begin()
            while not iterator.atEnd():
                fragment = iterator.fragment()
                if fragment.isValid() and fragment.charFormat().isImageFormat():
                    cursor = QTextCursor(self.document())
                    cursor.setPosition(fragment.position())
                    cursor.movePosition(
                        QTextCursor.MoveOperation.NextCharacter, QTextCursor.MoveMode.KeepAnchor
                    )
                    if self.image_rect(cursor).contains(point):
                        return fragment.position()
                iterator += 1
            block = block.next()
        return None

    def handle_at(self, point):
        rect = self.image_rect(self.image_cursor)
        if rect.isEmpty():
            return None
        for corner, position in enumerate(
            (rect.topLeft(), rect.topRight(), rect.bottomLeft(), rect.bottomRight())
        ):
            if QRect(position - QPoint(7, 7), position + QPoint(7, 7)).contains(point):
                return corner
        return None

    def paintEvent(self, event):
        super().paintEvent(event)
        rect = self.image_rect(self.image_cursor)
        if rect.isEmpty():
            return
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#66816d"), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(rect)
        painter.setBrush(QColor("white"))
        for point in (rect.topLeft(), rect.topRight(), rect.bottomLeft(), rect.bottomRight()):
            painter.drawRoundedRect(QRect(point - QPoint(3, 3), point + QPoint(3, 3)), 1, 1)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            point = event.position().toPoint()
            corner = self.handle_at(point)
            if corner is not None:
                rect = self.image_rect(self.image_cursor)
                self.image_drag = (corner, rect, QTextCursor(self.image_cursor))
                event.accept()
                return
            position = self.image_at(point)
            if position is None:
                self.image_cursor = None
                self.viewport().update()
            else:
                self.select_image(position)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.image_drag is not None:
            corner, rect, cursor = self.image_drag
            point = event.position()
            width = point.x() - rect.left() if corner in (1, 3) else rect.right() - point.x()
            height = point.y() - rect.top() if corner in (2, 3) else rect.bottom() - point.y()
            scale = (width * rect.width() + height * rect.height()) / (
                rect.width() ** 2 + rect.height() ** 2
            )
            target = max(40, min(self.viewport().width() - 12, round(rect.width() * scale)))
            fmt = cursor.charFormat().toImageFormat()
            fmt.setWidth(target)
            fmt.setHeight(target * rect.height() / rect.width())
            cursor.setCharFormat(fmt)
            self.image_cursor = QTextCursor(cursor)
            self.viewport().update()
            event.accept()
            return
        corner = self.handle_at(event.position().toPoint())
        if corner is None:
            self.viewport().unsetCursor()
        else:
            self.viewport().setCursor(
                Qt.CursorShape.SizeFDiagCursor
                if corner in (0, 3)
                else Qt.CursorShape.SizeBDiagCursor
            )
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.image_drag is not None:
            self.image_drag = None
            self.viewport().unsetCursor()
            self.window().flush()
            event.accept()
            return
        super().mouseReleaseEvent(event)
