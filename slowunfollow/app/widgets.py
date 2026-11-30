"""Building blocks: cards, stat tiles, charts (bars, ring), the PC-hours strip, toggle switches,
segmented controls, setting rows, the drop zone. All colours come from theme.P at paint time."""

from __future__ import annotations

import math
import os

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from . import theme
from .theme import P


def _c(key_or_hex, alpha=None):
    c = QtGui.QColor(P.get(key_or_hex, key_or_hex) if isinstance(key_or_hex, str) else key_or_hex)
    if alpha is not None:
        c.setAlphaF(alpha)
    return c


def series(i):
    return P["series"][i % len(P["series"])] if isinstance(i, int) else i


def label(text="", name=None, wrap=False, plain=False):
    """plain=True for text that comes from someone else (a chat title, an app name): shown as is,
    never as HTML, so it can't carry a link."""
    lb = QtWidgets.QLabel(text)
    if name:
        lb.setObjectName(name)
    if plain:
        lb.setTextFormat(Qt.PlainText)
    lb.setWordWrap(wrap)
    lb.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
    lb.setOpenExternalLinks(True)
    return lb


def button(text, kind=None, slot=None, tip=None):
    b = QtWidgets.QPushButton(text)
    if kind:
        b.setObjectName(kind)
    if slot:
        b.clicked.connect(slot)
    if tip:
        b.setToolTip(tip)
    b.setCursor(Qt.PointingHandCursor)
    return b


def sep():
    f = QtWidgets.QFrame()
    f.setObjectName("sep")
    return f


def card(title=None, spacing=10, action=None):
    """A rounded card: returns (frame, layout). `action` = a widget shown at the right of the title."""
    f = QtWidgets.QFrame()
    f.setObjectName("card")
    lay = QtWidgets.QVBoxLayout(f)
    lay.setContentsMargins(20, 18, 20, 18)
    lay.setSpacing(spacing)
    if title:
        head = QtWidgets.QHBoxLayout()
        head.setContentsMargins(0, 0, 0, 2)
        head.addWidget(label(title, "cardTitle"))
        head.addStretch(1)
        if action is not None:
            head.addWidget(action)
        lay.addLayout(head)
    return f, lay


def hbox(*widgets, spacing=10, stretch_end=True):
    w = QtWidgets.QWidget()
    lay = QtWidgets.QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(spacing)
    for x in widgets:
        if x is None:
            lay.addStretch(1)
        elif isinstance(x, QtWidgets.QLayout):
            lay.addLayout(x)
        else:
            lay.addWidget(x)
    if stretch_end:
        lay.addStretch(1)
    return w


def scroll_page():
    """A page that scrolls: returns (scroll_area, inner layout)."""
    area = QtWidgets.QScrollArea()
    area.setWidgetResizable(True)
    area.setFrameShape(QtWidgets.QFrame.NoFrame)
    inner = QtWidgets.QWidget()
    inner.setObjectName("root")
    lay = QtWidgets.QVBoxLayout(inner)
    lay.setContentsMargins(28, 24, 28, 28)
    lay.setSpacing(16)
    area.setWidget(inner)
    return area, lay


# ---------------------------------------------------------------- tiles

class IconChip(QtWidgets.QWidget):
    """A small rounded square in a soft tint of a chart colour, with an icon in that colour."""

    def __init__(self, icon, color=0, size=34):
        super().__init__()
        self.icon, self.color, self.size_ = icon, color, size
        self.setFixedSize(size, size)

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        col = series(self.color)
        p.setPen(Qt.NoPen)
        p.setBrush(_c(col, P["chip_alpha"]))
        p.drawRoundedRect(QtCore.QRectF(0, 0, self.size_, self.size_), 10, 10)
        g = int(self.size_ * 0.55)
        p.drawPixmap(int((self.size_ - g) / 2), int((self.size_ - g) / 2), theme.glyph_pixmap(self.icon, col, g))


class Tile(QtWidgets.QFrame):
    """A stat: icon chip + name, the value with an optional badge, a short note."""

    def __init__(self, name, tip=None, icon=None, color=0):
        super().__init__()
        self.setObjectName("card")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(6)
        top = QtWidgets.QHBoxLayout()
        top.setSpacing(10)
        if icon:
            top.addWidget(IconChip(icon, color))
        self.name = label(name, "tileLabel")
        top.addWidget(self.name)
        top.addStretch(1)
        lay.addLayout(top)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(10)
        self.value = label("-", "tileValue")
        self.badge = label("", "badge")
        self.badge.hide()
        row.addWidget(self.value)
        row.addWidget(self.badge, 0, Qt.AlignVCenter)
        row.addStretch(1)
        lay.addLayout(row)
        self.sub = label("", "tileSub", wrap=True)
        lay.addWidget(self.sub)
        lay.addStretch(1)                               # values line up whether or not there is a note
        if tip:
            self.setToolTip(tip)

    def set(self, value, sub="", badge=None, tone=None):
        """tone: 'good' | 'bad' | None for the badge colour."""
        self.value.setText(f"{value:,}" if isinstance(value, int) else str(value))
        self.sub.setText(sub)
        self.sub.setVisible(bool(sub))
        if badge:
            self.badge.setText(badge)
            self.badge.setObjectName({"good": "badgeGood", "bad": "badgeBad"}.get(tone, "badge"))
            self.badge.style().unpolish(self.badge)
            self.badge.style().polish(self.badge)
        self.badge.setVisible(bool(badge))


def tiles_row(tiles):
    w = QtWidgets.QWidget()
    grid = QtWidgets.QGridLayout(w)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setSpacing(14)
    for i, t in enumerate(tiles):
        grid.addWidget(t, 0, i)
        grid.setColumnStretch(i, 1)
    return w


# ---------------------------------------------------------------- charts

def _nice_ticks(top, n=4):
    """Round axis steps: (step, ticks) with ticks[-1] >= top."""
    if top <= 0:
        return 1, [0, 1]
    raw = top / n
    mag = 10 ** math.floor(math.log10(raw))
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    count = int(math.ceil(top / step))
    return step, [step * i for i in range(count + 1)]


def _short(v):
    if v >= 1_000_000:
        return f"{v / 1_000_000:.1f}M".replace(".0M", "M")
    if v >= 1000:
        return f"{v / 1000:.1f}k".replace(".0k", "k")
    return f"{v:g}"


class BarChart(QtWidgets.QWidget):
    """One series of columns (e.g. new followers per year): rounded tops, light gridlines with a
    value axis, the largest value labelled, every value in the hover tooltip."""

    def __init__(self, unit="", height=190, color=0):
        super().__init__()
        self.data = []
        self.unit = unit
        self.color = color
        self.hover = -1
        self.setMouseTracking(True)
        self.setMinimumHeight(height)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

    def set(self, data):
        self.data = list(data)
        self.update()

    def _geom(self):
        left, right, top, bottom = 36, 6, 22, 22
        w = self.width() - left - right
        n = max(1, len(self.data))
        slot = w / n
        bar = min(26, max(6, slot * 0.55))
        return left, top, bottom, slot, bar

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        left, top, bottom, slot, bar = self._geom()
        base = self.height() - bottom
        f = p.font()
        f.setPixelSize(11)
        p.setFont(f)
        if not self.data:
            p.setPen(_c("muted"))
            p.drawText(self.rect(), Qt.AlignCenter, "No data")
            return
        _, ticks = _nice_ticks(max(v for _, v in self.data))
        top_v = ticks[-1] or 1
        for t in ticks:                                   # gridlines + value axis
            y = base - (base - top) * t / top_v
            pen = QtGui.QPen(_c("line"), 1, Qt.SolidLine if t == 0 else Qt.DashLine)
            p.setPen(pen)
            p.drawLine(QtCore.QPointF(left, y), QtCore.QPointF(self.width() - 6, y))
            p.setPen(_c("faint"))
            p.drawText(QtCore.QRectF(0, y - 8, left - 8, 16), Qt.AlignRight | Qt.AlignVCenter, _short(t))
        imax = max(range(len(self.data)), key=lambda i: self.data[i][1])
        every = max(1, int(38 // slot) + 1)              # skip axis labels that wouldn't fit
        col = series(self.color)
        for i, (lab, v) in enumerate(self.data):
            x = left + i * slot + (slot - bar) / 2
            h = (base - top) * v / top_v
            c = _c(col)
            if self.hover not in (-1, i):
                c.setAlphaF(0.45)
            if h > 0:
                r = min(6, bar / 2, h)
                path = QtGui.QPainterPath()
                path.moveTo(x, base)
                path.lineTo(x, base - h + r)
                path.quadTo(x, base - h, x + r, base - h)
                path.lineTo(x + bar - r, base - h)
                path.quadTo(x + bar, base - h, x + bar, base - h + r)
                path.lineTo(x + bar, base)
                path.closeSubpath()
                p.fillPath(path, c)
            if i % every == 0 or i == len(self.data) - 1:
                p.setPen(_c("muted"))
                p.drawText(QtCore.QRectF(x - 24, base + 5, bar + 48, 16), Qt.AlignHCenter, str(lab))
            if i == imax or i == self.hover:
                p.setPen(_c("text"))
                p.drawText(QtCore.QRectF(x - 30, base - h - 18, bar + 60, 16), Qt.AlignHCenter, f"{v:,}")

    def mouseMoveEvent(self, e):
        left, _, _, slot, _ = self._geom()
        i = int((e.position().x() - left) // slot) if slot else -1
        i = i if 0 <= i < len(self.data) else -1
        if i != self.hover:
            self.hover = i
            self.update()
            if i >= 0:
                lab, v = self.data[i]
                QtWidgets.QToolTip.showText(e.globalPosition().toPoint(), f"{lab}: {v:,} {self.unit}".strip(), self)

    def leaveEvent(self, _):
        self.hover = -1
        self.update()


class RingChart(QtWidgets.QWidget):
    """A ring split into parts, a big number in the middle and a legend on the right."""

    def __init__(self, height=180):
        super().__init__()
        self.parts = []                 # [(label, value, colour index or hex)]
        self.center, self.caption = "", ""
        self.setMinimumHeight(height)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

    def set(self, parts, center="", caption=""):
        self.parts, self.center, self.caption = list(parts), center, caption
        self.update()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        d = min(self.height() - 8, self.width() * 0.48)
        ring = QtCore.QRectF(8, (self.height() - d) / 2, d, d)
        thick = max(10, d * 0.09)
        inner = ring.adjusted(thick / 2, thick / 2, -thick / 2, -thick / 2)
        p.setPen(QtGui.QPen(_c("line"), thick, Qt.SolidLine, Qt.FlatCap))
        p.drawArc(inner, 0, 360 * 16)
        total = sum(v for _, v, _ in self.parts) or 0
        start = 90 * 16
        gap = 3 * 16 if sum(1 for _, v, _ in self.parts if v) > 1 else 0
        if total:
            for _, v, col in self.parts:
                span = int(360 * 16 * v / total)
                if span <= 0:
                    continue
                p.setPen(QtGui.QPen(_c(series(col)), thick, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(inner, start - gap // 2, -(span - gap))
                start -= span
        f = p.font()
        f.setPixelSize(int(max(16, d * 0.17)))
        f.setWeight(QtGui.QFont.DemiBold)
        p.setFont(f)
        p.setPen(_c("text"))
        mid = ring.center()
        p.drawText(QtCore.QRectF(ring.left(), mid.y() - d * 0.17, d, d * 0.22), Qt.AlignCenter, self.center)
        f.setPixelSize(11)
        f.setWeight(QtGui.QFont.Normal)
        p.setFont(f)
        p.setPen(_c("muted"))
        p.drawText(QtCore.QRectF(ring.left(), mid.y() + d * 0.06, d, 16), Qt.AlignCenter, self.caption)
        # legend
        x0 = ring.right() + 22
        row_h = 24
        y = self.height() / 2 - row_h * len(self.parts) / 2
        f.setPixelSize(12)
        p.setFont(f)
        fm = QtGui.QFontMetrics(f)
        right = self.width() - 8
        for lab, v, col in self.parts:
            p.setPen(Qt.NoPen)
            p.setBrush(_c(series(col)))
            p.drawEllipse(QtCore.QPointF(x0 + 4, y + row_h / 2), 4, 4)
            value = f"{v:,}" + (f"   {v / total:.0%}" if total else "")
            vw = fm.horizontalAdvance(value)
            p.setPen(_c("text"))
            p.drawText(QtCore.QRectF(right - vw, y, vw, row_h), Qt.AlignRight | Qt.AlignVCenter, value)
            room = max(0, right - vw - 12 - (x0 + 16))      # the label never runs into the numbers
            p.setPen(_c("muted"))
            p.drawText(QtCore.QRectF(x0 + 16, y, room, row_h), Qt.AlignLeft | Qt.AlignVCenter,
                       fm.elidedText(lab, Qt.ElideRight, int(room)))
            y += row_h


class HoursStrip(QtWidgets.QWidget):
    """24 cells, one per hour: stronger colour = the PC is more often on then (learned)."""

    def __init__(self):
        super().__init__()
        self.values = [0.0] * 24
        self.active = None
        self.setMinimumHeight(46)
        self.setMouseTracking(True)

    def set(self, values, active=None):
        self.values = list(values) if values else [0.0] * 24
        self.active = active
        self.update()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        w = (self.width() - 2 * 23) / 24
        f = p.font()
        f.setPixelSize(11)
        p.setFont(f)
        for h, v in enumerate(self.values):
            x = h * (w + 2)
            p.setBrush(_c("accent", 0.10 + 0.90 * max(0.0, min(1.0, v))))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(QtCore.QRectF(x, 0, w, 22), 5, 5)
            if h % 3 == 0:
                p.setPen(_c("muted"))
                p.drawText(QtCore.QRectF(x, 26, 30, 16), Qt.AlignLeft, f"{h:02d}")

    def mouseMoveEvent(self, e):
        w = (self.width() - 2 * 23) / 24
        h = int(e.position().x() // (w + 2))
        if 0 <= h < 24:
            QtWidgets.QToolTip.showText(e.globalPosition().toPoint(),
                                        f"{h:02d}:00–{(h + 1) % 24:02d}:00: on {self.values[h]:.0%} of the time", self)


# ---------------------------------------------------------------- controls

class ToggleSwitch(QtWidgets.QCheckBox):
    """An on/off switch (a QCheckBox underneath: same signals and setChecked). The knob slides."""

    def __init__(self, text=""):
        super().__init__(text)
        self.setCursor(Qt.PointingHandCursor)
        self._pos = 0.0
        self._anim = QtCore.QVariantAnimation(self, duration=140, easingCurve=QtCore.QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._moved)
        self.toggled.connect(self._animate)

    def sizeHint(self):
        fm = self.fontMetrics()
        extra = fm.horizontalAdvance(self.text()) + 10 if self.text() else 0
        return QtCore.QSize(40 + extra, 24)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def _moved(self, v):
        self._pos = float(v)
        self.update()

    def _animate(self, on):
        self._anim.stop()
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def setChecked(self, on):
        super().setChecked(on)
        if self.signalsBlocked():                     # set from code: jump, don't animate
            self._anim.stop()
        self._pos = 1.0 if on else 0.0
        self.update()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        track = QtCore.QRectF(0, (self.height() - 22) / 2, 40, 22)
        off, on = _c("line2"), _c("accent")
        col = QtGui.QColor(
            int(off.red() + (on.red() - off.red()) * self._pos),
            int(off.green() + (on.green() - off.green()) * self._pos),
            int(off.blue() + (on.blue() - off.blue()) * self._pos))
        if not self.isEnabled():
            col.setAlphaF(0.4)
        p.setPen(Qt.NoPen)
        p.setBrush(col)
        p.drawRoundedRect(track, 11, 11)
        p.setBrush(QtGui.QColor("#ffffff"))
        p.drawEllipse(QtCore.QPointF(track.left() + 11 + 18 * self._pos, track.center().y()), 8, 8)
        if self.text():
            p.setPen(_c("text"))
            p.drawText(QtCore.QRectF(50, 0, self.width() - 50, self.height()), Qt.AlignVCenter, self.text())


class Segmented(QtWidgets.QFrame):
    """A row of exclusive choices (like Dark | Light). Emits changed(key)."""
    changed = QtCore.Signal(str)

    def __init__(self, options):
        super().__init__()
        self.setObjectName("segBar")
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self.group = QtWidgets.QButtonGroup(self)
        self.buttons = {}
        for key, text in options:
            b = QtWidgets.QPushButton(text)
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key: self.changed.emit(k))
            self.group.addButton(b)
            self.buttons[key] = b
            lay.addWidget(b)

    def set_value(self, key):
        b = self.buttons.get(key)
        if b:
            b.setChecked(True)

    def value(self):
        return next((k for k, b in self.buttons.items() if b.isChecked()), None)

    def clear(self):
        self.group.setExclusive(False)
        for b in self.buttons.values():
            b.setChecked(False)
        self.group.setExclusive(True)


class RowsModel(QtCore.QAbstractListModel):
    """A flat list of rows for a list view whose delegate paints them. ROW_ROLE gives the row itself;
    a subclass can add a tooltip (tip) and a display text (text, used by filter proxies)."""
    ROW_ROLE = Qt.UserRole

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = rows
        self.endResetModel()

    def rowCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        r = self.rows[index.row()]
        if role == self.ROW_ROLE:
            return r
        if role == Qt.ToolTipRole:
            return self.tip(r)
        if role == Qt.DisplayRole:
            return self.text(r)
        return None

    def tip(self, row):
        return None

    def text(self, row):
        return None


class ChoiceCard(QtWidgets.QFrame):
    """A big clickable option: title, a short line, a number. Emits clicked(key)."""
    clicked = QtCore.Signal(str)

    def __init__(self, key, title, text, number=""):
        super().__init__()
        self.key = key
        self.setObjectName("choice")
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(140)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        lay.setSpacing(6)
        lay.addWidget(label(title, "h2"))
        lay.addWidget(label(text, "muted", wrap=True))
        lay.addStretch(1)
        self.number = label(number, "choiceNumber")
        lay.addWidget(self.number)
        for w in self.findChildren(QtWidgets.QLabel):
            w.setTextInteractionFlags(Qt.NoTextInteraction)
            w.setAttribute(Qt.WA_TransparentForMouseEvents)

    def set_selected(self, on):
        self.setProperty("selected", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit(self.key)


class Alert(QtWidgets.QDialog):
    """A centred card over a dimmed window: icon, title, text, buttons; optionally a number the user
    types to confirm (the main button unlocks when it matches). exec_key() returns the pressed key."""

    def __init__(self, parent, title, text, buttons, icon="flag", color=0, number=None, extra=None):
        super().__init__(parent)
        self.key = None
        self.number = number
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(24, 24, 24, 24)
        c = QtWidgets.QFrame()
        c.setObjectName("alert")
        shadow = QtWidgets.QGraphicsDropShadowEffect(c)
        shadow.setBlurRadius(48)
        shadow.setOffset(0, 12)
        shadow.setColor(QtGui.QColor(0, 0, 0, 140))
        c.setGraphicsEffect(shadow)
        outer.addWidget(c)
        lay = QtWidgets.QVBoxLayout(c)
        lay.setContentsMargins(32, 28, 32, 24)
        lay.setSpacing(12)
        lay.addWidget(IconChip(icon, color, 60), 0, Qt.AlignHCenter)
        t = label(title, "h2", wrap=True)
        t.setAlignment(Qt.AlignHCenter)
        lay.addWidget(t)
        body = label(text, "muted", wrap=True)
        body.setAlignment(Qt.AlignHCenter)
        body.setMinimumWidth(380)
        lay.addWidget(body)
        body.setVisible(bool(text))
        if extra is not None:                      # e.g. the cleanup recap, under the text
            lay.addWidget(extra)
        self.input = None
        if number is not None:
            # also as a line of its own: Qt hides the placeholder of a centred box while it has focus,
            # and this box has the focus from the start
            hint = label(f"Type {number} to confirm", "rowTitle")
            hint.setAlignment(Qt.AlignHCenter)
            lay.addWidget(hint)
            self.input = QtWidgets.QLineEdit()
            self.input.setPlaceholderText(f"Type {number} to confirm")
            self.input.setAlignment(Qt.AlignHCenter)
            self.input.textChanged.connect(self._check)
            lay.addWidget(self.input)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        row.addStretch(1)
        self.main = None
        for key, text_, kind in buttons:
            b = button(text_, kind, lambda _=False, k=key: self._press(k))
            row.addWidget(b)
            if kind == "primary" and self.main is None:
                self.main = b
        row.addStretch(1)
        lay.addSpacing(4)
        lay.addLayout(row)
        self._check()

    def _check(self):
        if self.number is not None and self.main is not None:
            typed = self.input.text().replace(",", "").replace(".", "").replace(" ", "").strip()
            self.main.setEnabled(typed == str(self.number))

    def _press(self, key):
        self.key = key
        self.accept()

    def exec_key(self):
        parent = self.parentWidget()
        dim = None
        if parent is not None and parent.window().isVisible():
            win = parent.window()
            dim = QtWidgets.QWidget(win)
            dim.setObjectName("dim")
            dim.setAttribute(Qt.WA_StyledBackground, True)
            dim.setGeometry(win.rect())
            dim.show()
            self.adjustSize()
            g = win.frameGeometry()
            self.move(g.center() - self.rect().center())
        try:
            self.exec()
        finally:
            if dim is not None:
                dim.deleteLater()
        return self.key


def ask(parent, title, text, buttons, icon="flag", color=0, number=None, extra=None):
    """Show an Alert; returns the key of the pressed button (None when closed with Esc). `extra`: a
    widget shown under the text."""
    return Alert(parent, title, text, buttons, icon, color, number, extra).exec_key()


def setting_row(title, hint, control):
    """One settings line: title and hint on the left, the control on the right."""
    w = QtWidgets.QWidget()
    lay = QtWidgets.QHBoxLayout(w)
    lay.setContentsMargins(0, 6, 0, 6)
    lay.setSpacing(16)
    text = QtWidgets.QVBoxLayout()
    text.setSpacing(2)
    text.addWidget(label(title, "rowTitle"))
    if hint:
        text.addWidget(label(hint, "rowHint", wrap=True))
    lay.addLayout(text, 1)
    if control is not None:
        lay.addWidget(control, 0, Qt.AlignVCenter | Qt.AlignRight)
    return w


def rows_card(title, rows):
    """A card of setting rows separated by hairlines. Returns (frame, layout)."""
    c, cl = card(title, spacing=4)
    for i, r in enumerate(rows):
        if i:
            cl.addWidget(sep())
        cl.addWidget(r)
    return c, cl


# ---------------------------------------------------------------- inputs and lists

class DropZone(QtWidgets.QFrame):
    """Drop an export .zip (or several parts, or an unzipped folder) here."""
    dropped = QtCore.Signal(list)

    def __init__(self, text):
        super().__init__()
        self.setObjectName("drop")
        self.setAcceptDrops(True)
        self.setMinimumHeight(150)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        t = label(text, "h2")
        t.setAlignment(Qt.AlignCenter)
        s = label("or", "muted")
        s.setAlignment(Qt.AlignCenter)
        self.browse = button("Choose file…", slot=self.choose)
        lay.addWidget(t)
        lay.addWidget(s)
        lay.addWidget(self.browse, 0, Qt.AlignCenter)

    def choose(self):
        paths, _ = QtWidgets.QFileDialog.getOpenFileNames(self, "Instagram export", os.path.expanduser("~/Downloads"),
                                                          "Instagram export (*.zip)")
        if paths:
            self.dropped.emit(paths)

    def _hot(self, on):
        self.setProperty("hot", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
            self._hot(True)

    def dragLeaveEvent(self, _):
        self._hot(False)

    def dropEvent(self, e):
        self._hot(False)
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if paths:
            self.dropped.emit(paths)


class Spinner(QtWidgets.QWidget):
    """A turning arc. Only animates while it is visible."""

    def __init__(self, size=44):
        super().__init__()
        self.setFixedSize(size, size)
        self.angle = 0
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._turn)

    def _turn(self):
        self.angle = (self.angle + 8) % 360
        self.update()

    def showEvent(self, e):
        self.timer.start(33)
        super().showEvent(e)

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        r = QtCore.QRectF(self.rect()).adjusted(4, 4, -4, -4)
        pen = QtGui.QPen(_c("line2"), 4)
        p.setPen(pen)
        p.drawEllipse(r)
        pen.setColor(_c("accent"))
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(r, int(-self.angle * 16), int(100 * 16))


def _blurred(pm):
    """A soft blur of a window grab: shrink a lot, then grow back smoothly (cheap, no extra library)."""
    if pm.isNull():
        return pm
    w, h = pm.width(), pm.height()
    small = pm.scaled(max(1, w // 14), max(1, h // 14), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    mid = small.scaled(max(1, w // 4), max(1, h // 4), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return mid.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


class BusyOverlay(QtWidgets.QWidget):
    """Covers a whole window while it waits for something it can't hurry (Chrome opening): the window
    blurred and dimmed underneath, a spinner, what's happening, and a way out. Nothing under it can
    be clicked meanwhile."""
    dismissed = QtCore.Signal()

    def __init__(self, host):
        win = host.window()
        super().__init__(win)
        self.win = win
        self.back = QtGui.QPixmap()
        self.hide()
        outer = QtWidgets.QVBoxLayout(self)
        outer.setAlignment(Qt.AlignCenter)
        c = QtWidgets.QFrame()
        c.setObjectName("alert")
        c.setFixedWidth(440)
        shadow = QtWidgets.QGraphicsDropShadowEffect(c)
        shadow.setBlurRadius(48)
        shadow.setOffset(0, 12)
        shadow.setColor(QtGui.QColor(0, 0, 0, 120))
        c.setGraphicsEffect(shadow)
        lay = QtWidgets.QVBoxLayout(c)
        lay.setContentsMargins(32, 28, 32, 22)
        lay.setSpacing(12)
        self.spinner = Spinner()
        lay.addWidget(self.spinner, 0, Qt.AlignHCenter)
        self.title = label("", "h2", wrap=True)
        self.title.setAlignment(Qt.AlignHCenter)
        self.text = label("", "muted", wrap=True)
        self.text.setAlignment(Qt.AlignHCenter)
        lay.addWidget(self.title)
        lay.addWidget(self.text)
        self.close_b = button("Hide this", "link", self.dismiss)
        lay.addWidget(self.close_b, 0, Qt.AlignHCenter)
        outer.addWidget(c)
        win.installEventFilter(self)

    def start(self, title, text="", can_hide=True):
        """Blur the window as it looks now and show the message on top."""
        self.setGeometry(self.win.rect())
        self.back = _blurred(self.win.grab())
        self.set_text(title, text)
        self.close_b.setVisible(can_hide)
        self.raise_()
        self.show()
        self.setFocus()

    def set_text(self, title, text=""):
        self.title.setText(title)
        self.text.setText(text)
        self.text.setVisible(bool(text))

    def stop(self):
        self.hide()
        self.back = QtGui.QPixmap()

    def dismiss(self):
        self.stop()
        self.dismissed.emit()

    def eventFilter(self, obj, e):
        if obj is self.win and e.type() == QtCore.QEvent.Resize and self.isVisible():
            self.setGeometry(self.win.rect())
        return False

    def keyPressEvent(self, e):                     # keys don't reach the page underneath
        if e.key() == Qt.Key_Escape and self.close_b.isVisible():
            self.dismiss()

    def mousePressEvent(self, e):
        e.accept()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        if not self.back.isNull():
            p.drawPixmap(self.rect(), self.back)
        p.fillRect(self.rect(), _c("bg", 0.55))


class NameList(QtWidgets.QListWidget):
    """A list of usernames; double-click opens the profile in the user's normal browser.
    Shows a quiet placeholder when empty."""

    def __init__(self, height=180, empty="Nothing here"):
        super().__init__()
        self.empty = empty
        self.setMinimumHeight(height)
        self.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.itemDoubleClicked.connect(lambda it: QtGui.QDesktopServices.openUrl(
            QtCore.QUrl(f"https://www.instagram.com/{it.data(Qt.UserRole)}/")))
        self.setToolTip("Double-click to open the profile in your browser")

    def set(self, rows):
        """rows: [username] or [(username, extra text)]"""
        self.clear()
        for r in rows:
            u, extra = (r, "") if isinstance(r, str) else (r[0], r[1])
            it = QtWidgets.QListWidgetItem(f"@{u}" + (f"   {extra}" if extra else ""))
            it.setData(Qt.UserRole, u)
            self.addItem(it)

    def selected_names(self):
        return [it.data(Qt.UserRole) for it in self.selectedItems()]

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.count() == 0 and self.empty:
            p = QtGui.QPainter(self.viewport())
            p.setPen(_c("faint"))
            p.drawText(self.viewport().rect(), Qt.AlignCenter, self.empty)


__all__ = ["label", "button", "card", "sep", "hbox", "scroll_page", "IconChip", "Tile", "tiles_row", "BarChart",
           "RingChart", "HoursStrip", "ToggleSwitch", "Segmented", "setting_row", "rows_card", "DropZone",
           "NameList", "series", "Spinner", "BusyOverlay"]
