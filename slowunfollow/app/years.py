"""Year by year: your Instagram from your own download. Followers and follows come from the quick
download; likes, comments, chats, stories and posts from the full one. Who you message and whose posts you like
most, per year: click to read the chat (Messages) or open the profile.
A shareable image, with names only if you choose."""

from __future__ import annotations

import os
from datetime import datetime

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from .. import insights
from .theme import P
from .unlock import UnlockCard
from .pages import open_url
from .rank_list import RankList
from .widgets import BarChart, Segmented, Tile, ask, button, card, label, scroll_page, series

CHART_METRICS = [("followers", "Followers"), ("likes", "Likes"), ("messages", "Messages"), ("stories", "Stories")]
ICON = {"followers": ("people", 0), "following": ("person", 1), "likes": ("heart", 3), "story_likes": ("heart", 5),
        "comments": ("send", 2), "messages": ("messages", 4), "stories": ("memories", 5), "posts": ("memories", 2),
        "stickers": ("check", 1)}
COLS = 3


class YearsPage(QtWidgets.QWidget):
    def __init__(self, ctx, go):
        super().__init__()
        self.ctx, self.go = ctx, go
        area, lay = scroll_page()
        QtWidgets.QVBoxLayout(self).addWidget(area)
        self.layout().setContentsMargins(0, 0, 0, 0)

        head = QtWidgets.QHBoxLayout()
        text = QtWidgets.QVBoxLayout()
        text.setSpacing(4)
        text.addWidget(label("Year by year", "h1"))
        self.sub = label("", "muted", wrap=True)
        text.addWidget(self.sub)
        head.addLayout(text, 1)
        self.year = QtWidgets.QComboBox()
        self.year.setMinimumWidth(130)
        self.year.currentIndexChanged.connect(self.fill)
        head.addWidget(self.year, 0, Qt.AlignVCenter)
        self.share_b = button("Save as image…", "primary", self.share)
        head.addWidget(self.share_b, 0, Qt.AlignVCenter)
        lay.addLayout(head)

        self.unlock = UnlockCard(ctx, "Likes, comments, chats, stories and posts are in the full download. "
                                      "Followers below come from the quick one.", compact=True)
        self.unlock.unlocked.connect(self.refresh)
        lay.addWidget(self.unlock)

        self.grid_w = QtWidgets.QWidget()
        self.grid = QtWidgets.QGridLayout(self.grid_w)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(14)
        self.tiles = {}
        for i, (key, title) in enumerate(insights.METRICS):
            icon, color = ICON[key]
            t = Tile(title, icon=icon, color=color)
            self.tiles[key] = t
            self.grid.addWidget(t, i // COLS, i % COLS)
        for c in range(COLS):
            self.grid.setColumnStretch(c, 1)
        lay.addWidget(self.grid_w)

        c, cl = card("Over the years")
        self.metric_pick = Segmented(CHART_METRICS)
        self.metric_pick.set_value("followers")
        self.metric_pick.changed.connect(lambda _: self.fill_chart())
        cl.addWidget(self.metric_pick, 0, Qt.AlignLeft)
        self.chart = BarChart(height=200)
        cl.addWidget(self.chart)
        self.chart_note = label("", "small", wrap=True)
        cl.addWidget(self.chart_note)
        lay.addWidget(c)

        row = QtWidgets.QHBoxLayout()
        row.setSpacing(14)
        c, cl = card("Who you message most")
        self.msg_note = label("", "small", wrap=True)
        cl.addWidget(self.msg_note)
        self.msg_list = RankList(color=4, empty="No chats in this year.")
        self.msg_list.picked.connect(lambda u: self.go("messages", u))
        cl.addWidget(self.msg_list)
        cl.addStretch(1)
        self.msg_card = c
        row.addWidget(c, 1)
        c, cl = card("Whose posts you like most")
        self.like_note = label("", "small", wrap=True)
        cl.addWidget(self.like_note)
        self.like_list = RankList(color=3, empty="No likes in this year.")
        self.like_list.picked.connect(lambda u: open_url(f"https://www.instagram.com/{u}/"))
        cl.addWidget(self.like_list)
        cl.addStretch(1)
        self.like_card = c
        row.addWidget(c, 1)
        row2 = QtWidgets.QHBoxLayout()
        row2.setSpacing(14)
        c, cl = card("Whose stories you answer most")
        self.st_note = label("", "small", wrap=True)
        cl.addWidget(self.st_note)
        self.st_list = RankList(color=1, empty="No polls or quizzes answered in this year.")
        self.st_list.picked.connect(lambda u: open_url(f"https://www.instagram.com/{u}/"))
        cl.addWidget(self.st_list)
        cl.addStretch(1)
        row2.addWidget(c, 1)
        keep_b = button("Keep them all", None, self.keep_lost)
        keep_b.setToolTip("Add everyone in this list to your keep list, so no cleanup touches them")
        c, cl = card("Lost touch", action=keep_b)
        cl.addWidget(label("People you used to message a lot (50+ messages) and haven't in over a year. "
                           "Not tied to the year above. Click someone to open your chat.", "small", wrap=True))
        self.lost_list = RankList(color=5, empty="Nobody: you still talk to everyone you used to.")
        self.lost_list.picked.connect(lambda u: self.go("messages", u))
        cl.addWidget(self.lost_list)
        cl.addStretch(1)
        row2.addWidget(c, 1)
        self.lists = QtWidgets.QWidget()
        both = QtWidgets.QVBoxLayout(self.lists)
        both.setContentsMargins(0, 0, 0, 0)
        both.setSpacing(14)
        row.setContentsMargins(0, 0, 0, 0)
        row2.setContentsMargins(0, 0, 0, 0)
        both.addLayout(row)
        both.addLayout(row2)
        lay.addWidget(self.lists)
        lay.addStretch(1)
        self.data = {}

    # ---- data
    def refresh(self):
        act = self.ctx.activity
        self.unlock.setVisible(not act)
        if not act:
            self.unlock.refresh()
        self.data = insights.yearly(self.ctx.snap, act)
        ys = insights.years(self.data)
        keep = self.year.currentData()
        self.year.blockSignals(True)
        self.year.clear()
        self.year.addItem("All years", None)
        for y in reversed(ys):
            self.year.addItem(str(y), y)
        i = self.year.findData(keep if keep in ys else None)            # "All years" unless you picked one
        self.year.setCurrentIndex(max(0, i))
        self.year.blockSignals(False)
        created = ((act or {}).get("profile") or {}).get("created")
        first = ys[0] if ys else None
        self.sub.setText((f"On Instagram since {datetime.fromtimestamp(created):%B %Y}. " if created else
                          f"Your lists go back to {first}. " if first else "") +
                         "Everything here comes from your own download and stays on this PC.")
        self.fill()

    def fill(self):
        act = self.ctx.activity
        year = self.year.currentData()
        rows = {k: (t, n, ch) for k, t, n, ch in insights.year_card(self.data, year)}
        for key, tile in self.tiles.items():
            if key in rows:
                _, n, ch = rows[key]
                tile.set(n, "", f"{ch:+d}% vs {year - 1}" if ch is not None and year else None,
                         "good" if (ch or 0) >= 0 else "bad")
                tile.setVisible(True)
            else:
                tile.set("-", "Full download")
                tile.setVisible(key not in insights.NEEDS_DOWNLOAD or bool(act))
        self.fill_chart()
        self.lists.setVisible(bool(act))
        if act:
            when = f"in {year}" if year else "over all the years"
            msgs = insights.top_for_year(act, "messages", year, 30)
            self.msg_note.setText(f"One-to-one chats {when}. Click someone to read your chat.")
            self.msg_list.set_rows([{"u": u, "n": n, "sub": insights.engagement_line(act, u, "messages", n, year)}
                                    for u, n in msgs])
            likes = insights.top_for_year(act, "likes", year, 30)
            self.like_note.setText(f"Posts you liked {when}. Click someone to open their profile.")
            self.like_list.set_rows([{"u": u, "n": n, "sub": insights.engagement_line(act, u, "likes", n, year)}
                                     for u, n in likes])
            st = insights.top_for_year(act, "stickers", year, 30)
            self.st_note.setText(f"Polls, quizzes, sliders and questions you answered {when}. Click someone to "
                                 f"open their profile.")
            self.st_list.set_rows([{"u": u, "n": n, "sub": insights.engagement_line(act, u, "stickers", n, year)}
                                   for u, n in st])
            lost = insights.lost_touch(act)
            self.lost_list.set_rows([{"u": u, "n": n, "sub": f"{n:,} messages · last talked "
                                                           f"{datetime.fromtimestamp(last):%b %Y}"
                                                           + (" · kept" if self.ctx.safe and u in
                                                              self.ctx.safe.all_for() else "")}
                                     for u, n, last in lost])

    def keep_lost(self):
        people = [u for u, _, _ in insights.lost_touch(self.ctx.activity)]
        snap = self.ctx.snap
        mine = [u for u in people if snap and (u in snap.followers or u in snap.following)]
        if not mine:
            ask(self, "Nothing to keep", "None of them is in your followers or the people you follow.",
                [("ok", "OK", "primary")], icon="star", color=3)
            return
        if ask(self, f"Keep {len(mine)} people?", "They go on your keep list (a star on People): no cleanup will "
               "unfollow or remove them. You can take the star off any time.",
               [("keep", "Keep them", "primary"), ("cancel", "Cancel", None)], icon="star", color=3) != "keep":
            return
        self.ctx.safe.add_many(mine, tags=("lost touch",))
        self.ctx.save_safe()
        self.fill()

    def fill_chart(self):
        key = self.metric_pick.value() or "followers"
        per = self.data.get(key) or {}
        ys = insights.years(self.data)
        self.chart.set([(str(y), per.get(y, 0)) for y in ys] if per else [])
        self.chart.color = CHART_METRICS.index(next(m for m in CHART_METRICS if m[0] == key))
        best = insights.busiest(self.data, key)
        self.chart_note.setText(f"Biggest year: {best[0]} with {best[1]:,}." if best else
                                "Needs your full download." if key in insights.NEEDS_DOWNLOAD else "")

    # ---- share
    def share(self):
        year = self.year.currentData()
        choice = ask(self, "Save as image", "A picture of your numbers to share. Names of the people you "
                     "engage with are only on it if you choose.",
                     [("no", "Without names", "primary"), ("names", "With names", None), ("cancel", "Cancel", None)],
                     icon="share", color=2)
        if choice not in ("no", "names"):
            return
        default = os.path.join(os.path.expanduser("~/Pictures"), f"SlowUnfollow {year or 'all years'}.png")
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save image", default, "PNG image (*.png)")
        if not path:
            return
        share_image(self.data, self.ctx.activity, year, choice == "names").save(path, "PNG")
        ask(self, "Saved", os.path.basename(path), [("ok", "OK", "primary")], icon="check", color=4)


def share_image(data, act, year, names=False):
    """A 1080x1350 picture of one year (or all years) in the app's colours."""
    W, H = 1080, 1350
    img = QtGui.QImage(W, H, QtGui.QImage.Format_ARGB32)
    img.fill(QtGui.QColor(P["bg"]))
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.setRenderHint(QtGui.QPainter.TextAntialiasing)

    def font(px, bold=False):
        f = QtGui.QFont("Segoe UI")
        f.setPixelSize(px)
        f.setBold(bold)
        return f

    p.setPen(QtGui.QColor(P["muted"]))
    p.setFont(font(34))
    p.drawText(QtCore.QRect(80, 90, W - 160, 50), Qt.AlignLeft, "My Instagram")
    p.setPen(QtGui.QColor(P["text"]))
    p.setFont(font(120, True))
    p.drawText(QtCore.QRect(80, 140, W - 160, 150), Qt.AlignLeft, str(year) if year else "All years")
    rows = [r for r in insights.year_card(data, year) if r[2]][:8]
    cw, ch, gap, top = (W - 160 - 30) // 2, 170, 30, 340
    for i, (key, title, n, change) in enumerate(rows):
        x, y = 80 + (i % 2) * (cw + gap), top + (i // 2) * (ch + gap)
        p.setPen(Qt.NoPen)
        p.setBrush(QtGui.QColor(P["card"]))
        p.drawRoundedRect(QtCore.QRectF(x, y, cw, ch), 28, 28)
        p.setBrush(QtGui.QColor(series(ICON[key][1])))
        p.drawRoundedRect(QtCore.QRectF(x + 32, y + 36, 14, 14), 4, 4)
        p.setPen(QtGui.QColor(P["muted"]))
        p.setFont(font(28))
        p.drawText(QtCore.QRect(x + 60, y + 24, cw - 80, 40), Qt.AlignLeft | Qt.AlignVCenter, title)
        p.setPen(QtGui.QColor(P["text"]))
        p.setFont(font(64, True))
        p.drawText(QtCore.QRect(x + 32, y + 70, cw - 64, 80), Qt.AlignLeft | Qt.AlignVCenter, f"{n:,}")
    y = top + ((len(rows) + 1) // 2) * (ch + gap) + 10
    if names:
        top_m = insights.top_for_year(act, "messages", year, 3)
        if top_m:
            p.setPen(QtGui.QColor(P["muted"]))
            p.setFont(font(28))
            p.drawText(QtCore.QRect(80, y, W - 160, 40), Qt.AlignLeft, "Most messaged")
            p.setPen(QtGui.QColor(P["text"]))
            p.setFont(font(36, True))
            p.drawText(QtCore.QRect(80, y + 44, W - 160, 50), Qt.AlignLeft, "  ".join(f"@{u}" for u, _ in top_m))
    p.setPen(QtGui.QColor(P["faint"]))
    p.setFont(font(26))
    p.drawText(QtCore.QRect(80, H - 100, W - 160, 40), Qt.AlignLeft, "Made with SlowUnfollow · from my own data")
    p.end()
    return img
