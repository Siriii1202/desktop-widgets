"""Host backdrop clipped in the composition visual itself, rather than the HWND."""

from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes

from PySide6.QtGui import QGuiApplication

from . import windows

_queue_controller = None


def _ensure_dispatcher():
    global _queue_controller
    from winrt.windows.system import DispatcherQueue

    if DispatcherQueue.get_for_current_thread() is not None:
        return

    class Options(ctypes.Structure):
        _fields_ = [
            ("size", wintypes.DWORD),
            ("thread", wintypes.DWORD),
            ("apartment", wintypes.DWORD),
        ]

    core = ctypes.WinDLL("CoreMessaging")
    core.CreateDispatcherQueueController.argtypes = [Options, ctypes.POINTER(ctypes.c_void_p)]
    core.CreateDispatcherQueueController.restype = ctypes.c_long
    controller = ctypes.c_void_p()
    result = core.CreateDispatcherQueueController(
        Options(ctypes.sizeof(Options), 2, 2), ctypes.byref(controller)
    )
    if result < 0:
        raise OSError("Cannot initialize the composition dispatcher")
    # Retain the controller for the lifetime of the application's GUI thread.
    _queue_controller = controller


class RoundedGlass:
    def __init__(self, hwnd):
        from winrt.windows.ui.composition import Compositor
        from winrt.windows.ui.composition.interop import create_desktop_window_target

        _ensure_dispatcher()
        if not windows.configure_visual_host(hwnd):
            raise OSError("Host backdrop is unavailable")
        self.compositor = Compositor()
        self.target = create_desktop_window_target(self.compositor, hwnd, is_topmost=True)
        self.visual = self.compositor.create_sprite_visual()
        self.geometry = self.compositor.create_rounded_rectangle_geometry()
        self.visual.brush = self.compositor.create_host_backdrop_brush()
        self.visual.clip = self.compositor.create_geometric_clip_with_geometry(self.geometry)
        self.target.root = self.visual
        self.closed = False

    def resize(self, width, height, scale, radius):
        from winrt.windows.foundation.numerics import Vector2

        size = Vector2(width * scale, height * scale)
        self.visual.size = size
        self.geometry.size = size
        self.geometry.corner_radius = Vector2(radius * scale, radius * scale)

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.target.root = None
        self.target.close()
        self.compositor.close()


def create_rounded_glass(hwnd):
    if sys.platform != "win32" or QGuiApplication.platformName() != "windows":
        return None
    if not windows.transparency_enabled():
        return None
    try:
        return RoundedGlass(hwnd)
    except (OSError, ImportError, RuntimeError) as exc:
        logging.getLogger("desktop_widgets").warning("Rounded glass unavailable: %s", exc)
        return None
