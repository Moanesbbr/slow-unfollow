"""Memories: your own stories and posts, read straight from the full download's zip (nothing is
copied unless you save it). Year chips, kind / photo-video / order filters, an On this day banner,
a grid that fills the page, a full-window viewer with a video player, save all to a folder.

Smooth scrolling: thumbnails are made in a background thread (media_view.ThumbLoader), only for
what's on screen, and only the latest few hundred stay in memory."""

from __future__ import annotations

import os
from collections import Counter, OrderedDict
from datetime import datetime

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from .. import memories
from ..words import plural
from . import theme
from .media_view import Lightbox, ThumbLoader
from .theme import P
from .unlock import UnlockCard
from .widgets import IconChip, RowsModel, Segmented, ask, button, card, label, series

TILE = 180                                          # the grid's target tile width (it stretches to fill a row)
THUMB = 210                                         # thumbnails are made this big, times the screen's scale
CACHE = 150                                         # thumbnails kept: ~26 MB at 100 % scale, ~60 MB at 150 %
KINDS = [("", "All"), ("story", "Stories"), ("post", "Posts"), ("reel", "Reels"), ("archived", "Archived")]
TYPES = [("", "All"), ("photo", "Photos"), ("video", "Videos")]
ORDER = [("new", "Newest"), ("old", "Oldest")]

class MediaModel(QtCore.QAbstractListModel):
    def __init__(self, loader, parent=None):
        super().__init__(parent)
        self.loader = loader
        self.items = []
        self.cache = OrderedDict()                   # row -> QPixmap, or False when there's no picture
        self.asked = set()
        loader.ready.connect(self._ready)

    def set_items(self, items):
        self.beginResetModel()
        self.loader.reset()
        self.items = items
        self.cache.clear()
        self.asked.clear()
        self.endResetModel()

    def rowCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else len(self.items)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        m = self.items[index.row()]
        if role == Qt.UserRole:
            return m
        if role == Qt.DecorationRole:
            i = index.row()
            pm = self.cache.get(i)
            if pm is not None:
                self.cache.move_to_end(i)
                return pm or None
            if not m["video"] and i not in self.asked:
                self.asked.add(i)
                self.loader.want(i, m)
            return None
        if role == Qt.ToolTipRole:
            return f"{memories.KIND_WORDS.get(m['kind'], m['kind'])} · " + (
                f"{datetime.fromtimestamp(m['ts']):%d %b %Y, %H:%M}" if m["ts"] else "no date")
        return None

    def _ready(self, gen, row, img):
        if gen != self.loader.gen or row >= len(self.items):
            return
        self.cache[row] = QtGui.QPixmap.fromImage(img) if not img.isNull() else False
        while len(self.cache) > CACHE:
            old, _ = self.cache.popitem(last=False)
            self.asked.discard(old)                  # scrolled back: ask again
        ix = self.index(row)
        self.dataChanged.emit(ix, ix, [Qt.DecorationRole])


class TileDelegate(QtWidgets.QStyledItemDelegate):
    def sizeHint(self, option, index):
        g = option.widget.gridSize() if option.widget is not None else QtCore.QSize()
        return g if g.isValid() else QtCore.QSize(TILE, TILE)

    def paint(self, p, option, index):
        m = index.data(Qt.UserRole)
        r = QtCore.QRectF(option.rect).adjusted(4, 4, -4, -4)
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        path = QtGui.QPainterPath()
        path.addRoundedRect(r, 14, 14)
        p.setClipPath(path)
        pm = index.data(Qt.DecorationRole)
        if pm:
            p.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
            p.drawPixmap(r, pm, QtCore.QRectF(pm.rect()))
        else:                                        # videos and pictures still loading: a soft gradient
            g = QtGui.QLinearGradient(r.topLeft(), r.bottomRight())
            c = QtGui.QColor(series(hash(m["uri"]) % 6))
            c1, c2 = QtGui.QColor(c), QtGui.QColor(c)
            c1.setAlphaF(0.30 if m["video"] else 0.10)
            c2.setAlphaF(0.10 if m["video"] else 0.04)
            g.setColorAt(0, c1)
            g.setColorAt(1, c2)
            p.fillRect(r, QtGui.QColor(P["field"]))
            p.fillRect(r, g)
        if m["video"]:
            d = 40
            cr = QtCore.QRectF(r.center().x() - d / 2, r.center().y() - d / 2, d, d)
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(0, 0, 0, 120))
            p.drawEllipse(cr)
            gp = theme.glyph_cached("play", "#ffffff", 18)
            p.drawPixmap(int(cr.center().x() - 8), int(cr.center().y() - 9), gp)
        if m["ts"]:
            f = p.font()
            f.setPixelSize(11)
            f.setBold(True)
            p.setFont(f)
            text = datetime.fromtimestamp(m["ts"]).strftime("%d %b %Y")
            w = QtGui.QFontMetrics(f).horizontalAdvance(text) + 14
            pill = QtCore.QRectF(r.left() + 8, r.bottom() - 28, w, 20)
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(0, 0, 0, 140))
            p.drawRoundedRect(pill, 10, 10)
            p.setPen(QtGui.QColor("#ffffff"))
            p.drawText(pill, Qt.AlignCenter, text)
        p.restore()
        if option.state & QtWidgets.QStyle.State_MouseOver:
            p.save()
            p.setRenderHint(QtGui.QPainter.Antialiasing)
            p.setPen(QtGui.QPen(QtGui.QColor(P["accent"]), 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(r, 14, 14)
            p.restore()


class MediaGrid(QtWidgets.QListView):
    """Square tiles that stretch to fill each row exactly."""

    def __init__(self, model):
        super().__init__()
        self.setObjectName("grid")
        self.setModel(model)
        self.setItemDelegate(TileDelegate(self))
        self.setViewMode(QtWidgets.QListView.IconMode)
        self.setResizeMode(QtWidgets.QListView.Adjust)
        self.setMovement(QtWidgets.QListView.Static)
        self.setUniformItemSizes(True)
        self.setSpacing(0)
        self.setMouseTracking(True)
        self.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(40)
        self.viewport().setCursor(Qt.PointingHandCursor)

    def resizeEvent(self, e):
        w = self.viewport().width() - 2
        cols = max(2, w // TILE)
        side = max(80, w // cols)
        if self.gridSize().width() != side:
            self.setGridSize(QtCore.QSize(side, side))
        super().resizeEvent(e)


class SavedModel(RowsModel):
    def tip(self, row):
        return row[2]


class SavedDelegate(QtWidgets.QStyledItemDelegate):
    """A saved post: avatar initial, @owner, the start of its caption, when you saved it."""

    def sizeHint(self, option, index):
        return QtCore.QSize(1, 60)

    def paint(self, p, option, index):
        from .people_list import avatar_color
        ts, owner, url, caption = index.data(Qt.UserRole)
        r = option.rect
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        if option.state & QtWidgets.QStyle.State_MouseOver:
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(P["hover"]))
            p.drawRoundedRect(QtCore.QRectF(r).adjusted(0, 2, 0, -2), 10, 10)
        d = 38
        av = QtCore.QRectF(r.left() + 10, r.center().y() - d / 2, d, d)
        col = QtGui.QColor(avatar_color(owner or "?"))
        bg = QtGui.QColor(col)
        bg.setAlphaF(0.22)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawEllipse(av)
        f = p.font()
        f.setPixelSize(14)
        f.setBold(True)
        p.setFont(f)
        p.setPen(col)
        p.drawText(av, Qt.AlignCenter, ((owner or "?").lstrip("_.") or "?")[0].upper())
        tx = int(av.right()) + 12
        tw = r.width() - (tx - r.left()) - 130
        f.setPixelSize(13)
        p.setFont(f)
        p.setPen(QtGui.QColor(P["text"]))
        p.drawText(QtCore.QRect(tx, r.top() + 10, tw, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   "@" + owner if owner else "A saved post")
        f.setBold(False)
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(QtGui.QColor(P["muted"]))
        line = (caption or "No caption").replace("\n", " ")
        p.drawText(QtCore.QRect(tx, r.top() + 30, tw, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   QtGui.QFontMetrics(f).elidedText(line, Qt.ElideRight, tw))
        p.drawText(QtCore.QRect(r.right() - 120, r.top(), 104, r.height()), Qt.AlignRight | Qt.AlignVCenter,
                   ("Saved " + datetime.fromtimestamp(ts).strftime("%d %b %Y")) if ts else "")
        p.restore()


class MemoriesPage(QtWidgets.QWidget):
    def __init__(self, ctx, go):
        super().__init__()
        self.ctx, self.go = ctx, go
        self.setObjectName("root")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.source = memories.Source(ctx.activity)
        self._act_id = id(ctx.activity)
        self.loader = ThumbLoader(ctx.activity, THUMB)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 20)
        lay.setSpacing(14)

        head = QtWidgets.QHBoxLayout()
        text = QtWidgets.QVBoxLayout()
        text.setSpacing(4)
        text.addWidget(label("Memories", "h1"))
        self.sub = label("", "muted", wrap=True)
        text.addWidget(self.sub)
        head.addLayout(text, 1)
        self.view_pick = Segmented([("mine", "Your stories and posts"), ("saved", "Saved posts")])
        self.view_pick.set_value("mine")
        self.view_pick.changed.connect(self.set_view)
        head.addWidget(self.view_pick, 0, Qt.AlignVCenter)
        self.save_b = button("Save these to a folder…", "primary", self.save_all)
        head.addWidget(self.save_b, 0, Qt.AlignVCenter)
        lay.addLayout(head)

        self.unlock = UnlockCard(ctx, "Your stories, posts and reels are inside the full download. SlowUnfollow "
                                      "shows them from the zip itself.")
        self.unlock.unlocked.connect(self.refresh)
        lay.addWidget(self.unlock)

        self.body = QtWidgets.QWidget()
        bl = QtWidgets.QVBoxLayout(self.body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(12)
        # on this day: one slim line, opens the viewer
        self.banner, ban = card(spacing=0)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(IconChip("calendar", 1, 36))
        bt = QtWidgets.QVBoxLayout()
        bt.setSpacing(0)
        self.banner_title = label("", "bannerTitle")
        self.banner_text = label("", "muted")
        bt.addWidget(self.banner_title)
        bt.addWidget(self.banner_text)
        row.addLayout(bt, 1)
        row.addWidget(button("View", "primary", self.view_otd), 0, Qt.AlignVCenter)
        ban.addLayout(row)
        bl.addWidget(self.banner)

        # filters
        self.years_bar = QtWidgets.QWidget()
        self.years_lay = QtWidgets.QHBoxLayout(self.years_bar)
        self.years_lay.setContentsMargins(0, 0, 0, 0)
        self.years_lay.setSpacing(6)
        ys = QtWidgets.QScrollArea()
        ys.setWidget(self.years_bar)
        ys.setWidgetResizable(True)
        ys.setFrameShape(QtWidgets.QFrame.NoFrame)
        ys.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        ys.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        ys.setFixedHeight(40)
        ys.viewport().setAutoFillBackground(False)
        self.years_bar.setAutoFillBackground(False)
        bl.addWidget(ys)
        self.year_group = QtWidgets.QButtonGroup(self)
        self.year_group.setExclusive(True)
        self.year = None

        bar = QtWidgets.QHBoxLayout()
        bar.setSpacing(10)
        self.kind = Segmented(KINDS)
        self.kind.set_value("")
        self.kind.changed.connect(lambda _: self.fill())
        self.type = Segmented(TYPES)
        self.type.set_value("")
        self.type.changed.connect(lambda _: self.fill())
        self.order = Segmented(ORDER)
        self.order.set_value("new")
        self.order.changed.connect(lambda _: self.fill())
        bar.addWidget(self.kind)
        bar.addWidget(self.type)
        bar.addWidget(self.order)
        bar.addStretch(1)
        self.where = label("", "small")
        self.count = label("", "muted")
        bar.addWidget(self.where)
        bar.addWidget(self.count)
        bl.addLayout(bar)

        self.model = MediaModel(self.loader, self)
        self.grid = MediaGrid(self.model)
        self.grid.clicked.connect(self.view)
        self.grid.verticalScrollBar().valueChanged.connect(self._where)
        bl.addWidget(self.grid, 1)
        lay.addWidget(self.body, 1)

        # saved posts: others' posts you saved (the download has the link, not the picture)
        self.saved_box = QtWidgets.QWidget()
        sl = QtWidgets.QVBoxLayout(self.saved_box)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(10)
        srow = QtWidgets.QHBoxLayout()
        self.saved_find = QtWidgets.QLineEdit()
        self.saved_find.setPlaceholderText("Search by account or caption")
        self.saved_find.setClearButtonEnabled(True)
        self.saved_find.textChanged.connect(self.fill_saved)
        srow.addWidget(self.saved_find, 1)
        self.saved_count = label("", "muted")
        srow.addWidget(self.saved_count)
        sl.addLayout(srow)
        sl.addWidget(label("Posts you saved, newest first. The download has their link, not the picture: click one "
                           "to open it on Instagram.", "small", wrap=True))
        self.saved_list = QtWidgets.QListView()
        self.saved_list.setObjectName("convos")
        self.saved_model = SavedModel()
        self.saved_list.setModel(self.saved_model)
        self.saved_list.setItemDelegate(SavedDelegate(self.saved_list))
        self.saved_list.setUniformItemSizes(True)
        self.saved_list.setMouseTracking(True)
        self.saved_list.viewport().setCursor(Qt.PointingHandCursor)
        self.saved_list.clicked.connect(lambda ix: ix.data(Qt.UserRole)[2] and QtGui.QDesktopServices.openUrl(
            QtCore.QUrl(ix.data(Qt.UserRole)[2])))
        sl.addWidget(self.saved_list, 1)
        lay.addWidget(self.saved_box, 1)
        self.saved_box.hide()
        self.all = []
        self.otd = []

    # ---- data
    def refresh(self):
        act = self.ctx.activity
        if id(act) != self._act_id:                  # read again: new zip paths
            self.source.close()
            self.source.paths = list((act or {}).get("sources") or [])
            self.loader.reset(act)
            self._act_id = id(act)
        missing = bool(act) and self.source.missing()
        self.unlock.setVisible(not act or missing)
        self.body.setVisible(bool(act) and not missing and self.view_pick.value() != "saved")
        self.saved_box.setVisible(bool(act) and not missing and self.view_pick.value() == "saved")
        self.save_b.setVisible(bool(act) and not missing and self.view_pick.value() != "saved")
        self.view_pick.setVisible(bool(act) and not missing)
        if not act or missing:
            self.unlock.refresh()
            self.sub.setText("Your download was moved or deleted since it was read: read it again to see your "
                             "memories." if missing else
                             "Your stories and posts, straight from your download. Nothing is copied unless you "
                             "save it.")
            return
        self.loader.px = int(THUMB * min(2.0, self.devicePixelRatioF() or 1.0))
        n_saved = len(act.get("saved") or [])
        self.view_pick.buttons["saved"].setText(f"Saved posts · {n_saved:,}")
        self.view_pick.setVisible(bool(n_saved))
        if self.view_pick.value() == "saved":
            self.set_view("saved")
            return
        if self.all and self._act_seen == id(act):
            return                                   # nothing changed: keep the scroll position
        self._act_seen = id(act)
        self.all = memories.items(act)
        n_st = sum(m["kind"] == "story" for m in self.all)
        self.sub.setText(f"{n_st:,} stories and {len(self.all) - n_st:,} posts, straight from your download. "
                         f"Nothing is copied unless you save it.")
        otd = memories.on_this_day(self.all)
        week = not otd
        if week:
            otd = memories.on_this_day(self.all, days=3)
        self.otd = otd
        self.banner.setVisible(bool(otd))
        if otd:
            years = sorted({datetime.fromtimestamp(m["ts"]).year for m in otd}, reverse=True)
            self.banner_title.setText("This week, in other years" if week else "On this day")
            self.banner_text.setText(f"{len(otd)} {plural(len(otd), 'memory', 'memories')} from "
                                     + ", ".join(map(str, years[:6])) + ("…" if len(years) > 6 else ""))
        self._fill_years()
        self.fill()

    _act_seen = None

    def _fill_years(self):
        for b in self.year_group.buttons():
            self.year_group.removeButton(b)
            b.deleteLater()
        while self.years_lay.count():
            self.years_lay.takeAt(0)
        counts = memories.years(self.all)
        for key, text in [(None, f"All years · {len(self.all):,}")] + [
                (y, f"{y} · {counts[y]:,}") for y in sorted(counts, reverse=True)]:
            b = QtWidgets.QPushButton(text)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.setChecked(key == self.year)
            b.clicked.connect(lambda _=False, k=key: self._pick_year(k))
            self.year_group.addButton(b)
            self.years_lay.addWidget(b)
        self.years_lay.addStretch(1)

    def set_view(self, key):
        saved = key == "saved"
        ok = bool(self.ctx.activity) and not self.source.missing()
        self.body.setVisible(ok and not saved)
        self.saved_box.setVisible(ok and saved)
        self.save_b.setVisible(ok and not saved)
        if saved:
            self.fill_saved()

    def fill_saved(self):
        q = self.saved_find.text().strip().lower()
        rows = [tuple(r) for r in (self.ctx.activity or {}).get("saved") or []]
        if q:
            rows = [r for r in rows if q in r[1] or q in r[3].lower()]
        self.saved_model.set_rows(rows)
        self.saved_count.setText(f"{len(rows):,} saved {plural(len(rows), 'post')}")

    def _pick_year(self, y):
        self.year = y
        self.fill()

    def shown(self):
        items = memories.pick(self.all, self.year, self.kind.value() or None)
        t = self.type.value()
        if t:
            items = [m for m in items if m["video"] == (t == "video")]
        if self.kind.value() == "post":              # pick() counts archived posts as posts; here they have their own chip
            items = [m for m in items if m["kind"] == "post"]
        return items if self.order.value() == "old" else list(reversed(items))

    def fill(self):
        items = self.shown()
        self.model.set_items(items)
        self.grid.scrollToTop()
        c = Counter(m["video"] for m in items)
        self.count.setText(f"{len(items):,}  ·  {c[False]:,} photos, {c[True]:,} videos" if items else "Nothing here")
        self.save_b.setEnabled(bool(items))
        self._where()

    def _where(self, *_):
        ix = self.grid.indexAt(QtCore.QPoint(8, 8))
        m = ix.data(Qt.UserRole) if ix.isValid() else None
        self.where.setText(f"{datetime.fromtimestamp(m['ts']):%B %Y}  ·" if m and m["ts"] else "")

    def release(self):
        """Let go of the zip (the page is being freed)."""
        self.loader.stop()
        self.source.close()

    def busy(self):
        """True while thumbnails are still being made (the preview waits for them)."""
        return self.loader.pending() > 0

    # ---- viewer and saving
    def view(self, ix):
        if ix.isValid():
            Lightbox(self.window(), self.source, self.model.items, ix.row(), self._title)

    def view_otd(self):
        if self.otd:
            Lightbox(self.window(), self.source, self.otd, 0, self._title)

    @staticmethod
    def _title(m):
        return memories.KIND_WORDS.get(m["kind"], "Memory") + (" · video" if m["video"] else "")

    def save_all(self):
        items = self.shown()
        if not items:
            return
        size = self.source.total_size(items) / 1e6
        what = str(self.year) if self.year else "all years"
        if ask(self, f"Save {len(items):,} memories?", f"From {what}, about {size:,.0f} MB, into a folder by year "
               f"with dates in the file names. Files already there are skipped.",
               [("go", "Choose a folder", "primary"), ("cancel", "Cancel", None)], icon="folder", color=2) != "go":
            return
        folder = QtWidgets.QFileDialog.getExistingDirectory(self, "Save memories into",
                                                            os.path.expanduser("~/Pictures"))
        if not folder:
            return
        dlg = QtWidgets.QProgressDialog("Saving your memories…", "Stop", 0, len(items), self)
        dlg.setWindowTitle("SlowUnfollow")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(300)

        def progress(done, total):
            dlg.setValue(done)
            QtWidgets.QApplication.processEvents()
            return not dlg.wasCanceled()

        saved, skipped, failed = self.source.save_all(items, folder, progress)
        dlg.close()
        bits = [f"{saved:,} saved"] + ([f"{skipped:,} were already there"] if skipped else []) + \
               ([f"{failed:,} couldn't be saved"] if failed else [])
        if ask(self, "Done", " · ".join(bits), [("open", "Open the folder", "primary"), ("ok", "OK", None)],
               icon="check", color=4) == "open":
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(folder))
