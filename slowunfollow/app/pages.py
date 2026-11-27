"""The app's pages. Each has refresh(), called when it is shown and on a timer for live pages."""

from __future__ import annotations

import csv
import os
import time
from collections import deque

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from .. import compare as cmp
from .. import config, engine, rules, stats, store
from ..pace import DAY
from ..safelist import suggest
from . import procs
from .theme import TONES
from .widgets import (BarChart, HoursStrip, NameList, RingChart, Segmented, Tile, ToggleSwitch, button, card,
                      hbox, label, rows_card, scroll_page, setting_row, tiles_row)

RISK = ("Instagram's terms don't allow automated actions, and Instagram may limit or block accounts "
        "that use them. SlowUnfollow acts slowly, like a person, and checks every action live, but it can't "
        "promise anything. You use it on your own account, at your own risk.")

PRESET_TEXT = {
    "keep-mutuals": "Keep only people you follow each other with. Unfollow people who don't follow you back, "
                    "remove followers you don't follow.",
    "unfollow-non-followers": "Unfollow people who don't follow you back. Your followers stay.",
    "remove-fans": "Remove followers you don't follow back. Who you follow stays.",
    "fresh-start": "Unfollow everyone and remove every follower, mutuals too (the safe list still applies).",
    "unfollow-everyone": "Unfollow everyone, mutuals too (the safe list still applies).",
    "remove-everyone": "Remove every follower, mutuals too (the safe list still applies).",
    "cancel-requests": "Cancel the follow requests you sent that were never accepted.",
}
KIND_TEXT = {"unfollow": "Unfollow", "remove": "Remove follower", "cancel_request": "Cancel request",
             "accept_request": "Accept request", "decline_request": "Decline request"}


def open_url(url):
    QtGui.QDesktopServices.openUrl(QtCore.QUrl(url))


def open_folder(path):
    os.makedirs(path, exist_ok=True)
    QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(path))


def ensure_risk_accepted(parent, ctx):
    if ctx.cfg.get("accepted_risk"):
        return True
    box = QtWidgets.QMessageBox(parent)
    box.setWindowTitle("Before SlowUnfollow acts on your account")
    box.setText(RISK)
    box.setStandardButtons(QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.Cancel)
    box.button(QtWidgets.QMessageBox.Yes).setText("I understand, go ahead")
    if box.exec() != QtWidgets.QMessageBox.Yes:
        return False
    ctx.cfg["accepted_risk"] = True
    ctx.save_cfg()
    return True


def removal_check(actions, typed):
    """None when no confirmation is needed or `typed` matches the number of removals, else that number."""
    n = sum(1 for a in actions if a.kind == "remove")
    if not n or typed.strip().replace(",", "").replace(".", "").replace(" ", "") == str(n):
        return None
    return n


def confirm_removals(parent, ctx, actions):
    """Removing a follower can't be undone, so the user types how many before anything is queued."""
    n = removal_check(actions, "")
    if n is None:
        return True
    per_day = sum(ctx.cfg["limits"]["per_day"]) / 2
    text, ok = QtWidgets.QInputDialog.getText(
        parent, "Removals can't be undone",
        f"This removes {n:,} followers. Instagram has no undo for that: they would have to follow you again "
        f"themselves.\n\nThe whole list ({len(actions):,} actions) takes about {len(actions) / per_day:.0f} days, "
        f"and only runs while your PC is on.\n\nType {n} to confirm:")
    if not ok:
        return False
    if removal_check(actions, text) is None:
        return True
    QtWidgets.QMessageBox.information(parent, "Nothing queued", "The number didn't match, so nothing was queued.")
    return False


def status_of(ctx):
    """(tone, headline, detail) for the current account."""
    st = ctx.state()
    t = time.time()
    running = procs.running_for(ctx.account)
    left = st.get("queue_left", len(st.get("queue", [])))
    login = store.read_json_cached(store.file_in(ctx.account, "login.json"), {}) or {}
    if st.get("needs_human") == "language":
        return "red", "Needs you", ("Instagram is shown in another language, and SlowUnfollow reads its English buttons. "
                                    "On instagram.com open Settings → Language and choose English; SlowUnfollow "
                                    "checks again every few minutes.")
    if st.get("needs_human"):
        what = {"login": "Instagram signed you out", "challenge": "Instagram wants a security check",
                "other_account": "Signed in to a different account"}.get(st["needs_human"], st["needs_human"])
        return "red", "Needs you", f"{what}. Press “Sign in to Instagram”."
    if os.path.exists(store.file_in(ctx.account, "PAUSE")):
        return "amber", "Paused", "Paused by you."
    if st.get("paused_until", 0) > t:
        return "amber", "Paused", f"{st.get('pause_reason')}. Resumes {engine.fmt_ts(st['paused_until'])}."
    if not ctx.queue():
        return "grey", "Nothing to do", "Choose a cleanup on the Cleanup page."
    if login.get("state") != "ok":
        return "red", "Sign in first", "Sign in to Instagram so the cleanup can start."
    if not running:
        return "red", "Not running", "The cleanup engine isn't running. Press Start."
    s = st.get("status", "starting")
    if s == "working":
        return "green", "Working", f"{left:,} left."
    if s == "gap":
        nxt = st.get("next_action_at", 0)
        return "green", "Working", f"Next action in about {max(0, int(nxt - t)) // 60 + 1} min. {left:,} left."
    if s in ("24 h limit reached", "hourly limit reached"):
        return "blue", "Resting", f"{s.capitalize()}. {left:,} left."
    if s == "outside active hours":
        return "grey", "Sleeping", f"Outside active hours ({' – '.join(ctx.cfg['active_hours'])})."
    if s == "nothing to do":
        return "grey", "All done", "The queue is empty."
    return "blue", s.capitalize(), f"{left:,} left."


# ===================================================================== Home

class HomePage(QtWidgets.QWidget):
    def __init__(self, ctx, go):
        super().__init__()
        self.ctx, self.go = ctx, go
        area, lay = scroll_page()
        QtWidgets.QVBoxLayout(self).addWidget(area)
        self.layout().setContentsMargins(0, 0, 0, 0)
        head, hl = card()
        self.headline = label("", "h1")
        self.detail = label("", "muted", wrap=True)
        self.start_b = button("Start", "primary", self.start)
        self.pause_b = button("Pause", slot=self.pause)
        self.resume_b = button("Resume", slot=self.resume)
        self.signin_b = button("Sign in to Instagram", slot=lambda: go("settings", "signin"))
        hl.addWidget(self.headline)
        hl.addWidget(self.detail)
        hl.addWidget(hbox(self.start_b, self.pause_b, self.resume_b, self.signin_b))
        lay.addWidget(head)
        self.t_day = Tile("Last 24 h", "Actions in the current 24 h window, against its limit", "calendar", 0)
        self.t_hour = Tile("Last hour", None, "clock", 3)
        self.t_left = Tile("Left", None, "hourglass", 1)
        self.t_eta = Tile("Finishes in", "At the daily limits; nights and PC-off hours included", "flag", 4)
        lay.addWidget(tiles_row([self.t_day, self.t_hour, self.t_left, self.t_eta]))
        mid = QtWidgets.QHBoxLayout()
        mid.setSpacing(14)
        c, cl = card("Progress")
        self.progress = RingChart(170)
        cl.addWidget(self.progress)
        mid.addWidget(c, 2)
        c, cl = card("When your PC is on (learned)")
        self.hours = HoursStrip()
        self.hours_text = label("", "muted", wrap=True)
        cl.addWidget(self.hours)
        cl.addWidget(self.hours_text)
        cl.addStretch(1)
        mid.addWidget(c, 3)
        lay.addLayout(mid)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(14)
        c1, l1 = card("Next up")
        self.next = NameList(150, "Nothing queued")
        l1.addWidget(self.next)
        c2, l2 = card("Recent activity")
        self.recent = QtWidgets.QPlainTextEdit()
        self.recent.setReadOnly(True)
        self.recent.setMinimumHeight(150)
        l2.addWidget(self.recent)
        row.addWidget(c1, 1)
        row.addWidget(c2, 2)
        lay.addLayout(row)
        lay.addStretch(1)

    def start(self):
        if not self.ctx.queue():
            self.go("cleanup")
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
        self.refresh()

    def refresh(self):
        ctx = self.ctx
        if not ctx.account:
            return
        tone, head, detail = status_of(ctx)
        self.headline.setText(f"<span style='color:{TONES[tone]}'>●</span>&nbsp; {head}")
        self.detail.setText(detail)
        st = ctx.state()
        paused = os.path.exists(store.file_in(ctx.account, "PAUSE"))
        has_work = bool(ctx.queue())
        self.pause_b.setVisible(has_work and not paused)
        self.resume_b.setVisible(paused)
        self.start_b.setVisible(not procs.running_for(ctx.account))
        self.start_b.setText("Start" if ctx.queue() else "Choose a cleanup")
        self.signin_b.setVisible(tone == "red" and head in ("Needs you", "Sign in first"))
        w = st.get("window")
        t = time.time()
        if w and t < w["start"] + DAY:
            self.t_day.set(f"{w['stats'].get('actions', 0)} / {w['cap']}", f"resets {engine.fmt_ts(w['start'] + DAY)}")
        else:
            self.t_day.set(0, "the window starts with the next action")
        self.t_hour.set(sum(1 for a in st.get("actions", []) if a > t - 3600))
        q = st.get("queue") or ctx.queue()
        n_left = st.get("queue_left", len(q))         # live; the queue file itself is written every few minutes
        self.t_left.set(n_left, ", ".join(f"{sum(i['kind'] == k for i in q)} {KIND_TEXT[k].lower()}"
                                          for k in KIND_TEXT if any(i["kind"] == k for i in q)))
        lim = ctx.cfg["limits"]["per_day"]
        per_day = (lim[0] + lim[1]) / 2
        self.t_eta.set(f"{n_left / per_day:.0f} days" if n_left else "-", f"at ~{per_day:.0f} a day")
        tot = st.get("total", {})
        done = sum(tot.get(k, 0) for k in engine.COUNT.values())
        kept = tot.get("skip_mutual", 0) + tot.get("kept_live", 0) + tot.get("skip_gone", 0)
        whole = done + kept + n_left
        self.progress.set([("Done", done, 4), ("Kept / skipped", kept, 3), ("Left", n_left, 0)],
                          f"{done / whole:.0%}" if whole else "–", "done" if whole else "no cleanup yet")
        plan = st.get("plan") or {}
        self.hours.set(plan.get("by_hour"))
        self.hours_text.setText(f"Usually on: {plan['usual']}. Learned from {plan['days']} days; the pace only "
                                "speeds up when the PC is likely on for too few hours to finish the day."
                                if plan else "Learned while the cleanup runs.")
        handled = ctx.done()
        self.next.set([(i["u"], KIND_TEXT.get(i["kind"], i["kind"])) for i in q if i["u"] not in handled][:8])
        self.recent.setPlainText("\n".join(tail(store.file_in(ctx.account, "activity.log"), 14)))


def tail(path, n):
    if not os.path.exists(path):
        return ["Nothing yet."]
    with open(path, encoding="utf-8", errors="replace") as fh:
        return [l.rstrip("\n")[11:] for l in deque(fh, n)]


# ===================================================================== Insights

class InsightsPage(QtWidgets.QWidget):
    def __init__(self, ctx, go):
        super().__init__()
        self.ctx = ctx
        area, lay = scroll_page()
        QtWidgets.QVBoxLayout(self).addWidget(area)
        self.layout().setContentsMargins(0, 0, 0, 0)
        self.title = label("", "h1")
        self.sub = label("", "muted", wrap=True)
        lay.addWidget(self.title)
        lay.addWidget(self.sub)
        self.tiles = {k: Tile(n, tip, icon, col) for k, n, tip, icon, col in (
            ("followers", "Followers", None, "people", 0), ("following", "Following", None, "person", 3),
            ("mutuals", "Mutuals", "You follow each other", "heart", 1),
            ("not_following_back", "Not following back", "You follow them, they don't follow you", "send", 5),
            ("fans", "Fans", "They follow you, you don't follow them", "people", 2),
            ("requests_sent_pending", "Your pending requests", "Follow requests you sent, never accepted",
             "hourglass", 4))}
        lay.addWidget(tiles_row(list(self.tiles.values())[:3]))
        lay.addWidget(tiles_row(list(self.tiles.values())[3:]))
        rings = QtWidgets.QHBoxLayout()
        rings.setSpacing(14)
        c1, l1 = card("Your followers")
        self.ring_f = RingChart(170)
        l1.addWidget(self.ring_f)
        c2, l2 = card("People you follow")
        self.ring_g = RingChart(170)
        l2.addWidget(self.ring_g)
        rings.addWidget(c1)
        rings.addWidget(c2)
        lay.addLayout(rings)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(14)
        c1, l1 = card("New followers per year")
        self.ch_f = BarChart("new followers", color=0)
        l1.addWidget(self.ch_f)
        c2, l2 = card("People you followed per year")
        self.ch_g = BarChart("followed", color=1)
        l2.addWidget(self.ch_g)
        row.addWidget(c1)
        row.addWidget(c2)
        lay.addLayout(row)
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(14)
        self.lists = {}
        for i, (key, title, hint) in enumerate((
                ("bursts", "Busiest days", "Many new followers on one day: often a bot wave"),
                ("cf", "Close Friends who don't follow you", ""),
                ("oldest", "Your oldest followers", ""),
                ("other", "More", ""))):
            c, cl = card(title)
            if hint:
                cl.addWidget(label(hint, "muted", wrap=True))
            nl = NameList(140) if key in ("cf", "oldest") else QtWidgets.QPlainTextEdit()
            if isinstance(nl, QtWidgets.QPlainTextEdit):
                nl.setReadOnly(True)
                nl.setMinimumHeight(140)
            cl.addWidget(nl)
            self.lists[key] = nl
            grid.addWidget(c, i // 2, i % 2)
        lay.addLayout(grid)
        lay.addStretch(1)

    def refresh(self):
        s = self.ctx.snap
        if not s:
            return
        r = stats.report(s)
        self.title.setText(f"@{r['account']}")
        days = self.ctx.days_since_export()
        self.sub.setText(f"From Instagram's data export of {r['export_date']}"
                         + (f" ({days} days ago)" if days is not None else "")
                         + f" · {'private' if r['private'] else 'public'} account · ratio {r['ratio']} followers per following")
        for k, t in self.tiles.items():
            t.set(r[k])
        self.tiles["mutuals"].set(r["mutuals"], f"{r['mutuals'] / max(1, r['followers']):.0%} of your followers")
        self.tiles["followers"].set(r["followers"], badge=f"ratio {r['ratio']}" if r["ratio"] else None)
        self.ring_f.set([("Mutuals", r["mutuals"], 0), ("Fans (you don't follow)", r["fans"], 1)],
                        f"{r['followers']:,}", "followers")
        self.ring_g.set([("Mutuals", r["mutuals"], 0), ("Don't follow you back", r["not_following_back"], 5)],
                        f"{r['following']:,}", "following")
        years = sorted(set(r["followers_by_year"]) | set(r["following_by_year"]))
        self.ch_f.set([(y, r["followers_by_year"].get(y, 0)) for y in years])
        self.ch_g.set([(y, r["following_by_year"].get(y, 0)) for y in years])
        self.lists["bursts"].setPlainText("\n".join(f"{b['day']}   +{b['new_followers']} followers"
                                                    for b in r["follow_bursts"]) or "None found.")
        self.lists["cf"].set(r["close_friends_not_following_back"])
        self.lists["oldest"].set([(u, d) for u, d in r["oldest_followers"]])
        by_year = ", ".join(f"{y}: {n}" for y, n in r["requests_sent_by_year"].items())
        other = [f"Close Friends: {r['close_friends']}   Favorites: {r['favorites']}",
                 f"Blocked: {r['blocked']}   Restricted: {r['restricted']}   Hidden story from: {r['hide_story_from']}",
                 f"Requests waiting for you: {r['requests_received']}",
                 f"Recently unfollowed (by you): {r['recently_unfollowed']}",
                 f"Your pending requests by year: {by_year or 'none'}"]
        if r["deleted_accounts_skipped"]:
            other.append(f"Deleted accounts in your lists: {sum(r['deleted_accounts_skipped'].values())}")
        for c in r["username_changes"][:5]:
            other.append(f"Username {c['date'] or '?'}: {c['old'] or '?'} → {c['new']}")
        self.lists["other"].setPlainText("\n".join(other))


# ===================================================================== Cleanup

class CleanupPage(QtWidgets.QWidget):
    def __init__(self, ctx, go):
        super().__init__()
        self.ctx, self.go = ctx, go
        self.plan = None
        outer = QtWidgets.QHBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 24)
        outer.setSpacing(16)
        # left: choices
        left = QtWidgets.QWidget()
        left.setFixedWidth(330)
        ll = QtWidgets.QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(label("Cleanup", "h1"))
        c, cl = card("Goal")
        self.preset = QtWidgets.QComboBox()
        for k in rules.PRESETS:
            self.preset.addItem(k.replace("-", " ").capitalize(), k)
        self.preset_text = label("", "muted", wrap=True)
        self.preset.currentIndexChanged.connect(self._preset_changed)
        cl.addWidget(self.preset)
        cl.addWidget(self.preset_text)
        self.cancel_too = QtWidgets.QCheckBox("Also cancel my pending follow requests")
        cl.addWidget(self.cancel_too)
        ll.addWidget(c)
        c, cl = card("Keep")
        self.keep_cf = QtWidgets.QCheckBox("Close Friends")
        self.keep_fav = QtWidgets.QCheckBox("Favorites")
        self.keep_req = QtWidgets.QCheckBox("Followers I sent a request to")
        self.keep_new = QtWidgets.QSpinBox()
        self.keep_new.setRange(0, 3650)
        self.keep_new.setSuffix(" days")
        self.keep_new.setToolTip("Give new follows time to follow back")
        self.keep_kw = QtWidgets.QLineEdit()
        self.keep_kw.setPlaceholderText("e.g. tn, travel, mycompany")
        self.keep_ver = QtWidgets.QCheckBox("Verified accounts (checked live)")
        self.keep_min = QtWidgets.QSpinBox()
        self.keep_min.setRange(0, 100_000_000)
        self.keep_min.setSingleStep(1000)
        self.keep_min.setSpecialValueText("off")
        self.keep_min.setToolTip("Checked live on their profile right before acting (one extra page view each)")
        self.famous_scope = QtWidgets.QComboBox()
        self.famous_scope.addItem("for both", ["unfollow", "remove"])
        self.famous_scope.addItem("only my followers", ["remove"])
        self.famous_scope.addItem("only people I follow", ["unfollow"])
        for w in (self.keep_cf, self.keep_fav, self.keep_req):
            cl.addWidget(w)
        form = QtWidgets.QFormLayout()
        form.addRow("Follows newer than", self.keep_new)
        form.addRow("Names containing", self.keep_kw)
        cl.addLayout(form)
        cl.addWidget(self.keep_ver)
        form2 = QtWidgets.QFormLayout()
        form2.addRow("With at least", self.keep_min)
        form2.addRow("Famous rule applies", self.famous_scope)
        cl.addLayout(form2)
        ll.addWidget(c)
        c, cl = card("Only")
        self.bot_like = QtWidgets.QCheckBox("Usernames that look like bots")
        self.before = QtWidgets.QLineEdit()
        self.before.setPlaceholderText("YYYY-MM-DD")
        self.after = QtWidgets.QLineEdit()
        self.after.setPlaceholderText("YYYY-MM-DD")
        self.order = QtWidgets.QComboBox()
        self.order.addItem("Oldest first", "oldest")
        self.order.addItem("Newest first", "newest")
        self.limit = QtWidgets.QSpinBox()
        self.limit.setRange(0, 100000)
        self.limit.setSpecialValueText("no limit")
        cl.addWidget(self.bot_like)
        form3 = QtWidgets.QFormLayout()
        form3.addRow("Started before", self.before)
        form3.addRow("Started after", self.after)
        form3.addRow("Order", self.order)
        form3.addRow("At most", self.limit)
        cl.addLayout(form3)
        ll.addWidget(c)
        ll.addWidget(button("Preview", "primary", self.preview))
        ll.addStretch(1)
        lscroll = QtWidgets.QScrollArea()
        lscroll.setWidgetResizable(True)
        lscroll.setFixedWidth(350)
        holder = QtWidgets.QWidget()
        holder.setObjectName("root")
        QtWidgets.QVBoxLayout(holder).addWidget(left)
        holder.layout().setContentsMargins(0, 0, 8, 0)
        lscroll.setWidget(holder)
        outer.addWidget(lscroll)
        # right: preview
        right = QtWidgets.QVBoxLayout()
        self.summary = label("Pick a goal and press Preview. Nothing is done until you press Start.", "h2", wrap=True)
        self.kept = label("", "muted", wrap=True)
        right.addWidget(self.summary)
        right.addWidget(self.kept)
        self.table = QtWidgets.QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["", "Action", "Account", "Since", "Why"])
        self.table.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.table.setShowGrid(False)
        self.table.horizontalHeader().setSectionResizeMode(4, QtWidgets.QHeaderView.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.cellDoubleClicked.connect(lambda r, _: open_url(
            f"https://www.instagram.com/{self.table.item(r, 2).text().lstrip('@')}/"))
        right.addWidget(self.table, 1)
        self.start_b = button("Start cleanup", "primary", self.start)
        self.start_b.setEnabled(False)
        self.safe_b = button("Unticked → safe list", slot=self.unticked_to_safe,
                             tip="Never touch the accounts you unticked")
        self.all_b = button("Tick all", slot=lambda: self._tick(True))
        self.none_b = button("Untick all", slot=lambda: self._tick(False))
        self.csv_b = button("Save as CSV", slot=self.save_csv)
        right.addWidget(hbox(self.start_b, self.all_b, self.none_b, self.safe_b, self.csv_b))
        outer.addLayout(right, 1)

    def _preset_changed(self):
        k = self.preset.currentData()
        self.preset_text.setText(PRESET_TEXT.get(k, ""))
        self.cancel_too.setVisible(k != "cancel-requests")

    def load_settings(self):
        r = self.ctx.cfg["rules"]
        self.preset.setCurrentIndex(max(0, self.preset.findData(r.get("preset", "keep-mutuals"))))
        self._preset_changed()
        self.cancel_too.setChecked(bool(r.get("cancel_requests")))
        self.keep_cf.setChecked(r["keep_close_friends"])
        self.keep_fav.setChecked(r["keep_favorites"])
        self.keep_req.setChecked(r["keep_requested"])
        self.keep_new.setValue(int(r["keep_newer_than_days"]))
        self.keep_kw.setText(", ".join(r["keep_keywords"]))
        self.keep_ver.setChecked(r["keep_verified"])
        self.keep_min.setValue(int(r["keep_min_followers"]))
        self.famous_scope.setCurrentIndex(max(0, [self.famous_scope.itemData(i) for i in range(3)].index(
            r["keep_famous_applies_to"]) if r["keep_famous_applies_to"] in
            [self.famous_scope.itemData(i) for i in range(3)] else 0))
        self.bot_like.setChecked(r["only_bot_like"])
        self.before.setText(r["only_before"])
        self.after.setText(r["only_after"])
        self.order.setCurrentIndex(0 if r["order"] == "oldest" else 1)
        self.limit.setValue(int(r["limit"]))

    def settings(self):
        return {"preset": self.preset.currentData(), "cancel_requests": self.cancel_too.isChecked(),
                "keep_close_friends": self.keep_cf.isChecked(), "keep_favorites": self.keep_fav.isChecked(),
                "keep_requested": self.keep_req.isChecked(), "keep_newer_than_days": self.keep_new.value(),
                "keep_keywords": [k.strip().lower() for k in self.keep_kw.text().split(",") if k.strip()],
                "keep_verified": self.keep_ver.isChecked(), "keep_min_followers": self.keep_min.value(),
                "keep_famous_applies_to": self.famous_scope.currentData(),
                "only_bot_like": self.bot_like.isChecked(), "only_before": self.before.text().strip(),
                "only_after": self.after.text().strip(), "order": self.order.currentData(),
                "limit": self.limit.value()}

    def refresh(self):
        if self.ctx.cfg and self.plan is None:
            self.load_settings()

    def preview(self):
        ctx = self.ctx
        if not ctx.snap:
            return
        s = self.settings()
        for k in ("only_before", "only_after"):
            if s[k] and not QtCore.QDate.fromString(s[k], "yyyy-MM-dd").isValid():
                QtWidgets.QMessageBox.warning(self, "Date", f"Use the format YYYY-MM-DD (e.g. 2020-01-31).")
                return
        ctx.cfg["rules"].update(s)
        ctx.save_cfg()
        self.plan = rules.build_plan(ctx.snap, s, ctx.safe, ctx.done())
        c = self.plan.counts()
        parts = [f"{v:,} × {KIND_TEXT[k].lower()}" for k, v in c.items()]
        days = sum(c.values()) / max(1, sum(ctx.cfg["limits"]["per_day"]) / 2)
        self.summary.setText((" · ".join(parts) or "Nothing to do with these choices")
                             + (f"   (about {days:.0f} days at your pace)" if c else ""))
        kept = sorted(self.plan.kept.items(), key=lambda kv: -len(kv[1]))
        self.kept.setText("Kept: " + ", ".join(f"{len(v):,} {k}" for k, v in kept) if kept else "")
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(self.plan.actions))
        for r, a in enumerate(self.plan.actions):
            chk = QtWidgets.QTableWidgetItem()
            chk.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled)
            chk.setCheckState(Qt.Checked)
            self.table.setItem(r, 0, chk)
            why = a.reason + (f"  · checked live: {', '.join(a.live_checks)}" if a.live_checks else "")
            for col, val in enumerate((KIND_TEXT[a.kind], f"@{a.username}", a.since, why), 1):
                self.table.setItem(r, col, QtWidgets.QTableWidgetItem(val))
        self.table.resizeColumnsToContents()
        self.table.setColumnWidth(2, min(self.table.columnWidth(2), 260))
        self.table.setUpdatesEnabled(True)
        self.start_b.setEnabled(bool(self.plan.actions))

    def _tick(self, on):
        for r in range(self.table.rowCount()):
            self.table.item(r, 0).setCheckState(Qt.Checked if on else Qt.Unchecked)

    def _rows(self, checked):
        want = Qt.Checked if checked else Qt.Unchecked
        return [self.plan.actions[r] for r in range(self.table.rowCount())
                if self.table.item(r, 0).checkState() == want]

    def unticked_to_safe(self):
        if not self.plan:
            return
        names = [a.username for a in self._rows(False)]
        self.ctx.safe.add_many(names, tags=["from cleanup"])
        self.ctx.save_safe()
        QtWidgets.QMessageBox.information(self, "Safe list", f"{len(names)} accounts added to the safe list.")

    def save_csv(self):
        if not self.plan:
            return
        p, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save plan", os.path.expanduser("~/mutuals_plan.csv"),
                                                     "CSV (*.csv)")
        if not p:
            return
        with open(p, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(["action", "username", "since", "reason", "profile"])
            for a in self._rows(True):
                w.writerow([a.kind, a.username, a.since, a.reason, f"https://www.instagram.com/{a.username}/"])

    def start(self):
        ctx = self.ctx
        chosen = self._rows(True)
        if not chosen or not ensure_risk_accepted(self, ctx) or not confirm_removals(self, ctx, chosen):
            return
        kinds = {"unfollow", "remove"} | ({"cancel_request"} if self.settings()["cancel_requests"]
                                          or self.settings()["preset"] == "cancel-requests" else set())
        if procs.engine.running_account() not in (None, ctx.account, "?"):
            QtWidgets.QMessageBox.warning(self, "SlowUnfollow", procs.start_engine(ctx.account)[1])
            return
        engine.write_queue(ctx.account, chosen, ctx.snap.mutuals, ctx.snap.taken_at, replace_kinds=kinds)
        login = store.read_json(store.file_in(ctx.account, "login.json"), {}) or {}
        _, started = procs.start_engine(ctx.account)
        msg = f"{len(chosen):,} actions handed to the cleanup. {started}"
        if login.get("state") != "ok":
            msg += "\n\nSign in to Instagram first (Settings → Sign in), or it will wait for you."
        QtWidgets.QMessageBox.information(self, "Cleanup", msg)
        self.go("home")


# ===================================================================== Requests

class RequestsPage(QtWidgets.QWidget):
    def __init__(self, ctx, go):
        super().__init__()
        self.ctx, self.go = ctx, go
        area, lay = scroll_page()
        QtWidgets.QVBoxLayout(self).addWidget(area)
        self.layout().setContentsMargins(0, 0, 0, 0)
        lay.addWidget(label("Follow requests", "h1"))
        tabs = QtWidgets.QTabWidget()
        lay.addWidget(tabs, 1)
        sent = QtWidgets.QWidget()
        sl = QtWidgets.QVBoxLayout(sent)
        self.sent_info = label("", "muted", wrap=True)
        self.sent_list = NameList(320)
        sl.addWidget(self.sent_info)
        sl.addWidget(self.sent_list)
        sl.addWidget(hbox(button("Cancel all", "primary", lambda: self.cancel(False)),
                          button("Cancel selected", slot=lambda: self.cancel(True))))
        tabs.addTab(sent, "Sent by you")
        recv = QtWidgets.QWidget()
        rl = QtWidgets.QVBoxLayout(recv)
        self.recv_info = label("", "muted", wrap=True)
        self.recv_list = NameList(320)
        rl.addWidget(self.recv_info)
        rl.addWidget(self.recv_list)
        rl.addWidget(hbox(button("Accept selected", slot=lambda: self.answer(True)),
                          button("Decline selected", slot=lambda: self.answer(False)),
                          button("Accept people I follow", slot=self.accept_followed)))
        tabs.addTab(recv, "Sent to you")

    def refresh(self):
        s = self.ctx.snap
        if not s:
            return
        done = self.ctx.done()
        pending = sorted((e for u, e in s.requests_sent.items() if u not in s.following and u not in done),
                         key=lambda e: e.timestamp or 0)
        self.sent_info.setText(f"{len(pending):,} requests you sent were never accepted (oldest first). Cancelling "
                               "checks each profile live: if it now says “Following”, they accepted and nothing is "
                               "touched. Cancelled requests can't be undone.")
        from ..snapshot import day
        self.sent_list.set([(e.username, f"{day(e.timestamp)}  {e.name}") for e in pending])
        recv = sorted(s.requests_received.values(), key=lambda e: e.timestamp or 0)
        self.recv_info.setText(f"{len(recv):,} people asked to follow you (as of the export). Only private accounts "
                               "get requests. Experimental: not yet tested on a real private account; if the "
                               "expected button isn't there, nothing is clicked."
                               + ("" if s.is_private else " Your account is public now, so these may be gone."))
        self.recv_list.set([(e.username, f"{day(e.timestamp)}  {e.name}" + ("  · you follow them" if e.username in s.following else ""))
                            for e in recv])

    def _queue(self, kind, names, replace):
        if not names or not ensure_risk_accepted(self, self.ctx):
            return
        items = [{"u": u, "kind": kind, "since": "", "reason": "chosen on the Requests page", "live": [],
                  "even_mutual": False, "tries": 0} for u in names
                 if not self.ctx.safe.protects(u, "cancel_request" if kind == "cancel_request" else "requests_received")]
        if procs.engine.running_account() not in (None, self.ctx.account, "?"):
            QtWidgets.QMessageBox.warning(self, "SlowUnfollow", procs.start_engine(self.ctx.account)[1])
            return
        engine.write_queue(self.ctx.account, items, self.ctx.snap.mutuals, self.ctx.snap.taken_at,
                           replace_kinds=replace)
        _, started = procs.start_engine(self.ctx.account)
        QtWidgets.QMessageBox.information(self, "Queued", f"{len(items):,} added to the cleanup queue. {started}")

    def cancel(self, selected):
        names = self.sent_list.selected_names() if selected else [
            self.sent_list.item(i).data(Qt.UserRole) for i in range(self.sent_list.count())]
        self._queue("cancel_request", names, {"cancel_request"})

    def answer(self, accept):
        self._queue("accept_request" if accept else "decline_request", self.recv_list.selected_names(),
                    {"accept_request" if accept else "decline_request"})

    def accept_followed(self):
        s = self.ctx.snap
        self._queue("accept_request", [u for u in s.requests_received if u in s.following], {"accept_request"})


# ===================================================================== Changes

class ChangesPage(QtWidgets.QWidget):
    SECTIONS = [("lost_followers", "Stopped following you"), ("new_followers", "New followers"),
                ("stopped_following_back", "Were mutual, stopped following you back"),
                ("started_following_back", "Now follow you back"),
                ("quick_unfollowers", "Followed you, then left within 30 days"),
                ("came_back", "You removed them, they follow you again"),
                ("requests_accepted", "Accepted your request"), ("requests_gone", "Requests no longer pending"),
                ("you_unfollowed", "You unfollowed"), ("you_followed", "You followed")]

    def __init__(self, ctx, go):
        super().__init__()
        self.ctx, self.go = ctx, go
        area, lay = scroll_page()
        QtWidgets.QVBoxLayout(self).addWidget(area)
        self.layout().setContentsMargins(0, 0, 0, 0)
        lay.addWidget(label("What changed", "h1"))
        self.hint = label("", "muted", wrap=True)
        lay.addWidget(self.hint)
        self.old = QtWidgets.QComboBox()
        self.new = QtWidgets.QComboBox()
        self.old.currentIndexChanged.connect(self.compare)
        self.new.currentIndexChanged.connect(self.compare)
        lay.addWidget(hbox(label("From"), self.old, label("to"), self.new,
                           button("Import a newer export…", slot=lambda: go("import"))))
        self.body = QtWidgets.QWidget()
        body = QtWidgets.QVBoxLayout(self.body)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(16)
        lay.addWidget(self.body)
        lay = body
        self.t_f, self.t_g, self.t_m, self.t_w = (Tile("Followers", None, "people", 0), Tile("Following", None, "person", 3),
                                                  Tile("Mutuals", None, "heart", 1), Tile("Per week", None, "sync", 4))
        lay.addWidget(tiles_row([self.t_f, self.t_g, self.t_m, self.t_w]))
        self.renamed = label("", "muted", wrap=True)
        lay.addWidget(self.renamed)
        grid = QtWidgets.QGridLayout()
        grid.setSpacing(12)
        self.lists = {}
        for i, (k, title) in enumerate(self.SECTIONS):
            c, cl = card(title)
            nl = NameList(130)
            cl.addWidget(nl)
            b = button("Add selected to safe list", "link", lambda _=False, n=nl: self.to_safe(n))
            cl.addWidget(b)
            self.lists[k] = (c, nl)
            grid.addWidget(c, i // 2, i % 2)
        lay.addLayout(grid)
        self.layout().itemAt(0).widget().widget().layout().addStretch(1)

    def refresh(self):
        ctx = self.ctx
        files = getattr(ctx, "snapshot_files", [])
        self.body.setVisible(len(files) >= 2)
        dates = [os.path.basename(f)[:-5] for f in files]
        for combo, idx in ((self.old, len(dates) - 2), (self.new, len(dates) - 1)):
            combo.blockSignals(True)
            combo.clear()
            combo.addItems(dates)
            combo.setCurrentIndex(max(0, idx))
            combo.blockSignals(False)
        if len(dates) < 2:
            self.hint.setText("This needs two exports of the same account. Download a new one from Instagram "
                              "every week or two (only “Followers and following”, JSON) and import it here.")
        else:
            self.hint.setText("Compared by username; renamed accounts are recognised and not reported as lost.")
        self.compare()

    def compare(self):
        files = getattr(self.ctx, "snapshot_files", [])
        if len(files) < 2:
            for c, nl in self.lists.values():
                nl.set([])
            return
        a = store.load_snapshot_file(files[self.old.currentIndex()])
        b = store.load_snapshot_file(files[self.new.currentIndex()])
        removed = set()
        if os.path.exists(store.done_path(self.ctx.account)):
            with open(store.done_path(self.ctx.account), encoding="utf-8") as fh:   # closed: Windows locks open files
                removed = {l.split("#")[0].strip() for l in fh if "removed follower" in l}
        c = cmp.compare(a, b, removed)
        for tile, k in ((self.t_f, "followers"), (self.t_g, "following"), (self.t_m, "mutuals")):
            x, y = c[k]
            tile.set(y, f"{y - x:+,} since {c['from']}")
        self.t_w.set(f"{c.get('net_followers_per_week', 0):+}", "net followers per week")
        self.renamed.setText(("Renamed: " + ", ".join(f"@{x} → @{y}" for x, y in c["renamed"].items()))
                             if c["renamed"] else "")
        for k, (card_w, nl) in self.lists.items():
            nl.set(c[k])
            card_w.findChild(QtWidgets.QLabel).setText(f"{dict(self.SECTIONS)[k].upper()} ({len(c[k])})")

    def to_safe(self, nl):
        names = nl.selected_names()
        if names:
            self.ctx.safe.add_many(names)
            self.ctx.save_safe()


# ===================================================================== Safe list

class SafePage(QtWidgets.QWidget):
    def __init__(self, ctx, go):
        super().__init__()
        self.ctx = ctx
        area, lay = scroll_page()
        QtWidgets.QVBoxLayout(self).addWidget(area)
        self.layout().setContentsMargins(0, 0, 0, 0)
        lay.addWidget(label("Safe list", "h1"))
        lay.addWidget(label("Accounts here are never touched by any cleanup, even while one is running.", "muted", wrap=True))
        c, cl = card("Add")
        self.name = QtWidgets.QLineEdit()
        self.name.setPlaceholderText("Start typing a username or a name…")
        self.model = QtGui.QStandardItemModel(self)
        self.completer = QtWidgets.QCompleter(self.model, self)
        self.completer.setCaseSensitivity(Qt.CaseInsensitive)
        self.completer.setCompletionMode(QtWidgets.QCompleter.UnfilteredPopupCompletion)
        self.completer.activated[QtCore.QModelIndex].connect(self._picked)
        self.name.setCompleter(self.completer)
        self.name.textEdited.connect(self._suggest)
        self.name.returnPressed.connect(self.add)
        self.tags = QtWidgets.QLineEdit()
        self.tags.setPlaceholderText("tags, e.g. family, work")
        self.scope = QtWidgets.QComboBox()
        self.scope.addItem("Never touch (everything)", None)
        self.scope.addItem("Only: don't unfollow", "unfollow")
        self.scope.addItem("Only: don't remove as follower", "remove")
        self.scope.addItem("Only: don't cancel my request", "cancel_request")
        cl.addWidget(self.name)
        cl.addWidget(hbox(self.tags, self.scope, button("Add", "primary", self.add), stretch_end=False))
        cl.addWidget(hbox(label("Add a group:", "muted"),
                          button("Close Friends", slot=lambda: self.add_group("close_friends")),
                          button("Favorites", slot=lambda: self.add_group("favorites")),
                          button("All mutuals", slot=lambda: self.add_group("mutuals")),
                          button("Paste a list…", slot=self.paste)))
        lay.addWidget(c)
        c, cl = card("On the list")
        self.filter = QtWidgets.QLineEdit()
        self.filter.setPlaceholderText("Filter…")
        self.filter.textChanged.connect(self.refresh)
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["ACCOUNT", "RELATION", "TAGS", "APPLIES TO"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setMinimumHeight(340)
        cl.addWidget(self.filter)
        cl.addWidget(self.table)
        cl.addWidget(hbox(button("Remove selected", "danger", self.remove_selected)))
        lay.addWidget(c)
        lay.addStretch(1)

    def _suggest(self, text):
        self.model.clear()
        if not self.ctx.snap:
            return
        for u, rel, disp in suggest(self.ctx.snap, text, limit=12):
            it = QtGui.QStandardItem(f"{u}    {rel}" + (f" · {disp}" if disp else ""))
            it.setData(u, Qt.UserRole)
            self.model.appendRow(it)
        self.completer.complete()

    def _picked(self, index):
        u = index.data(Qt.UserRole)
        if u:
            QtCore.QTimer.singleShot(0, lambda: self.name.setText(u))

    def add(self):
        u = self.name.text().split()[0] if self.name.text().split() else ""
        if not u:
            return
        tags = [t.strip() for t in self.tags.text().split(",") if t.strip()]
        self.ctx.safe.add(u, tags, self.scope.currentData())
        self.ctx.save_safe()
        self.name.clear()
        self.refresh()

    def add_group(self, which):
        s = self.ctx.snap
        if not s:
            return
        names = {"close_friends": s.close_friends, "favorites": s.favorites, "mutuals": s.mutuals}[which]
        added = self.ctx.safe.add_many(names, tags=[which.replace("_", " ")])
        self.ctx.save_safe()
        self.refresh()
        QtWidgets.QMessageBox.information(self, "Safe list", f"{len(added):,} accounts added.")

    def paste(self):
        text, ok = QtWidgets.QInputDialog.getMultiLineText(self, "Paste a list", "One username per line "
                                                           "(or separated by commas):")
        if ok and text.strip():
            added = self.ctx.safe.import_text(text, tags=["pasted"])
            self.ctx.save_safe()
            self.refresh()
            QtWidgets.QMessageBox.information(self, "Safe list", f"{len(added):,} accounts added.")

    def remove_selected(self):
        for r in sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True):
            u = self.table.item(r, 0).data(Qt.UserRole)
            scope = self.table.item(r, 3).data(Qt.UserRole)
            self.ctx.safe.remove(u, scope)
        self.ctx.save_safe()
        self.refresh()

    def refresh(self):
        ctx = self.ctx
        if not ctx.safe:
            return
        f = self.filter.text().strip().lower()
        rows = [(u, ctx.safe.global_[u], None) for u in sorted(ctx.safe.global_)]
        for feat, users in sorted(ctx.safe.features.items()):
            rows += [(u, [], feat) for u in sorted(users)]
        rows = [r for r in rows if f in r[0] or any(f in t for t in r[1])]
        self.table.setRowCount(len(rows))
        for i, (u, tags, scope) in enumerate(rows):
            it = QtWidgets.QTableWidgetItem(f"@{u}")
            it.setData(Qt.UserRole, u)
            self.table.setItem(i, 0, it)
            self.table.setItem(i, 1, QtWidgets.QTableWidgetItem(ctx.snap.relation(u) if ctx.snap else ""))
            self.table.setItem(i, 2, QtWidgets.QTableWidgetItem(", ".join(tags)))
            sc = QtWidgets.QTableWidgetItem("everything" if not scope else KIND_TEXT.get(scope, scope.replace("_", " ")))
            sc.setData(Qt.UserRole, scope)
            self.table.setItem(i, 3, sc)
        self.table.resizeColumnsToContents()


# ===================================================================== Activity

class ActivityPage(QtWidgets.QWidget):
    def __init__(self, ctx, go):
        super().__init__()
        self.ctx = ctx
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.addWidget(label("Activity", "h1"))
        lay.addWidget(label("Every lookup and action, newest at the bottom.", "muted"))
        self.text = QtWidgets.QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        f = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont)
        f.setPointSize(9)
        self.text.setFont(f)
        lay.addWidget(self.text, 1)
        lay.addWidget(hbox(button("Open data folder", slot=lambda: open_folder(store.account_dir(ctx.account))),
                           button("Screenshots", slot=lambda: open_folder(store.file_in(ctx.account, "shots"))),
                           button("Done list", slot=lambda: open_folder(store.account_dir(ctx.account)))))

    def refresh(self):
        if not self.ctx.account:
            return
        p = store.file_in(self.ctx.account, "activity.log")
        lines = []
        if os.path.exists(p):
            with open(p, encoding="utf-8", errors="replace") as fh:
                lines = [l.rstrip("\n") for l in deque(fh, 500)]
        bar = self.text.verticalScrollBar()
        at_end = bar.value() >= bar.maximum() - 4
        self.text.setPlainText("\n".join(lines) or "Nothing yet.")
        if at_end:
            bar.setValue(bar.maximum())


# ===================================================================== Settings

class SettingsPage(QtWidgets.QWidget):
    PACE_HINT = {"gentle": "60–100 a day, 10–20 an hour", "normal": "150–200 a day, 30–50 an hour",
                 "fast": "200–250 a day: more risk of action blocks"}

    def __init__(self, ctx, go, on_change=None, on_theme=None):
        super().__init__()
        self.ctx, self.go, self.on_change, self.on_theme = ctx, go, on_change, on_theme
        area, lay = scroll_page()
        QtWidgets.QVBoxLayout(self).addWidget(area)
        self.layout().setContentsMargins(0, 0, 0, 0)
        lay.addWidget(label("Settings", "h1"))
        # Instagram
        self.login_state = label("", "rowHint", wrap=True)
        self.signin_b = button("Sign in to Instagram", "primary", self.sign_in)
        login_row = setting_row("Instagram account", "", self.signin_b)
        login_row.layout().itemAt(0).layout().addWidget(self.login_state)
        c, _ = rows_card("Instagram", [
            login_row,
            setting_row("Your password", "You sign in on Instagram's own page, in a browser window SlowUnfollow uses only "
                        "for this. SlowUnfollow never sees or stores your password; Instagram's sign-in stays in that "
                        "browser's folder on this PC.", None),
            setting_row("Newer download", "Import a newer export to refresh the lists and see what changed.",
                        button("Import…", slot=lambda: go("import")))])
        lay.addWidget(c)
        # Cleanup
        self.pace = Segmented([("gentle", "Gentle"), ("normal", "Normal"), ("fast", "Fast")])
        self.pace.changed.connect(self._set_pace)
        self.pace_row = setting_row("Pace", "", self.pace)
        self.start_t, self.end_t = QtWidgets.QTimeEdit(), QtWidgets.QTimeEdit()
        for w in (self.start_t, self.end_t):
            w.setDisplayFormat("HH:mm")
            w.editingFinished.connect(self._save_hours)
        hours = hbox(self.start_t, label("to", "muted"), self.end_t, spacing=8, stretch_end=False)
        self.dry = ToggleSwitch()
        self.dry.toggled.connect(lambda v: self._set("dry_run", v))
        self.hide = ToggleSwitch()
        self.hide.toggled.connect(lambda v: self._set("hide_browser", v))
        c, _ = rows_card("Cleanup", [
            self.pace_row,
            setting_row("Active hours", "It only acts between these times. Can run past midnight (08:00 → 02:00).",
                        hours),
            setting_row("Test mode", "Look everything up live, click nothing.", self.dry),
            setting_row("Hide the cleanup's browser", "The Chrome window it uses stays out of sight.", self.hide)])
        lay.addWidget(c)
        # Notifications
        self.win = ToggleSwitch()
        self.win.toggled.connect(lambda v: self._set_notify("windows", v))
        self.hook = QtWidgets.QLineEdit()
        self.hook.setPlaceholderText("https://discord.com/api/webhooks/…")
        self.hook.setMinimumWidth(280)
        self.hook.setEchoMode(QtWidgets.QLineEdit.PasswordEchoOnEdit)
        self.hook.editingFinished.connect(lambda: self._set_notify("discord_webhook", self.hook.text().strip()))
        c, _ = rows_card("Notifications", [
            setting_row("Windows notifications", "Blocks, pauses, sign-in needed, daily summary.", self.win),
            setting_row("Discord webhook", "Optional, to get the same messages on your phone.",
                        hbox(self.hook, button("Send a test", slot=self.test_notify), stretch_end=False))])
        lay.addWidget(c)
        # Appearance and this PC
        self.theme_seg = Segmented([("dark", "Dark"), ("light", "Light")])
        self.theme_seg.changed.connect(self._set_theme)
        self.boot = ToggleSwitch()
        self.boot.toggled.connect(self._boot)
        c, _ = rows_card("Appearance and this PC", [
            setting_row("Theme", "", self.theme_seg),
            setting_row("Start with Windows", "SlowUnfollow waits in the tray and restarts the cleanup after a reboot.",
                        self.boot)])
        lay.addWidget(c)
        # Data
        self.data_dir = label("", "rowHint", wrap=True)
        folder_row = setting_row("Data folder", "", button("Open", slot=lambda: open_folder(store.account_dir(ctx.account))))
        folder_row.layout().itemAt(0).layout().addWidget(self.data_dir)
        c, _ = rows_card("Your data", [
            folder_row,
            setting_row("Bug report", "Copies the end of the logs with every username replaced by @user.",
                        button("Copy log", slot=self.copy_log)),
            setting_row("Stop the cleanup", "Press Start on Home to continue later where it left off.",
                        button("Stop", slot=self.stop)),
            setting_row("Delete everything for this account", "Snapshots, settings, logs and the Instagram "
                        "sign-in saved on this PC. Nothing on Instagram changes.",
                        button("Delete…", "danger", self.delete))])
        lay.addWidget(c)
        lay.addStretch(1)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._login_poll)

    def refresh(self, focus=None):
        ctx = self.ctx
        if not ctx.cfg:
            return
        widgets = (self.pace, self.start_t, self.end_t, self.dry, self.win, self.hook, self.hide, self.boot,
                   self.theme_seg)
        for w in widgets:
            w.blockSignals(True)
        pace = ctx.cfg.get("pace", "normal")
        self.pace.set_value(pace)
        self._pace_hint(pace)
        a, b = ctx.cfg["active_hours"]
        self.start_t.setTime(QtCore.QTime.fromString(a, "HH:mm"))
        self.end_t.setTime(QtCore.QTime.fromString(b, "HH:mm"))
        self.dry.setChecked(ctx.cfg["dry_run"])
        self.win.setChecked(ctx.cfg["notify"].get("windows", True))
        self.hook.setText(ctx.cfg["notify"].get("discord_webhook", ""))
        self.hide.setChecked(ctx.cfg["hide_browser"])
        self.boot.setChecked(procs.startup_installed())
        from . import theme
        self.theme_seg.set_value(theme.MODE)
        for w in widgets:
            w.blockSignals(False)
        self._show_login()
        self.data_dir.setText(f"Everything for @{ctx.account} is in {store.account_dir(ctx.account)} and nowhere "
                              "else. Nothing is sent anywhere (except to your Discord webhook, if you set one).")
        if focus == "signin":
            self.sign_in()

    def _pace_hint(self, k):
        hint = self.pace_row.findChild(QtWidgets.QLabel, "rowHint")
        if hint is None:
            hint = label("", "rowHint", wrap=True)
            self.pace_row.layout().itemAt(0).layout().addWidget(hint)
        hint.setText(self.PACE_HINT.get(k, ""))

    def _set_theme(self, mode):
        self.ctx.set_app_setting("theme", mode)
        if self.on_theme:
            self.on_theme(mode)

    def _show_login(self):
        s = store.read_json(store.file_in(self.ctx.account, "login.json"), {}) or {}
        state = s.get("state")
        text = {"ok": f"<span style='color:{TONES['green']}'>●</span> Signed in as @{s.get('user')}",
                "other_account": f"<span style='color:{TONES['red']}'>●</span> That window was signed in as "
                                 f"@{s.get('user')}, not @{self.ctx.account}",
                "closed": "The sign-in window was closed before signing in.",
                "timeout": "The sign-in took too long; try again.",
                "error": "The sign-in window couldn't start (is Google Chrome installed?)."}.get(
            state, "Not signed in yet.")
        if procs.running_for(self.ctx.account) and (self.ctx.state().get("needs_human")):
            text += f"<br><span style='color:{TONES['amber']}'>The cleanup is waiting for you to sign in.</span>"
        self.login_state.setText(text)

    def sign_in(self):
        procs.start_login(self.ctx.account)
        self.login_state.setText("A Chrome window is opening on Instagram's login page. Sign in there "
                                 "(and finish any code step). This page updates when it's done.")
        self.signin_b.setEnabled(False)
        self.started = time.time()
        self.timer.start(3000)

    def _login_poll(self):
        s = store.read_json(store.file_in(self.ctx.account, "login.json"), {}) or {}
        if s.get("at", 0) >= self.started - 1 and s.get("state") in ("ok", "closed", "timeout", "error"):
            self.timer.stop()
            self.signin_b.setEnabled(True)
            self._show_login()
            if self.on_change:
                self.on_change()
        elif s.get("at", 0) >= self.started - 1 and s.get("state") == "other_account":
            self._show_login()
        if time.time() - self.started > 960:
            self.timer.stop()
            self.signin_b.setEnabled(True)

    def _set(self, k, v):
        self.ctx.cfg[k] = v
        self.ctx.save_cfg()

    def _set_notify(self, k, v):
        self.ctx.cfg["notify"][k] = v
        self.ctx.save_cfg()

    def _set_pace(self, k):
        config.set_pace(self.ctx.cfg, k)
        self.ctx.save_cfg()
        self._pace_hint(k)

    def _save_hours(self):
        self.ctx.cfg["active_hours"] = [self.start_t.time().toString("HH:mm"), self.end_t.time().toString("HH:mm")]
        self.ctx.save_cfg()

    def _boot(self, on):
        try:
            procs.install_startup() if on else procs.uninstall_startup()
        except OSError as e:
            QtWidgets.QMessageBox.warning(self, "Start with Windows", str(e))

    def stop(self):
        running = engine.running_account()
        if not procs.stop_engine(self.ctx.account):
            QtWidgets.QMessageBox.information(self, "Stop", "The cleanup isn't running.")
        else:
            QtWidgets.QMessageBox.information(self, "Stop", f"The cleanup for @{running} stops within a minute. "
                                              "Press Start on Home to continue later where it left off.")

    def copy_log(self):
        from .. import crashlog
        ctx = self.ctx
        names = set(ctx.done()) | (ctx.safe.all_for() if ctx.safe else set())
        if ctx.snap:
            names |= ctx.snap.known_usernames()
        text = crashlog.bug_report(ctx.account, names)
        QtWidgets.QApplication.clipboard().setText(text)
        QtWidgets.QMessageBox.information(
            self, "Copied", f"The end of SlowUnfollow's logs ({len(text.splitlines())} lines) is on the clipboard, with "
            "every username replaced by @user. Read it before you paste it into a bug report.")

    def test_notify(self):
        from ..notify import Notifier
        Notifier(self.ctx.cfg).send("SlowUnfollow test", "If you see this, notifications work.")

    def delete(self):
        a = self.ctx.account
        r = QtWidgets.QMessageBox.question(
            self, "Delete", f"Delete every snapshot, setting, log and the Instagram session saved for @{a} on this PC?\n\n"
            "Nothing on Instagram changes.")
        if r != QtWidgets.QMessageBox.Yes:
            return
        procs.stop_engine(a)
        time.sleep(1)
        try:
            store.delete_account(a)
        except OSError as e:
            QtWidgets.QMessageBox.warning(self, "Delete", f"Some files are still in use (close the cleanup first): {e}")
            return
        if self.on_change:
            self.on_change(deleted=True)
