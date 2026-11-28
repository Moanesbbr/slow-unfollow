"""A ranked list of people: rank, avatar initial, @name, a line of detail, the number with a bar
scaled to the top one, and a chevron. Clicking a row emits picked(username)."""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from .people_list import avatar_color
from .theme import P
from .widgets import RowsModel, series

ROW_H = 58


class RankModel(RowsModel):
    """Rows: [{u, sub, n, unit, tip}]; `top` is the biggest n (the bars' full length)."""

    def __init__(self):
        super().__init__()
        self.top = 1

    def set_rows(self, rows):
        self.top = max([r["n"] for r in rows] + [1])
        super().set_rows(rows)

    def tip(self, row):
        return row.get("tip")


class RankDelegate(QtWidgets.QStyledItemDelegate):
    def __init__(self, view, color):
        super().__init__(view)
        self.view, self.color = view, color

    def sizeHint(self, option, index):
        return QtCore.QSize(1, ROW_H)

    def paint(self, p, option, index):
        r = index.data(Qt.UserRole)
        rect = option.rect
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        if option.state & QtWidgets.QStyle.State_MouseOver:
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(P["hover"]))
            p.drawRoundedRect(QtCore.QRectF(rect).adjusted(0, 2, 0, -2), 10, 10)
        f = p.font()
        f.setPixelSize(12)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QtGui.QColor(P["faint"]))
        p.drawText(QtCore.QRect(rect.left() + 6, rect.top(), 22, rect.height()), Qt.AlignVCenter | Qt.AlignRight,
                   str(index.row() + 1))
        # avatar
        d = 34
        av = QtCore.QRectF(rect.left() + 38, rect.center().y() - d / 2, d, d)
        col = QtGui.QColor(avatar_color(r["u"]))
        bg = QtGui.QColor(col)
        bg.setAlphaF(0.22)
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawEllipse(av)
        f.setPixelSize(14)
        p.setFont(f)
        p.setPen(col)
        p.drawText(av, Qt.AlignCenter, (r["u"].lstrip("_.") or "?")[0].upper())
        # number + bar on the right
        right = rect.right() - 26
        bar_w = 110
        f.setPixelSize(14)
        p.setFont(f)
        p.setPen(QtGui.QColor(P["text"]))
        num = f"{r['n']:,}"
        p.drawText(QtCore.QRect(right - bar_w, rect.top() + 9, bar_w, 20), Qt.AlignRight | Qt.AlignVCenter, num)
        track = QtCore.QRectF(right - bar_w, rect.top() + 34, bar_w, 6)
        p.setPen(Qt.NoPen)
        p.setBrush(QtGui.QColor(P["line"]))
        p.drawRoundedRect(track, 3, 3)
        top = max(1, self.view.model().top)
        fill = QtCore.QRectF(track.left(), track.top(), max(6.0, bar_w * r["n"] / top), 6)
        p.setBrush(QtGui.QColor(series(self.color)))
        p.drawRoundedRect(fill, 3, 3)
        # chevron
        p.setPen(QtGui.QPen(QtGui.QColor(P["faint"]), 1.6))
        cx, cy = rect.right() - 10, rect.center().y()
        p.drawLine(QtCore.QPointF(cx - 3, cy - 5), QtCore.QPointF(cx + 2, cy))
        p.drawLine(QtCore.QPointF(cx + 2, cy), QtCore.QPointF(cx - 3, cy + 5))
        # name and detail
        tx = int(av.right()) + 12
        tw = int(right - bar_w - 14 - tx)
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QtGui.QColor(P["text"]))
        fm = QtGui.QFontMetrics(f)
        p.drawText(QtCore.QRect(tx, rect.top() + 9, tw, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText("@" + r["u"], Qt.ElideRight, tw))
        f.setBold(False)
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(QtGui.QColor(P["muted"]))
        fm = QtGui.QFontMetrics(f)
        p.drawText(QtCore.QRect(tx, rect.top() + 29, tw, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   fm.elidedText(r.get("sub", ""), Qt.ElideRight, tw))
        p.restore()


class RankList(QtWidgets.QWidget):
    """The list plus 'Show all' / 'Show fewer' when there are more than `short` rows."""
    picked = QtCore.Signal(str)

    def __init__(self, color=0, short=8, empty="Nobody yet"):
        super().__init__()
        self.short, self.expanded = short, False
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(4)
        self.view = QtWidgets.QListView()
        self.view.setObjectName("convos")
        self.model = RankModel()
        self.view.setModel(self.model)
        self.view.setItemDelegate(RankDelegate(self.view, color))
        self.view.setMouseTracking(True)
        self.view.setUniformItemSizes(True)
        self.view.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.viewport().setCursor(Qt.PointingHandCursor)
        self.view.clicked.connect(lambda ix: self.picked.emit(ix.data(Qt.UserRole)["u"]))
        lay.addWidget(self.view)
        self.empty = QtWidgets.QLabel(empty)
        self.empty.setObjectName("muted")
        lay.addWidget(self.empty)
        self.more = QtWidgets.QPushButton("")
        self.more.setObjectName("link")
        self.more.setCursor(Qt.PointingHandCursor)
        self.more.clicked.connect(self._toggle)
        lay.addWidget(self.more, 0, Qt.AlignLeft)
        self.rows = []

    def set_rows(self, rows):
        self.rows = rows
        self._show()

    def _toggle(self):
        self.expanded = not self.expanded
        self._show()

    def _show(self):
        rows = self.rows if self.expanded else self.rows[:self.short]
        self.model.set_rows(rows)
        self.model.top = max([r["n"] for r in self.rows] + [1])
        self.view.setFixedHeight(len(rows) * ROW_H + 2)
        self.view.setVisible(bool(rows))
        self.empty.setVisible(not rows)
        extra = len(self.rows) - self.short
        self.more.setVisible(extra > 0)
        self.more.setText("Show fewer" if self.expanded else f"Show {extra} more")
