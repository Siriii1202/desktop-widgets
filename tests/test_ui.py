"""Integration checks on real Qt widgets without touching the user's desktop data."""

import os
from datetime import date

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QCloseEvent, QColor, QImage, QMouseEvent, QTextCursor, QTextDocument
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QCheckBox, QDialog, QFrame, QLabel, QLineEdit, QSlider
from shiboken6 import delete

from desktop_widgets.model import Store
from desktop_widgets.ui import (
    CARD_RADIUS,
    TASK_ACCENT_ROLE,
    AgendaCard,
    Controller,
    NoteCard,
    PhotoCard,
    TaskDialog,
    TodoCard,
    accent_color,
)


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def glass_factory(monkeypatch):
    effects = []

    class Effect:
        def __init__(self, hwnd):
            self.hwnd = hwnd
            self.dimensions = None
            self.closed = False

        def resize(self, width, height, scale, radius):
            self.dimensions = width, height, scale, radius

        def close(self):
            self.closed = True

    def create(hwnd):
        effect = Effect(hwnd)
        effects.append(effect)
        return effect

    monkeypatch.setattr("desktop_widgets.ui.create_rounded_glass", create)
    return effects


@pytest.fixture
def controller(app, tmp_path):
    control = Controller(app, Store(tmp_path), native=False)
    yield control
    control.quitting = True
    control.cancel_subscription()
    control.timer.stop()
    control.sync_timer.stop()
    control.desktop_timer.stop()
    control.tray.hide()
    for card in control.cards.values():
        card.geometry_timer.stop()
        if isinstance(card, NoteCard):
            card.note_timer.stop()
        card.hide()
    control.manager.hide()
    # Delete synchronously; do not dispatch unrelated queued callbacks during teardown.
    for card in control.cards.values():
        delete(card)
    delete(control.manager)
    delete(control.tray)


def test_task_check_updates_progress_and_survives_reopen(controller):
    todo = next(card for card in controller.cards.values() if isinstance(card, TodoCard))
    todo.entry.setText("复习数据库")
    todo.quick_add()
    todo.tasks.item(0).setCheckState(Qt.CheckState.Checked)
    assert todo.bar.value() == 100
    saved = Store(controller.store.directory)
    assert saved.data["widgets"][0]["tasks"][0]["done"] is True


def test_completed_tasks_move_below_pending_and_restore_on_uncheck(controller, app):
    todo = next(card for card in controller.cards.values() if isinstance(card, TodoCard))
    for text in ("A", "B", "C"):
        todo.entry.setText(text)
        todo.quick_add()
    first, second = todo.tasks.item(0), todo.tasks.item(1)

    def texts():
        return [todo.tasks.item(index).text() for index in range(todo.tasks.count())]

    second.setCheckState(Qt.CheckState.Checked)
    assert texts() == ["A", "C", "B"]
    first.setCheckState(Qt.CheckState.Checked)
    assert texts() == ["C", "A", "B"]
    first.setCheckState(Qt.CheckState.Unchecked)
    assert texts() == ["A", "C", "B"]
    assert todo.summary.text() == "1 / 3"
    first.setText("Edited A")
    assert texts() == ["Edited A", "C", "B"]
    todo.entry.setText("D")
    todo.quick_add()
    assert texts() == ["Edited A", "C", "D", "B"]

    # Drag the last pending task to the front and verify its order survives reload.
    todo.tasks.insertItem(0, todo.tasks.takeItem(2))
    todo.reorder()
    app.processEvents()
    saved = Store(controller.store.directory)
    todo.record.update(
        next(widget for widget in saved.data["widgets"] if widget["id"] == todo.record["id"])
    )
    todo.reload()
    assert texts() == ["D", "Edited A", "C", "B"]
    completed = todo.tasks.item(3)
    completed.setCheckState(Qt.CheckState.Unchecked)
    assert texts() == ["D", "Edited A", "C", "B"]
    assert todo.summary.text() == "0 / 4"


def test_completion_click_and_recurring_reset_keep_status_groups(controller, app):
    todo = next(card for card in controller.cards.values() if isinstance(card, TodoCard))
    for text in ("A", "B", "C"):
        todo.entry.setText(text)
        todo.quick_add()
    first, _, recurring = todo.record["tasks"]
    first["done"] = recurring["done"] = True
    recurring["rule"] = {"kind": "daily", "anchor": date.today().isoformat()}
    recurring["next_reset"] = date.today().isoformat()
    todo.reload()
    app.processEvents()
    pending = todo.tasks.item(0)
    assert pending.text() == "B"
    rect = todo.tasks.visualItemRect(pending)
    QTest.mouseClick(
        todo.tasks.viewport(),
        Qt.MouseButton.LeftButton,
        pos=rect.topLeft() + QPoint(14, rect.height() // 2),
    )
    assert todo.bar.value() == 100
    controller.tick()
    assert [todo.tasks.item(i).text() for i in range(3)] == ["C", "A", "B"]
    assert todo.tasks.item(0).checkState() == Qt.CheckState.Unchecked
    assert todo.summary.text() == "2 / 3"
    # A drag across groups must not put completed tasks above pending tasks.
    todo.tasks.insertItem(0, todo.tasks.takeItem(1))
    todo.reorder()
    app.processEvents()
    assert [todo.tasks.item(i).text() for i in range(3)] == ["C", "A", "B"]


def test_vector_checkbox_click_updates_progress_and_saved_task(controller, app):
    todo = next(card for card in controller.cards.values() if isinstance(card, TodoCard))
    todo.entry.setText("点击勾选")
    todo.quick_add()
    app.processEvents()
    rect = todo.tasks.visualItemRect(todo.tasks.item(0))
    QTest.mouseClick(
        todo.tasks.viewport(),
        Qt.MouseButton.LeftButton,
        pos=rect.topLeft() + QPoint(14, rect.height() // 2),
    )
    assert todo.record["tasks"][0]["done"]
    assert todo.bar.value() == 100
    assert Store(controller.store.directory).data["widgets"][0]["tasks"][0]["done"]


def test_creation_asks_before_mutation_and_cancel_creates_nothing(controller, monkeypatch):
    before = len(controller.store.data["widgets"])

    def cancel(*args):
        assert len(controller.store.data["widgets"]) == before
        return "", "#E4EAE3", False

    monkeypatch.setattr("desktop_widgets.ui.ask_widget", cancel)
    assert controller.ask_create("note") is None
    assert len(controller.store.data["widgets"]) == before
    monkeypatch.setattr(
        "desktop_widgets.ui.ask_widget", lambda *args: ("英语阅读", "#F1E1E7", True)
    )
    card = controller.ask_create("todo")
    assert card.record["title"] == "英语阅读"
    saved = Store(controller.store.directory)
    assert saved.data["widgets"][-1]["title"] == "英语阅读"
    assert saved.data["widgets"][-1]["color"] == "#F1E1E7"


def test_manager_delete_button_saves_and_recycles_selected_note(controller):
    note = next(card for card in controller.cards.values() if isinstance(card, NoteCard))
    note.editor.setPlainText("管理面板删除后仍能恢复")
    for index in range(controller.manager.active.topLevelItemCount()):
        item = controller.manager.active.topLevelItem(index)
        if item.data(0, Qt.ItemDataRole.UserRole) == note.record["id"]:
            item.setSelected(True)
    assert controller.manager.delete_button.isEnabled()
    controller.manager.delete_button.click()
    assert note.record["deleted"]
    assert "管理面板删除后仍能恢复" in note.record["html"]
    controller.manager.deleted.setCurrentRow(0)
    controller.manager.restore_selected()
    assert not note.record["deleted"]
    assert "管理面板删除后仍能恢复" in note.editor.toPlainText()


def test_double_click_edits_title_inline_and_keeps_repeat_rule(controller, app, monkeypatch):
    todo = next(card for card in controller.cards.values() if isinstance(card, TodoCard))
    todo.entry.setText("Original")
    todo.quick_add()
    task = todo.record["tasks"][0]
    task["rule"] = {"kind": "daily", "interval": 2, "anchor": date.today().isoformat()}
    rule = dict(task["rule"])
    todo.reload()

    def reject_dialog(*args):
        pytest.fail("Double click must edit inline without a dialog")

    monkeypatch.setattr(TaskDialog, "exec", reject_dialog)
    app.processEvents()
    todo.activateWindow()
    app.processEvents()
    item = todo.tasks.item(0)
    todo.tasks.setCurrentItem(item)
    rect = todo.tasks.visualItemRect(item)
    QTest.mouseClick(todo.tasks.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    QTest.mouseDClick(todo.tasks.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())
    app.processEvents()
    editor = todo.tasks.findChild(QLineEdit)
    assert editor is not None
    editor.setFocus()
    editor.setText("Updated")
    QTest.keyClick(editor, Qt.Key.Key_Return)
    QTest.qWait(10)
    app.processEvents()
    assert task["text"] == "Updated"
    assert task["rule"] == rule
    assert Store(controller.store.directory).data["widgets"][0]["tasks"][0]["text"] == "Updated"


def test_task_details_stays_above_topmost_card(controller, monkeypatch):
    todo = next(card for card in controller.cards.values() if isinstance(card, TodoCard))
    todo.entry.setText("Repeat")
    todo.quick_add()
    todo.record["topmost"] = True

    def check_dialog(dialog):
        assert dialog.parentWidget() is controller.manager
        assert dialog.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
        return 0

    monkeypatch.setattr(TaskDialog, "exec", check_dialog)
    todo.edit_task(todo.tasks.item(0))


def test_lock_icon_locks_position_but_leaves_note_editable(controller):
    note = next(card for card in controller.cards.values() if isinstance(card, NoteCard))
    note.lock_button.click()
    assert note.record["locked"]
    assert not note.grip.isVisible()
    note.editor.setPlainText("锁定后仍可写")
    note.flush()
    assert "锁定后仍可写" in note.record["html"]
    note.lock_button.click()
    assert not note.record["locked"]


def test_background_opacity_works_without_native_blur(controller):
    note = next(card for card in controller.cards.values() if isinstance(card, NoteCard))
    note.native_blur = False
    note.record["opacity"] = 20
    alpha = note.grab().toImage().pixelColor(8, 100).alpha()
    assert 49 <= alpha <= 53
    assert note.windowOpacity() == 1.0
    note.record["opacity"] = 100
    assert note.grab().toImage().pixelColor(8, 100).alpha() == 255


def test_show_manager_restores_minimized_window(controller, app):
    controller.manager.showMinimized()
    app.processEvents()
    assert controller.manager.isMinimized()
    controller.show_manager()
    app.processEvents()
    assert controller.manager.isVisible()
    assert not controller.manager.isMinimized()


def test_explicit_quit_allows_close_without_marking_widgets_hidden(controller, monkeypatch):
    quit_calls = []
    monkeypatch.setattr(controller.app, "quit", lambda: quit_calls.append(True))
    before = {key: card.record["visible"] for key, card in controller.cards.items()}
    controller.quit()
    assert controller.quitting
    assert quit_calls == [True]
    event = QCloseEvent()
    event.ignore()
    controller.manager.closeEvent(event)
    assert event.isAccepted()
    for key, card in controller.cards.items():
        event = QCloseEvent()
        event.ignore()
        card.closeEvent(event)
        assert event.isAccepted()
        assert card.record["visible"] == before[key]


def test_desktop_timer_respects_closed_deleted_topmost_and_global_hidden(controller, monkeypatch):
    captured = []
    monkeypatch.setattr(controller.desktop, "sync", lambda windows: captured.append(windows))
    cards = list(controller.cards.values())
    cards[0].record["topmost"] = True
    cards[1].close()
    controller.native = True
    controller.refresh_desktop()
    assert captured[-1] == [cards[2].windowHandle()]
    controller.hidden_ids = {cards[2].record["id"]}
    controller.refresh_desktop()
    assert captured[-1] == []
    controller.hidden_ids = None
    cards[2].record["deleted"] = True
    controller.refresh_desktop()
    assert captured[-1] == []


def test_appearance_is_nonmodal_reusable_and_saves_final_opacity(controller, monkeypatch):
    note = next(card for card in controller.cards.values() if isinstance(card, NoteCard))

    def reject_modal(*args):
        pytest.fail("Appearance must not enter a blocking dialog event loop")

    monkeypatch.setattr(QDialog, "exec", reject_modal)
    note.appearance()
    dialog = note.appearance_dialog
    assert dialog.isVisible()
    assert dialog.parentWidget() is controller.manager
    assert dialog.windowModality() == Qt.WindowModality.NonModal
    assert controller.manager.isEnabled()
    note.appearance()
    assert note.appearance_dialog is dialog
    slider = dialog.findChild(QSlider)
    for value in range(30, 81):
        slider.setValue(value)
    assert note.record["opacity"] == 80
    # Closing flushes the final value even before the debounce timer expires.
    dialog.accept()
    saved = Store(controller.store.directory)
    record = next(item for item in saved.data["widgets"] if item["id"] == note.record["id"])
    assert record["opacity"] == 80
    assert note.appearance_dialog is None


def test_changing_blur_does_not_reparent_card_or_close_settings(
    controller, monkeypatch, glass_factory
):
    note = next(card for card in controller.cards.values() if isinstance(card, NoteCard))
    note.appearance()
    dialog = note.appearance_dialog

    def reject_reparent(*args):
        pytest.fail("Appearance change must not detach and reattach the window")

    monkeypatch.setattr(note, "apply_layer", reject_reparent)
    monkeypatch.setattr("desktop_widgets.ui.windows.backdrop", lambda *args: True)
    monkeypatch.setattr("desktop_widgets.ui.windows.stack_behind", lambda *args: None)
    monkeypatch.setattr(controller.desktop, "attach", lambda *args: True)
    monkeypatch.setattr(controller.desktop, "detach", lambda *args: None)
    controller.native = True
    checkbox = dialog.findChild(QCheckBox)
    checkbox.setChecked(not checkbox.isChecked())
    assert dialog.isVisible()
    assert not note.native_blur
    checkbox.setChecked(True)
    assert note.native_blur and note.blur_plane.isVisible()
    assert dialog.isVisible()
    assert controller.manager.isEnabled()
    dialog.reject()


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


def test_dragging_note_image_corner_preserves_ratio_and_saves(controller, app):
    note = next(card for card in controller.cards.values() if isinstance(card, NoteCard))
    note.resize(520, 420)
    image = QImage(160, 80, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.red)
    note.editor.insert_image(image)
    app.processEvents()
    rect = note.editor.image_rect(note.editor.image_cursor)
    assert rect.width() == 160
    pixels = note.editor.viewport().grab().toImage()
    reds = [
        y
        for y in range(pixels.height())
        if pixels.pixelColor(rect.center().x(), y) == QColor("red")
    ]
    assert abs(min(reds) - rect.top()) <= 2
    assert abs(max(reds) - rect.bottom()) <= 2
    start, end = rect.bottomRight(), rect.bottomRight() + QPoint(80, 40)
    QTest.mousePress(note.editor.viewport(), Qt.MouseButton.LeftButton, pos=start)
    assert note.editor.image_drag is not None
    QTest.mouseMove(note.editor.viewport(), end, 10)
    QTest.mouseRelease(note.editor.viewport(), Qt.MouseButton.LeftButton, pos=end)
    app.processEvents()
    fmt = note.editor.image_cursor.charFormat().toImageFormat()
    assert fmt.width() > 200
    assert fmt.width() / fmt.height() == pytest.approx(2)
    stored = Store(controller.store.directory)
    record = next(item for item in stored.data["widgets"] if item["id"] == note.record["id"])
    assert str(round(fmt.width())) in record["html"]


def test_progress_accent_follows_background_and_font_is_larger(controller):
    todo = next(card for card in controller.cards.values() if isinstance(card, TodoCard))
    todo.entry.setText("颜色与字号")
    todo.quick_add()
    previous = todo.bar.styleSheet()
    todo.change_color("#F1E1E7")
    assert todo.bar.styleSheet() != previous
    assert accent_color("#F1E1E7").name() in todo.bar.styleSheet()
    assert todo.tasks.item(0).font().pointSize() == 12


def test_completed_check_and_strikethrough_follow_color_change(controller, app):
    todo = next(card for card in controller.cards.values() if isinstance(card, TodoCard))
    todo.entry.setText("已完成")
    todo.quick_add()
    item = todo.tasks.item(0)
    item.setCheckState(Qt.CheckState.Checked)
    todo.change_color("#F1E1E7")
    app.processEvents()
    accent = accent_color("#F1E1E7")
    assert item.data(TASK_ACCENT_ROLE) == accent
    assert item.foreground().color() == accent.lighter(120)
    assert item.font().strikeOut()
    rect = todo.tasks.visualItemRect(item)
    pixels = todo.tasks.viewport().grab().toImage()
    # Sample inside the filled checkbox, away from the white tick and antialiasing.
    assert pixels.pixelColor(rect.left() + 14, rect.center().y() - 5).name() == accent.name()


def test_photo_stores_image_restores_and_has_no_visible_chrome(controller, app, monkeypatch):
    image = QImage(200, 100, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.red)
    monkeypatch.setattr("desktop_widgets.ui.choose_picture", lambda parent: (image, "旅行照片"))
    photo = controller.ask_create("photo")
    assert isinstance(photo, PhotoCard)
    assert not photo.header.isVisible()
    assert not photo.lock_button.isVisible()
    assert photo.record["opacity"] == 100 and photo.record["blur"] is False
    assert (controller.store.assets / photo.record["photo"]).is_file()
    photo.record["opacity"] = 20
    pixels = photo.grab().toImage()
    assert pixels.pixelColor(pixels.width() // 2, pixels.height() // 2).alpha() == 255
    assert not photo.mask().contains(QPoint(0, 0))
    photo.resize(140, 100)
    photo.remember_geometry()
    record = next(
        item
        for item in Store(controller.store.directory).data["widgets"]
        if item["id"] == photo.record["id"]
    )
    restored = PhotoCard(controller, record)
    assert restored.pixmap.width() == 200
    assert restored.width() == 140
    restored.geometry_timer.stop()
    restored.deleteLater()


def test_manager_and_components_use_rounded_window_masks(controller, app):
    app.processEvents()
    manager = controller.manager
    assert not manager.mask().contains(QPoint(0, 0))
    assert manager.mask().contains(manager.rect().center())
    for card in controller.cards.values():
        assert not card.mask().contains(QPoint(0, 0))
        assert card.mask().contains(card.rect().center())


def test_photo_hover_lock_and_locked_drag(controller, app, monkeypatch):
    image = QImage(180, 140, QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.red)
    monkeypatch.setattr("desktop_widgets.ui.choose_picture", lambda parent: (image, "照片"))
    photo = controller.ask_create("photo")
    app.processEvents()

    def move_pointer(point):
        # The offscreen platform has no native cursor dispatch between windows.
        event = QMouseEvent(
            QEvent.Type.MouseMove,
            QPointF(point),
            QPointF(photo.mapToGlobal(point)),
            Qt.MouseButton.NoButton,
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
        )
        QApplication.sendEvent(photo, event)

    move_pointer(QPoint(40, 40))
    app.processEvents()
    assert photo.lock_button.isVisible()
    QTest.mouseClick(photo.lock_button, Qt.MouseButton.LeftButton)
    assert photo.record["locked"]
    move_pointer(photo.rect().center())
    app.processEvents()
    assert not photo.lock_button.isVisible()
    origin = photo.pos()
    QTest.mousePress(photo, Qt.MouseButton.LeftButton, pos=QPoint(70, 70))
    move_pointer(QPoint(95, 95))
    QTest.mouseRelease(photo, Qt.MouseButton.LeftButton, pos=QPoint(95, 95))
    assert photo.pos() == origin
    move_pointer(QPoint(40, 40))
    app.processEvents()
    assert photo.lock_button.isVisible()
    QTest.mouseClick(photo.lock_button, Qt.MouseButton.LeftButton)
    assert not photo.record["locked"]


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


def test_subscription_save_refresh_failure_and_disconnect_ignore_old_request(
    controller, monkeypatch
):
    queued = []
    monkeypatch.setattr(controller, "launch_job", lambda *args: queued.append(args))
    manager = controller.manager
    assert not hasattr(manager, "client_id")
    assert not hasattr(controller, "login")
    manager.subscription.setText("https://outlook.live.com/owa/calendar/test/calendar.ics")
    controller.subscribe()
    assert controller.refreshing
    assert Store(controller.store.directory).data["outlook"]["ics_url"].endswith("calendar.ics")
    agenda = next(card for card in controller.cards.values() if isinstance(card, AgendaCard))
    event = {
        "id": "sample",
        "title": "同步日程",
        "location": "图书馆",
        "all_day": True,
        "start": date.today().isoformat() + "T00:00:00+08:00",
        "end": date.today().isoformat() + "T23:59:00+08:00",
    }
    queued.pop()[1]([event])
    assert any(label.text() == "同步日程" for label in agenda.content.findChildren(QLabel))
    assert agenda.refresh_button.isEnabled()
    controller.refresh_agenda()
    queued.pop()[2]("网络暂不可用")
    assert agenda.record["events"] == [event]
    assert "网络暂不可用" in agenda.status.text()
    agenda.render()
    assert "网络暂不可用" in agenda.status.text()
    controller.refresh_agenda()
    _, stale_done, stale_failed = queued.pop()
    controller.disconnect()
    stale_done([event])
    stale_failed("过期错误")
    assert agenda.record["events"] == []
    assert manager.subscription.text() == ""
    assert "已断开" in manager.subscription_status.text()
    assert Store(controller.store.directory).data["outlook"] == {"ics_url": ""}


def test_invalid_subscription_leaves_saved_link_and_cache_untouched(controller, monkeypatch):
    valid = "https://outlook.live.com/owa/calendar/test/calendar.ics"
    controller.store.data["outlook"] = {"ics_url": valid}
    controller.manager.subscription.setText("https://outlook.live.com/calendar.html")
    launch = []
    monkeypatch.setattr(controller, "launch_job", lambda *args: launch.append(args))
    controller.subscribe()
    assert not launch
    assert controller.store.data["outlook"]["ics_url"] == valid
    assert "ICS" in controller.manager.subscription_status.text()


def test_agenda_has_left_time_right_details_and_dividers(controller, app):
    agenda = next(card for card in controller.cards.values() if isinstance(card, AgendaCard))
    assert not agenda.content.panel.autoFillBackground()
    assert not agenda.content.viewport().autoFillBackground()
    day = date.today().isoformat()
    agenda.record.update(
        synced_day=day,
        events=[
            {
                "id": "1",
                "title": "课程",
                "location": "教学楼",
                "all_day": False,
                "start": day + "T08:00:00+08:00",
                "end": day + "T09:35:00+08:00",
            },
            {
                "id": "2",
                "title": "午餐",
                "location": "",
                "all_day": True,
                "start": day + "T00:00:00+08:00",
                "end": day + "T23:59:00+08:00",
            },
        ],
    )
    agenda.render()
    app.processEvents()
    clocks = agenda.content.findChildren(QLabel, "agendaTime")
    titles = agenda.content.findChildren(QLabel, "agendaTitle")
    assert [label.text() for label in clocks] == ["08:00\n09:35", "全天"]
    assert len(agenda.content.findChildren(QFrame, "agendaDivider")) == 1
    assert (
        clocks[0].mapTo(agenda.content, QPoint()).x()
        < titles[0].mapTo(agenda.content, QPoint()).x()
    )
    assert "16px" in clocks[0].styleSheet() and "#34473c" in clocks[0].styleSheet()
    agenda.render()
    assert agenda.content.findChildren(QLabel, "agendaTime")[0] is clocks[0]


def test_matching_round_blur_planes_follow_all_card_types(
    controller, app, monkeypatch, glass_factory
):
    calls = []

    def backdrop(hwnd, enabled):
        calls.append((hwnd, enabled))
        return enabled

    monkeypatch.setattr("desktop_widgets.windows.backdrop", backdrop)
    monkeypatch.setattr("desktop_widgets.windows.stack_behind", lambda *args: None)
    monkeypatch.setattr(controller.desktop, "attach", lambda window: True)
    monkeypatch.setattr(controller.desktop, "detach", lambda window: None)
    controller.native = True
    for card in list(controller.cards.values()):
        calls.clear()
        card.record["blur"] = True
        card.apply_layer()
        plane = card.blur_plane
        assert plane is not None and plane.isVisible()
        assert (int(card.winId()), False) in calls
        assert all(not enabled for _, enabled in calls)
        assert plane.geometry() == card.geometry()
        assert plane.effect.dimensions == (
            card.width(),
            card.height(),
            plane.devicePixelRatio(),
            CARD_RADIUS,
        )
        assert not plane.flags() & Qt.WindowType.WindowTransparentForInput
        assert plane.flags() & Qt.WindowType.WindowDoesNotAcceptFocus
        assert card.windowFlags() & Qt.WindowType.NoDropShadowWindowHint
        card.resize(card.width() + 15, card.height() + 10)
        card.move(card.pos() + QPoint(10, 12))
        app.processEvents()
        assert plane.geometry() == card.geometry()
        assert plane.effect.dimensions[:2] == (card.width(), card.height())
        card.setting("topmost", True)
        assert plane.isVisible()
        assert card.windowFlags() & Qt.WindowType.NoDropShadowWindowHint
        card.hide()
        assert not plane.isVisible()
        card.show()
        assert plane.isVisible()
        card.setting("blur", False)
        assert not plane.isVisible()
        card.setting("blur", True)
        assert plane.isVisible()
        card.delete()
        assert not plane.isVisible()
