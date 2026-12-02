"""Small Windows integrations; no administrator privileges or shell processes."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from pathlib import Path

from PySide6.QtGui import QWindow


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
    api.GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    api.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    api.SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
    api.SetWindowLongPtrW.restype = ctypes.c_ssize_t
    api.IsWindow.argtypes = [wintypes.HWND]
    api.IsWindow.restype = wintypes.BOOL
    api.IsWindowVisible.argtypes = [wintypes.HWND]
    api.IsWindowVisible.restype = wintypes.BOOL
    api.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    api.GetWindowRect.restype = wintypes.BOOL
    api.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    api.GetClientRect.restype = wintypes.BOOL
    api.SetWindowRgn.argtypes = [wintypes.HWND, wintypes.HRGN, wintypes.BOOL]
    api.SetWindowRgn.restype = ctypes.c_int
    api.MapWindowPoints.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.POINTER(wintypes.POINT),
        wintypes.UINT,
    ]
    api.MapWindowPoints.restype = ctypes.c_int
    api.GetForegroundWindow.restype = wintypes.HWND
    api.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    api.GetWindow.restype = wintypes.HWND
    api.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
    api.GetAncestor.restype = wintypes.HWND
    api.IsIconic.argtypes = [wintypes.HWND]
    api.IsIconic.restype = wintypes.BOOL
    return api


def transparency_enabled() -> bool:
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            return bool(winreg.QueryValueEx(key, "EnableTransparency")[0])
    except OSError:
        return True


def _accent_blur(hwnd: int, enabled: bool) -> bool:
    """Native blur for layered Qt windows; keep tint in the Qt background paint."""

    class AccentPolicy(ctypes.Structure):
        _fields_ = [
            ("state", ctypes.c_int),
            ("flags", ctypes.c_uint),
            ("color", ctypes.c_uint),
            ("animation", ctypes.c_uint),
        ]

    class AttributeData(ctypes.Structure):
        _fields_ = [
            ("attribute", ctypes.c_int),
            ("data", ctypes.c_void_p),
            ("size", ctypes.c_size_t),
        ]

    api = ctypes.WinDLL("user32", use_last_error=True)
    function = getattr(api, "SetWindowCompositionAttribute", None)
    if function is None:
        return False
    function.argtypes = [wintypes.HWND, ctypes.POINTER(AttributeData)]
    function.restype = wintypes.BOOL
    # WCA_ACCENT_POLICY=19, ACCENT_ENABLE_BLURBEHIND=3, ACCENT_DISABLED=0.
    policy = AccentPolicy(3 if enabled else 0, 0, 0, 0)
    data = AttributeData(
        19, ctypes.cast(ctypes.pointer(policy), ctypes.c_void_p), ctypes.sizeof(policy)
    )
    return bool(function(hwnd, ctypes.byref(data)))


def backdrop(hwnd: int, enabled: bool) -> bool:
    """Select a material path compatible with the actual native window style."""
    if sys.platform != "win32" or sys.getwindowsversion().build < 10240:
        return False
    enabled = enabled and transparency_enabled()
    layered = bool(_user32().GetWindowLongPtrW(hwnd, -20) & 0x00080000)
    if layered:
        # DWMWA_SYSTEMBACKDROP_TYPE often does not paint into WS_EX_LAYERED
        # raster surfaces. Use native blur without extending their client frame.
        return _accent_blur(hwnd, enabled) and enabled
    if sys.getwindowsversion().build < 22621:
        return _accent_blur(hwnd, enabled) and enabled
    api = ctypes.WinDLL("dwmapi")
    api.DwmSetWindowAttribute.argtypes = [
        wintypes.HWND,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    api.DwmSetWindowAttribute.restype = ctypes.c_long
    value = ctypes.c_int(3 if enabled else 1)
    result = api.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(value), ctypes.sizeof(value))
    return enabled and result == 0


def configure_visual_host(hwnd: int) -> bool:
    """Expose the host backdrop only to composition visuals, with no rectangular effect."""
    if sys.platform != "win32" or sys.getwindowsversion().build < 22000:
        return False
    api = _user32()
    style = api.GetWindowLongPtrW(hwnd, -20)
    if style & 0x00080000:
        return False
    # Avoid Qt's WindowTransparentForInput flag: it adds WS_EX_LAYERED, which
    # prevents a composition target. Native hit testing supplies input pass-through.
    api.SetWindowLongPtrW(hwnd, -20, style | 0x00200000 | 0x08000000 | 0x20)
    dwm = ctypes.WinDLL("dwmapi")
    dwm.DwmSetWindowAttribute.argtypes = [
        wintypes.HWND,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    dwm.DwmSetWindowAttribute.restype = ctypes.c_long
    enabled = ctypes.c_int(1)
    return dwm.DwmSetWindowAttribute(hwnd, 17, ctypes.byref(enabled), 4) == 0


def stack_behind(hwnd: int, foreground: int) -> None:
    """Keep the rounded effect surface directly below its interactive card."""
    if sys.platform != "win32":
        return
    api = _user32()
    flags = 0x0001 | 0x0002 | 0x0010 | 0x0200
    top = bool(api.GetWindowLongPtrW(foreground, -20) & 8)
    if bool(api.GetWindowLongPtrW(hwnd, -20) & 8) != top:
        api.SetWindowPos(hwnd, -1 if top else -2, 0, 0, 0, 0, flags)
    api.SetWindowPos(hwnd, foreground, 0, 0, 0, 0, flags)


class DesktopLayer:
    """Keep independent Qt surfaces in the desktop band, including Show Desktop.

    Never embed raster widgets in Explorer. Foreground and shell z-order changes
    are reconciled by the controller's timer without changing Qt window parents.
    """

    def __init__(self):
        self.host = 0
        self.windows: dict[int, QWindow] = {}
        self.desktop_active = False
        self.last_layout = None

    def find_host(self) -> int:
        if sys.platform != "win32":
            return 0
        api = _user32()
        shell = api.FindWindowW("Progman", None)
        if shell and api.FindWindowExW(shell, 0, "SHELLDLL_DefView", None):
            self.host = shell
            return shell
        candidates = []
        callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

        @callback_type
        def inspect(hwnd, _):
            if api.IsWindowVisible(hwnd) and api.FindWindowExW(hwnd, 0, "SHELLDLL_DefView", None):
                candidates.append(hwnd)
            return True

        api.EnumWindows(inspect, 0)
        self.host = candidates[0] if candidates else 0
        return self.host

    def attach(self, window: QWindow) -> bool:
        if sys.platform != "win32":
            return False
        hwnd = int(window.winId())
        self.windows[hwnd] = window
        return self.reconcile()

    def detach(self, window: QWindow | None) -> None:
        if window is not None:
            self.windows.pop(int(window.winId()), None)

    def sync(self, windows):
        self.windows = {int(window.winId()): window for window in windows}
        return self.reconcile()

    def reconcile(self) -> bool:
        host = self.find_host()
        if not host:
            return False
        api = _user32()
        foreground = api.GetForegroundWindow()
        shell_is_raised = bool(api.GetWindowLongPtrW(host, -20) & 0x00000008)
        if foreground not in self.windows:
            self.desktop_active = (
                shell_is_raised
                or foreground == host
                or (bool(foreground) and api.GetAncestor(foreground, 2) == host)
            )
        elif shell_is_raised:
            self.desktop_active = True

        # Do not keep raising unchanged surfaces: IME candidate windows and
        # transient system popups must retain their natural position above us.
        layout = (host, foreground, self.desktop_active, shell_is_raised, tuple(self.windows))
        hidden = any(not api.IsWindowVisible(hwnd) or api.IsIconic(hwnd) for hwnd in self.windows)
        if layout == self.last_layout and not hidden:
            return True

        # Find the last non-widget window immediately above the desktop. This
        # keeps desktop widgets behind applications without putting them below
        # the desktop's own surface.
        anchor = api.GetWindow(host, 3)  # GW_HWNDPREV
        visited = set()
        while anchor in self.windows and anchor not in visited:
            visited.add(anchor)
            anchor = api.GetWindow(anchor, 3)
        if not self.desktop_active and anchor and api.GetWindowLongPtrW(anchor, -20) & 8:
            anchor = 0
        if self.desktop_active and anchor and not api.GetWindowLongPtrW(anchor, -20) & 8:
            anchor = 0
        flags = 0x0001 | 0x0002 | 0x0010 | 0x0200  # NOSIZE, NOMOVE, NOACTIVATE, NOOWNERZORDER
        okay = True
        for hwnd, window in self.windows.items():
            was_topmost = bool(api.GetWindowLongPtrW(hwnd, -20) & 8)
            if was_topmost != self.desktop_active:
                okay = (
                    bool(
                        api.SetWindowPos(hwnd, -1 if self.desktop_active else -2, 0, 0, 0, 0, flags)
                    )
                    and okay
                )
            if not api.IsWindowVisible(hwnd) or api.IsIconic(hwnd):
                window.showNormal()
            target = anchor or (-1 if self.desktop_active else 1)
            okay = bool(api.SetWindowPos(hwnd, target, 0, 0, 0, 0, flags | 0x0040)) and okay
            anchor = hwnd
        self.last_layout = layout if okay else None
        return okay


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
