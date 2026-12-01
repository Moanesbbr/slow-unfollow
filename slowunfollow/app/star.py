"""Once, after the cleanup has clearly helped: a popup asking for a GitHub star.

It comes when the cleanup has done 100 accounts, or a week after its first one, whichever is first,
and only while Home is on screen with nothing more important on it (a problem, a banner, another
popup). Stars are how people find a free app, and they decide whether it gets free code signing
(SignPath turned it down for lack of visibility), which stops Windows warning about the installer.
Two buttons; either one, Esc, or Help → Star on GitHub, and it never comes back. It only opens a
link: nothing is sent and nothing is counted.
"""

from __future__ import annotations

import time

from PySide6 import QtCore, QtWidgets

from .. import store, updates
from .pages import open_url
from .widgets import ask

AFTER_DONE = 100                  # accounts the cleanup has handled
AFTER_DAYS = 7                    # or this long after the first one
FILE = "star.json"
DELAY_MS = 2000                   # let Home paint first, so it doesn't pop up mid-click

TITLE = "SlowUnfollow is free. Did it help?"
TEXT = ("If it did, a star on GitHub helps other people find it. Enough stars also get the installer signed, "
        "so Windows stops warning when they install it.<br><br>"
        "It opens GitHub in your browser. SlowUnfollow sends nothing, and won't ask again.")
BUTTONS = [("star", "★ Star on GitHub", "primary"), ("no", "No thanks", None)]


def state(account):
    return store.read_json(store.file_in(account, FILE), {}) or {}


def answer(account, how):
    """Never ask again. `how`: "star", "no" or "menu" (starred from the Help menu)."""
    if account:
        st = state(account)
        st.update(answered=how, answered_at=time.time())
        store.write_json(store.file_in(account, FILE), st)


def due(account, done, now=None):
    """Whether to ask now. Remembers when the first account was done, to count the week from."""
    st = state(account)
    if st.get("answered") or done <= 0:
        return False
    now = now or time.time()
    first = st.get("first_done_at")
    if not first:
        st["first_done_at"] = first = now
        store.write_json(store.file_in(account, FILE), st)
    return done >= AFTER_DONE or now - first >= AFTER_DAYS * 86400


def star_on_github(account, how="star"):
    answer(account, how)
    open_url(updates.REPO_URL)


class StarPrompt(QtCore.QObject):
    """Home calls `refresh(done, quiet)` on every refresh; the popup shows at most once."""

    def __init__(self, page, ctx):
        super().__init__(page)
        self.page, self.ctx = page, ctx
        self.waiting = False

    def refresh(self, done, quiet=False):
        acc = self.ctx.account
        if not acc or self.waiting or not due(acc, done) or quiet:    # due() counts the week even while quiet
            return
        self.waiting = True
        QtCore.QTimer.singleShot(DELAY_MS, self.show)

    def can_show(self):
        win = self.page.window()
        return (self.page.isVisible() and win.isVisible() and not win.isMinimized()
                and QtWidgets.QApplication.activeModalWidget() is None)

    def show(self):
        self.waiting = False
        acc = self.ctx.account
        if not acc or state(acc).get("answered") or not self.can_show():
            return                                       # the next refresh tries again
        key = ask(self.page.window(), TITLE, TEXT, BUTTONS, icon="star_fill", color=2)
        if key == "star":
            star_on_github(acc)
        else:                                            # No thanks, or closed with Esc
            answer(acc, "no")
