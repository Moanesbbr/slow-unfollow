"""Security & privacy: a check-up from your full download (two-factor, password age, new devices,
synced contacts, advertisers, connected apps) and your profile history. Each fix opens Instagram's own settings page:
SlowUnfollow changes nothing here."""

from __future__ import annotations

import html
from datetime import datetime

from PySide6 import QtWidgets
from PySide6.QtCore import Qt

from .. import insights
from ..words import plural
from .pages import open_url
from .theme import TONES
from .unlock import UnlockCard
from .widgets import BarChart, IconChip, Tile, button, card, label, scroll_page, sep, tiles_row

TONE = {"warn": ("warn", "amber"), "good": ("check", "green"), "info": ("info", "blue")}


class SecurityPage(QtWidgets.QWidget):
    def __init__(self, ctx, go):
        super().__init__()
        self.ctx, self.go = ctx, go
        area, lay = scroll_page()
        QtWidgets.QVBoxLayout(self).addWidget(area)
        self.layout().setContentsMargins(0, 0, 0, 0)
        lay.addWidget(label("Security & privacy", "h1"))
        self.sub = label("", "muted", wrap=True)
        lay.addWidget(self.sub)

        self.unlock = UnlockCard(ctx, "The check-up reads the sign-ins, password changes, two-factor devices, "
                                      "synced contacts and advertisers listed in your full download.")
        self.unlock.unlocked.connect(self.refresh)
        lay.addWidget(self.unlock)

        self.body = QtWidgets.QWidget()
        bl = QtWidgets.QVBoxLayout(self.body)
        bl.setContentsMargins(0, 0, 0, 0)
        bl.setSpacing(16)
        self.t_look = Tile("To look at", icon="warn", color=5)
        self.t_logins = Tile("Sign-ins", icon="lock", color=0)
        self.t_dev = Tile("Kinds of device", icon="person", color=3)
        self.t_ips = Tile("Internet addresses", icon="search", color=1)
        bl.addWidget(tiles_row([self.t_look, self.t_logins, self.t_dev, self.t_ips]))

        c, self.check_l = card("Check-up", spacing=4)
        bl.addWidget(c)
        c, self.track_l = card("What Instagram tracks", spacing=4)
        self.track_card = c
        bl.addWidget(c)

        row = QtWidgets.QHBoxLayout()
        row.setSpacing(14)
        c, cl = card("Sign-ins per year")
        self.chart = BarChart(height=200, color=3)
        cl.addWidget(self.chart)
        cl.addStretch(1)
        row.addWidget(c, 3)
        c, self.dev_l = card("Devices", spacing=4)
        row.addWidget(c, 2)
        bl.addLayout(row)
        c, self.hist_l = card("Profile history", spacing=4)
        bl.addWidget(c)
        bl.addStretch(1)
        lay.addWidget(self.body)
        lay.addStretch(1)
        self._rows = []

    def _clear(self, lay, keep=1):
        while lay.count() > keep:                    # keep the card title
            it = lay.takeAt(keep)
            if it.widget():
                it.widget().deleteLater()

    def refresh(self):
        act = self.ctx.activity
        self.unlock.setVisible(not act)
        self.body.setVisible(bool(act))
        if not act:
            self.unlock.refresh()
            self.sub.setText("A check-up of your account's security from Instagram's own records. "
                             "Each fix opens Instagram's settings page: SlowUnfollow changes nothing here.")
            return
        date = insights.download_date(act)
        self.sub.setText(f"From your download{' of ' + date if date else ''}. Each fix opens Instagram's own "
                         f"settings page: SlowUnfollow changes nothing here.")
        items = insights.checkup(act)
        devs = insights.devices(act)
        logins = (act.get("security") or {}).get("logins") or []
        warn = sum(i["tone"] == "warn" for i in items)
        self.t_look.set(warn, "Everything looks fine" if not warn else "See the check-up below")
        self.t_logins.set(len(logins), f"Since {datetime.fromtimestamp(logins[0][0]):%Y}" if logins and logins[0][0] else "")
        self.t_dev.set(len(devs), devs[0]["device"] if devs else "")
        self.t_ips.set(len({l[2] for l in logins if l[2]}), "Changes with every network you use")

        self._clear(self.check_l)
        for i, it in enumerate(items):
            if i:
                self.check_l.addWidget(sep())
            self.check_l.addWidget(self._check_row(it))
        self.chart.set([(str(y), n) for y, n in insights.logins_per_year(act).items()])

        self._clear(self.track_l)
        tracked = insights.tracked(act)
        self.track_card.setVisible(bool(tracked))
        self.track_l.addWidget(label("From the logs in your download: what you looked at, as Instagram recorded it.",
                                     "small", wrap=True))
        for i, it in enumerate(tracked):
            if i:
                self.track_l.addWidget(sep())
            self.track_l.addWidget(self._check_row(dict(it, tone="info", fix="Review", icon="eye")))

        self._clear(self.dev_l)
        newest = max((d["last"] for d in devs), default=0)
        for i, d in enumerate(devs[:8]):
            if i:
                self.dev_l.addWidget(sep())
            w = QtWidgets.QWidget()
            r = QtWidgets.QVBoxLayout(w)
            r.setContentsMargins(0, 6, 0, 6)
            r.setSpacing(1)
            new = d["first"] and newest - d["first"] <= 30 * insights.DAY
            title = label(html.escape(d["device"]) + ("  ·  <b style='color:%s'>New</b>" % TONES["amber"] if new else ""), "rowTitle")
            title.setTextFormat(Qt.RichText)
            r.addWidget(title)
            span = (f"{datetime.fromtimestamp(d['first']):%Y} – {datetime.fromtimestamp(d['last']):%b %Y}"
                    if d["first"] else "")
            r.addWidget(label(f"{d['logins']:,} {plural(d['logins'], 'sign-in')} · {span} · "
                              f"{d['ips']} {plural(d['ips'], 'address', 'addresses')}", "rowHint"))
            self.dev_l.addWidget(w)
        if len(devs) > 8:
            self.dev_l.addWidget(label(f"and {len(devs) - 8} more", "small"))
        self.dev_l.addStretch(1)

        # profile history: when the account was made, name / username / bio changes, private or public
        self._clear(self.hist_l)
        events = list(reversed(insights.profile_events(act)))
        for i, (ts, text) in enumerate(events[:20]):
            if i:
                self.hist_l.addWidget(sep())
            w = QtWidgets.QWidget()
            r = QtWidgets.QHBoxLayout(w)
            r.setContentsMargins(0, 6, 0, 6)
            r.setSpacing(16)
            when = label(f"{datetime.fromtimestamp(ts):%d %b %Y}", "rowHint")
            when.setFixedWidth(96)
            r.addWidget(when)
            r.addWidget(label(text, "rowTitle", wrap=True, plain=True), 1)
            self.hist_l.addWidget(w)
        if not events:
            self.hist_l.addWidget(label("No profile changes in your download.", "muted"))
        elif len(events) > 20:
            self.hist_l.addWidget(label(f"and {len(events) - 20} older changes", "small"))

    def _check_row(self, it):
        w = QtWidgets.QWidget()
        lay = QtWidgets.QHBoxLayout(w)
        lay.setContentsMargins(0, 8, 0, 8)
        lay.setSpacing(14)
        icon, tone = TONE[it["tone"]]
        icon = it.get("icon", icon)
        lay.addWidget(IconChip(icon, TONES[tone], 36), 0, Qt.AlignTop)
        text = QtWidgets.QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(label(it["title"], "rowTitle", wrap=True, plain=True))     # may name apps or sites
        text.addWidget(label(it["text"], "rowHint", wrap=True, plain=True))
        lay.addLayout(text, 1)
        if it["fix"]:
            lay.addWidget(button(it["fix"], "primary" if it["tone"] == "warn" else None,
                                 lambda _=False, u=it["url"]: open_url(u)), 0, Qt.AlignVCenter)
        return w
