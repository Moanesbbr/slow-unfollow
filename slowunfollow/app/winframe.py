"""Windows' frame around the app's own windows.

- The main window draws its own title bar (menus in it, like VS Code) inside Windows' frame:
  own_title_bar() and native_event() below. Snapping, resizing, the shadow, rounded corners,
  double-click to maximise and the system menu stay Windows' own.
- style(): dialogs keep the normal title bar, in the app's colours (Windows 11: bar and border
  colours; Windows 10: dark or light only). Elsewhere: nothing (no-op).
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


# ------------------------------------------------------------------ one bar: menus in the title bar
# The main window draws its own title bar (logo, File / View / Help, title, Update, and the minimise /
# maximise / close buttons), like VS Code. Windows still owns the frame: WM_NCCALCSIZE hands the
# caption area to the app, WM_NCHITTEST says which parts drag the window (so snapping, double-click
# to maximise, the system menu, resizing from the edges, the shadow and rounded corners all keep
# working). Dialogs keep the normal title bar.

WM_NCCALCSIZE, WM_NCHITTEST = 0x0083, 0x0084
HTCLIENT, HTCAPTION = 1, 2
HTLEFT, HTRIGHT, HTTOP, HTTOPLEFT, HTTOPRIGHT, HTBOTTOM, HTBOTTOMLEFT, HTBOTTOMRIGHT = 10, 11, 12, 13, 14, 15, 16, 17
GWL_STYLE = -16
WS_SYSMENU, WS_THICKFRAME, WS_MINIMIZEBOX, WS_MAXIMIZEBOX, WS_CAPTION = 0x80000, 0x40000, 0x20000, 0x10000, 0xC00000
SM_CXSIZEFRAME, SM_CYSIZEFRAME, SM_CXPADDEDBORDER = 32, 33, 92
DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND = 33, 2
SWP_FRAMECHANGED, SWP_NOMOVE, SWP_NOSIZE, SWP_NOZORDER, SWP_NOACTIVATE = 0x20, 0x2, 0x1, 0x4, 0x10


class _MARGINS(ctypes.Structure):
    _fields_ = [("left", ctypes.c_int), ("right", ctypes.c_int), ("top", ctypes.c_int), ("bottom", ctypes.c_int)]


def _frame(hwnd):
    """The resize border's thickness in physical pixels, for this window's DPI."""
    u = ctypes.windll.user32
    try:
        dpi = u.GetDpiForWindow(hwnd)
        return (u.GetSystemMetricsForDpi(SM_CXSIZEFRAME, dpi) + u.GetSystemMetricsForDpi(SM_CXPADDEDBORDER, dpi),
                u.GetSystemMetricsForDpi(SM_CYSIZEFRAME, dpi) + u.GetSystemMetricsForDpi(SM_CXPADDEDBORDER, dpi))
    except AttributeError:                            # before Windows 10 1607
        return (u.GetSystemMetrics(SM_CXSIZEFRAME) + u.GetSystemMetrics(SM_CXPADDEDBORDER),
                u.GetSystemMetrics(SM_CYSIZEFRAME) + u.GetSystemMetrics(SM_CXPADDEDBORDER))


def own_title_bar(widget):
    """Make `widget` (a top-level window with Qt.FramelessWindowHint already set) behave like a normal
    Windows window again: caption and resize styles back, shadow, rounded corners. Returns False
    where it can't (not Windows): then the app keeps the normal title bar."""
    if os.name != "nt":
        return False
    try:
        from ctypes import wintypes
        hwnd = wintypes.HWND(int(widget.winId()))
        u = ctypes.windll.user32
        u.GetWindowLongW.restype = ctypes.c_long
        style = u.GetWindowLongW(hwnd, GWL_STYLE)
        u.SetWindowLongW(hwnd, GWL_STYLE, style | WS_CAPTION | WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX
                         | WS_MAXIMIZEBOX)
        dwm = ctypes.WinDLL("dwmapi")
        dwm.DwmExtendFrameIntoClientArea(hwnd, ctypes.byref(_MARGINS(0, 0, 1, 0)))   # keeps the shadow
        v = ctypes.c_int(DWMWCP_ROUND)
        dwm.DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, ctypes.byref(v), ctypes.sizeof(v))
        u.SetWindowPos(hwnd, None, 0, 0, 0, 0, SWP_FRAMECHANGED | SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER
                       | SWP_NOACTIVATE)
        return True
    except (OSError, AttributeError, ValueError):
        return False


def native_event(widget, message, title_height, is_drag_area):
    """For the window's nativeEvent: (True, result) when handled here, else None.
    `is_drag_area(local_logical_point)` says whether that point of the title bar drags the window."""
    from ctypes import wintypes
    msg = wintypes.MSG.from_address(int(message))
    zoomed = bool(ctypes.windll.user32.IsZoomed(msg.hWnd))   # not Qt's state: it lags while maximising
    if msg.message == WM_NCCALCSIZE and msg.wParam:
        if zoomed:                                    # maximised windows overhang the screen by the frame
            fx, fy = _frame(msg.hWnd)
            rect = wintypes.RECT.from_address(msg.lParam)
            rect.left += fx
            rect.top += fy
            rect.right -= fx
            rect.bottom -= fy
        return True, 0                                # no caption, no visible border: the app draws the top
    if msg.message == WM_NCHITTEST:
        x = ctypes.c_short(msg.lParam & 0xFFFF).value
        y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
        r = wintypes.RECT()
        ctypes.windll.user32.GetWindowRect(msg.hWnd, ctypes.byref(r))
        if not zoomed:
            fx, fy = _frame(msg.hWnd)
            left, right = x < r.left + fx, x >= r.right - fx
            top, bottom = y < r.top + max(4, fy // 2), y >= r.bottom - fy
            for hit, code in (((top and left), HTTOPLEFT), ((top and right), HTTOPRIGHT),
                              ((bottom and left), HTBOTTOMLEFT), ((bottom and right), HTBOTTOMRIGHT),
                              (left, HTLEFT), (right, HTRIGHT), (top, HTTOP), (bottom, HTBOTTOM)):
                if hit:
                    return True, code
        pt = wintypes.POINT(x, y)
        ctypes.windll.user32.ScreenToClient(msg.hWnd, ctypes.byref(pt))   # right also when maximised
        dpr = widget.devicePixelRatioF() or 1.0
        lx, ly = pt.x / dpr, pt.y / dpr
        if ly < title_height and is_drag_area(lx, ly):
            return True, HTCAPTION
        return True, HTCLIENT
    return None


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

