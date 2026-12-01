"""Small Windows integrations; no administrator privileges or shell processes."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path


def _user32():
    api = ctypes.WinDLL("user32", use_last_error=True)
    api.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
    api.FindWindowW.restype = wintypes.HWND
    api.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
    api.FindWindowExW.restype = wintypes.HWND
    api.SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
    api.SetParent.restype = wintypes.HWND
    api.GetParent.argtypes = [wintypes.HWND]
    api.GetParent.restype = wintypes.HWND
    api.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]
    api.SetWindowPos.restype = wintypes.BOOL
    return api


def backdrop(hwnd: int, enabled: bool) -> bool:
    """Windows 11 system Acrylic; return false when unsupported or disabled."""
    if sys.platform != "win32" or sys.getwindowsversion().build < 22621:
        return False
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            if winreg.QueryValueEx(key, "EnableTransparency")[0] == 0:
                enabled = False
    except OSError:
        pass
    api = ctypes.WinDLL("dwmapi")
    api.DwmSetWindowAttribute.argtypes = [
        wintypes.HWND,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    value = ctypes.c_int(3 if enabled else 1)  # DWMSBT_TRANSIENTWINDOW / NONE
    result = api.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(value), ctypes.sizeof(value))
    corner = ctypes.c_int(2)
    api.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(corner), ctypes.sizeof(corner))

    class Margins(ctypes.Structure):
        _fields_ = [(name, ctypes.c_int) for name in ("left", "right", "top", "bottom")]

    margins = Margins(*([-1] * 4 if enabled else [0] * 4))
    api.DwmExtendFrameIntoClientArea.argtypes = [wintypes.HWND, ctypes.POINTER(Margins)]
    api.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(margins))
    return enabled and result == 0


class DesktopLayer:
    """Attach widgets to Explorer's desktop host, rather than merely lowering them.

    WorkerW discovery uses an undocumented Explorer message. Shell changes may
    invalidate the host; callers must reattach after Explorer restarts.
    """

    def __init__(self):
        self.host = 0
        self.attached: set[int] = set()

    def find_host(self) -> int:
        if sys.platform != "win32":
            return 0
        api = _user32()
        if self.host and api.IsWindow(wintypes.HWND(self.host)):
            return self.host
        progman = api.FindWindowW("Progman", None)
        if not progman:
            return 0
        api.SendMessageTimeoutW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
            wintypes.UINT,
            wintypes.UINT,
            ctypes.POINTER(ctypes.c_size_t),
        ]
        result = ctypes.c_size_t()
        api.SendMessageTimeoutW(progman, 0x052C, 0, 0, 2, 1000, ctypes.byref(result))
        found = []
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        @callback_type
        def visit(window, _):
            if api.FindWindowExW(window, 0, "SHELLDLL_DefView", None):
                host = api.FindWindowExW(0, window, "WorkerW", None)
                if host:
                    found.append(host)
                # Recent Windows 11 may host WorkerW inside Progman.
                child = api.FindWindowExW(progman, 0, "WorkerW", None)
                if child:
                    found.append(child)
            return True

        api.EnumWindows(visit, 0)
        self.host = found[0] if found else 0
        return self.host

    def attach(self, hwnd: int) -> bool:
        host = self.find_host()
        if not host:
            return False
        api = _user32()
        ctypes.set_last_error(0)
        api.SetParent(hwnd, host)
        if api.GetParent(hwnd) != host:
            return False
        self.attached.add(hwnd)
        return True

    def detach(self, hwnd: int) -> None:
        if sys.platform == "win32" and hwnd in self.attached:
            _user32().SetParent(hwnd, 0)
            self.attached.discard(hwnd)


def startup_enabled() -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"
        ) as key:
            winreg.QueryValueEx(key, "DesktopWidgets")
        return True
    except OSError:
        return False


def set_startup(enabled: bool, data_dir: Path) -> None:
    if sys.platform != "win32":
        raise OSError("当前系统不支持 Windows 开机启动。")
    import winreg

    with winreg.CreateKey(
        winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"
    ) as key:
        if enabled:
            pythonw = Path(sys.executable).with_name("pythonw.exe")
            command = f'"{pythonw}" -X utf8 -m desktop_widgets --background --data-dir "{data_dir}"'
            winreg.SetValueEx(key, "DesktopWidgets", 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, "DesktopWidgets")
            except FileNotFoundError:
                pass
