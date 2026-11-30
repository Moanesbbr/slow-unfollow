"""The app's one design system: colour tokens (dark and light), the Qt stylesheet built from them,
chart colours and icons.

Rules (keep the UI consistent):
- colours live here only; widgets read P[...] at paint time, so switching themes repaints everything
- style by objectName selectors in qss(), never by inline setStyleSheet() on single widgets
- spacing scale: 4 / 8 / 12 / 16 / 24 / 28 px; radius: 8 (controls), 12 (chips), 16 (cards)
- icons come from Windows' own icon font (Segoe Fluent Icons, or Segoe MDL2 Assets on Windows 10):
  no image files, no icon package
"""

from __future__ import annotations

PALETTES = {
    "dark": {
        "bg": "#0e0f13", "side": "#08090b", "card": "#16181d", "field": "#1c1f26", "hover": "#20232b",
        "line": "#252932", "line2": "#323744", "text": "#ececf1", "muted": "#959cab", "faint": "#5d6370",
        "accent": "#8b7cf6", "accent_hover": "#a092ff", "on_accent": "#ffffff", "accent_soft": "#262041",
        "select": "#272b37",
        "tones": {"green": "#4ade80", "blue": "#60a5fa", "grey": "#959cab", "amber": "#fbbf24", "red": "#f87171"},
        "series": ["#b4a7ff", "#f9a8d4", "#d9f99d", "#a5c8ff", "#86efac", "#fdba74"],
        "chip_alpha": 0.16,
    },
    "light": {
        "bg": "#f4f5f8", "side": "#ffffff", "card": "#ffffff", "field": "#f6f7f9", "hover": "#eef0f4",
        "line": "#e6e8ec", "line2": "#d6d9df", "text": "#16181d", "muted": "#6b7280", "faint": "#a0a6b1",
        "accent": "#6d5dfc", "accent_hover": "#5b4be8", "on_accent": "#ffffff", "accent_soft": "#eeebff",
        "select": "#eceefe",
        "tones": {"green": "#059669", "blue": "#2563eb", "grey": "#6b7280", "amber": "#d97706", "red": "#dc2626"},
        "series": ["#a594ff", "#f472b6", "#a3e635", "#60a5fa", "#34d399", "#fb923c"],
        "chip_alpha": 0.18,
    },
}

P = dict(PALETTES["dark"])          # the current palette (mutated in place by set_mode)
TONES = dict(P["tones"])            # kept as the same dict object: modules that imported it see changes
MODE = "dark"

# Fluent / MDL2 icon font code points (same in both fonts for these)
ICONS = {
    "home": "", "insights": "", "cleanup": "", "requests": "", "changes": "",
    "safe": "", "activity": "", "settings": "", "people": "", "person": "",
    "heart": "", "clock": "", "calendar": "", "check": "", "send": "",
    "chevron_left": "", "chevron_right": "", "chevron_down": "", "hourglass": "", "sync": "",
    "flag": "", "shield": "", "search": "", "star": "", "star_fill": "",
    "download": "", "lock": "", "play": "", "pause": "", "folder": "",
    "turtle": "", "remove_person": "", "eye": "",
    "years": "", "security": "", "memories": "", "share": "", "video": "",
    "warn": "", "info": "", "messages": "", "close": "", "volume": "",
    "mute": "", "link": "", "mic": "", "phone": "", "sort": "",
}


# the window's own minimise / maximise / restore / close buttons (Windows' "Chrome" glyphs)
ICONS.update({"win_min": "", "win_max": "", "win_restore": "", "win_close": "",
              "open": ""})                   # "open in new window": a profile link in the lists


def set_mode(mode):
    """Switch the palette ('dark' or 'light'). Call qss() again and repaint afterwards."""
    global MODE
    MODE = mode if mode in PALETTES else "dark"
    P.clear()
    P.update(PALETTES[MODE])
    TONES.clear()
    TONES.update(P["tones"])


def _check_svg(color):
    """A tick mark for checked boxes, as a tiny SVG file (Qt stylesheets can only draw images from
    files). Written once per colour to a temp folder; returns a path usable in url()."""
    import os
    import tempfile
    d = os.path.join(tempfile.gettempdir(), "slowunfollow-ui")
    path = os.path.join(d, f"check-{color.lstrip('#')}.svg")
    if not os.path.exists(path):
        try:
            os.makedirs(d, exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="M3.5 8.3l3 3 6-6.6" '
                         f'fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" '
                         f'stroke-linejoin="round"/></svg>')
        except OSError:
            return ""
    return path.replace("\\", "/")


def qss(p=None):
    p = p or P
    return f"""
QWidget#root, QDialog, QMessageBox, QInputDialog {{ background: {p['bg']}; }}
QWidget {{ color: {p['text']}; font-size: 13px; font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", sans-serif; }}
QLabel {{ background: transparent; }}
QWidget#side {{ background: {p['side']}; border-right: 1px solid {p['line']}; }}
QFrame#card {{ background: {p['card']}; border: 1px solid {p['line']}; border-radius: 16px; }}
QFrame#sideCard {{ background: {p['card']}; border: 1px solid {p['line']}; border-radius: 12px; }}
QFrame#sep {{ background: {p['line']}; border: none; max-height: 1px; min-height: 1px; }}
QFrame#drop {{ background: {p['field']}; border: 2px dashed {p['line2']}; border-radius: 16px; }}
QFrame#drop[hot="true"] {{ border-color: {p['accent']}; background: {p['accent_soft']}; }}
QLabel#brand {{ font-size: 19px; }}
QLabel#h1 {{ font-size: 28px; font-weight: 700; }}
QLabel#h2 {{ font-size: 17px; font-weight: 600; }}
QLabel#muted, QLabel#tileSub {{ color: {p['muted']}; }}
QLabel#small {{ color: {p['muted']}; font-size: 11px; }}
QLabel#cardTitle {{ font-size: 14px; font-weight: 600; }}
QLabel#tileLabel {{ color: {p['muted']}; font-size: 12px; }}
QLabel#tileValue {{ font-size: 26px; font-weight: 600; }}
QLabel#rowTitle {{ font-size: 13px; font-weight: 600; }}
QLabel#rowHint {{ color: {p['muted']}; font-size: 12px; }}
QLabel#badgeGood {{ color: {p['tones']['green']}; background: {p['field']}; border: 1px solid {p['line2']};
    border-radius: 6px; padding: 1px 7px; font-size: 11px; font-weight: 600; }}
QLabel#badgeBad {{ color: {p['tones']['red']}; background: {p['field']}; border: 1px solid {p['line2']};
    border-radius: 6px; padding: 1px 7px; font-size: 11px; font-weight: 600; }}
QLabel#badge {{ color: {p['muted']}; background: {p['field']}; border: 1px solid {p['line2']};
    border-radius: 6px; padding: 1px 7px; font-size: 11px; font-weight: 600; }}
QLabel#warn {{ color: {p['tones']['amber']}; }}
QLabel#bad {{ color: {p['tones']['red']}; }}
QLabel#good {{ color: {p['tones']['green']}; }}
QListWidget#nav {{ background: transparent; border: none; padding: 4px 0; outline: 0; }}
QListWidget#nav::item {{ padding: 9px 10px; border-radius: 10px; color: {p['muted']}; margin: 2px 0;
    border: 1px solid transparent; }}
QListWidget#nav::item:selected {{ background: {p['accent_soft']}; color: {p['text']}; border: 1px solid {p['line2']}; }}
QListWidget#nav::item:hover:!selected {{ background: {p['hover']}; color: {p['text']}; }}
QListWidget#nav[narrow="true"]::item {{ padding: 8px 0; margin: 2px 0; }}
QPushButton {{ background: {p['field']}; color: {p['text']}; border: 1px solid {p['line2']}; border-radius: 8px;
    padding: 8px 16px; }}
QPushButton:hover {{ background: {p['hover']}; border-color: {p['faint']}; }}
QPushButton:pressed {{ background: {p['select']}; }}
QPushButton:disabled {{ color: {p['faint']}; border-color: {p['line']}; }}
QPushButton#primary {{ background: {p['accent']}; color: {p['on_accent']}; border: none; font-weight: 600;
    padding: 9px 18px; }}
QPushButton#primary:hover {{ background: {p['accent_hover']}; }}
QPushButton#primary:disabled {{ background: {p['accent_soft']}; color: {p['faint']}; }}
QPushButton#danger {{ background: transparent; color: {p['tones']['red']}; border: 1px solid {p['line2']}; }}
QPushButton#danger:hover {{ border-color: {p['tones']['red']}; }}
QPushButton#link {{ background: transparent; border: none; color: {p['accent']}; padding: 4px 6px; }}
QPushButton#link:hover {{ color: {p['accent_hover']}; }}
QPushButton#icon {{ background: transparent; border: none; padding: 6px; border-radius: 8px; }}
QPushButton#icon:hover {{ background: {p['hover']}; }}
QPushButton#seg {{ background: transparent; border: none; border-radius: 7px; padding: 6px 14px; color: {p['muted']};
    font-weight: 600; }}
QPushButton#seg:hover {{ color: {p['text']}; }}
QPushButton#seg:checked {{ background: {p['card']}; color: {p['text']}; border: 1px solid {p['line2']}; }}
QFrame#segBar {{ background: {p['field']}; border: 1px solid {p['line']}; border-radius: 10px; }}
QPushButton#chip {{ background: transparent; border: 1px solid {p['line2']}; border-radius: 12px; padding: 4px 12px;
    color: {p['muted']}; font-weight: 600; }}
QPushButton#chip:hover {{ color: {p['text']}; border-color: {p['faint']}; }}
QPushButton#chip:checked {{ background: {p['accent_soft']}; color: {p['text']}; border-color: {p['accent']}; }}
QLineEdit#search {{ background: {p['card']}; border: 1px solid {p['line2']}; border-radius: 12px; padding: 9px 10px;
    font-size: 13px; }}
QLineEdit#search:focus {{ border-color: {p['accent']}; }}
QListView#people {{ background: transparent; border: none; outline: 0; }}
QFrame#choice {{ background: {p['card']}; border: 1px solid {p['line2']}; border-radius: 16px; }}
QFrame#choice:hover {{ border-color: {p['faint']}; }}
QFrame#choice[selected="true"] {{ background: {p['accent_soft']}; border: 2px solid {p['accent']}; }}
QLabel#big {{ font-size: 34px; font-weight: 700; }}
QLabel#choiceNumber {{ font-size: 26px; font-weight: 700; color: {p['accent']}; }}
QLabel#stepOn {{ color: {p['text']}; font-weight: 700; }}
QLabel#stepOff {{ color: {p['faint']}; font-weight: 600; }}
QFrame#alert {{ background: {p['card']}; border: 1px solid {p['line2']}; border-radius: 20px; }}
QWidget#dim {{ background: rgba(0, 0, 0, 120); }}
QWidget#panel {{ background: {p['card']}; border: 1px solid {p['line']}; border-radius: 16px; }}
QPushButton#sectionHead {{ background: transparent; border: none; padding: 4px 0; text-align: left; color: {p['muted']};
    font-size: 11px; font-weight: 700; letter-spacing: 1px; }}
QPushButton#sectionHead:hover {{ color: {p['text']}; }}
QFrame#option {{ background: {p['field']}; border: 1px solid {p['line']}; border-radius: 12px; }}
QFrame#option:hover {{ border-color: {p['faint']}; }}
QFrame#option[selected="true"] {{ background: {p['accent_soft']}; border: 2px solid {p['accent']}; }}
QLabel#optionCount {{ color: {p['accent']}; font-weight: 700; font-size: 12px; }}
QLabel#recapHead {{ color: {p['muted']}; font-size: 11px; font-weight: 700; letter-spacing: 1px; }}
QLabel#recapWarn {{ color: {p['tones']['amber']}; font-weight: 600; }}
QLabel#unsaved {{ color: {p['tones']['amber']}; font-weight: 600; }}
QLabel#stepNumber {{ background: {p['accent_soft']}; color: {p['accent']}; border-radius: 11px; min-width: 22px;
    max-width: 22px; min-height: 22px; max-height: 22px; font-weight: 700; font-size: 12px;
    qproperty-alignment: AlignCenter; }}
QLabel#beta {{ color: {p['tones']['amber']}; border: 1px solid {p['tones']['amber']}; border-radius: 6px; padding: 0 6px;
    font-size: 10px; font-weight: 700; }}
QWidget#actionBar {{ background: {p['card']}; border: 1px solid {p['line']}; border-radius: 14px; }}
QCalendarWidget QWidget {{ alternate-background-color: {p['field']}; }}
QCalendarWidget QAbstractItemView {{ background: {p['card']}; selection-background-color: {p['accent']};
    selection-color: {p['on_accent']}; }}
QCalendarWidget QToolButton {{ background: transparent; color: {p['text']}; padding: 4px 8px; border-radius: 6px; }}
QCalendarWidget QToolButton:hover {{ background: {p['hover']}; }}
QCalendarWidget #qt_calendar_navigationbar {{ background: {p['card']}; }}
QLineEdit, QPlainTextEdit, QSpinBox, QTimeEdit, QComboBox, QDateEdit {{
    background: {p['field']}; border: 1px solid {p['line2']}; border-radius: 8px; padding: 6px 8px;
    selection-background-color: {p['accent']}; selection-color: {p['on_accent']}; }}
QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QComboBox:focus, QTimeEdit:focus {{ border-color: {p['accent']}; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 0; border: none; }}
QAbstractSpinBox {{ padding-right: 8px; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {p['card']}; border: 1px solid {p['line']}; padding: 4px;
    selection-background-color: {p['select']}; selection-color: {p['text']}; outline: 0; }}
QTableWidget, QListWidget {{ background: {p['card']}; border: 1px solid {p['line']}; border-radius: 12px;
    gridline-color: transparent; alternate-background-color: {p['field']}; outline: 0; }}
QTableWidget::item {{ padding: 6px 8px; border-bottom: 1px solid {p['line']}; }}
QListWidget::item {{ padding: 5px 8px; border-radius: 6px; }}
QTableWidget::item:selected, QListWidget::item:selected {{ background: {p['select']}; color: {p['text']}; }}
QHeaderView {{ background: {p['card']}; border: none; }}
QTableCornerButton::section {{ background: {p['card']}; border: none; }}
QHeaderView::section {{ background: {p['card']}; color: {p['muted']}; border: none; border-bottom: 1px solid {p['line']};
    padding: 8px; font-size: 12px; font-weight: 600; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: transparent; color: {p['muted']}; padding: 9px 16px; border-bottom: 2px solid transparent;
    font-weight: 600; }}
QTabBar::tab:selected {{ color: {p['text']}; border-bottom-color: {p['accent']}; }}
QTabBar::tab:hover:!selected {{ color: {p['text']}; }}
QCheckBox, QRadioButton {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator, QRadioButton::indicator {{ width: 16px; height: 16px; border: 1px solid {p['line2']};
    background: {p['field']}; }}
QCheckBox::indicator {{ border-radius: 5px; }}
QRadioButton::indicator {{ border-radius: 8px; }}
QCheckBox::indicator:checked, QRadioButton::indicator:checked {{ background: {p['accent']}; border-color: {p['accent']}; }}
QCheckBox::indicator:checked {{ image: url({_check_svg(p['on_accent'])}); }}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {{ border-color: {p['accent']}; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {p['line2']}; border-radius: 3px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {p['faint']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {p['line2']}; border-radius: 3px; min-width: 30px; }}
QMenu {{ background: {p['card']}; color: {p['text']}; border: 1px solid {p['line']}; padding: 6px; border-radius: 10px; }}
QMenu::item {{ padding: 7px 22px; border-radius: 6px; }}
QMenu::item:selected {{ background: {p['select']}; }}
QMenu::item:disabled {{ color: {p['faint']}; }}
QMenu::separator {{ height: 1px; background: {p['line']}; margin: 5px 8px; }}
QMenu::indicator {{ width: 14px; height: 14px; left: 4px; }}
QWidget#titlebar {{ background: {p['side']}; border-bottom: 1px solid {p['line']}; }}
QLabel#titleText {{ color: {p['muted']}; font-size: 12px; }}
QPushButton#winBtn, QPushButton#winClose {{ background: transparent; border: none; border-radius: 0;
    min-width: 46px; max-width: 46px; min-height: 34px; max-height: 34px; padding: 0; }}
QPushButton#winBtn:hover {{ background: {p['hover']}; }}
QPushButton#winClose:hover {{ background: #c42b1c; }}
QMenuBar#topbar {{ background: transparent; color: {p['muted']}; border: none; padding: 2px 0; }}
QMenuBar#topbar::item {{ background: transparent; padding: 5px 10px; border-radius: 6px; }}
QMenuBar#topbar::item:selected, QMenuBar#topbar::item:pressed {{ background: {p['hover']}; color: {p['text']}; }}
QPushButton#updatePill {{ background: {p['accent_soft']}; color: {p['accent']}; border: 1px solid {p['accent']};
    border-radius: 11px; padding: 2px 12px; margin: 2px 6px; font-weight: 600; }}
QPushButton#updatePill:hover {{ background: {p['accent']}; color: {p['on_accent']}; }}
QFrame#updateBar {{ background: {p['accent_soft']}; border-top: 1px solid {p['accent']}; }}QToolTip {{ background: {p['card']}; color: {p['text']}; border: 1px solid {p['line2']}; padding: 6px; border-radius: 6px; }}
QProgressBar {{ background: {p['line']}; border: none; border-radius: 3px; max-height: 6px; }}
QProgressBar::chunk {{ background: {p['accent']}; border-radius: 3px; }}
QSlider::groove:horizontal {{ height: 4px; background: {p['line2']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {p['accent']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {p['text']}; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; }}
QWidget#lightbox QLabel {{ color: #f4f4f6; }}
QWidget#lightbox QLabel#lbMuted {{ color: #a8acb6; font-size: 12px; }}
QWidget#lightbox QSlider::groove:horizontal {{ background: rgba(255,255,255,0.22); }}
QWidget#lightbox QSlider::handle:horizontal {{ background: #ffffff; }}
QPushButton#lbButton {{ background: rgba(255,255,255,0.12); color: #ffffff; border: none; border-radius: 18px;
    padding: 8px 16px; font-weight: 600; }}
QPushButton#lbButton:hover {{ background: rgba(255,255,255,0.22); }}
QPushButton#lbRound {{ background: rgba(255,255,255,0.10); color: #ffffff; border: none; border-radius: 22px;
    min-width: 44px; max-width: 44px; min-height: 44px; max-height: 44px; font-size: 22px;
    padding: 0; }}
QPushButton#lbRound:hover {{ background: rgba(255,255,255,0.24); }}
QPushButton#lbRound:disabled {{ background: transparent; color: rgba(255,255,255,0.15); }}
QLabel#bannerTitle {{ font-size: 15px; font-weight: 600; }}
QFrame#featureCard {{ background: {p['accent_soft']}; border: 1px solid {p['accent']}; border-radius: 16px; }}
QLabel#featureNumber {{ color: {p['accent']}; font-size: 38px; font-weight: 700; min-width: 96px; }}
QLabel#featureBadge {{ background: {p['accent']}; color: {p['on_accent']}; border-radius: 9px; padding: 2px 9px;
    font-size: 11px; font-weight: 600; }}
QLabel#starNotice {{ background: {p['accent_soft']}; color: {p['text']}; border-radius: 10px; padding: 8px 12px; }}
QLabel#stepNum {{ background: {p['accent_soft']}; color: {p['accent']}; border-radius: 14px; font-weight: 700; }}
QListView#grid {{ background: transparent; border: none; outline: 0; }}
QListView#chat {{ background: {p['bg']}; border: none; outline: 0; }}
QListView#convos {{ background: transparent; border: none; outline: 0; }}
"""


QSS = qss()                          # the dark stylesheet, for code that only wants the default


# ---------------------------------------------------------------- icons

_icon_family = None


def icon_family():
    """'Segoe Fluent Icons' (Windows 11), 'Segoe MDL2 Assets' (Windows 10), or '' if neither."""
    global _icon_family
    if _icon_family is None:
        from PySide6 import QtGui
        fams = set(QtGui.QFontDatabase.families())
        _icon_family = next((f for f in ("Segoe Fluent Icons", "Segoe MDL2 Assets") if f in fams), "")
    return _icon_family


def glyph_pixmap(name, color, size=20, ratio=2.0):
    """A crisp pixmap of one icon in `color`. Empty (transparent) when no icon font is installed."""
    from PySide6 import QtCore, QtGui
    from PySide6.QtCore import Qt
    pm = QtGui.QPixmap(int(size * ratio), int(size * ratio))
    pm.setDevicePixelRatio(ratio)
    pm.fill(Qt.transparent)
    fam = icon_family()
    if fam and name in ICONS:
        p = QtGui.QPainter(pm)
        p.setRenderHint(QtGui.QPainter.TextAntialiasing)
        f = QtGui.QFont(fam)
        f.setPixelSize(int(size * 0.8))
        p.setFont(f)
        p.setPen(QtGui.QColor(color))
        p.drawText(QtCore.QRectF(0, 0, size, size), Qt.AlignCenter, ICONS[name])
        p.end()
    return pm


_glyph_cache = {}


def glyph_cached(name, color, size=20):
    """glyph_pixmap, made once per (icon, colour, size): list delegates paint the same icon on
    thousands of rows and must not render the icon font each time. Don't draw into the result."""
    key = (name, color, size)
    pm = _glyph_cache.get(key)
    if pm is None:
        pm = _glyph_cache[key] = glyph_pixmap(name, color, size)
    return pm


def glyph_icon(name, size=20):
    """An icon that is muted normally and full text colour when selected (for the sidebar)."""
    from PySide6 import QtGui
    ic = QtGui.QIcon()
    ic.addPixmap(glyph_pixmap(name, P["muted"], size), QtGui.QIcon.Normal, QtGui.QIcon.Off)
    ic.addPixmap(glyph_pixmap(name, P["text"], size), QtGui.QIcon.Selected, QtGui.QIcon.Off)
    ic.addPixmap(glyph_pixmap(name, P["text"], size), QtGui.QIcon.Active, QtGui.QIcon.Off)
    return ic


# backward-compatible names (dark values; prefer P[...] in new code)
BG, CARD, LINE, TEXT, MUTED, ACCENT, FAINT = (PALETTES["dark"][k] for k in
                                              ("bg", "card", "line", "text", "muted", "accent", "faint"))
