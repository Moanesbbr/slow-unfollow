"""First run, in plain words: what SlowUnfollow does → your data → your goal → who stays → sign in →
ready. Good defaults for everything else (pace, hours, start with Windows), all changeable later.

mode="import" shows only the data step (Settings → Import a newer download)."""

from __future__ import annotations

import time

from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import Qt

from .. import rules, session, workflow
from . import procs
from .pages import DYI_URL, RISK, RISK_TITLE, confirm_removals, open_url
from .people_data import days_left, goal_counts, people_rows
from .people_list import PeopleList
from .theme import TONES
from .widgets import (ChoiceCard, IconChip, ToggleSwitch, ask, button, card, hbox, label, rows_card,
                      setting_row)

STEPS = ["Your data", "Goal", "Who stays", "Sign in"]
GOAL_CARDS = [("keep-mutuals", "Keep only mutuals",
               "Unfollow people who don't follow you back, and remove followers you don't follow."),
              ("unfollow-non-followers", "Unfollow non-followers",
               "Unfollow people who don't follow you back. Your followers stay."),
              ("remove-fans", "Remove fans",
               "Remove followers you don't follow back. Who you follow stays.")]


class StepBar(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(18)
        lay.addStretch(1)
        self.labels = []
        for i, name in enumerate(STEPS):
            lb = label("")
            lb.setTextFormat(Qt.RichText)
            self.labels.append((lb, name, i))
            lay.addWidget(lb)
        lay.addStretch(1)

    def set(self, current):
        for lb, name, i in self.labels:
            on = i == current
            done = i < current
            lb.setObjectName("stepOn" if on else "stepOff")
            mark = "●" if on else ("✓" if done else "○")
            color = TONES["green"] if done else ""
            lb.setText(f"<span style='color:{color}'>{mark}</span>&nbsp; {name}" if color else f"{mark}&nbsp; {name}")
            lb.style().unpolish(lb)
            lb.style().polish(lb)


class Setup(QtWidgets.QWidget):
    finished = QtCore.Signal()

    def __init__(self, ctx, mode="first"):
        super().__init__()
        self.ctx, self.mode = ctx, mode
        self.goal = "keep-mutuals"
        self.setObjectName("root")
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 22, 0, 18)
        self.bar = StepBar()
        outer.addWidget(self.bar)
        self.stack = QtWidgets.QStackedWidget()
        outer.addWidget(self.stack, 1)
        self.pages = {}
        for name, build in (("welcome", self.p_welcome), ("data", self.p_data), ("goal", self.p_goal),
                            ("keep", self.p_keep), ("signin", self.p_signin), ("ready", self.p_ready)):
            w = QtWidgets.QWidget()
            w.setObjectName("root")
            lay = QtWidgets.QVBoxLayout(w)
            lay.setContentsMargins(0, 18, 0, 0)
            col = QtWidgets.QWidget()
            col.setMaximumWidth(820)
            col.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
            cl = QtWidgets.QVBoxLayout(col)
            cl.setContentsMargins(36, 0, 36, 0)
            cl.setSpacing(16)
            build(cl)
            row = QtWidgets.QHBoxLayout()          # one centred column, up to 820 px wide on every step
            row.addStretch(0)
            row.addWidget(col, 1)
            row.addStretch(0)
            lay.addLayout(row, 1)
            if name in ("data", "keep"):           # taller than a small window: scroll
                area = QtWidgets.QScrollArea()
                area.setWidgetResizable(True)
                area.setFrameShape(QtWidgets.QFrame.NoFrame)
                area.setWidget(w)
                w = area
            self.pages[name] = w
            self.stack.addWidget(w)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._poll)
        self.setAcceptDrops(True)
        self.data_timer = QtCore.QTimer(self)
        self.data_timer.timeout.connect(self._rescan)
        self.show_page("data" if mode == "import" else "welcome")

    # ---- navigation
    def show_page(self, name):
        self.stack.setCurrentWidget(self.pages[name])
        idx = {"data": 0, "goal": 1, "keep": 2, "signin": 3, "ready": 4}.get(name, -1)
        self.bar.setVisible(idx >= 0 and self.mode != "import")
        self.bar.set(idx)
        self.data_timer.stop()
        if name == "data":
            self.scan_downloads()
            self.data_timer.start(4000)                   # the zip shows up here as soon as it lands
        elif name == "goal":
            self.fill_goal()
        elif name == "keep":
            self.fill_keep()
        elif name == "ready":
            self.fill_ready()
        elif name == "signin":
            self.signin_b.setEnabled(self.chrome.check() and not self.timer.isActive())
            if not self.timer.isActive() and self.ctx.account:
                from .pages import set_signin_button
                done = session.signed_in(self.ctx.account)
                set_signin_button(self.signin_b, done, "Open Instagram")
                self.signin_msg.setText(f"<span style='color:{TONES['green']}'>You're already signed in as "
                                        f"@{self.ctx.account}.</span>" if done else "")
                self.signin_next.setText("Next" if done else "Later")

    def nav(self, back=None, next_text="Next", next_slot=None, extra=None, kind="primary"):
        btns = []
        if back:
            btns.append(button("Back", "link", lambda: self.show_page(back)))
        btns.append(None)
        if extra:
            btns.append(extra)
        nb = button(next_text, kind, next_slot)
        btns.append(nb)
        return hbox(*btns, stretch_end=False), nb

    # ---- welcome
    def p_welcome(self, lay):
        lay.addWidget(label("Clean up your Instagram, slowly", "h1"))
        lay.addWidget(label("Unfollow and remove at a human pace, see the requests Instagram hides, and explore "
                            "your own data. Everything stays on this PC.", "muted", wrap=True))

        def feature(cl, icon, col, head, text):
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(12)
            row.addWidget(IconChip(icon, col, 34), 0, Qt.AlignTop)
            t = QtWidgets.QVBoxLayout()
            t.setSpacing(1)
            t.addWidget(label(head, "rowTitle"))
            t.addWidget(label(text, "rowHint", wrap=True))
            row.addLayout(t, 1)
            cl.addLayout(row)

        cols = QtWidgets.QHBoxLayout()
        cols.setSpacing(14)
        c, cl = card("The cleanup", spacing=12)
        for f in (("clock", 4, "Slow, like a person", "150–200 a day with breaks, only while your PC is on."),
                  ("star_fill", 5, "You decide who stays", "See everyone first; a star keeps anyone."),
                  ("send", 3, "Requests you sent", "Every request still waiting, which Instagram's app hides."),
                  ("lock", 0, "Never sees your password", "You sign in on Instagram's own page.")):
            feature(cl, *f)
        cl.addStretch(1)
        cols.addWidget(c, 1)
        c, cl = card("Your own data", spacing=12)
        for f in (("years", 1, "Year by year", "Who you message and like most, every year."),
                  ("messages", 4, "Messages", "Every chat, searchable, photos and videos too."),
                  ("memories", 2, "Memories", "Your stories and posts, On this day, save them all."),
                  ("security", 0, "Security check-up", "New devices, password, what Instagram tracks.")):
            feature(cl, *f)
        cl.addWidget(label("With Instagram's full download, whenever you like: optional.", "small", wrap=True))
        cols.addWidget(c, 1)
        lay.addLayout(cols)
        rc, rl = card(spacing=8)
        top = QtWidgets.QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(IconChip("shield", 4, 34), 0, Qt.AlignTop)
        tt = QtWidgets.QVBoxLayout()
        tt.setSpacing(2)
        tt.addWidget(label(RISK_TITLE, "rowTitle"))
        tt.addWidget(label(RISK, "rowHint", wrap=True))
        top.addLayout(tt, 1)
        rl.addLayout(top)
        self.accept = QtWidgets.QCheckBox("Got it: I'm using it on my own account")
        self.accept.setChecked(bool(self.ctx.cfg and self.ctx.cfg.get("accepted_risk")))
        rl.addWidget(self.accept)
        lay.addWidget(rc)
        lay.addStretch(1)
        row, nb = self.nav(next_text="Let's start", next_slot=lambda: self.show_page("data"))
        nb.setEnabled(self.accept.isChecked())
        self.accept.toggled.connect(nb.setEnabled)
        lay.addWidget(row)

    # ---- data
    def p_data(self, lay):
        lay.addWidget(label("Import a newer download" if self.mode == "import"
                            else "Get your follower list from Instagram", "h1"))
        lay.addWidget(label("Instagram sends it to you as a .zip file, usually within minutes.", "muted",
                            wrap=True))
        from .import_picker import DownloadPicker
        self.picker = DownloadPicker(self.ctx, first_run=self.mode != "import")
        self.picker.chosen.connect(self.do_import)
        # hidden before the rows go in: a window holding all of it at once grows taller than the screen
        # and doesn't shrink back
        self.picker.filling.connect(lambda: (self.how.hide(), self.notice.hide()))
        lay.addWidget(self.picker)
        # the easy way: a video on the left, three short steps on the right
        from .download_guide import GuideDialog, VideoCard
        self.how = QtWidgets.QWidget()
        hl = QtWidgets.QHBoxLayout(self.how)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(16)
        hl.addWidget(VideoCard("followers", open_page=lambda: open_url(DYI_URL)), 5)
        c, cl = card(spacing=14)
        for n, (head, text) in enumerate((
                ("Open Instagram's download page", "Sign in if asked: it's Instagram's own site. Press "
                                                   "<b>Create export</b>, pick your account, <b>Export to device</b>."),
                ("Change three settings, then Start export", "Customize information: only “Followers and "
                                                             "following” · Date range: <b>All time</b> · Format: "
                                                             "<b>JSON</b>."),
                ("Download the zip", "Usually a few minutes: Instagram emails you, and the same page lists it "
                                     "under Available downloads. SlowUnfollow picks it up from your Downloads "
                                     "folder by itself.")), 1):
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(12)
            num = label(str(n), "stepNum")
            num.setAlignment(Qt.AlignCenter)
            num.setFixedSize(28, 28)
            row.addWidget(num, 0, Qt.AlignTop)
            t = QtWidgets.QVBoxLayout()
            t.setSpacing(2)
            t.addWidget(label(head, "rowTitle", wrap=True))
            hint = label(text, "rowHint", wrap=True)
            t.addWidget(hint)
            row.addLayout(t, 1)
            cl.addLayout(row)
        cl.addWidget(hbox(button("Open Instagram's download page", "primary", lambda: open_url(DYI_URL))))
        hl.addWidget(c, 6)
        lay.addWidget(self.how)
        self.notice = self._format_notice()
        lay.addWidget(self.notice)
        self.waiting = label("Waiting for your zip in Downloads…", "small")
        lay.addWidget(hbox(self.waiting,
                           button("Step by step", "link", lambda: GuideDialog(self, lambda: open_url(DYI_URL)).exec()),
                           button("Choose the zip myself", "link", self.choose_zip)))
        self.import_msg = label("", wrap=True)
        lay.addWidget(self.import_msg)
        lay.addStretch(1)
        if self.mode != "import":
            lay.addWidget(hbox(button("Back", "link", lambda: self.show_page("welcome"))))
        else:
            lay.addWidget(hbox(button("Cancel", "link", self.finished.emit)))

    @staticmethod
    def _format_notice():
        """Instagram's defaults (HTML, Last year) are the two ways to get an unusable zip: say so up front."""
        c, cl = card(spacing=4)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(IconChip("warn", 2, 34), 0, Qt.AlignTop)
        t = QtWidgets.QVBoxLayout()
        t.setSpacing(2)
        t.addWidget(label("Choose JSON and All time: Instagram picks HTML and Last year", "rowTitle", wrap=True))
        t.addWidget(label("SlowUnfollow can't read the HTML version. And with “Last year”, everyone who followed "
                          "you earlier is missing from the list, so they'd look like they don't follow you back.",
                          "rowHint", wrap=True))
        row.addLayout(t, 1)
        cl.addLayout(row)
        return c

    # a zip dropped anywhere on the data step
    def dragEnterEvent(self, e):
        if self.stack.currentWidget() is self.pages.get("data") and e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() for u in e.mimeData().urls() if u.toLocalFile().lower().endswith(".zip")]
        if paths:
            self.do_import(paths)

    def choose_zip(self):
        import os
        paths, _ = QtWidgets.QFileDialog.getOpenFileNames(self, "Choose your Instagram download",
                                                          os.path.expanduser("~/Downloads"), "Zip files (*.zip)")
        if paths:
            self.do_import(paths)

    def _rescan(self):
        """Every few seconds on the data step: show a zip that just arrived (only redraws on change)."""
        self.scan_downloads(force=False)

    def scan_downloads(self, force=True):
        """A usable download found: the picker is the page (the how-to steps are only for getting one)."""
        shown = self.picker.refresh(force)
        found = self.picker.selected() is not None
        self.how.setVisible(not found)
        self.notice.setVisible(not found)
        self.waiting.setVisible(not shown)

    def do_import(self, paths):
        QtWidgets.QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            if self.mode == "import" and self.ctx.snap:      # a newer download: also bring the lists up to date
                from .fresh import import_new
                rep, msg = import_new(self.ctx, paths)
                snap = self.ctx.snap if rep is not None else None
            else:
                snap, msg = self.ctx.import_paths(paths)
                if snap is None and self.ctx.import_problem == "range_maybe":
                    QtWidgets.QApplication.restoreOverrideCursor()
                    k = ask(self, "Is this download for All time?", msg,
                            [("again", "Request it again", "primary"), ("new", "My account is that new: use it", None)],
                            icon="warn")
                    QtWidgets.QApplication.setOverrideCursor(Qt.WaitCursor)
                    if k == "new":
                        snap, msg = self.ctx.import_paths(paths, allow_recent=True)
                    elif k == "again":
                        open_url(DYI_URL)
        except Exception as e:
            snap, msg = None, f"Couldn't read that file: {e}"
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        self.import_msg.setText(f"<span style='color:{TONES['green'] if snap else TONES['red']}'>{msg}</span>")
        if snap:
            QtCore.QTimer.singleShot(400, self.finished.emit if self.mode == "import" else
                                     lambda: self.show_page("goal"))

    # ---- goal
    def p_goal(self, lay):
        lay.addWidget(label("What do you want to do?", "h1"))
        self.goal_sub = label("", "muted", wrap=True)
        lay.addWidget(self.goal_sub)
        grid = QtWidgets.QHBoxLayout()
        grid.setSpacing(14)
        self.cards = {}
        for key, title, text in GOAL_CARDS:
            c = ChoiceCard(key, title, text)
            c.clicked.connect(self._pick)
            self.cards[key] = c
            grid.addWidget(c, 1)
        lay.addLayout(grid)
        self.cancel = ToggleSwitch("")
        self.cancel_row = setting_row("Also cancel your old follow requests", "", self.cancel)
        c, _ = rows_card(None, [self.cancel_row])
        lay.addWidget(c)
        lay.addStretch(1)
        row, _ = self.nav("data", next_slot=lambda: self.show_page("keep"))
        lay.addWidget(row)

    def fill_goal(self):
        s = self.ctx.snap
        self.goal_sub.setText(f"@{s.owner}: {len(s.followers):,} followers, {len(s.following):,} following, "
                              f"{len(s.mutuals):,} of them follow each other with you.")
        counts = goal_counts(s, self.ctx.cfg["rules"], self.ctx.safe, self.ctx.done())
        for key, c in self.cards.items():
            n = sum(counts[key].values())
            c.number.setText(f"{n:,} people")
        pending = sum(1 for u in s.requests_sent if u not in s.following)
        self.cancel_row.findChild(QtWidgets.QLabel, "rowTitle").setText(
            f"Also cancel your {pending:,} old follow requests" if pending else "Also cancel your old follow requests")
        self.cancel_row.setVisible(bool(pending))
        hint = self.cancel_row.findChild(QtWidgets.QLabel, "rowHint")
        if hint is None:
            hint = label("", "rowHint", wrap=True)
            self.cancel_row.layout().itemAt(0).layout().addWidget(hint)
        oldest = min((e.timestamp for u, e in s.requests_sent.items() if u not in s.following and e.timestamp),
                     default=None)
        hint.setText(("Some have waited since " + time.strftime("%Y", time.localtime(oldest)) + ". " if oldest else "")
                     + "Instagram's app doesn't show you the requests you sent; SlowUnfollow found them in your "
                       "download and can cancel them slowly.")
        self._pick(self.goal)

    def _pick(self, key):
        self.goal = key
        for k, c in self.cards.items():
            c.set_selected(k == key)

    def settings(self):
        s = dict(self.ctx.cfg["rules"])
        s.update(preset=self.goal, cancel_requests=self.cancel.isChecked())
        if getattr(self, "keep_loaded", False):          # the "Always keep" switches, once shown
            s.update(self.keep_card.values())
        return s

    # ---- who stays
    def p_keep(self, lay):
        lay.addWidget(label("Who should stay?", "h1"))
        self.keep_sub = label("", "muted", wrap=True)
        lay.addWidget(self.keep_sub)
        from .keep_card import KeepCard
        self.keep_card = KeepCard()                      # famous accounts etc.: asked about before it starts
        self.keep_card.changed.connect(self.fill_keep)
        lay.addWidget(self.keep_card)
        self.keep_list = PeopleList((("all", "Everyone who goes"), ("remove", "Will remove"),
                                     ("unfollow", "Will unfollow"), ("request", "Requests")), "Nobody goes")
        self.keep_list.starToggled.connect(self._star)
        self.keep_list.setMinimumHeight(360)
        lay.addWidget(self.keep_list, 1)
        row, _ = self.nav("goal", next_slot=lambda: self.show_page("signin"))
        lay.addWidget(row)

    def fill_keep(self):
        ctx = self.ctx
        if not getattr(self, "keep_loaded", False):
            self.keep_card.load(ctx.cfg["rules"], ctx.snap)
            self.keep_loaded = True
        self.plan = rules.build_plan(ctx.snap, self.settings(), ctx.safe, ctx.done())
        kept = self.plan.kept
        bits = [f"{len(kept[k]):,} {w}" for k, w in (("mutual", "mutuals"), ("close friend", "Close Friends"),
                                                       ("you sent them a follow request", "people you sent a request to"))
                if kept.get(k)]
        self.keep_sub.setText("Kept automatically: " + ", ".join(bits) + ". Choose who else always stays, and "
                              "star anyone in the list to keep them too." if bits else
                              "Choose who always stays, and star anyone in the list to keep them too.")
        # only people something will happen to (pending requests only when they'll be cancelled)
        rows = [r for r in people_rows(ctx.snap, self.plan, [], ctx.safe)
                if r["cat"] in ("remove", "unfollow") or (r["cat"] == "request" and r["pill"] != "Waiting")]
        self.keep_list.set_rows(rows)

    def _star(self, u, on):
        (self.ctx.safe.add if on else self.ctx.safe.remove)(u)
        self.ctx.save_safe()
        self.keep_list.view.model_.update_row(u, star=on)

    # ---- sign in
    def p_signin(self, lay):
        lay.addWidget(label("Sign in to Instagram", "h1"))
        lay.addWidget(label("A Chrome window opens in the middle of your screen, on Instagram's own login page. "
                            "Sign in there as usual, including any code Instagram sends you.", "muted", wrap=True))
        c, cl = card(spacing=12)
        for icon, text in (("lock", "SlowUnfollow never sees or stores your password: you type it into Instagram."),
                           ("shield", "The sign-in stays in that window's own folder on this PC, apart from your "
                                      "normal browser."),
                           ("people", "SlowUnfollow checks you signed in as the account from your download.")):
            row = QtWidgets.QHBoxLayout()
            row.addWidget(IconChip(icon, 0, 32))
            row.addWidget(label(text, "rowHint", wrap=True), 1)
            cl.addLayout(row)
        lay.addWidget(c)
        from .chrome import ChromeCard
        self.chrome = ChromeCard()
        self.chrome.ready.connect(lambda: self.signin_b.setEnabled(not self.timer.isActive()))
        lay.addWidget(self.chrome)
        self.chrome.check()
        self.signin_msg = label("", wrap=True)
        lay.addWidget(self.signin_msg)
        lay.addStretch(1)
        self.signin_b = button("Open Instagram", "primary", self.start_sign_in)
        row, self.signin_next = self.nav("keep", next_text="Later", next_slot=lambda: self.show_page("ready"),
                          extra=self.signin_b, kind=None)
        lay.addWidget(row)

    def start_sign_in(self):
        if not self.chrome.check():
            return
        from .chrome import ChromeOpening
        procs.start_login(self.ctx.account)
        self.started = time.time()
        self.signin_b.setEnabled(False)
        self.signin_msg.setText("Opening Chrome… sign in there. This page updates when you're done.")
        self.timer.start(2500)
        self.opening = ChromeOpening(self, self.ctx.account)
        self.opening.finished.connect(self._chrome_opened)
        self.opening.start()

    def _chrome_opened(self, reason):
        if reason == "open":
            self.signin_msg.setText("Sign in in the Chrome window (it's in the middle of your screen). This page "
                                    "updates when you're done.")
        elif reason == "timeout":
            self.signin_msg.setText("Chrome is taking long to open. If no window shows up, close every Chrome "
                                    "window and press Open Instagram again.")
            self.signin_b.setEnabled(True)

    def _poll(self):
        s = session.status(self.ctx.account)
        if s.get("at", 0) < self.started - 1:
            return
        st = s.get("state")
        if st == "ok":
            self.timer.stop()
            self.signin_next.setText("Next")
            self.signin_msg.setText(f"<span style='color:{TONES['green']}'>Signed in as @{s['user']}.</span>")
            QtCore.QTimer.singleShot(1000, lambda: self.show_page("ready"))
        elif st == "other_account":
            self.signin_msg.setText(f"<span style='color:{TONES['amber']}'>That window is signed in as @{s['user']}. "
                                    f"Log out there and sign in as @{self.ctx.account}.</span>")
        elif st in ("closed", "timeout", "error", "no_chrome"):
            self.timer.stop()
            self.signin_b.setEnabled(self.chrome.check())
            self.signin_msg.setText({"closed": "The window was closed. Try again when you're ready.",
                                     "timeout": "That took too long. Try again.",
                                     "error": "Chrome couldn't start. Close every Chrome window and try again.",
                                     "no_chrome": "Google Chrome isn't installed: install it, then press Open "
                                                  "Instagram again."}[st])

    # ---- ready
    def p_ready(self, lay):
        lay.addWidget(label("Ready", "h1"))
        self.ready_rows = QtWidgets.QVBoxLayout()
        self.ready_rows.setSpacing(12)
        c, cl = card(spacing=12)
        cl.addLayout(self.ready_rows)
        lay.addWidget(c)
        self.boot = ToggleSwitch()
        self.boot.setChecked(True)
        c, _ = rows_card(None, [setting_row("Start with Windows", "SlowUnfollow waits in the tray and carries on "
                                            "after a restart. You can turn this off in Settings.", self.boot)])
        lay.addWidget(c)
        lay.addStretch(1)
        later = button("Not now, just look around", "link", lambda: self.finish(start=False))
        row, _ = self.nav("signin", next_text="Start the cleanup", next_slot=lambda: self.finish(start=True),
                          extra=later)
        lay.addWidget(row)

    def fill_ready(self):
        while self.ready_rows.count():
            item = self.ready_rows.takeAt(0)
            if item.layout():
                while item.layout().count():
                    item.layout().takeAt(0).widget().deleteLater()
        self.plan = rules.build_plan(self.ctx.snap, self.settings(), self.ctx.safe, self.ctx.done())
        c = self.plan.counts()
        cfg = self.ctx.cfg
        lim = cfg["limits"]["per_day"]
        lines = []
        if c.get("remove"):
            lines.append(("remove_person", 1, f"Removes {c['remove']:,} followers you don't follow back"))
        if c.get("unfollow"):
            lines.append(("person", 5, f"Unfollows {c['unfollow']:,} accounts that don't follow you back"))
        if c.get("cancel_request"):
            lines.append(("send", 3, f"Cancels {c['cancel_request']:,} old follow requests"))
        n = sum(c.values())
        lines.append(("clock", 4, f"About {days_left(n, cfg)} days, {lim[0]}–{lim[1]} a day, only while your PC is on"))
        from .keep_card import kept_summary
        bits, famous_unkept = kept_summary(self.settings())
        lines.append(("star_fill", 0, "Stay: everyone you starred, your mutuals"
                      + "".join(f", {b}" for b in bits)))
        if famous_unkept:
            lines.append(("flag", 3, "Famous accounts aren't kept (verified, or with many followers)"))
        if session.status(self.ctx.account).get("state") != "ok":
            lines.append(("lock", 5, "You still need to sign in: it waits for you (Settings → Sign in)"))
        for icon, col, text in lines:
            row = QtWidgets.QHBoxLayout()
            row.addWidget(IconChip(icon, col, 32))
            row.addWidget(label(text, "rowTitle", wrap=True), 1)
            if icon == "flag":
                row.addWidget(button("Keep them", None, self.keep_famous))
            self.ready_rows.addLayout(row)

    def keep_famous(self):
        """Ready page: keep verified accounts and accounts with 30,000+ followers, in one click."""
        if not getattr(self, "keep_loaded", False):
            self.keep_card.load(self.ctx.cfg["rules"], self.ctx.snap)
            self.keep_loaded = True
        self.keep_card.t_ver.set_on(True)
        self.keep_card.t_big.set_on(True)
        self.fill_ready()

    def finish(self, start):
        ctx = self.ctx
        ctx.cfg["accepted_risk"] = True
        ctx.cfg["rules"].update(self.settings())
        ctx.save_cfg()
        if self.boot.isChecked() and not procs.startup_installed():
            try:
                procs.install_startup()
            except OSError:
                pass
        if start:
            acts = self.plan.actions
            if acts and not confirm_removals(self, ctx, acts):
                return
            # one workflow at a time: the cleanup first; old requests wait and start when it's done
            cleanup = [a for a in acts if a.kind in workflow.KINDS[workflow.CLEANUP]]
            requests = [a for a in acts if a.kind in workflow.KINDS[workflow.REQUESTS]]
            if cleanup:
                workflow.set_items(ctx.account, workflow.CLEANUP, cleanup, ctx.snap)
            if requests:
                workflow.set_items(ctx.account, workflow.REQUESTS, requests, ctx.snap)
            state, msg = procs.start_engine(ctx.account)
            if state == "other":                 # the list is saved; it starts once the other one stops
                QtWidgets.QMessageBox.warning(self, "SlowUnfollow", msg)
        self.timer.stop()
        self.finished.emit()
