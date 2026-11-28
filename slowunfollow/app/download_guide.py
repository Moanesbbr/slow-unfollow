"""'How to get your zip', as a short animated walkthrough: each step is a simple drawing of the
screen you'll see, a cursor moves to what to click, and it plays by itself like a video (pause,
back, next, or click a dot). Drawn, not screenshots: no Instagram logos, and nothing that goes
stale when Instagram restyles its pages; the words match the buttons you'll read."""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import QPointF, QRectF, Qt

from . import theme
from .theme import P, TONES
from .widgets import _c, button, label

SLIDE_MS = 5200
VIDEO_URL = "https://www.youtube.com/watch?v=f7uGuV4Rsdw"      # "How To Download Data From Instagram"

# (caption, kind of drawing)
STEPS = [
    ("Open Instagram's <b>Download your information</b> page (the button below opens it). Sign in if asked: "
     "it's Instagram's own site.", "start"),
    ("Choose <b>Download or transfer information</b>, your Instagram account, then <b>Some of your "
     "information</b>. Not “All available information”: that one is huge and slow.", "some"),
    ("Tick only <b>Followers and following</b>. Nothing else is needed.", "tick"),
    ("<b>Download to device</b> · Date range <b>All time</b> · Format <b>JSON</b> · then <b>Create files</b>.",
     "form"),
    ("In a few minutes Instagram emails you. Open the email and press <b>Download</b>: you get a .zip.", "email"),
    ("That's it. SlowUnfollow finds the zip in your Downloads folder by itself.", "found"),
]


class Stage(QtWidgets.QWidget):
    """Draws one step; `t` (0..1) animates the cursor and the click."""

    def __init__(self):
        super().__init__()
        self.kind = "start"
        self.t = 0.0
        self.setMinimumHeight(300)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)

    # ---- small drawing helpers
    def _font(self, p, px, bold=False):
        f = QtGui.QFont(self.font())
        f.setPixelSize(px)
        f.setBold(bold)
        p.setFont(f)

    def _text(self, p, r, s, px=13, bold=False, color="text", align=Qt.AlignLeft | Qt.AlignVCenter):
        self._font(p, px, bold)
        p.setPen(_c(color))
        p.drawText(r, align, s)

    def _box(self, p, r, fill="field", line="line2", radius=10, width=1.0):
        p.setPen(QtGui.QPen(_c(line), width))
        p.setBrush(_c(fill))
        p.drawRoundedRect(r, radius, radius)

    def _row(self, p, r, text, chosen=False, check=None, tag=None):
        """An option row; `check` None (none), False (empty box), True (ticked)."""
        self._box(p, r, "field", "accent" if chosen else "line2", 10, 2 if chosen else 1)
        x = r.left() + 14
        if check is not None:
            b = QRectF(x, r.center().y() - 9, 18, 18)
            p.setPen(QtGui.QPen(_c("accent" if check else "faint"), 1.6))
            p.setBrush(_c("accent") if check else Qt.NoBrush)
            p.drawRoundedRect(b, 4, 4)
            if check:
                p.setPen(QtGui.QPen(QtGui.QColor("#ffffff"), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPolyline([QPointF(b.left() + 4, b.center().y()), QPointF(b.left() + 8, b.bottom() - 5),
                                QPointF(b.right() - 4, b.top() + 5)])
            x += 30
        self._text(p, QRectF(x, r.top(), r.width() - (x - r.left()) - 10, r.height()), text, 13, chosen,
                   "text" if chosen or check is None else "muted")
        if tag:
            tw = 110
            tr = QRectF(r.right() - tw - 12, r.center().y() - 11, tw, 22)
            p.setPen(Qt.NoPen)
            p.setBrush(_c(TONES["red"], 0.16))
            p.drawRoundedRect(tr, 11, 11)
            self._text(p, tr, tag, 11, True, TONES["red"], Qt.AlignCenter)

    def _button(self, p, r, text, primary=True):
        p.setPen(Qt.NoPen)
        p.setBrush(_c("accent") if primary else _c("field"))
        p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        self._text(p, r, text, 13, True, "on_accent" if primary else "text", Qt.AlignCenter)

    def _window(self, p, title, url=None):
        """A browser-like frame; returns the content rect."""
        r = QRectF(self.rect()).adjusted(8, 8, -8, -8)
        self._box(p, r, "card", "line2", 14)
        bar = QRectF(r.left(), r.top(), r.width(), 40)
        for i, col in enumerate(("#ff6159", "#ffbd2e", "#28c941")):
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(col))
            p.drawEllipse(QPointF(r.left() + 20 + i * 18, bar.center().y()), 5, 5)
        if url:
            ur = QRectF(r.left() + 80, r.top() + 9, min(460, r.width() - 100), 22)
            self._box(p, ur, "field", "line", 11)
            self._text(p, ur.adjusted(12, 0, -8, 0), url, 11, False, "muted")
        p.setPen(QtGui.QPen(_c("line"), 1))
        p.drawLine(QPointF(r.left(), bar.bottom()), QPointF(r.right(), bar.bottom()))
        body = QRectF(r.left() + 28, bar.bottom() + 18, r.width() - 56, r.height() - 40 - 36)
        self._text(p, QRectF(body.left(), body.top(), body.width(), 30), title, 19, True)
        return QRectF(body.left(), body.top() + 44, body.width(), body.height() - 44)

    def _cursor(self, p, target, start=None):
        """A cursor gliding to `target`, then a click ripple."""
        t = self.t
        start = start or QPointF(self.width() * 0.82, self.height() * 0.9)
        k = min(1.0, t / 0.55)
        k = 1 - (1 - k) ** 3                          # ease out
        pos = QPointF(start.x() + (target.x() - start.x()) * k, start.y() + (target.y() - start.y()) * k)
        if t > 0.55:                                  # click ripple
            rt = min(1.0, (t - 0.55) / 0.3)
            col = _c("accent", 0.45 * (1 - rt))
            p.setPen(QtGui.QPen(col, 3))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(target, 8 + 22 * rt, 8 + 22 * rt)
        path = QtGui.QPainterPath()
        x, y = pos.x(), pos.y()
        path.moveTo(x, y)
        path.lineTo(x, y + 20)
        path.lineTo(x + 5, y + 15)
        path.lineTo(x + 9, y + 23)
        path.lineTo(x + 12, y + 21)
        path.lineTo(x + 8, y + 14)
        path.lineTo(x + 14, y + 14)
        path.closeSubpath()
        p.setPen(QtGui.QPen(QtGui.QColor("#111111"), 1.2))
        p.setBrush(QtGui.QColor("#ffffff"))
        p.drawPath(path)

    # ---- the steps
    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        getattr(self, "_draw_" + self.kind)(p)

    def _draw_start(self, p):
        c = self._window(p, "Download your information", "accountscenter.instagram.com/info_and_permissions/dyi")
        self._text(p, QRectF(c.left(), c.top(), c.width(), 40),
                   "Download a copy of the information you've shared with Instagram.", 13, False, "muted")
        b = QRectF(c.left(), c.top() + 56, min(360, c.width()), 52)
        self._row(p, b, "Download or transfer information", chosen=self.t > 0.55)
        self._cursor(p, QPointF(b.left() + 220, b.center().y()))

    def _draw_some(self, p):
        c = self._window(p, "How much information do you want?")
        w = min(520, c.width())
        a = QRectF(c.left(), c.top(), w, 52)
        b = QRectF(c.left(), c.top() + 66, w, 52)
        self._row(p, a, "All available information", tag="Not this one")
        self._row(p, b, "Some of your information", chosen=self.t > 0.55)
        self._cursor(p, QPointF(b.left() + 200, b.center().y()))

    def _draw_tick(self, p):
        c = self._window(p, "Select information")
        w = min(520, c.width())
        rows = ["Messages", "Likes", "Comments", "Followers and following", "Posts", "Stories"]
        target = None
        for i, name in enumerate(rows):
            r = QRectF(c.left(), c.top() + i * 46, w, 38)
            chosen = name == "Followers and following"
            self._row(p, r, name, chosen=chosen, check=chosen and self.t > 0.55)
            if chosen:
                target = QPointF(r.left() + 23, r.center().y())
        self._cursor(p, target)

    def _draw_form(self, p):
        c = self._window(p, "Choose file options")
        w = min(520, c.width())
        rows = [("Destination", "Download to device"), ("Date range", "All time"), ("Format", "JSON"),
                ("Media quality", "Medium")]
        for i, (k, v) in enumerate(rows):
            r = QRectF(c.left(), c.top() + i * 48, w, 40)
            chosen = k == "Format"
            self._box(p, r, "field", "accent" if chosen else "line2", 10, 2 if chosen else 1)
            self._text(p, r.adjusted(14, 0, 0, 0), k, 13, False, "muted")
            self._text(p, r.adjusted(0, 0, -14, 0), v, 13, True, "text", Qt.AlignRight | Qt.AlignVCenter)
        b = QRectF(c.left() + w - 150, c.top() + 4 * 48 + 10, 150, 40)
        self._button(p, b, "Create files")
        self._cursor(p, b.center())

    def _draw_email(self, p):
        c = self._window(p, "Your Instagram information is ready")
        self._text(p, QRectF(c.left(), c.top(), c.width(), 40),
                   "The file you asked for is ready to download. It's available for a few days.", 13, False,
                   "muted")
        b = QRectF(c.left(), c.top() + 56, 150, 42)
        self._button(p, b, "Download")
        if self.t > 0.7:                              # the zip appears
            z = QRectF(c.left(), c.top() + 120, min(430, c.width()), 46)
            self._box(p, z, "field", "line2", 10)
            p.drawPixmap(int(z.left() + 12), int(z.center().y() - 10), theme.glyph_pixmap("download", P["accent"], 20))
            self._text(p, z.adjusted(44, 0, 0, 0), "instagram-yourname-2026-…-xxxx.zip", 13, True)
        self._cursor(p, b.center())

    def _draw_found(self, p):
        r = QRectF(self.rect()).adjusted(8, 8, -8, -8)
        self._box(p, r, "card", "line2", 14)
        mid = r.center()
        z = QRectF(mid.x() - 250, mid.y() - 40, 190, 80)
        a = QRectF(mid.x() + 60, mid.y() - 40, 190, 80)
        self._box(p, z, "field", "line2", 14)
        p.drawPixmap(int(z.left() + 14), int(z.center().y() - 12), theme.glyph_pixmap("folder", P["accent"], 24))
        self._text(p, z.adjusted(50, 0, -8, 0), "Downloads\ninstagram-….zip", 12, True)
        self._box(p, a, "accent_soft", "accent", 14, 2)
        self._text(p, a, "SlowUnfollow", 15, True, "text", Qt.AlignCenter)
        k = min(1.0, self.t / 0.6)
        x0, x1 = z.right() + 8, a.left() - 8
        x = x0 + (x1 - x0) * k
        p.setPen(QtGui.QPen(_c("accent"), 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(x0, mid.y()), QPointF(x, mid.y()))
        if k >= 1:
            p.drawLine(QPointF(x1 - 10, mid.y() - 8), QPointF(x1, mid.y()))
            p.drawLine(QPointF(x1 - 10, mid.y() + 8), QPointF(x1, mid.y()))
            d = 34
            cr = QRectF(a.right() - d / 2, a.top() - d / 2, d, d)
            p.setPen(Qt.NoPen)
            p.setBrush(_c(TONES["green"]))
            p.drawEllipse(cr)
            p.setPen(QtGui.QPen(QtGui.QColor("#ffffff"), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline([QPointF(cr.left() + 9, cr.center().y()), QPointF(cr.left() + 15, cr.bottom() - 10),
                            QPointF(cr.right() - 8, cr.top() + 10)])


class DownloadGuide(QtWidgets.QFrame):
    """The player: the drawing, a caption, and ◀ ❚❚ ▶ with step dots. Plays by itself."""

    def __init__(self, autoplay=True):
        super().__init__()
        self.setObjectName("card")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 14)
        lay.setSpacing(10)
        self.stage = Stage()
        lay.addWidget(self.stage, 1)
        self.caption = label("", wrap=True)
        self.caption.setMinimumHeight(40)
        lay.addWidget(self.caption)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        self.step_l = label("", "small")
        row.addWidget(self.step_l)
        row.addStretch(1)
        self.dots = []
        for i in range(len(STEPS)):
            d = QtWidgets.QPushButton("")
            d.setObjectName("chip")
            d.setCheckable(True)
            d.setFixedSize(26, 12)
            d.setCursor(Qt.PointingHandCursor)
            d.clicked.connect(lambda _=False, k=i: self.go(k))
            self.dots.append(d)
            row.addWidget(d)
        row.addStretch(1)
        self.prev_b = button("Back", None, lambda: self.go(self.i - 1))
        self.play_b = button("Pause", None, self.toggle)
        self.next_b = button("Next", "primary", lambda: self.go(0 if self.i == len(STEPS) - 1 else self.i + 1))
        for b in (self.prev_b, self.play_b, self.next_b):
            row.addWidget(b)
        lay.addLayout(row)
        self.anim = QtCore.QVariantAnimation(self)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(int(SLIDE_MS * 0.6))
        self.anim.valueChanged.connect(self._tick)
        self.timer = QtCore.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda: self.go((self.i + 1) % len(STEPS)))
        self.playing = autoplay
        self.i = -1
        self.go(0)

    def _tick(self, v):
        self.stage.t = float(v)
        self.stage.update()

    def go(self, i):
        i = max(0, min(len(STEPS) - 1, i))
        self.i = i
        text, kind = STEPS[i]
        self.stage.kind = kind
        self.caption.setText(text)
        self.step_l.setText(f"Step {i + 1} of {len(STEPS)}")
        for k, d in enumerate(self.dots):
            d.setChecked(k == i)
        self.prev_b.setEnabled(i > 0)
        self.next_b.setText("Next" if i < len(STEPS) - 1 else "Again")
        self.anim.stop()
        self.anim.start()
        self.timer.stop()
        if self.playing:
            self.timer.start(SLIDE_MS)

    def toggle(self):
        self.playing = not self.playing
        self.play_b.setText("Pause" if self.playing else "Play")
        if self.playing:
            self.go(self.i + 1 if self.i < len(STEPS) - 1 else 0)
        else:
            self.timer.stop()

    def show_end(self):
        """For screenshots: the current step fully drawn."""
        self.anim.stop()
        self._tick(1.0)

    def hideEvent(self, e):                          # not seen: don't animate
        self.timer.stop()
        self.anim.stop()
        super().hideEvent(e)

    def showEvent(self, e):
        super().showEvent(e)
        if self.playing:
            self.go(self.i)


class VideoCard(QtWidgets.QFrame):
    """A big, friendly "watch the video" tile. Opens the video in your browser (no player inside the
    app: nothing from YouTube loads unless you click)."""
    clicked = QtCore.Signal()

    def __init__(self, title="Watch how it's done", sub="A short video · opens on YouTube"):
        super().__init__()
        self.title, self.sub = title, sub
        self.hover = False
        self.setMinimumSize(300, 190)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self.setToolTip(VIDEO_URL)

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            from .pages import open_url
            open_url(VIDEO_URL)
            self.clicked.emit()

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        g = QtGui.QLinearGradient(r.topLeft(), r.bottomRight())
        a, b = QtGui.QColor(P["accent"]), QtGui.QColor(P["series"][1])
        g.setColorAt(0, a)
        g.setColorAt(1, b)
        p.setPen(Qt.NoPen)
        p.setBrush(g)
        p.drawRoundedRect(r, 18, 18)
        shade = QtGui.QColor(0, 0, 0, 40 if self.hover else 70)
        p.setBrush(shade)
        p.drawRoundedRect(r, 18, 18)
        d = 64 if self.hover else 58
        c = QRectF(r.center().x() - d / 2, r.center().y() - d / 2 - 14, d, d)
        p.setBrush(QtGui.QColor(255, 255, 255, 235))
        p.drawEllipse(c)
        tri = QtGui.QPolygonF([QPointF(c.left() + d * 0.40, c.top() + d * 0.30),
                               QPointF(c.left() + d * 0.40, c.bottom() - d * 0.30),
                               QPointF(c.right() - d * 0.26, c.center().y())])
        p.setBrush(QtGui.QColor(P["accent"]))
        p.drawPolygon(tri)
        f = QtGui.QFont(self.font())
        f.setPixelSize(16)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QtGui.QColor("#ffffff"))
        p.drawText(QRectF(r.left(), c.bottom() + 12, r.width(), 24), Qt.AlignCenter, self.title)
        f.setPixelSize(12)
        f.setBold(False)
        p.setFont(f)
        p.setPen(QtGui.QColor(255, 255, 255, 210))
        p.drawText(QRectF(r.left(), c.bottom() + 36, r.width(), 20), Qt.AlignCenter, self.sub)


class GuideDialog(QtWidgets.QDialog):
    """The same walkthrough in its own window (from Home's "Get fresh lists")."""

    def __init__(self, parent, open_page):
        super().__init__(parent)
        self.setWindowTitle("How to get your follower list")
        self.resize(760, 560)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 20)
        lay.setSpacing(12)
        lay.addWidget(DownloadGuide(), 1)
        row = QtWidgets.QHBoxLayout()
        from .pages import open_url as _open
        row.addWidget(button("Watch the video", "link", lambda: _open(VIDEO_URL)))
        row.addStretch(1)
        row.addWidget(button("Close", None, self.accept))
        row.addWidget(button("Open Instagram's download page", "primary", lambda: (open_page(), self.accept())))
        lay.addLayout(row)

    def showEvent(self, e):
        super().showEvent(e)
        from . import winframe
        winframe.style(self, hide_title=False)
