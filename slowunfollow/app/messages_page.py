"""Messages: your chats, read from the full download's zip while you look at them (nothing is
copied into SlowUnfollow's data). On the left every chat (find, sort, groups and requests); on the
right the chat as bubbles with filters: words, who sent it, kind (photos, links, voice notes...),
year. 'Search every chat' looks through all of them in the background.

Fast with big chats: each bubble's height is worked out once (one line for most messages, so
that's cheap), and only the open chat is in memory."""

from __future__ import annotations

import math
import threading
from datetime import datetime

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from .. import chats, memories
from ..words import plural
from .media_view import Lightbox
from .pages import open_url
from .people_list import avatar_color
from .theme import P
from .unlock import UnlockCard
from .widgets import RowsModel, Segmented, button, card, label

SORTS = [("most", "Most messages"), ("recent", "Recent"), ("az", "A–Z")]
WHO = [("", "Everyone"), ("me", "Me"), ("them", "Them")]
ICON_TEXT = {"photo": "📷 Photo", "video": "🎬 Video", "voice": "🎤 Voice note", "gif": "GIF", "file": "📎 File",
             "unsent": "Unsent message"}


def _title(t):
    return t.title or ("@" + t.handle)


# ---------------------------------------------------------------- the chat list

class ConvoModel(RowsModel):
    pass


class ConvoDelegate(QtWidgets.QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QtCore.QSize(1, 58)

    def paint(self, p, option, index):
        t = index.data(Qt.UserRole)
        r = option.rect
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        sel = option.state & QtWidgets.QStyle.State_Selected
        if sel or option.state & QtWidgets.QStyle.State_MouseOver:
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(P["select"] if sel else P["hover"]))
            p.drawRoundedRect(QtCore.QRectF(r).adjusted(0, 2, 0, -2), 10, 10)
        d = 36
        av = QtCore.QRectF(r.left() + 8, r.center().y() - d / 2, d, d)
        col = QtGui.QColor(avatar_color(t.handle))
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
        p.drawText(av, Qt.AlignCenter, "#" if t.people > 2 else (_title(t).lstrip("@_.") or "?")[0].upper())
        tx, tw = int(av.right()) + 10, r.width() - d - 30
        f.setPixelSize(13)
        p.setFont(f)
        p.setPen(QtGui.QColor(P["text"]))
        p.drawText(QtCore.QRect(tx, r.top() + 9, tw, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   QtGui.QFontMetrics(f).elidedText(_title(t), Qt.ElideRight, tw))
        f.setBold(False)
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(QtGui.QColor(P["muted"]))
        bits = [f"{t.n:,} messages"]
        if t.last:
            bits.append(f"{datetime.fromtimestamp(t.last):%b %Y}")
        if t.people > 2:
            bits.insert(0, f"group of {t.people}")
        elif t.folder != "inbox":
            bits.insert(0, "request")
        else:
            bits.insert(0, "@" + t.handle)
        p.drawText(QtCore.QRect(tx, r.top() + 29, tw, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   QtGui.QFontMetrics(f).elidedText(" · ".join(bits), Qt.ElideRight, tw))
        p.restore()


# ---------------------------------------------------------------- one chat as bubbles

class ChatModel(QtCore.QAbstractListModel):
    """The messages shown (after filters), with a day header where the day changes. Only the newest
    PAGE are in the list at first; older ones are added on top as you scroll up (a chat can have
    tens of thousands of messages, and laying them all out at once takes seconds)."""
    PAGE = 1000

    def __init__(self):
        super().__init__()
        self.full = []                               # every message that passes the filters
        self.offset = 0                              # full[offset:] is in the list
        self.msgs = []
        self.day = []
        self.group = False
        self.terms = []
        self.flash = -1
        self.heights = {}

    def set_msgs(self, msgs, group=False, terms=(), show_from=None):
        self.beginResetModel()
        self.full, self.group, self.terms = msgs, group, list(terms)
        prev = None
        self.day = []
        for m in msgs:
            d = datetime.fromtimestamp(m.ts).date() if m.ts else None
            self.day.append(d != prev)
            prev = d
        start = max(0, len(msgs) - self.PAGE)
        if show_from is not None:
            start = min(start, max(0, show_from - 200))
        self.offset = start
        self.msgs = msgs[start:]
        self.flash = -1
        self.heights = {}
        self.endResetModel()

    def older(self):
        """Add up to PAGE older messages on top. Returns how many were added."""
        k = min(self.PAGE, self.offset)
        if k:
            self.beginInsertRows(QtCore.QModelIndex(), 0, k - 1)
            self.offset -= k
            self.msgs = self.full[self.offset:]
            if self.flash >= 0:
                self.flash += k
            self.endInsertRows()
        return k

    def is_day(self, row):
        return self.day[self.offset + row]

    def hkey(self, row, w):
        return (self.offset + row, w)

    def rowCount(self, parent=QtCore.QModelIndex()):
        return 0 if parent.isValid() else len(self.msgs)

    def data(self, index, role=Qt.DisplayRole):
        if index.isValid() and role == Qt.UserRole:
            return self.msgs[index.row()]
        return None


class BubbleDelegate(QtWidgets.QStyledItemDelegate):
    PAD, DAY_H, META_H, GAP = 10, 34, 16, 6

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self._family = None

    def _fonts(self):
        """The view's font as styled (the stylesheet sets it after this delegate is made)."""
        fam = self.view.font().family()
        if fam != self._family:
            self._family = fam
            self.font = QtGui.QFont(self.view.font())
            self.font.setPixelSize(13)
            self.fm = QtGui.QFontMetrics(self.font)
            self.fmf = QtGui.QFontMetricsF(self.font)
            self.small = QtGui.QFont(self.view.font())
            self.small.setPixelSize(11)
            model = self.view.model()
            if model is not None:
                model.heights = {}

    def _text(self, m):
        if m.kind in ICON_TEXT:
            return ICON_TEXT[m.kind] + (f"\n{m.text}" if m.text and m.kind not in ("unsent",) else "")
        if m.kind == "link" and m.link and m.link not in m.text:
            return f"{m.text}\n{m.link}" if m.text else m.link
        return m.text or "…"

    def _max_w(self):
        return max(160, int(self.view.viewport().width() * 0.62))

    def _flags(self, text):
        long_word = any(len(w) > 34 for w in text.split())
        return Qt.TextWordWrap | (Qt.TextWrapAnywhere if long_word else 0)

    def _layout(self, index):
        """(bubble text width, text height, wrap width or 0 for one line) for a message; cached per width.
        One line is measured to the pixel, rounded up, and drawn without wrapping: measured rounded
        down, the text could need one pixel more, wrap, and lose its second line."""
        self._fonts()
        model = index.model()
        w = self._max_w()
        key = model.hkey(index.row(), w)
        got = model.heights.get(key)
        if got:
            return got
        m = model.msgs[index.row()]
        text = self._text(m)
        inner = w - 2 * self.PAD
        one = math.ceil(self.fmf.horizontalAdvance(text)) + 2 if "\n" not in text else inner + 1
        if one <= inner:                             # one line: most messages, and cheap
            got = (max(one, 40), self.fm.height() + 2, 0)
        else:                                        # measured and drawn at the same wrap width
            br = self.fm.boundingRect(QtCore.QRect(0, 0, inner, 100000), self._flags(text), text)
            got = (min(inner, br.width() + 2), br.height() + 2, inner)
        model.heights[key] = got
        return got

    def sizeHint(self, option, index):
        model = index.model()
        _, th, _ = self._layout(index)
        h = th + 2 * self.PAD + self.META_H + self.GAP
        if model.is_day(index.row()):
            h += self.DAY_H
        m = model.msgs[index.row()]
        if model.group and not m.me:
            h += 16
        return QtCore.QSize(1, h)

    def paint(self, p, option, index):
        self._fonts()
        model = index.model()
        m = model.msgs[index.row()]
        r = option.rect
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        y = r.top()
        if model.is_day(index.row()) and m.ts:
            p.setFont(self.small)
            p.setPen(QtGui.QColor(P["muted"]))
            p.drawText(QtCore.QRect(r.left(), y + 8, r.width(), 18), Qt.AlignCenter,
                       datetime.fromtimestamp(m.ts).strftime("%A %d %B %Y"))
            y += self.DAY_H
        if model.group and not m.me:
            p.setFont(self.small)
            p.setPen(QtGui.QColor(avatar_color(m.sender or "?")))
            p.drawText(QtCore.QRect(r.left() + 20, y, r.width(), 16), Qt.AlignLeft | Qt.AlignVCenter, m.sender)
            y += 16
        tw, th, wrap = self._layout(index)
        bw = tw + 2 * self.PAD
        bh = th + 2 * self.PAD + self.META_H
        x = r.right() - 16 - bw if m.me else r.left() + 16
        bub = QtCore.QRectF(x, y, bw, bh)
        mine = m.me
        if mine:
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(P["accent"]))
        else:
            p.setPen(QtGui.QPen(QtGui.QColor(P["line"]), 1))
            p.setBrush(QtGui.QColor(P["card"]))
        p.drawRoundedRect(bub, 14, 14)
        if index.row() == model.flash or (model.terms and m.text):
            if index.row() == model.flash:
                p.setPen(QtGui.QPen(QtGui.QColor(P["tones"]["amber"]), 2))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(bub.adjusted(-3, -3, 3, 3), 16, 16)
        text = self._text(m)
        p.setFont(self.font)
        fg = QtGui.QColor(P["on_accent"]) if mine else QtGui.QColor(P["text"])
        if m.kind in ICON_TEXT or m.kind == "call":
            fg.setAlphaF(0.9)
        p.setPen(fg)
        if wrap:
            p.drawText(QtCore.QRectF(x + self.PAD, y + self.PAD, wrap, th), self._flags(text) | Qt.AlignLeft, text)
        else:
            p.drawText(QtCore.QRectF(x + self.PAD, y + self.PAD, tw + 40, th), Qt.TextSingleLine | Qt.AlignLeft, text)
        meta = datetime.fromtimestamp(m.ts).strftime("%H:%M") if m.ts else ""
        if m.reactions:
            meta = " ".join(m.reactions[:4]) + ("  " if meta else "") + meta
        p.setFont(self.small)
        mc = QtGui.QColor(P["on_accent"] if mine else P["muted"])
        mc.setAlphaF(0.75)
        p.setPen(mc)
        p.drawText(QtCore.QRectF(x + self.PAD, y + self.PAD + th + 1, tw, self.META_H),
                   Qt.AlignRight | Qt.AlignVCenter, meta)
        p.restore()

    def hit(self, index, pos):
        """True when `pos` (viewport coordinates) is on the bubble of `index`."""
        return self.view.visualRect(index).contains(pos)


class ResultModel(ConvoModel):
    """Search results across every chat: rows are (thread, msg)."""


class ResultDelegate(QtWidgets.QStyledItemDelegate):
    def sizeHint(self, option, index):
        return QtCore.QSize(1, 62)

    def paint(self, p, option, index):
        t, m = index.data(Qt.UserRole)
        r = option.rect
        p.save()
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        if option.state & QtWidgets.QStyle.State_MouseOver:
            p.setPen(Qt.NoPen)
            p.setBrush(QtGui.QColor(P["hover"]))
            p.drawRoundedRect(QtCore.QRectF(r).adjusted(0, 2, 0, -2), 10, 10)
        f = p.font()
        f.setPixelSize(13)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QtGui.QColor(P["text"]))
        who = "You" if m.me else (m.sender or _title(t))
        head = f"{_title(t)}"
        p.drawText(QtCore.QRect(r.left() + 12, r.top() + 8, r.width() - 150, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   QtGui.QFontMetrics(f).elidedText(head, Qt.ElideRight, r.width() - 150))
        f.setBold(False)
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(QtGui.QColor(P["muted"]))
        p.drawText(QtCore.QRect(r.right() - 140, r.top() + 8, 128, 20), Qt.AlignRight | Qt.AlignVCenter,
                   datetime.fromtimestamp(m.ts).strftime("%d %b %Y") if m.ts else "")
        line = f"{who}: " + (m.text or ICON_TEXT.get(m.kind, m.link or "")).replace("\n", " ")
        p.setPen(QtGui.QColor(P["text"]))
        p.drawText(QtCore.QRect(r.left() + 12, r.top() + 32, r.width() - 24, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   QtGui.QFontMetrics(f).elidedText(line, Qt.ElideRight, r.width() - 24))
        p.restore()


# ---------------------------------------------------------------- the page

class MessagesPage(QtWidgets.QWidget):
    searched = QtCore.Signal(int, list)              # search id, results
    progressed = QtCore.Signal(int, int, int)        # search id, done, total

    def __init__(self, ctx, go):
        super().__init__()
        self.ctx, self.go = ctx, go
        self.setObjectName("root")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.reader = None
        self.thread = None
        self.all_msgs = []
        self._search_id = 0
        self._act_id = None
        self.media_source = None

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 20)
        outer.setSpacing(14)
        self.unlock = UnlockCard(ctx, "Your chats are in the full download. SlowUnfollow shows them from the zip "
                                      "while you read; nothing is copied.")
        self.unlock.unlocked.connect(self.refresh)
        outer.addWidget(self.unlock)

        self.body = QtWidgets.QWidget()
        row = QtWidgets.QHBoxLayout(self.body)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)
        outer.addWidget(self.body, 1)

        # left: every chat
        left, ll = card(spacing=8)
        left.setFixedWidth(330)
        ll.addWidget(label("Messages", "h2"))
        self.total = label("", "small", wrap=True)
        ll.addWidget(self.total)
        self.search_all_e = QtWidgets.QLineEdit()
        self.search_all_e.setPlaceholderText("Search every chat…  (Enter)")
        self.search_all_e.setClearButtonEnabled(True)
        self.search_all_e.returnPressed.connect(self.search_everywhere)
        ll.addWidget(self.search_all_e)
        ll.addSpacing(4)
        self.find = QtWidgets.QLineEdit()
        self.find.setPlaceholderText("Find a chat")
        self.find.setClearButtonEnabled(True)
        self.find.textChanged.connect(self.fill_convos)
        ll.addWidget(self.find)
        self.sort = Segmented(SORTS)
        self.sort.set_value("most")
        self.sort.changed.connect(lambda _: self.fill_convos())
        ll.addWidget(self.sort)
        chips = QtWidgets.QHBoxLayout()
        chips.setSpacing(6)
        self.groups_c = self._chip("Groups", True)
        self.requests_c = self._chip("Requests", True)
        chips.addWidget(self.groups_c)
        chips.addWidget(self.requests_c)
        chips.addStretch(1)
        ll.addLayout(chips)
        self.convos = QtWidgets.QListView()
        self.convos.setObjectName("convos")
        self.convo_model = ConvoModel()
        self.convos.setModel(self.convo_model)
        self.convos.setItemDelegate(ConvoDelegate(self.convos))
        self.convos.setUniformItemSizes(True)
        self.convos.setMouseTracking(True)
        self.convos.clicked.connect(lambda ix: self.open_thread(ix.data(Qt.UserRole)))
        ll.addWidget(self.convos, 1)
        row.addWidget(left)

        # right: one chat, or search results
        self.stack = QtWidgets.QStackedWidget()
        row.addWidget(self.stack, 1)
        self.empty = label("Pick a chat on the left, or search every chat.", "muted")
        self.empty.setAlignment(Qt.AlignCenter)
        self.stack.addWidget(self.empty)

        chat, cl = card(spacing=10)
        head = QtWidgets.QHBoxLayout()
        ht = QtWidgets.QVBoxLayout()
        ht.setSpacing(2)
        self.chat_title = label("", "h2", plain=True)             # a group's name: anyone in it sets it
        self.chat_sub = label("", "small", wrap=True)
        ht.addWidget(self.chat_title)
        ht.addWidget(self.chat_sub)
        head.addLayout(ht, 1)
        self.profile_b = button("Open profile", "link", self.open_profile)
        self.photos_b = button("Photos and videos", None, self.view_media)
        head.addWidget(self.photos_b, 0, Qt.AlignVCenter)
        head.addWidget(self.profile_b, 0, Qt.AlignVCenter)
        cl.addLayout(head)
        bar = QtWidgets.QHBoxLayout()
        bar.setSpacing(8)
        self.words = QtWidgets.QLineEdit()
        self.words.setPlaceholderText("Search this chat")
        self.words.setClearButtonEnabled(True)
        self.words.textChanged.connect(lambda _: self.filter_timer.start())
        bar.addWidget(self.words, 1)
        self.who = Segmented(WHO)
        self.who.set_value("")
        self.who.changed.connect(lambda _: self.apply_filters())
        bar.addWidget(self.who)
        self.kind = QtWidgets.QComboBox()
        for k, t in chats.KINDS:
            self.kind.addItem(t, k)
        self.kind.currentIndexChanged.connect(lambda _: self.apply_filters())
        bar.addWidget(self.kind)
        self.year = QtWidgets.QComboBox()
        self.year.currentIndexChanged.connect(lambda _: self.apply_filters())
        bar.addWidget(self.year)
        cl.addLayout(bar)
        info = QtWidgets.QHBoxLayout()
        self.count = label("", "small")
        info.addWidget(self.count)
        info.addStretch(1)
        self.clear_b = button("Clear filters", "link", self.clear_filters)
        info.addWidget(self.clear_b)
        cl.addLayout(info)
        self.chat = QtWidgets.QListView()
        self.chat.setObjectName("chat")
        self.chat_model = ChatModel()
        self.chat.setModel(self.chat_model)
        self.chat.setItemDelegate(BubbleDelegate(self.chat))
        self.chat.setVerticalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        self.chat.verticalScrollBar().setSingleStep(30)
        self.chat.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.chat.setResizeMode(QtWidgets.QListView.Adjust)
        self.chat.clicked.connect(self.message_clicked)
        self.chat.verticalScrollBar().valueChanged.connect(self._maybe_older)
        self.chat.doubleClicked.connect(self.show_in_chat)
        cl.addWidget(self.chat, 1)
        self.stack.addWidget(chat)
        self.chat_card = chat

        res, rl = card(spacing=10)
        rh = QtWidgets.QHBoxLayout()
        self.res_title = label("", "h2")
        rh.addWidget(self.res_title, 1)
        self.res_kind = QtWidgets.QComboBox()
        for k, t in chats.KINDS:
            self.res_kind.addItem(t, k)
        self.res_kind.currentIndexChanged.connect(lambda _: self.search_everywhere())
        self.res_who = Segmented(WHO)
        self.res_who.set_value("")
        self.res_who.changed.connect(lambda _: self.search_everywhere())
        rh.addWidget(self.res_who)
        rh.addWidget(self.res_kind)
        rl.addLayout(rh)
        self.res_sub = label("", "small")
        rl.addWidget(self.res_sub)
        self.res_bar = QtWidgets.QProgressBar()
        self.res_bar.setTextVisible(False)
        rl.addWidget(self.res_bar)
        self.results = QtWidgets.QListView()
        self.results.setObjectName("convos")
        self.res_model = ResultModel()
        self.results.setModel(self.res_model)
        self.results.setItemDelegate(ResultDelegate(self.results))
        self.results.setUniformItemSizes(True)
        self.results.setMouseTracking(True)
        self.results.viewport().setCursor(Qt.PointingHandCursor)
        self.results.clicked.connect(lambda ix: self.open_result(*ix.data(Qt.UserRole)))
        rl.addWidget(self.results, 1)
        self.stack.addWidget(res)
        self.res_card = res

        self.filter_timer = QtCore.QTimer(self)
        self.filter_timer.setSingleShot(True)
        self.filter_timer.setInterval(220)
        self.filter_timer.timeout.connect(self.apply_filters)
        self.searched.connect(self._search_done)
        self.progressed.connect(self._search_progress)
        self.current = None

    def _chip(self, text, on):
        b = QtWidgets.QPushButton(text)
        b.setObjectName("chip")
        b.setCheckable(True)
        b.setChecked(on)
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(lambda _=False: self.fill_convos())
        return b

    # ---- data
    def refresh(self):
        act = self.ctx.activity
        ok = bool(act and act.get("threads") is not None)
        self.unlock.setVisible(not ok)
        self.body.setVisible(ok)
        if not ok:
            self.unlock.refresh()
            return
        if id(act) != self._act_id:
            self._act_id = id(act)
            if self.reader:
                self.reader.close()
            self.reader = chats.Reader(act)
            self.media_source = memories.Source(act)
            c = act.get("chats") or {}
            self.total.setText(f"{c.get('threads', 0):,} chats · {c.get('messages', 0):,} messages. Read from your "
                               f"download while you look; nothing is copied.")
            self.fill_convos()
            self.current = None
        if self.current is None and self.convo_model.rows and self.stack.currentWidget() is self.empty:
            self.open_thread(self.convo_model.rows[0])      # start on the chat with the most messages

    def fill_convos(self):
        act = self.ctx.activity
        ts = chats.threads(act, groups=self.groups_c.isChecked(), requests=self.requests_c.isChecked())
        q = self.find.text().strip().lower()
        if q:
            ts = [t for t in ts if q in t.handle or q in (t.title or "").lower()]
        how = self.sort.value()
        if how == "recent":
            ts.sort(key=lambda t: -t.last)
        elif how == "az":
            ts.sort(key=lambda t: _title(t).lower())
        self.convo_model.set_rows(ts)

    def open_handle(self, handle):
        """Open the chat with an account (from Year by year)."""
        self.refresh()
        t = chats.find(self.ctx.activity, handle)
        if t:
            self.open_thread(t)
        else:
            self.stack.setCurrentWidget(self.empty)
            self.empty.setText(f"No chat with @{handle} in your download.")

    def open_thread(self, t, jump_to=None):
        if t is None:
            return
        self.current = t
        if t in self.convo_model.rows:
            self.convos.setCurrentIndex(self.convo_model.index(self.convo_model.rows.index(t)))
        QtWidgets.QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self.all_msgs = self.reader.messages(t)
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.chat_title.setText(_title(t))
        who = f"@{t.handle} · " if t.people <= 2 and t.folder == "inbox" else (
            f"Group of {t.people} · " if t.people > 2 else "Message request · ")
        self.chat_sub.setText(who + f"{len(self.all_msgs):,} messages · " + chats.stats(t, self.all_msgs))
        self.profile_b.setVisible(t.people <= 2)
        n_media = sum(m.kind in ("photo", "video") for m in self.all_msgs)
        self.photos_b.setVisible(bool(n_media))
        self.photos_b.setText(f"Photos and videos · {n_media:,}")
        years = sorted({datetime.fromtimestamp(m.ts).year for m in self.all_msgs if m.ts}, reverse=True)
        for w in (self.words, self.who, self.kind, self.year):
            w.blockSignals(True)
        self.words.clear()
        self.who.set_value("")
        self.kind.setCurrentIndex(0)
        self.year.clear()
        self.year.addItem("All years", None)
        for y in years:
            self.year.addItem(str(y), y)
        for w in (self.words, self.who, self.kind, self.year):
            w.blockSignals(False)
        self.stack.setCurrentWidget(self.chat_card)
        if jump_to is not None:
            self.apply_filters(show_from=max(0, self._index_of(jump_to)))
            self._jump(jump_to)
        else:
            self.apply_filters()

    def _index_of(self, m):
        try:
            return self.all_msgs.index(m)
        except ValueError:
            return -1

    def _filter(self):
        y = self.year.currentData()
        start = int(datetime(y, 1, 1).timestamp()) if y else None
        end = int(datetime(y + 1, 1, 1).timestamp()) if y else None
        return chats.make_filter(self.words.text(), self.who.value() or "", self.kind.currentData() or "",
                                 start, end)

    def apply_filters(self, show_from=None):
        test = self._filter()
        shown = [m for m in self.all_msgs if test(m)] if test.active else self.all_msgs
        self.chat_model.set_msgs(shown, group=bool(self.current and self.current.people > 2), terms=test.terms,
                                 show_from=show_from)
        self.clear_b.setVisible(test.active)
        self.count.setText(f"{len(shown):,} of {len(self.all_msgs):,} messages · double-click one to see it in "
                           f"the chat" if test.active else f"{len(shown):,} messages · scroll up for older ones")
        if show_from is None:
            self.chat.scrollToBottom()

    def _maybe_older(self, value):
        """Near the top: add older messages above, keeping what's on screen in place."""
        bar = self.chat.verticalScrollBar()
        if value > 300 or self.chat_model.offset == 0 or getattr(self, "_adding", False):
            return
        self._adding = True
        try:
            before = bar.maximum()
            if self.chat_model.older():
                self.chat.doItemsLayout()
                bar.setValue(value + bar.maximum() - before)
        finally:
            self._adding = False

    def clear_filters(self, show_from=None):
        for w in (self.words, self.who, self.kind, self.year):
            w.blockSignals(True)
        self.words.clear()
        self.who.set_value("")
        self.kind.setCurrentIndex(0)
        self.year.setCurrentIndex(0)
        for w in (self.words, self.who, self.kind, self.year):
            w.blockSignals(False)
        self.filter_timer.stop()
        self.apply_filters(show_from)

    def show_in_chat(self, ix):
        """From a filtered list: the same message in the whole chat."""
        m = ix.data(Qt.UserRole)
        if m is None or not self._filter().active:
            return
        self._jump(m, clear=True)

    def _jump(self, m, clear=False):
        try:
            absolute = self.all_msgs.index(m)
        except ValueError:
            return
        if clear or self._filter().active:
            self.clear_filters(show_from=absolute)
        elif absolute < self.chat_model.offset:
            self.apply_filters(show_from=absolute)
        row = absolute - self.chat_model.offset
        self.chat_model.flash = row
        ix = self.chat_model.index(row)
        QtCore.QTimer.singleShot(0, lambda: self.chat.scrollTo(ix, QtWidgets.QAbstractItemView.PositionAtCenter))
        QtCore.QTimer.singleShot(2500, self._unflash)

    def _unflash(self):
        self.chat_model.flash = -1
        self.chat.viewport().update()

    def message_clicked(self, ix):
        m = ix.data(Qt.UserRole)
        if m is None:
            return
        if m.kind in ("photo", "video", "voice") and m.uris:
            items = self._media_items([x for x in self.all_msgs if x.kind == m.kind and x.uris])
            start = next((i for i, it in enumerate(items) if it["uri"] == m.uris[0]), 0)
            Lightbox(self.window(), self.media_source, items, start, lambda it: it["title"])
        elif m.kind == "link" and chats.is_web_link(m.link):
            open_url(m.link)

    def _media_items(self, msgs):
        out = []
        for m in msgs:
            for uri in m.uris:
                out.append({"uri": uri, "part": None, "ts": m.ts, "kind": m.kind,
                            "video": m.kind in ("video", "voice"),
                            "title": ("You" if m.me else (m.sender or "Them")) + " · " + ICON_TEXT.get(m.kind, "")})
        return out

    def view_media(self):
        items = self._media_items([m for m in self.all_msgs if m.kind in ("photo", "video") and m.uris])
        if items:
            Lightbox(self.window(), self.media_source, items, len(items) - 1, lambda it: it["title"])

    def open_profile(self):
        if self.current:
            open_url(f"https://www.instagram.com/{self.current.handle}/")

    # ---- search every chat (in the background)
    def search_everywhere(self):
        words = self.search_all_e.text().strip()
        if not words:
            return
        self._search_id += 1
        sid = self._search_id
        act = self.ctx.activity
        test = chats.make_filter(words, self.res_who.value() or "", self.res_kind.currentData() or "")
        self.stack.setCurrentWidget(self.res_card)
        self.res_title.setText(f"“{words}” in every chat")
        self.res_sub.setText("Searching…")
        self.res_bar.setValue(0)
        self.res_bar.show()
        self.res_model.set_rows([])

        def work():
            def progress(done, total):
                self.progressed.emit(sid, done, total)
                return sid == self._search_id            # a newer search stops this one
            found = chats.search_all(act, test, progress, limit=2000)
            self.searched.emit(sid, found)

        threading.Thread(target=work, name="chat-search", daemon=True).start()

    def _search_progress(self, sid, done, total):
        if sid == self._search_id:
            self.res_bar.setValue(int(done * 100 / max(1, total)))

    def _search_done(self, sid, found):
        if sid != self._search_id:
            return
        self.res_bar.hide()
        self.res_model.set_rows(found)
        n_chats = len({t.key for t, _ in found})
        self.res_sub.setText((f"{len(found):,} {plural(len(found), 'message')} in {n_chats:,} "
                              f"{plural(n_chats, 'chat')}, newest first" +
                              (" (the first 2,000)" if len(found) >= 2000 else "") + ". Click one to open it in its chat.")
                             if found else "Nothing found.")

    def open_result(self, t, m):
        self.open_thread(t, jump_to=m)

    def busy(self):
        return False

    def release(self):
        """Let go of the zip (the page is being freed)."""
        self._search_id += 1                          # stops a search that's still running
        for x in (self.reader, self.media_source):
            if x is not None:
                x.close()
