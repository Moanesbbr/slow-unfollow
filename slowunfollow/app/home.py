"""Home: what the cleanup is doing, in four calm cards. Status with one main button; progress with
the days left; today against the daily limit; the account in three numbers; recent actions in
plain words."""

from __future__ import annotations

import os
import time

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from .. import engine, store, workflow
from ..pace import DAY
from ..words import plural
from . import procs
from .pages import ensure_risk_accepted, status_of
from .people_data import days_left, pending_requests, recent_rows
from .people_list import PeopleView
from .theme import TONES
from .fresh import FreshBanner
from .star import StarPrompt
from .widgets import RingChart, _c, ask, button, card, label, scroll_page


class HourStrip(QtWidgets.QWidget):
    """24 bars, one per hour: how likely this PC is on then (learned, not set), and where "now" is."""

    def __init__(self):
        super().__init__()
        self.values = []
        self.now = None                               # hour as a float, or None
        self.setMinimumHeight(96)
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)

    def set(self, values, now):
        self.values, self.now = list(values or []), now
        self.update()

    def paintEvent(self, _):
        if len(self.values) != 24:
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        w, h = self.width(), self.height()
        axis = 18                                     # room for the hour labels
        top = 14                                      # room for the "now" label
        slot = w / 24
        f = QtGui.QFont(self.font())
        f.setPixelSize(10)
        p.setFont(f)
        for i, v in enumerate(self.values):
            bh = max(3.0, (h - axis - top) * v)
            r = QtCore.QRectF(i * slot + 2, h - axis - bh, slot - 4, bh)
            p.setPen(Qt.NoPen)
            p.setBrush(_c("accent", 0.25 + 0.75 * v))
            p.drawRoundedRect(r, 3, 3)
        p.setPen(_c("faint"))
        for hr in (0, 6, 12, 18):
            p.drawText(QtCore.QRectF(hr * slot, h - axis + 4, slot * 3, axis - 4), Qt.AlignLeft | Qt.AlignTop,
                       f"{hr:02d}:00")
        if self.now is not None:
            x = self.now * slot
            p.setPen(QtGui.QPen(_c("text"), 1.5, Qt.DashLine))
            p.drawLine(QtCore.QPointF(x, top), QtCore.QPointF(x, h - axis))
            p.setPen(_c("text"))
            p.drawText(QtCore.QRectF(x - 30, 0, 60, top), Qt.AlignCenter, "now")


class HomePage(QtWidgets.QWidget):
    def __init__(self, ctx, go):
        super().__init__()
        self.ctx, self.go = ctx, go
        area, lay = scroll_page()
        QtWidgets.QVBoxLayout(self).addWidget(area)
        self.layout().setContentsMargins(0, 0, 0, 0)

        head, hl = card()
        row = QtWidgets.QHBoxLayout()
        text = QtWidgets.QVBoxLayout()
        text.setSpacing(4)
        self.headline = label("", "h1")
        self.detail = label("", "muted", wrap=True)
        text.addWidget(self.headline)
        text.addWidget(self.detail)
        wf = QtWidgets.QHBoxLayout()
        wf.setSpacing(10)
        self.wf_line = label("", "small")
        self.wf_switch = button("Switch", "link", self.switch_workflow)
        wf.addWidget(self.wf_line)
        wf.addWidget(self.wf_switch)
        wf.addStretch(1)
        text.addLayout(wf)
        row.addLayout(text, 1)
        self.start_b = button("Start", "primary", self.start)
        self.pause_b = button("Pause", slot=self.pause)
        self.resume_b = button("Resume", "primary", self.resume)
        self.signin_b = button("Sign in to Instagram", "primary", lambda: go("settings", "signin"))
        for b in (self.signin_b, self.start_b, self.resume_b, self.pause_b):
            row.addWidget(b, 0, Qt.AlignVCenter)
        hl.addLayout(row)
        lay.addWidget(head)

        # the requests you sent: Instagram's app doesn't show this list, the download does. The app's
        # flex, so it sits right under the status, in the accent colour, with the number big.
        self.req_card = QtWidgets.QFrame()
        self.req_card.setObjectName("featureCard")
        self.req_card.setAttribute(Qt.WA_StyledBackground, True)
        row = QtWidgets.QHBoxLayout(self.req_card)
        row.setContentsMargins(22, 18, 22, 18)
        row.setSpacing(18)
        num = QtWidgets.QVBoxLayout()
        num.setSpacing(0)
        self.req_count = label("", "featureNumber")
        self.req_count.setAlignment(Qt.AlignCenter)
        self.req_count_sub = label("waiting", "small")
        self.req_count_sub.setAlignment(Qt.AlignCenter)
        num.addWidget(self.req_count)
        num.addWidget(self.req_count_sub)
        row.addLayout(num)
        t = QtWidgets.QVBoxLayout()
        t.setSpacing(4)
        badge = label("Not shown in Instagram's app", "featureBadge")
        t.addWidget(badge, 0, Qt.AlignLeft)
        self.req_title = label("", "h2", wrap=True)
        self.req_text = label("", "muted", wrap=True)
        t.addWidget(self.req_title)
        t.addWidget(self.req_text)
        row.addLayout(t, 1)
        self.req_see = button("See them", slot=lambda: go("requests"))
        self.req_cancel = button("Cancel them all", "primary", self.cancel_requests)
        row.addWidget(self.req_see, 0, Qt.AlignVCenter)
        row.addWidget(self.req_cancel, 0, Qt.AlignVCenter)
        lay.addWidget(self.req_card)

        self.fresh = FreshBanner(ctx, self.refresh)        # lists getting old / what a new download changed
        lay.addWidget(self.fresh)
        self.star = StarPrompt(self, ctx)                  # a popup, once, after the cleanup has clearly helped

        cards = QtWidgets.QHBoxLayout()
        cards.setSpacing(14)
        c, cl = card("Progress")
        self.ring = RingChart(160)
        cl.addWidget(self.ring)
        cards.addWidget(c, 5)
        c, cl = card("Today")
        self.today = label("-", "big")
        self.today_sub = label("", "muted", wrap=True)
        self.today_bar = QtWidgets.QProgressBar()
        self.today_bar.setTextVisible(False)
        cl.addStretch(1)
        cl.addWidget(self.today)
        cl.addWidget(self.today_bar)
        cl.addWidget(self.today_sub)
        cl.addStretch(1)
        cards.addWidget(c, 3)
        c, cl = card("Your account")
        self.acc_rows = {}
        for key, name in (("followers", "Followers"), ("following", "Following"), ("mutuals", "Mutuals"),
                          ("requests", "Requests you sent")):
            r = QtWidgets.QHBoxLayout()
            r.addWidget(label(name, "muted"))
            r.addStretch(1)
            v = label("-", "rowTitle")
            r.addWidget(v)
            self.acc_rows[key] = v
            cl.addLayout(r)
        self.acc_note = label("", "small", wrap=True)
        cl.addStretch(1)
        cl.addWidget(self.acc_note)
        cards.addWidget(c, 3)
        lay.addLayout(cards)

        # what the engine learned about when this PC is on, and how it uses it today
        self.rhythm_badge = label("", "small")
        self.rhythm_card, rl = card("Your PC's rhythm", action=self.rhythm_badge)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(22)
        left = QtWidgets.QVBoxLayout()
        left.setSpacing(6)
        self.strip = HourStrip()
        left.addWidget(self.strip)
        self.rhythm_usual = label("", "small", wrap=True)
        left.addWidget(self.rhythm_usual)
        row.addLayout(left, 3)
        right = QtWidgets.QVBoxLayout()
        right.setSpacing(4)
        self.rhythm_rate = label("", "big")
        self.rhythm_plan = label("", "muted", wrap=True)
        right.addWidget(self.rhythm_rate)
        right.addWidget(self.rhythm_plan)
        right.addStretch(1)
        row.addLayout(right, 2)
        rl.addLayout(row)
        rl.addWidget(label("SlowUnfollow learns when this PC is usually on, so each day's actions are spread over "
                           "the hours it will really be on: not crammed into an evening, not cut short when it goes "
                           "to sleep. Recent days count more, weekdays and weekends apart. It stays on this PC.",
                           "rowHint", wrap=True))
        lay.addWidget(self.rhythm_card)

        see = button("See everyone →", "link", lambda: go("people"))
        c, cl = card("Recent", action=see)
        self.recent = PeopleView("Nothing yet. The first actions show up here.")
        self.recent.setMinimumHeight(8 * 58)
        self.recent.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        cl.addWidget(self.recent)
        lay.addWidget(c)
        lay.addStretch(1)

    # ---- buttons
    def start(self):
        if not self.ctx.queue():
            self.go("people")
            return
        if not ensure_risk_accepted(self, self.ctx):
            return
        state, msg = procs.start_engine(self.ctx.account)
        if state == "other":
            QtWidgets.QMessageBox.warning(self, "SlowUnfollow", msg)
        QtCore.QTimer.singleShot(1500, self.refresh)

    def pause(self):
        open(store.file_in(self.ctx.account, "PAUSE"), "w").close()
        self.refresh()

    def resume(self):
        p = store.file_in(self.ctx.account, "PAUSE")
        if os.path.exists(p):
            os.remove(p)
        if not procs.running_for(self.ctx.account) and self.ctx.queue():
            procs.start_engine(self.ctx.account)
        self.refresh()

    # ---- the requests you sent
    def fill_requests(self, pending, st):
        acc = self.ctx.account
        queued = sum(1 for i in workflow.items(acc, workflow.REQUESTS) if i.get("kind") == "cancel_request")
        self.req_card.setVisible(bool(pending or queued))
        oldest = next((ts for _, ts in pending if ts), None)
        first = f"The oldest has waited since {time.strftime('%Y', time.localtime(oldest))}. " if oldest else ""
        if queued:
            later = workflow.active(acc) != workflow.REQUESTS
            self.req_count.setText(f"{queued:,}")
            self.req_count_sub.setText("to cancel")
            self.req_title.setText("Cancelling your old follow requests")
            self.req_text.setText(("They start when the cleanup is done. " if later else "Running now, slowly. ")
                                  + "Instagram's app doesn't show this list; SlowUnfollow found it in your download.")
        else:
            self.req_count.setText(f"{len(pending):,}")
            self.req_count_sub.setText("waiting")
            self.req_title.setText(f"Follow {plural(len(pending), 'request')} you sent, still waiting")
            self.req_text.setText(f"{first}Instagram's app has no screen for this list; SlowUnfollow found it in "
                                  "your data download. Cancel them all, slowly, or pick which ones.")
        self.req_cancel.setVisible(not queued and bool(pending))

    def cancel_requests(self):
        self.go("requests", "cancel_all")

    # ---- the learned PC hours
    def fill_rhythm(self, st, running):
        plan = st.get("plan") or {}
        by_hour = plan.get("by_hour") or []
        self.rhythm_card.setVisible(len(by_hour) == 24)
        if len(by_hour) != 24:
            return
        days = plan.get("days", 0)
        at = time.localtime(plan.get("at") or time.time())
        weekend = at.tm_wday >= 5
        now = time.localtime()
        self.strip.set(by_hour, now.tm_hour + now.tm_min / 60)
        self.rhythm_badge.setText(f"Learned over {days:.0f} {plural(round(days), 'day')}" if days >= 2
                                  else "Still learning: it gets sharper over the first week")
        self.rhythm_usual.setText(f"Usually on ({'weekends' if weekend else 'weekdays'}): {plan.get('usual') or '–'}")
        rate, left, hours = plan.get("rate", 0), plan.get("left", 0), plan.get("hours", 0)
        self.rhythm_rate.setText(f"~{rate:.0f} actions an hour")
        if not left:
            text = "Today's limit is used up: it carries on when the 24 h window resets."
        else:
            text = (f"This PC is likely on about {hours:.1f} h more in this 24 h window, so the {left} "
                    f"{plural(left, 'action')} left are spread over those hours.")
        if not running:
            text += " (Not running now: the pace picks up from here when it does.)"
        self.rhythm_plan.setText(text)

    # ---- the two workflows
    def fill_workflow(self):
        acc = self.ctx.account
        cur = workflow.active(acc)
        mine, theirs = workflow.items(acc, cur), workflow.items(acc, workflow.other(cur))
        name = {workflow.CLEANUP: "Cleanup", workflow.REQUESTS: "Requests"}
        if not mine and not theirs:
            self.wf_line.setText("")
            self.wf_switch.hide()
            return
        text = f"Now: <b>{name[cur]}</b>" + (f" · {len(mine):,} left" if mine else " · done")
        if theirs:
            text += f"  ·  Waiting: {name[workflow.other(cur)]} ({len(theirs):,})"
        self.wf_line.setText(text)
        self.wf_switch.setText(f"Switch to {name[workflow.other(cur)].lower()}")
        self.wf_switch.setVisible(bool(theirs))

    def switch_workflow(self):
        acc = self.ctx.account
        cur = workflow.active(acc)
        nxt = workflow.other(cur)
        names = {workflow.CLEANUP: "the cleanup", workflow.REQUESTS: "the requests"}
        if ask(self, f"Switch to {names[nxt]}?",
               f"Only one runs at a time. {names[cur].capitalize()} pauses and keeps its place "
               f"({len(workflow.items(acc, cur)):,} left); {names[nxt]} start with the next action.",
               [("no", "Cancel", None), ("yes", "Switch", "primary")], icon="sync") != "yes":
            return
        workflow.switch(acc, nxt, self.ctx.snap)
        procs.start_engine(acc)
        self.refresh()

    # ---- data
    def refresh(self):
        ctx = self.ctx
        if not ctx.account:
            return
        tone, head, detail = status_of(ctx)
        self.headline.setText(f"<span style='color:{TONES[tone]}'>●</span>&nbsp; {head}")
        self.detail.setText(detail)
        st = ctx.state()
        paused = os.path.exists(store.file_in(ctx.account, "PAUSE"))
        running = procs.running_for(ctx.account)
        has_work = bool(ctx.queue())
        needs_sign_in = tone == "red" and head in ("Needs you", "Sign in first")
        self.signin_b.setVisible(needs_sign_in)
        self.resume_b.setVisible(paused and not needs_sign_in)
        self.pause_b.setVisible(has_work and running and not paused)
        self.start_b.setVisible(not paused and not running and not needs_sign_in)
        self.start_b.setText("Start" if has_work else "Choose who goes")

        tot = st.get("total", {})
        done = sum(tot.get(k, 0) for k in engine.COUNT.values())
        kept = tot.get("skip_mutual", 0) + tot.get("kept_live", 0) + tot.get("skip_gone", 0)
        left = st.get("queue_left", len(st.get("queue") or ctx.queue()))
        whole = done + kept + left
        d = days_left(left, ctx.cfg)
        self.ring.set([("Done", done, 4), ("Kept / skipped", kept, 3), ("Left", left, 0)],
                      f"{done / whole:.0%}" if whole else "–",
                      (f"~{d} {plural(d, 'day')} left" if left else "all done") if whole else "nothing planned")

        w, t = st.get("window"), time.time()
        if w and t < w["start"] + DAY:
            n, cap = w["stats"].get("actions", 0), w["cap"]
            self.today.setText(f"{n} / {cap}")
            self.today_bar.setMaximum(max(cap, 1))
            self.today_bar.setValue(min(n, cap))
            self.today_sub.setText(f"actions in this 24 h window · resets {time.strftime('%H:%M', time.localtime(w['start'] + DAY))}")
        else:
            lim = ctx.cfg["limits"]["per_day"]
            self.today.setText("0")
            self.today_bar.setValue(0)
            self.today_sub.setText(f"up to {lim[0]}–{lim[1]} a day, starting with the next action")

        s = ctx.snap
        if s:
            pending = pending_requests(s, {d[0] for d in self.ctx.done_log()})
            for key, v in (("followers", len(s.followers)), ("following", len(s.following)),
                           ("mutuals", len(s.mutuals)), ("requests", len(pending))):
                self.acc_rows[key].setText(f"{v:,}")
            self.fill_requests(pending, st)
            age = ctx.days_since_export()
            self.acc_note.setText(f"From your Instagram download of {s.taken_at}"
                                  + (f" ({age} days ago)" if age else ""))
        self.fill_rhythm(st, running and not paused)
        self.fill_workflow()
        self.fresh.refresh()
        self.star.refresh(done, quiet=tone == "red" or self.fresh.isVisibleTo(self))
        self.recent.set_rows(recent_rows(self.ctx.done_log()))
