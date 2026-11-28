"""Requests: the follow requests you sent (still waiting) and the ones you received, in one place.

Instagram's app doesn't show the requests you've sent; the data download does. Filter the list on
the left, then act on exactly what you see: cancel the requests you sent, accept or decline the
ones you received (Beta). A star keeps someone out of any action. Everything is done slowly by the
cleanup engine, with a live check first."""

from __future__ import annotations

import time
from datetime import datetime

from PySide6 import QtCore, QtWidgets

from .. import engine, rules, workflow
from ..snapshot import day
from ..words import plural
from . import procs
from .filters import Chips, Section, ToggleRow, panel
from .pages import ensure_risk_accepted
from .people_data import ago, days_left, waiting
from .people_list import PeopleList
from .widgets import Segmented, ask, button, label

AGES = [("30", "1 month"), ("182", "6 months"), ("365", "1 year"), ("1095", "3 years")]
SENT_CHIPS = [("all", "All"), ("waiting", "Waiting"), ("queued", "Will cancel"), ("done", "Cancelled")]
RECEIVED_CHIPS = [("all", "All"), ("waiting", "Waiting"), ("queued", "Will answer"), ("done", "Answered")]


# ---------------------------------------------------------------- data (no Qt: easy to test)

def sent_records(snap, done, queue):
    """Requests you sent: [{u, ts, state, follows_you}] where state is waiting | queued | done."""
    done_map = {u: pill for u, pill, _, _ in done}
    queued = {i["u"] for i in queue if i.get("kind") == "cancel_request" and i["u"] not in done_map}
    out = []
    for u, e in snap.requests_sent.items():
        if u in snap.following:
            continue                                   # accepted since the download
        state = "done" if done_map.get(u) == "Cancelled" else "queued" if u in queued else \
            "done" if u in done_map else "waiting"
        out.append({"u": u, "ts": e.timestamp, "state": state, "follows_you": u in snap.followers,
                    "pill": done_map.get(u)})
    return out


def received_records(snap, done, queue):
    """Requests you received: [{u, ts, state, you_follow, name, decision}]."""
    done_map = {u: pill for u, pill, _, _ in done}
    decided = {i["u"]: i["kind"] for i in queue
               if i.get("kind") in ("accept_request", "decline_request") and i["u"] not in done_map}
    out = []
    for u, e in snap.requests_received.items():
        state = "done" if done_map.get(u) in ("Accepted", "Declined") else "queued" if u in decided else "waiting"
        out.append({"u": u, "ts": e.timestamp, "state": state, "you_follow": u in snap.following, "name": e.name,
                    "decision": decided.get(u), "pill": done_map.get(u)})
    return out


def filter_records(records, older_than_days=0, years=(), who="all", bots=False, words=(), now=None):
    """The filters of the panel. who: all | follows_you | not_follows_you | you_follow | not_you_follow."""
    now = now or time.time()
    words = [w.lower() for w in words if w]
    out = []
    for r in records:
        ts = r.get("ts")
        if older_than_days and (not ts or now - ts < older_than_days * 86400):
            continue
        if years and (not ts or day(ts)[:4] not in years):
            continue
        if who == "follows_you" and not r.get("follows_you"):
            continue
        if who == "not_follows_you" and r.get("follows_you"):
            continue
        if who == "you_follow" and not r.get("you_follow"):
            continue
        if who == "not_you_follow" and r.get("you_follow"):
            continue
        if bots and not rules.bot_like(r["u"]):
            continue
        if words and not any(w in r["u"] or w in (r.get("name") or "").lower() for w in words):
            continue
        out.append(r)
    return out


def to_rows(records, sent, safe_names, newest_first=False, now=None):
    rows = []
    for r in sorted(records, key=lambda r: r.get("ts") or 0, reverse=newest_first):
        if sent:
            sub = waiting(r["ts"]) + (" · follows you" if r.get("follows_you") else "")
            pill, tone = {"queued": ("Will cancel", 3), "done": (r.get("pill") or "Cancelled", "muted")}.get(
                r["state"], ("Waiting", "muted"))
        else:
            when = datetime.fromtimestamp(r["ts"]) if r.get("ts") else None
            sub = (f"Asked {ago(when, None if now is None else datetime.fromtimestamp(now))}" if when else "Asked you")
            sub += (" · you follow them" if r.get("you_follow") else "") + (f" · {r['name']}" if r.get("name") else "")
            if r["state"] == "queued":
                pill, tone = ("Will accept", 4) if r.get("decision") == "accept_request" else ("Will decline", 1)
            elif r["state"] == "done":
                pill, tone = r.get("pill") or "Answered", "muted"
            else:
                pill, tone = "Waiting", "muted"
        rows.append({"u": r["u"], "sub": sub, "pill": pill, "tone": tone, "cat": r["state"],
                     "star": r["u"] in safe_names, "can_star": r["state"] != "done"})
    return rows


# ---------------------------------------------------------------- the page

class RequestsPage(QtWidgets.QWidget):
    def __init__(self, ctx, go):
        super().__init__()
        self.ctx, self.go = ctx, go
        self.view = "sent"
        self.setObjectName("root")
        self.timer = QtCore.QTimer(self, singleShot=True, interval=100)
        self.timer.timeout.connect(self.rebuild)
        outer = QtWidgets.QHBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 20)
        outer.setSpacing(18)
        area, pl = panel()
        outer.addWidget(area)
        self.build_panel(pl)

        right = QtWidgets.QVBoxLayout()
        right.setSpacing(12)
        head = QtWidgets.QHBoxLayout()
        head.addWidget(label("Requests", "h1"))
        head.addStretch(1)
        self.switch = Segmented([("sent", "Sent by you"), ("received", "Sent to you")])
        self.switch.changed.connect(self.set_view)
        head.addWidget(self.switch)
        right.addLayout(head)
        self.intro = label("", "muted", wrap=True)
        right.addWidget(self.intro)
        self.sent_list = PeopleList(SENT_CHIPS, "No requests here")
        self.recv_list = PeopleList(RECEIVED_CHIPS, "No requests here")
        for lst in (self.sent_list, self.recv_list):
            lst.starToggled.connect(self.star)
            lst.view.proxy.layoutChanged.connect(self.update_bar)
            lst.view.proxy.rowsInserted.connect(self.update_bar)
            lst.view.proxy.rowsRemoved.connect(self.update_bar)
            lst.catChanged.connect(lambda _: self.update_bar())
            lst.search.textChanged.connect(lambda _: self.update_bar())
            right.addWidget(lst, 1)
        bar = QtWidgets.QWidget()
        bar.setObjectName("actionBar")
        bar.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        bl = QtWidgets.QHBoxLayout(bar)
        bl.setContentsMargins(16, 12, 12, 12)
        self.summary = label("", wrap=True)
        bl.addWidget(self.summary, 1)
        self.beta = label("BETA", "beta")
        bl.addWidget(self.beta)
        self.stop_b = button("Stop cancelling", slot=self.stop_cancelling)
        self.cancel_b = button("Cancel", "primary", self.cancel_shown)
        self.decline_b = button("Decline", slot=lambda: self.answer_shown(False))
        self.accept_b = button("Accept", "primary", lambda: self.answer_shown(True))
        for b in (self.stop_b, self.cancel_b, self.decline_b, self.accept_b):
            bl.addWidget(b)
        right.addWidget(bar)
        outer.addLayout(right, 1)
        self.set_view("sent")

    def build_panel(self, lay):
        # requests you sent
        self.sent_panel = QtWidgets.QWidget()
        sp = QtWidgets.QVBoxLayout(self.sent_panel)
        sp.setContentsMargins(0, 0, 0, 0)
        sp.setSpacing(14)
        sec = Section("Show")
        self.s_age = Chips(AGES, multi=False, per_row=2)
        self.s_t_age = sec.add(ToggleRow("Waiting longer than", "", self.s_age))
        self.s_years = Chips()
        self.s_t_years = sec.add(ToggleRow("Sent in these years", "", self.s_years))
        self.s_who = Chips([("all", "Anyone"), ("follows_you", "Follows you"),
                            ("not_follows_you", "Doesn't")], multi=False, per_row=3)
        sec.add(label("Who", "rowTitle"))
        sec.add(self.s_who)
        self.s_t_bot = sec.add(ToggleRow("Usernames that look like bots"))
        self.s_words = QtWidgets.QLineEdit()
        self.s_words.setPlaceholderText("travel, shop, …")
        self.s_t_words = sec.add(ToggleRow("Names with these words", "", self.s_words))
        sp.addWidget(sec)
        sec = Section("Order", open_=False)
        self.s_order = Chips([("oldest", "Oldest first"), ("newest", "Newest first")], multi=False, per_row=2)
        sec.add(self.s_order)
        sp.addWidget(sec)
        sec = Section("Quick picks")
        sec.add(button("Everything older than a year", slot=lambda: self.quick_sent(365)))
        sec.add(button("Everything older than 3 years", slot=lambda: self.quick_sent(1095)))
        sec.add(button("Show all", "link", lambda: self.quick_sent(0)))
        sp.addWidget(sec)
        sp.addStretch(1)
        lay.addWidget(self.sent_panel)

        # requests you received
        self.recv_panel = QtWidgets.QWidget()
        rp = QtWidgets.QVBoxLayout(self.recv_panel)
        rp.setContentsMargins(0, 0, 0, 0)
        rp.setSpacing(14)
        sec = Section("Show")
        self.r_who = Chips([("all", "Anyone"), ("you_follow", "You follow"),
                            ("not_you_follow", "You don't")], multi=False, per_row=3)
        sec.add(label("Who", "rowTitle"))
        sec.add(self.r_who)
        self.r_age = Chips(AGES, multi=False, per_row=2)
        self.r_t_age = sec.add(ToggleRow("Asked longer ago than", "", self.r_age))
        self.r_years = Chips()
        self.r_t_years = sec.add(ToggleRow("Asked in these years", "", self.r_years))
        self.r_t_bot = sec.add(ToggleRow("Usernames that look like bots"))
        self.r_words = QtWidgets.QLineEdit()
        self.r_words.setPlaceholderText("names or words")
        self.r_t_words = sec.add(ToggleRow("Names with these words", "", self.r_words))
        rp.addWidget(sec)
        sec = Section("Order", open_=False)
        self.r_order = Chips([("oldest", "Oldest first"), ("newest", "Newest first")], multi=False, per_row=2)
        sec.add(self.r_order)
        rp.addWidget(sec)
        sec = Section("Quick picks")
        sec.add(button("Accept people I follow", slot=lambda: self.quick_received("you_follow", True)))
        sec.add(button("Decline usernames that look like bots", slot=lambda: self.quick_received("bots", False)))
        sec.add(button("Show all", "link", lambda: self.quick_received(None, None)))
        rp.addWidget(sec)
        rp.addStretch(1)
        lay.addWidget(self.recv_panel)

        for c in (self.s_age, self.s_years, self.s_who, self.s_order, self.r_who, self.r_age, self.r_years, self.r_order):
            c.changed.connect(self.timer.start)
        for t in (self.s_t_age, self.s_t_years, self.s_t_bot, self.s_t_words, self.r_t_age, self.r_t_years,
                  self.r_t_bot, self.r_t_words):
            t.changed.connect(self.timer.start)
        for w in (self.s_words, self.r_words):
            w.textChanged.connect(self.timer.start)
        for c, k in ((self.s_who, "all"), (self.r_who, "all"), (self.s_order, "oldest"), (self.r_order, "oldest"),
                     (self.s_age, "365"), (self.r_age, "30")):
            c.set_checked([k])

    # ---- view
    def set_view(self, view):
        self.view = view
        self.switch.set_value(view)
        sent = view == "sent"
        self.sent_panel.setVisible(sent)
        self.recv_panel.setVisible(not sent)
        self.sent_list.setVisible(sent)
        self.recv_list.setVisible(not sent)
        self.rebuild()

    def refresh(self):
        if not self.ctx.snap:
            return
        snap = self.ctx.snap
        for chips, data in ((self.s_years, snap.requests_sent), (self.r_years, snap.requests_received)):
            counts = {}
            for e in data.values():
                if e.timestamp:
                    y = day(e.timestamp)[:4]
                    counts[y] = counts.get(y, 0) + 1
            keep = chips.checked()
            chips.set_items([(y, f"{y} · {n:,}") for y, n in sorted(counts.items())], keep)
        self.rebuild()

    def filters(self, sent):
        if sent:
            return dict(older_than_days=int((self.s_age.checked() or ["0"])[0]) if self.s_t_age.on() else 0,
                        years=self.s_years.checked() if self.s_t_years.on() else (),
                        who=(self.s_who.checked() or ["all"])[0], bots=self.s_t_bot.on(),
                        words=[w.strip() for w in self.s_words.text().split(",")] if self.s_t_words.on() else ())
        return dict(older_than_days=int((self.r_age.checked() or ["0"])[0]) if self.r_t_age.on() else 0,
                    years=self.r_years.checked() if self.r_t_years.on() else (),
                    who=(self.r_who.checked() or ["all"])[0], bots=self.r_t_bot.on(),
                    words=[w.strip() for w in self.r_words.text().split(",")] if self.r_t_words.on() else ())

    def rebuild(self):
        ctx = self.ctx
        if not ctx.snap:
            return
        done, safe = self.ctx.done_log(), ctx.safe.all_for()
        queue = workflow.items(ctx.account, workflow.REQUESTS)
        snap = ctx.snap
        self.sent_all = sent_records(snap, done, queue)
        self.recv_all = received_records(snap, done, queue)
        self.switch.buttons["sent"].setText(f"Sent by you  {sum(r['state'] != 'done' for r in self.sent_all):,}")
        self.switch.buttons["received"].setText(f"Sent to you  {sum(r['state'] != 'done' for r in self.recv_all):,}")
        sent = self.view == "sent"
        lst = self.sent_list if sent else self.recv_list
        records = filter_records(self.sent_all if sent else self.recv_all, **self.filters(sent))
        newest = ((self.s_order if sent else self.r_order).checked() or ["oldest"])[0] == "newest"
        lst.set_rows(to_rows(records, sent, safe, newest))
        if sent:
            oldest = min((r["ts"] for r in self.sent_all if r["ts"] and r["state"] == "waiting"), default=None)
            self.intro.setText("The follow requests you sent that are still waiting. Instagram's app doesn't show "
                               "you this list; it comes from your data download."
                               + (f" The oldest has waited since {time.strftime('%Y', time.localtime(oldest))}."
                                  if oldest else ""))
        else:
            self.intro.setText("People who asked to follow you (only private accounts get requests), from your data "
                               "download." + ("" if snap.is_private else " Your account is public now, so these may "
                                                                          "have been accepted already."))
        self.update_bar()

    def shown(self):
        """The waiting requests the user currently sees (after chips and search), minus anyone starred."""
        lst = self.sent_list if self.view == "sent" else self.recv_list
        proxy, rows = lst.view.proxy, lst.view.model_.rows
        out = []
        for i in range(proxy.rowCount()):
            r = rows[proxy.mapToSource(proxy.index(i, 0)).row()]
            if r["cat"] == "waiting" and not r.get("star"):
                out.append(r["u"])
        return out

    def update_bar(self):
        if not hasattr(self, "sent_all"):
            return
        sent = self.view == "sent"
        n = len(self.shown())
        queued = sum(r["state"] == "queued" for r in (self.sent_all if sent else self.recv_all))
        self.beta.setVisible(not sent)
        self.cancel_b.setVisible(sent)
        self.stop_b.setVisible(sent and queued > 0)
        self.accept_b.setVisible(not sent)
        self.decline_b.setVisible(not sent)
        self.cancel_b.setText(f"Cancel {n:,} {plural(n, 'request')}")
        self.accept_b.setText(f"Accept {n:,}")
        self.decline_b.setText(f"Decline {n:,}")
        for b in (self.cancel_b, self.accept_b, self.decline_b):
            b.setEnabled(n > 0)
        what = "cancel" if sent else "answer"
        # n counts what the button acts on: starred and already queued rows are shown but left out
        rows = (self.sent_list if sent else self.recv_list).view.proxy.rowCount()
        text = (f"<b>{n:,}</b> {plural(n, 'request')} in this list can be {'cancelled' if sent else 'answered'}"
                + (" (starred and already queued ones are left out)" if rows > n else ""))
        if queued:
            text += f" · {queued:,} already queued to {what}"
            if workflow.active(self.ctx.account) != workflow.REQUESTS:
                text += " (they start when the cleanup is done)"
        self.summary.setText(text)

    # ---- quick picks
    def quick_sent(self, older):
        self.s_t_age.set_on(bool(older))
        if older:
            self.s_age.set_checked([str(older)])
        self.s_t_years.set_on(False)
        self.s_t_bot.set_on(False)
        self.s_t_words.set_on(False)
        self.s_who.set_checked(["all"])
        self.sent_list.select("waiting" if older else "all")
        self.rebuild()

    def quick_received(self, what, accept):
        self.r_t_age.set_on(False)
        self.r_t_years.set_on(False)
        self.r_t_words.set_on(False)
        self.r_who.set_checked(["you_follow" if what == "you_follow" else "all"])
        self.r_t_bot.set_on(what == "bots")
        self.recv_list.select("waiting" if what else "all")
        self.rebuild()
        if accept is not None:
            self.answer_shown(accept)

    # ---- actions
    def star(self, u, on):
        (self.ctx.safe.add if on else self.ctx.safe.remove)(u)
        self.ctx.save_safe()
        self.rebuild()

    def _queue(self, title, text, new_items, keep_kinds, verb, icon, color):
        """Add requests to the requests workflow (a newer decision for the same person wins).
        When the cleanup is running, the user picks: switch now, or run the requests after it."""
        ctx, acc = self.ctx, self.ctx.account
        other = engine.running_account()
        if other not in (None, acc):             # another account, or another data folder's engine
            ask(self, "Another cleanup is running", procs.start_engine(acc)[1], [("ok", "OK", "primary")])
            return False
        cleanup_running = workflow.active(acc) == workflow.CLEANUP and bool(workflow.items(acc, workflow.CLEANUP))
        if cleanup_running:
            left = len(workflow.items(acc, workflow.CLEANUP))
            text += (f"\n\nThe cleanup is running ({left:,} left). Only one runs at a time: switch to the requests "
                     "now (the cleanup keeps its place), or run them when the cleanup is done?")
            buttons = [("no", "Cancel", None), ("after", "After the cleanup", None), ("now", "Switch now", "primary")]
        else:
            buttons = [("no", "Cancel", None), ("now", verb, "primary")]
        choice = ask(self, title, text, buttons, icon=icon, color=color)
        if choice not in ("now", "after"):
            return False
        new_users = {i["u"] for i in new_items}
        keep = [i for i in workflow.items(acc, workflow.REQUESTS)
                if i.get("kind") in keep_kinds and i["u"] not in new_users]
        others = [i for i in workflow.items(acc, workflow.REQUESTS) if i.get("kind") not in keep_kinds]
        workflow.set_items(acc, workflow.REQUESTS, others + keep + new_items, ctx.snap)
        if choice == "now":
            workflow.switch(acc, workflow.REQUESTS, ctx.snap)
        procs.start_engine(acc)
        self.rebuild()
        return True

    def cancel_shown(self):
        users = self.shown()
        if not users or not ensure_risk_accepted(self, self.ctx):
            return
        n = len(users)
        self._queue(f"Cancel {n:,} follow {plural(n, 'request')}?",
                    f"They're cancelled slowly, one by one (about {days_left(n, self.ctx.cfg)} days for these). "
                    "Anyone you starred is left alone. A cancelled request can't be restored, but you can always "
                    "send a new one.",
                    [rules.Action("cancel_request", u, reason="chosen on Requests").to_item() for u in users],
                    {"cancel_request"}, f"Cancel {n:,}", "send", 3)

    def stop_cancelling(self):
        if ask(self, "Stop cancelling?", "Take the queued cancellations out. Requests already cancelled stay "
               "cancelled.", [("no", "Keep them", None), ("yes", "Stop cancelling", "primary")], icon="send",
               color=3) != "yes":
            return
        acc = self.ctx.account
        rest = [i for i in workflow.items(acc, workflow.REQUESTS) if i.get("kind") != "cancel_request"]
        workflow.set_items(acc, workflow.REQUESTS, rest, self.ctx.snap)
        self.rebuild()

    def answer_shown(self, accept):
        users = self.shown()
        if not users or not ensure_risk_accepted(self, self.ctx):
            return
        n = len(users)
        verb = "Accept" if accept else "Decline"
        kind = "accept_request" if accept else "decline_request"
        self._queue(f"{verb} {n:,} {plural(n, 'request')}? (Beta)",
                    "Done slowly, with a live check first; if Instagram's button isn't where it's expected, nothing "
                    "is clicked. This part is new: watch the first few on Home.",
                    [rules.Action(kind, u, reason="chosen on Requests").to_item() for u in users],
                    {"accept_request", "decline_request"}, f"{verb} {n:,}", "people", 4 if accept else 1)
