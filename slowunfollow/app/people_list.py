"""The people list used everywhere (People, the setup's Keep step, Home's recent actions):
rows with a coloured initial, @name, one grey detail line, a pill saying what happens, and a star
to keep someone. A search bar and filter chips on top. Painted by a delegate, so thousands of rows
stay smooth.

A row is a dict: {"u", "sub", "pill", "tone", "cat", "star", "can_star"}
    tone: a chart colour index (theme.P["series"]) or a theme key ('muted', 'red', ...)
    cat:  the filter chip it belongs to
"""

from __future__ import annotations

import zlib

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from . import theme
from .theme import P
from .widgets import RowsModel

ROW_H = 58
ROLE = Qt.UserRole + 1


def tone_color(tone):
    if isinstance(tone, int):
        return QtGui.QColor(P["series"][tone % len(P["series"])])
    return QtGui.QColor(P["tones"].get(tone) or P.get(tone) or P["muted"])


def avatar_color(u):
    return QtGui.QColor(P["series"][zlib.crc32(u.encode()) % len(P["series"])])


class PeopleModel(RowsModel):
    ROW_ROLE = ROLE

    def set_rows(self, rows):
        super().set_rows(list(rows))

    def text(self, row):
        return f"@{row['u']}"

    def tip(self, row):
        return f"@{row['u']}: {row.get('sub', '')}\nDouble-click to open the profile in your browser"

    def update_row(self, u, **changes):
        for i, r in enumerate(self.rows):
            if r["u"] == u:
                r.update(changes)
                ix = self.index(i)
                self.dataChanged.emit(ix, ix)


class PeopleFilter(QtCore.QSortFilterProxyModel):
    def __init__(self):
        super().__init__()
        self.cat, self.text = "all", ""

    def set(self, cat=None, text=None):
        newer = hasattr(self, "beginFilterChange")         # Qt 6.10+: invalidateFilter() is deprecated
        if newer:
            self.beginFilterChange()
        if cat is not None:
            self.cat = cat
        if text is not None:
            self.text = text.strip().lstrip("@").lower()
        if newer:
            self.endFilterChange()
        else:
            self.invalidateFilter()

    def filterAcceptsRow(self, row, parent):
        r = self.sourceModel().rows[row]
        if self.cat != "all" and r.get("cat") != self.cat:
            return False
        return not self.text or self.text in r["u"] or self.text in (r.get("sub") or "").lower()


class PeopleDelegate(QtWidgets.QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QtCore.QSize(1, ROW_H)          # width: the view's own

    @staticmethod
    def star_rect(rect):
        return QtCore.QRect(rect.right() - 40, rect.top() + (ROW_H - 28) // 2, 28, 28)

    @staticmethod
    def name_font(base):
        f = QtGui.QFont(base)
        f.setPixelSize(13)
        f.setWeight(QtGui.QFont.DemiBold)
        return f

    @staticmethod
    def name_rect(rect, u, base_font):
        """The @name and the "open" icon after it: one click there opens the profile."""
        w = QtGui.QFontMetrics(PeopleDelegate.name_font(base_font)).horizontalAdvance(f"@{u}")
        return QtCore.QRect(rect.left() + 58, rect.top() + 8, min(w, rect.width() - 260) + 6 + 14 + 4, 22)

    def paint(self, p, option, index):
        r = index.data(ROLE)
        rect = option.rect
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        if option.state & QtWidgets.QStyle.State_MouseOver:
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(P["hover"]))
            p.drawRoundedRect(QtCore.QRectF(rect.adjusted(4, 2, -4, -2)), 10, 10)
        # avatar: a soft circle with the first letter
        col = avatar_color(r["u"])
        bg = QtGui.QColor(col)
        bg.setAlphaF(P["chip_alpha"] + 0.06)
        cx, cy = rect.left() + 30, rect.center().y()
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawEllipse(QtCore.QPointF(cx, cy + 0.5), 17, 17)
        f = QtGui.QFont(option.font)
        f.setPixelSize(14)
        f.setWeight(QtGui.QFont.DemiBold)
        p.setFont(f)
        p.setPen(col)
        letter = next((c for c in r["u"] if c.isalnum()), "?").upper()
        p.drawText(QtCore.QRectF(cx - 17, cy - 17, 34, 35), Qt.AlignCenter, letter)
        # right side: star, then the pill
        right = rect.right() - 8
        if r.get("can_star", True):
            sr = self.star_rect(rect)
            on = r.get("star")
            p.drawPixmap(sr.left() + 5, sr.top() + 5, theme.glyph_cached(
                "star_fill" if on else "star", P["tones"]["amber"] if on else P["faint"], 18))
            right = sr.left() - 6
        pill = r.get("pill") or ""
        if pill:
            pf = QtGui.QFont(option.font)
            pf.setPixelSize(11)
            pf.setWeight(QtGui.QFont.DemiBold)
            fm = QtGui.QFontMetrics(pf)
            pw = fm.horizontalAdvance(pill) + 20
            pr = QtCore.QRectF(right - pw, cy - 11, pw, 22)
            tc = tone_color(r.get("tone", "muted"))
            fill = QtGui.QColor(tc)
            fill.setAlphaF(P["chip_alpha"])
            p.setBrush(fill)
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(pr, 11, 11)
            p.setFont(pf)
            p.setPen(tc)
            p.drawText(pr, Qt.AlignCenter, pill)
            right = pr.left() - 10
        # name (a link to the profile: accent and underlined on hover, with an "open" icon) and detail
        x = rect.left() + 58
        w = max(40, right - x)
        on_link = getattr(self.parent(), "hover_link", None) == index.row()
        f = self.name_font(option.font)
        f.setUnderline(on_link)
        p.setFont(f)
        p.setPen(QtGui.QColor(P["accent"] if on_link else P["text"]))
        fm = QtGui.QFontMetrics(f)
        name = fm.elidedText(f"@{r['u']}", Qt.ElideRight, int(w - 24))
        p.drawText(QtCore.QRectF(x, rect.top() + 10, w, 18), Qt.AlignLeft | Qt.AlignVCenter, name)
        ix_ = x + fm.horizontalAdvance(name) + 6
        p.drawPixmap(int(ix_), rect.top() + 12, theme.glyph_cached("open", P["accent"] if on_link else P["faint"], 14))
        f.setPixelSize(12)
        f.setWeight(QtGui.QFont.Normal)
        f.setUnderline(False)                         # only the @name is the link
        p.setFont(f)
        p.setPen(QtGui.QColor(P["muted"]))
        fm = QtGui.QFontMetrics(f)
        p.drawText(QtCore.QRectF(x, rect.top() + 30, w, 17), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(r.get("sub") or "", Qt.ElideRight, int(w)))
        # hairline between rows
        p.setPen(QtGui.QPen(QtGui.QColor(P["line"]), 1))
        p.drawLine(x, rect.bottom(), rect.right() - 12, rect.bottom())
        p.restore()


class PeopleView(QtWidgets.QListView):
    """The list itself. Click the star to keep or un-keep; click the @name (or its "open" icon), or
    double-click the row, to open the profile on Instagram."""
    starToggled = QtCore.Signal(str, bool)

    def __init__(self, empty="Nobody here"):
        super().__init__()
        self.setObjectName("people")
        self.empty = empty
        self.hover_link = None                       # proxy row whose @name is under the mouse
        self.model_ = PeopleModel()
        self.proxy = PeopleFilter()
        self.proxy.setSourceModel(self.model_)
        self.setModel(self.proxy)
        self.setItemDelegate(PeopleDelegate(self))
        self.setMouseTracking(True)
        self.setUniformItemSizes(True)
        self.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(24)
        self.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.doubleClicked.connect(self._open)

    def set_rows(self, rows):
        self.model_.set_rows(rows)

    def _open(self, ix):
        r = ix.data(ROLE)
        if r:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(f"https://www.instagram.com/{r['u']}/"))

    def _hit(self, pos):
        """(row dict, "star" | "link" | None) under `pos`."""
        ix = self.indexAt(pos)
        if not ix.isValid():
            return None, None, ix
        r = ix.data(ROLE) or {}
        rect = self.visualRect(ix)
        if r.get("can_star", True) and PeopleDelegate.star_rect(rect).contains(pos):
            return r, "star", ix
        if r.get("u") and PeopleDelegate.name_rect(rect, r["u"], self.font()).contains(pos):
            return r, "link", ix
        return r, None, ix

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            r, part, ix = self._hit(e.position().toPoint())
            if part == "star":
                self.starToggled.emit(r["u"], not r.get("star"))
                return
            if part == "link":
                self._open(ix)
                return
        super().mouseReleaseEvent(e)

    def mouseMoveEvent(self, e):
        r, part, ix = self._hit(e.position().toPoint())
        self.viewport().setCursor(Qt.PointingHandCursor if part else Qt.ArrowCursor)
        link = ix.row() if part == "link" else None
        if link != self.hover_link:
            self.hover_link = link
            self.viewport().update()
        super().mouseMoveEvent(e)

    def leaveEvent(self, e):
        if self.hover_link is not None:
            self.hover_link = None
            self.viewport().update()
        super().leaveEvent(e)

    def viewportEvent(self, e):
        if e.type() == QtCore.QEvent.ToolTip:          # say what the star and the name do
            r, part, _ = self._hit(e.pos())
            if part == "star":
                QtWidgets.QToolTip.showText(e.globalPos(), "Starred: kept for good. Click to un-star." if r.get("star")
                                            else f"Star @{r['u']} to keep them: never unfollowed, removed or "
                                                 "cancelled, even mid-cleanup.", self)
            elif part == "link":
                QtWidgets.QToolTip.showText(e.globalPos(), f"Open @{r['u']}'s profile on Instagram", self)
            else:
                QtWidgets.QToolTip.hideText()
            return True
        return super().viewportEvent(e)

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.proxy.rowCount() == 0 and self.empty:
            p = QtGui.QPainter(self.viewport())
            p.setPen(QtGui.QColor(P["faint"]))
            p.drawText(self.viewport().rect(), Qt.AlignCenter, self.empty)


class PeopleList(QtWidgets.QWidget):
    """Search bar + filter chips + the list. chips: [(key, label)]; 'all' shows everyone."""
    starToggled = QtCore.Signal(str, bool)
    catChanged = QtCore.Signal(str)

    def __init__(self, chips=(("all", "All"),), empty="Nobody here", search=True):
        super().__init__()
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        self.search = QtWidgets.QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("Search people…")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(QtGui.QIcon(theme.glyph_pixmap("search", P["muted"], 16)),
                              QtWidgets.QLineEdit.LeadingPosition)
        self.search.textChanged.connect(lambda t: self.view.proxy.set(text=t))
        if search:
            lay.addWidget(self.search)
        self.chips = {}
        self.chip_names = dict(chips)
        if len(chips) > 1:
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(6)
            group = QtWidgets.QButtonGroup(self)
            for key, text in chips:
                b = QtWidgets.QPushButton(text)
                b.setObjectName("chip")
                b.setCheckable(True)
                b.setCursor(Qt.PointingHandCursor)
                b.clicked.connect(lambda _=False, k=key: self.select(k))
                group.addButton(b)
                self.chips[key] = b
                row.addWidget(b)
            row.addStretch(1)
            lay.addLayout(row)
            next(iter(self.chips.values())).setChecked(True)
        # after a star: what it means and where the person went (they leave "Goes" for "Stays")
        self.notice = QtWidgets.QLabel()
        self.notice.setObjectName("starNotice")
        self.notice.setWordWrap(True)
        self.notice.setTextFormat(Qt.RichText)
        self.notice.linkActivated.connect(self.select)
        self.notice.hide()
        lay.addWidget(self.notice)
        self.notice_timer = QtCore.QTimer(self, singleShot=True, interval=10000)
        self.notice_timer.timeout.connect(self.notice.hide)
        self.view = PeopleView(empty)
        self.view.starToggled.connect(self.starToggled)
        self.view.starToggled.connect(self._star_notice)
        lay.addWidget(self.view, 1)
        if self.chips:                                  # the list opens on the first chip, whatever it is
            self.view.proxy.set(cat=next(iter(self.chips)))

    def set_rows(self, rows):
        self.view.set_rows(rows)
        counts = {}
        for r in rows:
            counts[r.get("cat")] = counts.get(r.get("cat"), 0) + 1
        sizes = {key: len(rows) if key == "all" else counts.get(key, 0) for key in self.chips}
        cur = next((k for k, b in self.chips.items() if b.isChecked()), None)
        if cur is not None and not sizes[cur] and "all" not in self.chips:
            first = next((k for k in self.chips if sizes[k]), None)   # never open on an empty chip
            if first:
                self.select(first)
        for key, b in self.chips.items():
            n = sizes[key]
            b.setText(f"{self.chip_names[key]}  {n:,}")
            b.setVisible(key == "all" or n > 0 or b.isChecked())

    def _star_notice(self, u, on):
        amber = P["tones"]["amber"]
        if on:
            where = (f" They're under <a href='kept' style='color:{P['accent']}'>Stays</a> now."
                     if "kept" in self.chips else "")
            text = (f"<span style='color:{amber}'>★</span> <b>@{u} is starred:</b> SlowUnfollow will never "
                    f"unfollow, remove or cancel them, even mid-cleanup.{where}")
        else:
            text = f"<b>@{u} is no longer starred:</b> your other choices decide about them again."
        self.notice.setText(text)
        self.notice.show()
        self.notice_timer.start()

    def select(self, key):
        if key in self.chips:
            self.chips[key].setChecked(True)
            self.view.proxy.set(cat=key)
            self.catChanged.emit(key)
