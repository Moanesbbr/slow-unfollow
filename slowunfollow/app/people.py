"""People: your followers and the people you follow, in one place, with every choice beside the list.

Left: what to do (in plain sentences, with how many people each means) and the filters, in folding
sections. A filter is a switch; its input shows only when it's on. The list on the right updates as
you change things; nothing happens on Instagram until you press the button under the list. A star
keeps someone for good, even in the middle of a cleanup.

Follow requests have their own page (requests.py)."""

from __future__ import annotations

import copy
import time
from collections import Counter

from PySide6 import QtCore, QtWidgets

from .. import engine, rules, session, workflow
from ..snapshot import day
from ..stats import follow_bursts
from . import procs
from .filters import Chips, FollowerPicker, OptionGroup, Section, ToggleRow, date_edit, inline, panel, spin
from .pages import ensure_risk_accepted
from .keep_card import kept_summary
from .people_data import days_left, goal_counts, people_rows
from .people_list import PeopleList
from ..words import plural
from .theme import TONES
from .widgets import _c, ask, button, label, series

GOALS = [
    ("keep-mutuals", "Keep only mutuals",
     "Unfollow people who don't follow you back, and remove followers you don't follow back."),
    ("unfollow-non-followers", "Unfollow people who don't follow me back",
     "Your followers stay as they are."),
    ("remove-fans", "Remove followers I don't follow back",
     "The people you follow stay as they are."),
]
START_OVER = [
    ("fresh-start", "Everyone", "Unfollow everyone and remove every follower, mutuals too."),
    ("unfollow-everyone", "Unfollow everyone", "Mutuals too. Your followers stay."),
    ("remove-everyone", "Remove every follower", "Mutuals too. Who you follow stays."),
]
GOAL_KEYS = {k for k, _, _ in GOALS}
START_OVER_KEYS = {k for k, _, _ in START_OVER}
# No "All" (or "Goes"): mixing who goes with the mutuals who stay read as "mutuals go too". Each chip
# is one kind of person; the summary above the list gives the totals. The list opens on the first chip
# that has anyone in it.
CHIPS = [("unfollow", "Will unfollow"), ("remove", "Will remove"), ("kept", "Stays"), ("done", "Done"),
         ("left", "Unfollowed you")]


class _Half(QtWidgets.QFrame):
    """One side of the summary: a big number with a word, a line on who it is. Click: filter the list."""
    clicked = QtCore.Signal()

    def __init__(self, align):
        super().__init__()
        self.setCursor(QtCore.Qt.PointingHandCursor)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(1)
        self.head = label("", "h2")
        self.text = label("", "small", wrap=True)
        for w in (self.head, self.text):
            w.setAlignment(align)
            w.setTextInteractionFlags(QtCore.Qt.NoTextInteraction)
            w.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents)
            lay.addWidget(w)

    def mouseReleaseEvent(self, e):
        if e.button() == QtCore.Qt.LeftButton:
            self.clicked.emit()


class SplitBar(QtWidgets.QWidget):
    """Stays / will unfollow / will remove as one bar, in the badges' colours."""

    def __init__(self):
        super().__init__()
        self.parts = []
        self.setFixedHeight(8)

    def set(self, parts):
        self.parts = parts                             # [(count, colour)]
        self.update()

    def paintEvent(self, _):
        from PySide6 import QtGui
        total = sum(n for n, _ in self.parts)
        if not total:
            return
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        path = QtGui.QPainterPath()
        path.addRoundedRect(QtCore.QRectF(self.rect()), 4, 4)
        p.setClipPath(path)
        x = 0.0
        for n, colour in self.parts:
            w = self.width() * n / total
            p.fillRect(QtCore.QRectF(x, 0, w + 0.5, self.height()), _c(colour))
            x += w


class StayGoSummary(QtWidgets.QFrame):
    """The answer to "what will this do?" above the list: who stays, who goes, and what each means.
    People read "Keep only mutuals" and expected the list to show their mutuals; this says it plainly."""
    picked = QtCore.Signal(str)

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(8)
        row = QtWidgets.QHBoxLayout()
        self.stay = _Half(QtCore.Qt.AlignLeft)
        self.go_ = _Half(QtCore.Qt.AlignRight)
        self.stay.clicked.connect(lambda: self.picked.emit("kept"))
        self.go_.clicked.connect(lambda: self.picked.emit("go"))
        row.addWidget(self.stay, 1)
        row.addWidget(self.go_, 1)
        lay.addLayout(row)
        self.bar = SplitBar()
        lay.addWidget(self.bar)
        # the list is a snapshot; Instagram moves on. Say so, and say what protects against it.
        self.asof = label("", "small", wrap=True)
        lay.addWidget(self.asof)

    def set_snapshot(self, taken_at):
        when = f"your download of {taken_at}" if taken_at else "your download"
        self.asof.setText(f"From {when}; Instagram may have changed since. Right before each unfollow or removal, "
                          "SlowUnfollow checks your lists on Instagram and skips anyone who follows you now.")

    def set(self, rows):
        kept = [r for r in rows if r.get("cat") == "kept"]
        unf = sum(1 for r in rows if r.get("cat") == "unfollow")
        rem = sum(1 for r in rows if r.get("cat") == "remove")
        mutual = sum(1 for r in kept if r.get("sub", "").startswith("You follow each other"))
        green, c_unf, c_rem = TONES["green"], series(5), series(1)      # the badges' colours

        def dot(c):
            return f"<span style='color:{c}'>●</span>&nbsp;"
        self.stay.head.setText(f"<span style='color:{green}'>{len(kept):,}</span> stay")
        other = len(kept) - mutual
        self.stay.text.setText(dot(green) + (", ".join(x for x in (
            f"{mutual:,} {plural(mutual, 'mutual')}" if mutual else "",
            f"{other:,} kept by your choices and stars" if other else "") if x) or "Nobody is kept"))
        live = any(r.get("live") for r in rows if r.get("cat") in ("unfollow", "remove"))
        self.go_.head.setText(f"up to {unf + rem:,} go" if live else f"{unf + rem:,} go")
        self.go_.text.setText(" &nbsp;".join(x for x in (
            f"{dot(c_unf)}{unf:,} you unfollow" if unf else "",
            f"{dot(c_rem)}{rem:,} {plural(rem, 'follower')} removed" if rem else "")
            if x) or "Nobody, with these choices")
        if live:                                        # big / verified: only known on the profile itself
            self.go_.text.setText(self.go_.text.text() + "<br>big or verified accounts are checked on their "
                                  "profile first, and stay")
        self.bar.set([(len(kept), green), (unf, c_unf), (rem, c_rem)])


class PeoplePage(QtWidgets.QWidget):
    def __init__(self, ctx, go):
        super().__init__()
        self.ctx, self.go = ctx, go
        self.settings = None
        self.changed = False
        self.loading = False
        self.setObjectName("root")
        self.timer = QtCore.QTimer(self, singleShot=True, interval=120)
        self.timer.timeout.connect(self.rebuild)

        outer = QtWidgets.QHBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 20)
        outer.setSpacing(18)
        area, pl = panel()
        outer.addWidget(area)
        self.build_panel(pl)

        right = QtWidgets.QVBoxLayout()
        right.setSpacing(12)
        right.addWidget(label("People", "h1"))
        right.addWidget(label("Pick what to do on the left. The list shows who stays and who goes; nothing happens "
                              "on Instagram until you press Start cleanup. Star anyone to keep them.", "muted", wrap=True))
        self.stay_go = StayGoSummary()
        self.stay_go.picked.connect(self.show_part)
        right.addWidget(self.stay_go)
        self.list = PeopleList(CHIPS, "Nobody here")
        self.list.starToggled.connect(self.star)
        right.addWidget(self.list, 1)
        bar = QtWidgets.QWidget()
        bar.setObjectName("actionBar")
        bar.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        bl = QtWidgets.QHBoxLayout(bar)
        bl.setContentsMargins(16, 12, 12, 12)
        self.summary = label("", wrap=True)
        bl.addWidget(self.summary, 1)
        self.revert_b = button("Revert", None, self.revert)         # back to the saved choices
        bl.addWidget(self.revert_b)
        self.apply_b = button("Start cleanup", "primary", self.apply)
        bl.addWidget(self.apply_b)
        right.addWidget(bar)
        outer.addLayout(right, 1)

    # ---- the panel
    def build_panel(self, lay):
        sec = Section("What to do")
        self.goal = OptionGroup(GOALS)
        self.goal.changed.connect(self._goal_picked)
        sec.add(self.goal)
        lay.addWidget(sec)

        sec = self.keep_sec = Section("Always keep")
        self.eng_months = spin(6, 120, suffix=" months")
        self.t_eng = sec.add(ToggleRow("People you engage with", "You liked, commented on or messaged them.",
                                       inline("in the last", self.eng_months)))
        self.eng_unlock = sec.add(button("Locked: needs your full download. What's that?", "link", self.unlock_engagement))
        self.t_cf = sec.add(ToggleRow("Close Friends"))
        self.t_fav = sec.add(ToggleRow("Favorites"))
        self.t_req = sec.add(ToggleRow("Followers you asked to follow", "Your request may still be accepted."))
        self.new_days = spin(14, 3650, suffix=" days")
        self.t_new = sec.add(ToggleRow("Recent follows", "Give them time to follow back.",
                                       inline("younger than", self.new_days)))
        self.keywords = QtWidgets.QLineEdit()
        self.keywords.setPlaceholderText("travel, mycompany, …")
        self.t_kw = sec.add(ToggleRow("Names with these words", "", self.keywords))
        self.t_ver = sec.add(ToggleRow("Verified accounts", "Checked on their profile right before acting."))
        self.big = FollowerPicker()
        self.t_big = sec.add(ToggleRow("Big accounts", "With at least this many followers. Checked on their "
                                       "profile right before acting.", self.big))
        lay.addWidget(sec)

        sec = Section("Only these", open_=False)
        self.t_bot = sec.add(ToggleRow("Usernames that look like bots", "Long numbers or random letters."))
        self.t_wave = sec.add(ToggleRow("Followers from a follow wave",
                                        "Days when unusually many accounts followed you at once: often bots."))
        self.years = Chips()
        self.t_years = sec.add(ToggleRow("Followed in these years", "", self.years))
        self.d_from, self.d_to = date_edit(), date_edit()
        self.t_range = sec.add(ToggleRow("Followed between two dates", "", inline(self.d_from, "and", self.d_to)))
        lay.addWidget(sec)

        sec = Section("Order", open_=False)
        self.order = Chips([("oldest", "Oldest first"), ("newest", "Newest first")], multi=False, per_row=2)
        sec.add(self.order)
        self.limit = spin(100, 100000, 10, suffix=" people")
        self.t_limit = sec.add(ToggleRow("Stop after a number of people", "", inline("at most", self.limit)))
        lay.addWidget(sec)

        sec = Section("Start over", open_=False)
        sec.add(label("For a completely fresh account. Mutuals go too; removals can't be undone. "
                      "Your stars still apply.", "rowHint", wrap=True))
        self.start_over = OptionGroup(START_OVER)
        self.start_over.changed.connect(self._start_over_picked)
        sec.add(self.start_over)
        lay.addWidget(sec)
        lay.addWidget(button("Back to the usual settings", "link", self.reset))
        lay.addStretch(1)

        for row in (self.t_eng, self.t_cf, self.t_fav, self.t_req, self.t_new, self.t_kw, self.t_ver, self.t_big, self.t_bot,
                    self.t_wave, self.t_years, self.t_range, self.t_limit):
            row.changed.connect(self.edited)
        for w in (self.new_days, self.big, self.limit, self.eng_months):
            w.valueChanged.connect(self.edited)
        for w in (self.d_from, self.d_to):
            w.dateChanged.connect(self.edited)
        self.keywords.textChanged.connect(self.edited)
        self.years.changed.connect(self.edited)
        self.order.changed.connect(self.edited)

    def load_panel(self):
        """Settings -> switches and inputs, with how many people each switch covers."""
        s, snap = self.settings, self.ctx.snap
        self.loading = True
        preset = s.get("preset")
        self.goal.set_value(preset if preset in GOAL_KEYS else None)
        self.start_over.set_value(preset if preset in START_OVER_KEYS else None)
        self.t_cf.set_on(s["keep_close_friends"])
        self.t_fav.set_on(s["keep_favorites"])
        self.t_req.set_on(s["keep_requested"])
        self.t_new.set_on(s["keep_newer_than_days"])
        self.new_days.setValue(int(s["keep_newer_than_days"] or 14))
        self.t_kw.set_on(s["keep_keywords"])
        self.keywords.setText(", ".join(s["keep_keywords"] or []))
        self.t_ver.set_on(s["keep_verified"])
        self.t_big.set_on(s["keep_min_followers"])
        self.big.setValue(s["keep_min_followers"] or 30_000)
        self.t_bot.set_on(s["only_bot_like"])
        self.t_wave.set_on(s.get("only_waves"))
        has_act = bool(self.ctx.activity)
        self.t_eng.setEnabled(has_act)
        self.eng_unlock.setVisible(not has_act)
        self.t_eng.set_on(has_act and s.get("keep_engaged_months"))
        self.eng_months.setValue(int(s.get("keep_engaged_months") or 6))
        years = Counter(day(e.timestamp)[:4] for e in list(snap.followers.values()) + list(snap.following.values())
                        if e.timestamp)
        self.years.set_items([(y, f"{y} · {n:,}") for y, n in sorted(years.items())], s.get("only_years") or [])
        self.t_years.set_on(s.get("only_years"))
        self.t_range.set_on(s["only_after"] or s["only_before"])
        if s["only_after"]:
            self.d_from.setDate(QtCore.QDate.fromString(s["only_after"], "yyyy-MM-dd"))
        if s["only_before"]:
            self.d_to.setDate(QtCore.QDate.fromString(s["only_before"], "yyyy-MM-dd").addDays(-1))
        self.order.set_checked([s.get("order", "oldest")])
        self.t_limit.set_on(s["limit"])
        self.limit.setValue(int(s["limit"] or 100))
        cf, fav = snap.close_friends, snap.favorites
        asked = (set(snap.requests_sent) | set(snap.requests_sent_recent)) & set(snap.followers)
        everyone = set(snap.followers) | set(snap.following)
        waves = {b["day"] for b in follow_bursts(snap, top=100)}
        for row, n in ((self.t_cf, len(cf)), (self.t_fav, len(fav)), (self.t_req, len(asked)),
                       (self.t_bot, sum(rules.bot_like(u) for u in everyone)),
                       (self.t_wave, sum(day(e.timestamp) in waves for e in snap.followers.values()))):
            row.count.setText(f"{n:,}" if n else "")
        self.loading = False

    def read_panel(self):
        """Switches and inputs -> settings."""
        s = self.settings
        s["preset"] = self.goal.value or self.start_over.value or "keep-mutuals"
        s["cancel_requests"] = False                   # requests have their own page
        s["keep_close_friends"] = self.t_cf.on()
        s["keep_favorites"] = self.t_fav.on()
        s["keep_requested"] = self.t_req.on()
        s["keep_newer_than_days"] = self.new_days.value() if self.t_new.on() else 0
        s["keep_keywords"] = ([k.strip().lower() for k in self.keywords.text().split(",") if k.strip()]
                              if self.t_kw.on() else [])
        s["keep_engaged_months"] = self.eng_months.value() if self.t_eng.on() else 0
        s["keep_verified"] = self.t_ver.on()
        s["keep_min_followers"] = self.big.value() if self.t_big.on() else 0
        s["only_bot_like"] = self.t_bot.on()
        s["only_waves"] = self.t_wave.on()
        s["only_years"] = self.years.checked() if self.t_years.on() else []
        if self.t_range.on():
            a, b = sorted([self.d_from.date(), self.d_to.date()])
            s["only_after"], s["only_before"] = a.toString("yyyy-MM-dd"), b.addDays(1).toString("yyyy-MM-dd")
        else:
            s["only_after"] = s["only_before"] = ""
        s["order"] = (self.order.checked() or ["oldest"])[0]
        s["limit"] = self.limit.value() if self.t_limit.on() else 0

    def edited(self):
        if self.loading:
            return
        self.read_panel()
        self.changed = True
        self.timer.start()

    def _goal_picked(self, key):
        self.start_over.set_value(None)
        self.edited()

    def _start_over_picked(self, key):
        self.goal.set_value(None)
        self.edited()

    def reset(self):
        self.settings = copy.deepcopy(rules.DEFAULTS)
        self.settings["preset"] = self.goal.value or "keep-mutuals"
        self.load_panel()
        self.changed = True
        self.rebuild()

    def dirty(self):
        """The choices on the left differ from the saved ones (the ones the cleanup uses). Compared,
        not just "touched": switching something off and on again isn't a change."""
        if self.settings is None:
            return False
        saved = dict(rules.DEFAULTS)
        saved.update(self.ctx.cfg["rules"])
        return any(self.settings.get(k, v) != saved.get(k, v) for k, v in rules.DEFAULTS.items()
                   if k != "cancel_requests")

    def revert(self):
        """Back to the saved choices."""
        self.settings = copy.deepcopy(self.ctx.cfg["rules"])
        self.settings["cancel_requests"] = False
        self.load_panel()
        self.changed = False
        self.rebuild()

    # ---- data
    def refresh(self):
        if not self.ctx.snap:
            return
        if not self.changed or self.settings is None:
            self.settings = copy.deepcopy(self.ctx.cfg["rules"])
            self.settings["cancel_requests"] = False
            self.load_panel()
        self.rebuild()

    def rebuild(self):
        ctx = self.ctx
        done = self.ctx.done_log()
        names = {d[0] for d in done}
        self.plan = rules.build_plan(ctx.snap, self.settings, ctx.safe, names, activity=ctx.activity)
        for key, counts in goal_counts(ctx.snap, self.settings, ctx.safe, names, ctx.activity).items():
            self.goal.set_count(key, f"{sum(counts.values()):,} go")   # not a bare number: read as "kept"
        bar = self.list.view.verticalScrollBar()
        pos = bar.value()
        rows = [r for r in people_rows(ctx.snap, self.plan, done, ctx.safe, ctx.prev, activity=ctx.activity)
                if r["cat"] != "request"]
        self.list.set_rows(rows)
        self.stay_go.set(rows)
        self.stay_go.set_snapshot(ctx.snap.taken_at)
        bar.setValue(pos)
        if ctx.activity:                               # how many people the "engage with" switch covers
            from ..activity import last_engaged
            since = time.time() - self.eng_months.value() * 30 * 86400
            n_eng = sum(last_engaged(ctx.activity, u) >= since
                        for u in set(ctx.snap.followers) | set(ctx.snap.following))
            self.t_eng.count.setText(f"{n_eng:,}" if n_eng else "")
        c = self.plan.counts()
        n = c.get("remove", 0) + c.get("unfollow", 0)
        acc = ctx.account
        current = workflow.items(acc, workflow.CLEANUP)
        running = workflow.active(acc) == workflow.CLEANUP and bool(current)
        waiting_on_requests = workflow.active(acc) == workflow.REQUESTS and bool(workflow.items(acc, workflow.REQUESTS))
        dirty = self.dirty()
        if dirty or not current:
            parts = [f"<b>{c[k]:,}</b> to {w}" for k, w in (("remove", "remove"), ("unfollow", "unfollow")) if c.get(k)]
            text = (" · ".join(parts) + f" · about {days_left(n, ctx.cfg)} days, only while your PC is on") if n else                 "Nobody to unfollow or remove with these choices."
            if dirty:                                   # people forgot to press Update: say it plainly
                text = (f"<span style='color:{TONES['amber']}'><b>● Unsaved changes.</b> "
                        + ("The cleanup still uses your previous choices." if current else
                           "They're saved when you start the cleanup.") + "</span><br>" + text)
        else:
            left = len(current)
            text = (f"The cleanup is running · <b>{left:,}</b> left" if running else
                    f"The cleanup waits while the requests run · <b>{left:,}</b> left")
            text += " · change anything on the left to update it"
        self.summary.setText(text)
        self.apply_b.setText("Save and update cleanup" if current else "Start cleanup")
        self.apply_b.setVisible(bool(n) and (dirty or not current))
        self.revert_b.setVisible(dirty)
        self.waiting_on_requests = waiting_on_requests

    def show_part(self, part):
        """From the summary: "kept" shows who stays; "go" shows who goes (the bigger kind first)."""
        if part == "go":
            c = self.plan.counts()
            part = "unfollow" if c.get("unfollow", 0) >= c.get("remove", 0) else "remove"
        self.list.select(part)

    def unlock_engagement(self):
        """Who you like, comment on and message is only in the full download."""
        from .unlock import UnlockDialog, read_download
        parts = self.ctx.full_download_in_downloads()
        if parts:
            if read_download(self, self.ctx, parts):
                self.load_panel()
                self.rebuild()
            return
        if UnlockDialog(self, self.ctx, "To keep the people you like, comment on and message, SlowUnfollow needs "
                        "to know who they are: that's only in your full download.").exec():
            self.load_panel()
            self.rebuild()

    # ---- actions
    def star(self, u, on):
        safe = self.ctx.safe
        (safe.add if on else safe.remove)(u)
        self.ctx.save_safe()
        self.rebuild()

    def show_keep(self):
        """Open "Always keep" in the side panel and bring it into view, famous accounts first."""
        self.keep_sec.head.setChecked(True)
        w = self.keep_sec.parentWidget()
        while w is not None and not isinstance(w, QtWidgets.QScrollArea):
            w = w.parentWidget()
        if w is not None:
            w.ensureWidgetVisible(self.t_ver, 0, 40)
        self.t_ver.switch.setFocus()

    def apply(self):
        ctx, acc = self.ctx, self.ctx.account
        acts = [a for a in self.plan.actions if a.kind in ("remove", "unfollow")]
        if not acts or not ensure_risk_accepted(self, ctx):
            return
        other = engine.running_account()
        if other not in (None, acc):             # another account, or another data folder's engine
            QtWidgets.QMessageBox.warning(self, "SlowUnfollow", procs.start_engine(acc)[1])
            return
        from .recap import Recap, recap_lines
        now = Counter(a.kind for a in acts)
        current = workflow.items(acc, workflow.CLEANUP)
        before = Counter(i["kind"] for i in current) if current else None
        title = "Update your cleanup?" if current else "Start the cleanup?"
        # the recap: what it does, who stays, which filters narrow it (asked about a lot: said before it starts)
        recap = Recap(recap_lines(self.plan, self.settings, ctx.cfg, before))
        famous_unkept = kept_summary(self.settings)[1]
        notes = []
        if now["remove"]:
            notes.append("Removals can't be undone.")
        if self.waiting_on_requests:
            notes.append("The requests are running right now. Switch to the cleanup, or run it after them?")
            buttons = [("no", "Cancel", None), ("after", "After the requests", None), ("now", "Switch now", "primary")]
        else:
            buttons = [("no", "Cancel", None), ("now", "Update cleanup" if current else "Start cleanup", "primary")]
        if famous_unkept:
            buttons.insert(1, ("keep", "Keep famous accounts", None))
        choice = ask(self, title, " ".join(notes), buttons, icon="sync" if current else "play", color=0,
                     number=now["remove"] or None, extra=recap)
        if choice == "keep":
            self.show_keep()
            return
        if choice not in ("now", "after"):
            return
        ctx.cfg["rules"].update(self.settings)
        ctx.save_cfg()
        workflow.set_items(acc, workflow.CLEANUP, acts, ctx.snap)
        if choice == "now":
            workflow.switch(acc, workflow.CLEANUP, ctx.snap)
        self.changed = False
        procs.start_engine(acc)
        if session.status(acc).get("state") != "ok":
            ask(self, "Sign in to Instagram", "The cleanup is ready and waits until you sign in "
                "(Settings → Sign in to Instagram).", [("ok", "OK", "primary")], icon="lock")
        self.go("home")
