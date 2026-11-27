"""First run: welcome → get your data → import it → your account at a glance → sign in."""

from __future__ import annotations

import time

from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import Qt

from .. import stats, store
from . import procs
from .pages import RISK, open_url
from .theme import TONES
from .widgets import DropZone, Tile, button, card, hbox, label, tiles_row

DOWNLOAD_URL = "https://accountscenter.instagram.com/info_and_permissions/dyi/"


class Onboarding(QtWidgets.QWidget):
    finished = QtCore.Signal()

    def __init__(self, ctx, first_run=True):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("root")
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.steps = QtWidgets.QStackedWidget()
        outer.addWidget(self.steps)
        self.dots = label("", "muted")
        self.dots.setAlignment(Qt.AlignCenter)
        outer.addWidget(self.dots)
        outer.addSpacing(14)
        for build in (self.welcome, self.get_data, self.import_step, self.glance, self.sign_in):
            self.steps.addWidget(self._page(build))
        self.steps.currentChanged.connect(self._dots)
        if not first_run:
            self.steps.setCurrentIndex(2)
        self._dots()
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self._poll)

    def _page(self, build):
        w = QtWidgets.QWidget()
        w.setObjectName("root")
        lay = QtWidgets.QVBoxLayout(w)
        lay.setContentsMargins(80, 50, 80, 20)
        lay.setSpacing(16)
        build(lay)
        lay.addStretch(1)
        return w

    def _dots(self):
        i = self.steps.currentIndex()
        self.dots.setText("   ".join("●" if k == i else "○" for k in range(self.steps.count())))

    def go(self, i):
        self.steps.setCurrentIndex(i)
        if i == 2:
            self.scan_downloads()
        if i == 3:
            self.fill_glance()

    # ---- 1
    def welcome(self, lay):
        lay.addWidget(label("Keep the followers that matter", "h1"))
        lay.addWidget(label("SlowUnfollow cleans up your Instagram account slowly and carefully, from your own data file.",
                            "muted", wrap=True))
        c, cl = card()
        for head, text in (
                ("Works from Instagram's own data file",
                 "You download your follower lists from Instagram. SlowUnfollow reads them on this PC; nothing is uploaded."),
                ("You sign in on Instagram's real page",
                 "SlowUnfollow never sees or stores your password. It uses its own browser window, separate from yours."),
                ("Slow, like a person",
                 "150–200 actions a day at most, with breaks, and every action is checked live first."),
                ("Your choice, every time",
                 "You see exactly who would be affected before anything happens, and a safe list protects anyone you pick.")):
            cl.addWidget(label(f"<b>{head}</b><br><span style='color:#8b93a1'>{text}</span>", wrap=True))
        lay.addWidget(c)
        rc, rl = card("Please read")
        rl.addWidget(label(RISK, wrap=True))
        self.accept = QtWidgets.QCheckBox("I understand, and I accept this risk for my own account")
        rl.addWidget(self.accept)
        lay.addWidget(rc)
        self.accept.setChecked(bool(self.ctx.cfg and self.ctx.cfg.get("accepted_risk")))
        nxt = button("Get started", "primary", lambda: self.go(1))
        nxt.setEnabled(self.accept.isChecked())
        self.accept.toggled.connect(nxt.setEnabled)
        lay.addWidget(hbox(nxt))

    # ---- 2
    def get_data(self, lay):
        lay.addWidget(label("Download your follower lists from Instagram", "h1"))
        c, cl = card()
        for i, t in enumerate((
                "Open Instagram's <b>Download your information</b> page (button below) and sign in there if asked.",
                "Choose <b>Download or transfer information</b> → your account → <b>Some of your information</b>.",
                "Tick only <b>Followers and following</b>. (Less to download: it arrives in minutes instead of days.)",
                "Choose <b>Download to device</b>, date range <b>All time</b>, format <b>JSON</b>, then <b>Create files</b>.",
                "Instagram emails you when it's ready. Download the .zip and come back here."), 1):
            cl.addWidget(label(f"<b>{i}.</b>&nbsp; {t}", wrap=True))
        lay.addWidget(c)
        lay.addWidget(hbox(button("Open Instagram's download page", "primary", lambda: open_url(DOWNLOAD_URL)),
                           button("I have the file", slot=lambda: self.go(2)),
                           button("Back", "link", lambda: self.go(0))))

    # ---- 3
    def import_step(self, lay):
        lay.addWidget(label("Add your export", "h1"))
        lay.addWidget(label("The file is named like instagram-yourname-2026-11-17-….zip. If Instagram split it into "
                            "parts, add them all.", "muted", wrap=True))
        drop = DropZone("Drop the .zip here")
        drop.dropped.connect(self.do_import)
        lay.addWidget(drop)
        self.found = QtWidgets.QWidget()
        self.found_lay = QtWidgets.QVBoxLayout(self.found)
        self.found_lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.found)
        self.import_msg = label("", wrap=True)
        lay.addWidget(self.import_msg)
        self.import_back = button("Back", "link", lambda: self.go(1))
        lay.addWidget(hbox(self.import_back))

    def scan_downloads(self):
        while self.found_lay.count():
            self.found_lay.takeAt(0).widget().deleteLater()
        for path, owner, date in self.ctx.exports_in_downloads()[:4]:
            self.found_lay.addWidget(hbox(label(f"Found in Downloads: <b>@{owner}</b>, export of {date}"),
                                          button("Use this", "primary", lambda _=False, p=path: self.do_import([p]))))

    def do_import(self, paths):
        QtWidgets.QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            snap, msg = self.ctx.import_paths(paths)
        except Exception as e:
            snap, msg = None, f"Couldn't read that file: {e}"
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        color = TONES["green"] if snap else TONES["red"]
        self.import_msg.setText(f"<span style='color:{color}'>{msg}</span>")
        if snap:
            QtCore.QTimer.singleShot(500, lambda: self.go(3))

    # ---- 4
    def glance(self, lay):
        self.glance_title = label("", "h1")
        lay.addWidget(self.glance_title)
        self.g = {k: Tile(n) for k, n in (("followers", "Followers"), ("following", "Following"),
                                         ("mutuals", "Mutuals"), ("not_following_back", "Not following back"),
                                         ("fans", "Fans"), ("requests_sent_pending", "Your pending requests"))}
        lay.addWidget(tiles_row(list(self.g.values())[:3]))
        lay.addWidget(tiles_row(list(self.g.values())[3:]))
        self.glance_note = label("", "muted", wrap=True)
        lay.addWidget(self.glance_note)
        lay.addWidget(hbox(button("Next: sign in", "primary", lambda: self.go(4)),
                           button("Skip, just look around", slot=self.done)))

    def fill_glance(self):
        s = self.ctx.snap
        if not s:
            return
        r = stats.report(s)
        self.glance_title.setText(f"@{r['account']} at a glance")
        for k, t in self.g.items():
            t.set(r[k])
        self.g["fans"].set(r["fans"], "follow you, you don't follow them")
        self.g["not_following_back"].set(r["not_following_back"], "you follow them, they don't follow you")
        self.glance_note.setText(f"From the export of {r['export_date']}. Nothing has been changed on your account. "
                                 "Next you choose what to clean, and see the exact list first.")

    # ---- 5
    def sign_in(self, lay):
        lay.addWidget(label("Sign in to Instagram", "h1"))
        c, cl = card()
        cl.addWidget(label("A separate Chrome window opens on <b>instagram.com</b>. Sign in there as usual, including any "
                           "code Instagram sends you.", wrap=True))
        cl.addWidget(label("• SlowUnfollow never sees or stores your password: you type it into Instagram's own page.<br>"
                           "• Instagram's session stays in that window's own folder on this PC, separate from your "
                           "normal browser.<br>• SlowUnfollow checks you signed in as the same account as the export.",
                           "muted", wrap=True))
        lay.addWidget(c)
        self.signin_msg = label("", wrap=True)
        lay.addWidget(self.signin_msg)
        self.signin_b = button("Open Instagram to sign in", "primary", self.start_sign_in)
        lay.addWidget(hbox(self.signin_b, button("Later", slot=self.done)))

    def start_sign_in(self):
        procs.start_login(self.ctx.account)
        self.started = time.time()
        self.signin_b.setEnabled(False)
        self.signin_msg.setText("Opening Chrome… sign in there. This page updates when you're done.")
        self.timer.start(2500)

    def _poll(self):
        s = store.read_json(store.file_in(self.ctx.account, "login.json"), {}) or {}
        if s.get("at", 0) < self.started - 1:
            return
        st = s.get("state")
        if st == "ok":
            self.timer.stop()
            self.signin_msg.setText(f"<span style='color:{TONES['green']}'>Signed in as @{s['user']}.</span>")
            QtCore.QTimer.singleShot(1200, self.done)
        elif st == "other_account":
            self.signin_msg.setText(f"<span style='color:{TONES['amber']}'>That window is signed in as @{s['user']}. "
                                    f"Log out there and sign in as @{self.ctx.account}.</span>")
        elif st in ("closed", "timeout", "error"):
            self.timer.stop()
            self.signin_b.setEnabled(True)
            self.signin_msg.setText({"closed": "The window was closed. Try again when you're ready.",
                                     "timeout": "That took too long. Try again.",
                                     "error": "Chrome couldn't start. Is Google Chrome installed?"}[st])

    def done(self):
        if self.ctx.cfg is not None and self.accept.isChecked():
            self.ctx.cfg["accepted_risk"] = True
            self.ctx.save_cfg()
        self.timer.stop()
        self.finished.emit()
