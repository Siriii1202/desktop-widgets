"""Integration checks on real Qt widgets without touching the user's desktop data."""

import os
from datetime import date

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QImage, QTextCursor, QTextDocument
from PySide6.QtWidgets import QApplication, QInputDialog

from desktop_widgets.model import Store
from desktop_widgets.ui import Controller, NoteCard, TaskDialog, TodoCard


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def controller(app, tmp_path):
    control = Controller(app, Store(tmp_path), native=False)
    yield control
    control.timer.stop()
    control.sync_timer.stop()
    control.tray.hide()
    for card in control.cards.values():
        card.geometry_timer.stop()
        if isinstance(card, NoteCard):
            card.note_timer.stop()
        card.hide()
        card.deleteLater()
    control.manager.hide()
    control.manager.deleteLater()
    app.processEvents()


def test_task_check_updates_progress_and_survives_reopen(controller):
    todo = next(card for card in controller.cards.values() if isinstance(card, TodoCard))
    todo.entry.setText("复习数据库")
    todo.quick_add()
    todo.tasks.item(0).setCheckState(Qt.CheckState.Checked)
    assert todo.bar.value() == 100
    saved = Store(controller.store.directory)
    assert saved.data["widgets"][0]["tasks"][0]["done"] is True


def test_individually_closed_note_stays_closed_after_global_restore(controller):
    note = next(card for card in controller.cards.values() if isinstance(card, NoteCard))
    note.editor.setPlainText("不要弄丢的内容")
    note.close()
    controller.toggle_all()
    controller.toggle_all()
    assert not note.isVisible()
    assert not note.record["visible"]
    assert "不要弄丢的内容" in note.record["html"]


def test_note_image_copied_into_assets_and_restored(controller):
    note = next(card for card in controller.cards.values() if isinstance(card, NoteCard))
    image = QImage(160, 80, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.red)
    note.editor.insert_image(image)
    note.flush()
    assert "asset://image/" in note.record["html"]
    assert len(list(controller.store.assets.glob("*.png"))) == 1
    note.editor.clear()
    note.editor.setHtml(note.record["html"])
    cursor = note.editor.textCursor()
    cursor.movePosition(QTextCursor.MoveOperation.Start)
    cursor.movePosition(QTextCursor.MoveOperation.NextCharacter)
    fmt = cursor.charFormat().toImageFormat()
    resource = note.editor.document().resource(
        QTextDocument.ResourceType.ImageResource,
        QUrl(fmt.name()),
    )
    assert not resource.isNull()
    assert resource.width() == 160


def test_image_resizing_preserves_aspect_ratio(controller, monkeypatch):
    note = next(card for card in controller.cards.values() if isinstance(card, NoteCard))
    image = QImage(160, 80, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.blue)
    note.editor.insert_image(image)
    monkeypatch.setattr(QInputDialog, "getInt", lambda *args: (320, True))
    note.editor.resize_image()
    cursor = note.editor.textCursor()
    cursor.movePosition(QTextCursor.MoveOperation.Start)
    cursor.movePosition(QTextCursor.MoveOperation.NextCharacter)
    fmt = cursor.charFormat().toImageFormat()
    assert fmt.width() == 320
    assert fmt.height() == 160


def test_delete_to_recycle_and_restore_keeps_note(controller):
    note = next(card for card in controller.cards.values() if isinstance(card, NoteCard))
    note.editor.setPlainText("恢复后还在")
    note.delete()
    assert note.record["deleted"]
    controller.manager.deleted.setCurrentRow(0)
    controller.manager.restore_selected()
    assert not note.record["deleted"]
    assert note.isVisible()
    assert "恢复后还在" in note.editor.toPlainText()


def test_recurring_task_configuration_and_lock(controller):
    todo = next(card for card in controller.cards.values() if isinstance(card, TodoCard))
    dialog = TaskDialog(parent=todo)
    dialog.title.setText("背单词")
    dialog.kind.setCurrentIndex(dialog.kind.findData("daily"))
    dialog.interval.setValue(3)
    task = dialog.result_task()
    assert task["rule"]["interval"] == 3
    assert date.fromisoformat(task["next_reset"]) > date.today()
    todo.record["locked"] = True
    todo.grip.setVisible(False)
    todo.entry.setText("锁定时仍能操作")
    todo.quick_add()
    assert todo.record["tasks"][0]["text"] == "锁定时仍能操作"
