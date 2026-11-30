"""Google Chrome on the sign-in screens (first-run Sign in step, Settings → Sign in).

- ChromeCard: Chrome isn't installed. Says why SlowUnfollow needs it, opens Google's download page,
  and notices by itself (every few seconds) once it's there. A Chrome the check can't find
  (installed somewhere unusual) can still be tried.
- ChromeOpening: from "Open Instagram" until the Chrome window is on screen, the whole app is
  blurred with a spinner and what it's waiting for (the first start can take a while).
"""

from __future__ import annotations

import time

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from .. import session
from ..browser import CHROME_DOWNLOAD, chrome_path
from .widgets import BusyOverlay, IconChip, button, card, label

OPEN_TIMEOUT = 150                       # seconds before the overlay gives up waiting for the window


class ChromeCard(QtWidgets.QWidget):
    """Shown only while Chrome is missing. `ready` once it's installed (or the user says it is)."""
    ready = QtCore.Signal()

    def __init__(self):
        super().__init__()
        self.forced = False
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        c, cl = card(spacing=8)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(12)
        row.addWidget(IconChip("warn", 2, 36), 0, Qt.AlignTop)
        t = QtWidgets.QVBoxLayout()
        t.setSpacing(2)
        t.addWidget(label("Google Chrome isn't installed on this PC", "rowTitle", wrap=True))
        t.addWidget(label("SlowUnfollow signs in and works on instagram.com in its own Chrome window, kept apart "
                          "from your normal browser. Install Chrome (free, from Google), then come back here: "
                          "this page notices by itself.", "rowHint", wrap=True))
        row.addLayout(t, 1)
        cl.addLayout(row)
        cl.addWidget(_buttons(button("Get Google Chrome", "primary", self.get),
                              button("It's installed: try anyway", "link", self.force)))
        lay.addWidget(c)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.check)

    def missing(self):
        return not self.forced and not chrome_path()

    def check(self):
        """Show the card while Chrome is missing; True when Chrome is there."""
        gone = self.missing()
        was = self.timer.isActive()
        if gone and not was:
            self.timer.start(3000)
        elif not gone and was:
            self.timer.stop()
            self.ready.emit()
        if self.isHidden() == gone:
            self.setVisible(gone)
        return not gone

    @staticmethod
    def get():
        QtGui.QDesktopServices.openUrl(QtCore.QUrl(CHROME_DOWNLOAD))

    def force(self):
        self.forced = True
        self.check()
        self.ready.emit()

    def showEvent(self, e):                       # the page came back: look again (installed meanwhile?)
        super().showEvent(e)
        QtCore.QTimer.singleShot(0, self.check)

    def hideEvent(self, e):                       # nobody sees it: no checking in the background
        self.timer.stop()
        super().hideEvent(e)


def _buttons(*widgets):
    w = QtWidgets.QWidget()
    lay = QtWidgets.QHBoxLayout(w)
    lay.setContentsMargins(48, 0, 0, 0)
    lay.setSpacing(8)
    for b in widgets:
        lay.addWidget(b)
    lay.addStretch(1)
    return w


STEPS = {
    "waiting_engine": ("Opening Google Chrome…", "The cleanup is letting go of the browser first (about 20 seconds)."),
    "starting": ("Opening Google Chrome…", "A Chrome window opens in the middle of your screen, on Instagram's login "
                                           "page. The first time can take up to a minute."),
}


class ChromeOpening(QtCore.QObject):
    """Blur `host`'s window from now until the sign-in's Chrome window is open (or the sign-in ended).
    `finished(reason)`: 'open', a login.json state ('error', 'no_chrome', ...), 'timeout' or 'hidden'."""
    finished = QtCore.Signal(str)

    def __init__(self, host, account):
        super().__init__(host)
        self.account = account
        self.overlay = BusyOverlay(host)
        self.overlay.dismissed.connect(lambda: self._end("hidden"))
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.started = 0.0

    def start(self):
        self.started = time.time()
        self.overlay.start(*STEPS["starting"])
        self.timer.start(700)

    def poll(self):
        if not self.timer.isActive():
            return
        st = session.status(self.account)
        if st.get("at", 0) >= self.started - 1 and st.get("state") not in (None, "", "other_account"):
            return self._end(st["state"])            # it ended before the window showed (error, no Chrome...)
        step = session.step(self.account)
        name = step.get("step") if step.get("at", 0) >= self.started - 1 else ""
        if name == "open":
            return self._end("open")
        if name in STEPS:
            self.overlay.set_text(*STEPS[name])
        if time.time() - self.started > OPEN_TIMEOUT:
            self._end("timeout")

    def _end(self, reason):
        self.timer.stop()
        self.overlay.stop()
        self.finished.emit(reason)
