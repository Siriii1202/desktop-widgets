"""Desktop band transitions without modifying the user's shell."""

import ctypes
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from desktop_widgets import windows


@pytest.fixture
def native(monkeypatch):
    api = Mock()
    api.FindWindowW.return_value = 100
    api.FindWindowExW.return_value = 101
    api.GetForegroundWindow.return_value = 900
    api.GetAncestor.return_value = 900
    api.GetWindow.return_value = 800
    api.GetWindowLongPtrW.return_value = 0
    api.IsWindowVisible.return_value = True
    api.IsIconic.return_value = False
    api.SetWindowPos.return_value = True
    monkeypatch.setattr(windows, "_user32", lambda: api)
    monkeypatch.setattr(windows.sys, "platform", "win32")
    return api


def test_regular_apps_stay_above_desktop_widgets_without_embedding(native):
    layer = windows.DesktopLayer()
    widget = Mock()
    widget.winId.return_value = 200
    assert layer.attach(widget)
    widget.setParent.assert_not_called()
    native.SetParent.assert_not_called()
    assert native.SetWindowPos.call_args.args[1] == 800


@pytest.mark.parametrize("foreground", [100, 101, 200, 900])
@pytest.mark.parametrize("shell_raised", [False, True])
def test_desktop_and_widget_focus_never_promote_surfaces(native, foreground, shell_raised):
    layer = windows.DesktopLayer()
    card, glass = Mock(), Mock()
    card.winId.return_value, glass.winId.return_value = 200, 201
    native.GetForegroundWindow.return_value = foreground
    native.GetAncestor.return_value = 100
    native.GetWindowLongPtrW.side_effect = lambda hwnd, index: (
        8 if hwnd in (200, 201) or (hwnd == 100 and shell_raised) else 0
    )
    assert layer.sync([card, glass])
    calls = native.SetWindowPos.call_args_list
    assert [call.args[1] for call in calls] == [-2, 800, -2, 200]
    assert all(call.args[-1] & 0x0010 for call in calls)  # NOACTIVATE


def test_topmost_shell_neighbor_cannot_promote_desktop_surfaces(native):
    layer = windows.DesktopLayer()
    card = Mock()
    card.winId.return_value = 200
    native.GetForegroundWindow.return_value = 100
    native.GetWindowLongPtrW.return_value = 8
    assert layer.attach(card)
    assert [call.args[1] for call in native.SetWindowPos.call_args_list] == [-2, 1]


def test_sync_drops_hidden_surfaces_and_does_not_restore_them(native):
    layer = windows.DesktopLayer()
    first, second = Mock(), Mock()
    first.winId.return_value, second.winId.return_value = 200, 201
    layer.sync([first, second])
    native.SetWindowPos.reset_mock()
    layer.sync([second])
    assert 200 not in layer.windows
    assert all(call.args[0] == 201 for call in native.SetWindowPos.call_args_list)


def test_shell_hidden_surface_is_restored_when_still_requested_visible(native):
    layer = windows.DesktopLayer()
    widget = Mock()
    widget.winId.return_value = 200
    native.IsWindowVisible.return_value = False
    assert layer.attach(widget)
    widget.showNormal.assert_called_once()


def test_unchanged_layout_does_not_raise_widgets_over_new_input_popup(native):
    layer = windows.DesktopLayer()
    widget = Mock()
    widget.winId.return_value = 200
    native.GetForegroundWindow.return_value = 200
    assert layer.attach(widget)
    native.SetWindowPos.reset_mock()
    # An IME popup changes the window immediately above the desktop, not app focus.
    native.GetWindow.return_value = 777
    for _ in range(5):
        assert layer.reconcile()
    native.SetWindowPos.assert_not_called()


def test_switching_between_regular_apps_still_updates_desktop_band(native):
    layer = windows.DesktopLayer()
    widget = Mock()
    widget.winId.return_value = 200
    assert layer.attach(widget)
    native.SetWindowPos.reset_mock()
    native.GetForegroundWindow.return_value = 901
    assert layer.reconcile()
    native.SetWindowPos.assert_called()


def test_unavailable_shell_does_not_claim_success(native):
    layer = windows.DesktopLayer()
    native.FindWindowW.return_value = 0
    assert not layer.reconcile()
    native.SetWindowPos.assert_not_called()


def test_layered_surfaces_use_native_blur_and_turn_it_off_cleanly(native, monkeypatch):
    monkeypatch.setattr(
        windows.sys, "getwindowsversion", lambda: SimpleNamespace(build=26200), raising=False
    )
    monkeypatch.setattr(windows, "transparency_enabled", lambda: True)
    native.GetWindowLongPtrW.return_value = 0x00080000
    accent = Mock(return_value=True)
    monkeypatch.setattr(windows, "_accent_blur", accent)
    assert windows.backdrop(200, True)
    accent.assert_called_with(200, True)
    assert not windows.backdrop(200, False)
    accent.assert_called_with(200, False)


def test_system_transparency_off_is_reported_without_changing_system(native, monkeypatch):
    monkeypatch.setattr(
        windows.sys, "getwindowsversion", lambda: SimpleNamespace(build=26200), raising=False
    )
    monkeypatch.setattr(windows, "transparency_enabled", lambda: False)
    native.GetWindowLongPtrW.return_value = 0x00080000
    accent = Mock(return_value=True)
    monkeypatch.setattr(windows, "_accent_blur", accent)
    assert not windows.backdrop(200, True)
    accent.assert_called_with(200, False)


def test_blur_surface_stays_behind_card_without_raising_input_window(native):
    native.GetWindowLongPtrW.side_effect = lambda hwnd, index: 8 if hwnd == 200 else 0
    windows.stack_behind(201, 200)
    assert native.SetWindowPos.call_args_list[0].args[:2] == (201, -1)
    assert native.SetWindowPos.call_args.args[:2] == (201, 200)
    assert all(call.args[0] == 201 for call in native.SetWindowPos.call_args_list)
    assert native.SetWindowPos.call_args.args[-1] & 0x0010  # NOACTIVATE


def test_visual_host_is_transparent_nonactivating_and_has_no_legacy_backdrop(native, monkeypatch):
    monkeypatch.setattr(windows.sys, "getwindowsversion", lambda: SimpleNamespace(build=26200))
    dwm = Mock()
    dwm.DwmSetWindowAttribute.return_value = 0
    monkeypatch.setattr(ctypes, "WinDLL", lambda name: dwm)
    assert windows.configure_visual_host(200)
    style = native.SetWindowLongPtrW.call_args.args[2]
    assert style & 0x00200000  # NOREDIRECTIONBITMAP
    assert style & 0x08000000  # NOACTIVATE
    assert style & 0x20  # transparent input/painting
    assert not style & 0x00080000  # not layered
    assert dwm.DwmSetWindowAttribute.call_args.args[1] == 17  # allow the host brush only


def test_visual_host_rejects_layered_window_without_enabling_rectangular_effect(
    native, monkeypatch
):
    monkeypatch.setattr(windows.sys, "getwindowsversion", lambda: SimpleNamespace(build=26200))
    native.GetWindowLongPtrW.return_value = 0x00080000
    assert not windows.configure_visual_host(200)
    native.SetWindowLongPtrW.assert_not_called()
