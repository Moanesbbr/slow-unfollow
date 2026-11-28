"""The window's title bar in the app's colours, keeping Windows' own frame (so snapping, resizing,
the shadow and the minimise / maximise / close buttons work as everywhere else).

- Windows 11: the bar takes the page colour, its border the app's line colour, and the
  minimise / maximise / close buttons follow dark or light.
- The title text and icon inside the bar are hidden (the sidebar already says what this is); the
  taskbar and Alt+Tab still show both.
- Windows 10: only dark or light. Elsewhere: nothing (no-op).
"""

from __future__ import annotations

import ctypes
import os

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_USE_IMMERSIVE_DARK_MODE_OLD = 19            # Windows 10 before 20H1
DWMWA_BORDER_COLOR = 34
DWMWA_CAPTION_COLOR = 35
DWMWA_TEXT_COLOR = 36
WTA_NONCLIENT = 1
WTNCA_NODRAWCAPTION, WTNCA_NODRAWICON = 0x1, 0x2


def _colorref(hex_color):
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return r | (g << 8) | (b << 16)


class _WTA_OPTIONS(ctypes.Structure):
    _fields_ = [("dwFlags", ctypes.c_uint32), ("dwMask", ctypes.c_uint32)]


def style(widget, hide_title=True):
    """Colour `widget`'s title bar like the app (call again after switching dark / light)."""
    if os.name != "nt":
        return False
    try:
        from ctypes import wintypes
        from . import theme
        hwnd = wintypes.HWND(int(widget.winId()))
        dwm = ctypes.WinDLL("dwmapi")
        dwm.DwmSetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]

        def put(attr, value):
            v = ctypes.c_int(value)
            return dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v)) == 0

        dark = 1 if theme.MODE == "dark" else 0
        if not put(DWMWA_USE_IMMERSIVE_DARK_MODE, dark):
            put(DWMWA_USE_IMMERSIVE_DARK_MODE_OLD, dark)
        bar = _colorref(theme.P["bg"])
        put(DWMWA_CAPTION_COLOR, bar)                 # Windows 11 only; ignored before
        put(DWMWA_BORDER_COLOR, _colorref(theme.P["line"]))
        if hide_title:
            put(DWMWA_TEXT_COLOR, bar)                # the title text in the bar's own colour
            ux = ctypes.WinDLL("uxtheme")
            opts = _WTA_OPTIONS(WTNCA_NODRAWCAPTION | WTNCA_NODRAWICON, WTNCA_NODRAWCAPTION | WTNCA_NODRAWICON)
            ux.SetWindowThemeAttribute(hwnd, WTA_NONCLIENT, ctypes.byref(opts), ctypes.sizeof(opts))
        return True
    except (OSError, AttributeError, ValueError):
        return False

