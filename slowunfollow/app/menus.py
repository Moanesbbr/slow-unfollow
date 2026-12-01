"""The window's top bar: File, View and Help menus; and when a new version is out (see updates.py), a
bar along the bottom of the window with an Update button (hidden for that version with ×, an "Update
to x.y.z" button at the top bar's right end takes over).

Feedback and bug reports open a GitHub issue form with the text filled in: the user reads it and
posts it themselves. The app sends nothing (no server: see the project rules)."""

from __future__ import annotations

import os
import platform
import re
import threading
import time
import urllib.error
import urllib.parse

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from .. import __version__, crashlog, store, updates
from . import star, theme
from .widgets import IconChip, Segmented, ask, button, label

SITE = "https://slowunfollow.vercel.app"
GUIDE = SITE + "/guides"
FAQ = SITE + "/#faq"
PRIVACY = SITE + "/privacy"
NEW_ISSUE = updates.REPO_URL + "/issues/new"


def open_url(url):
    QtGui.QDesktopServices.openUrl(QtCore.QUrl(url))


def _act(menu, text, slot, shortcut=None):
    a = menu.addAction(text)
    a.triggered.connect(lambda _=False: slot())
    if shortcut:
        a.setShortcut(QtGui.QKeySequence(shortcut))
        a.setShortcutContext(Qt.ApplicationShortcut)
    return a


def build(win, on_quit):
    """The menu bar for the main window. `on_quit` stops everything (the cleanup and the app)."""
    bar = QtWidgets.QMenuBar(win)
    bar.setObjectName("topbar")
    bar.setNativeMenuBar(False)

    f = bar.addMenu("&File")
    _act(f, "Open the data folder", lambda: os.startfile(store.home()))
    f.addSeparator()
    _act(f, "Settings", lambda: win.go("settings"), "Ctrl+,")
    f.addSeparator()
    _act(f, "Close the window (keeps running in the tray)", win.close, "Ctrl+W")
    _act(f, "Quit (stops the cleanup)", on_quit, "Ctrl+Q")

    v = bar.addMenu("&View")
    group = QtGui.QActionGroup(v)
    themes = {}
    for mode, text in (("dark", "Dark theme"), ("light", "Light theme")):
        a = _act(v, text, lambda m=mode: win.set_theme(m))
        a.setCheckable(True)
        group.addAction(a)
        themes[mode] = a
    v.aboutToShow.connect(lambda: themes[win.ctx.app_settings().get("theme", "dark")].setChecked(True))
    v.addSeparator()
    _act(v, "Collapse or expand the sidebar", win.toggle_side, "Ctrl+B")

    h = bar.addMenu("&Help")
    _act(h, "How to use SlowUnfollow", lambda: open_url(GUIDE), "F1")
    _act(h, "Questions and answers", lambda: open_url(FAQ))
    _act(h, "What's new", lambda: open_url(updates.RELEASES_URL))
    h.addSeparator()
    _act(h, "★ Star SlowUnfollow on GitHub", lambda: star.star_on_github(win.ctx.account, "menu"))   # how others find it
    _act(h, "Send feedback…", lambda: FeedbackDialog(win).exec())
    _act(h, "Report a problem…", lambda: report_problem(win))
    h.addSeparator()
    _act(h, "Check for updates…", lambda: win.updater.check(manual=True))
    _act(h, "About SlowUnfollow", lambda: about(win))

    pill = button("", "updatePill", lambda: win.updater.show_dialog(), "A new version of SlowUnfollow is out")
    pill.hide()
    bar.update_button = pill
    bar.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Preferred)
    return bar


class TitleBar(QtWidgets.QWidget):
    """The window's one top bar, in place of Windows' own title bar (like VS Code): logo, the menus,
    the title, the Update button, and minimise / maximise / close. Empty parts drag the window
    (winframe.native_event asks drag_at); double-click maximises, as Windows does it."""
    HEIGHT = 34

    def __init__(self, win, bar, logo):
        super().__init__()
        self.win = win
        self.setObjectName("titlebar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setFixedHeight(self.HEIGHT)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(12, 0, 0, 0)
        lay.setSpacing(6)
        self.logo = QtWidgets.QLabel()
        self.logo.setPixmap(logo)
        lay.addWidget(self.logo)
        lay.addWidget(bar)
        lay.addStretch(1)
        self.title = label("SlowUnfollow", "titleText")
        self.title.setTextInteractionFlags(Qt.NoTextInteraction)
        lay.addWidget(self.title)
        lay.addStretch(1)
        lay.addWidget(bar.update_button)
        self.min_b = button("", "winBtn", win.showMinimized, "Minimise")
        self.max_b = button("", "winBtn", self.toggle_max, "Maximise")
        self.close_b = button("", "winClose", win.close, "Close (SlowUnfollow stays in the tray)")
        for b in (self.min_b, self.max_b, self.close_b):
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.ArrowCursor)
            b.setIconSize(QtCore.QSize(10, 10))
            lay.addWidget(b)
        self.restyle()

    def toggle_max(self):
        self.win.showNormal() if self.win.isMaximized() else self.win.showMaximized()

    def restyle(self):
        col = theme.P["text"]
        self.min_b.setIcon(QtGui.QIcon(theme.glyph_pixmap("win_min", col, 10)))
        self.close_b.setIcon(QtGui.QIcon(theme.glyph_pixmap("win_close", col, 10)))
        self.update_max()

    def update_max(self):
        big = self.win.isMaximized()
        self.max_b.setIcon(QtGui.QIcon(theme.glyph_pixmap("win_restore" if big else "win_max", theme.P["text"], 10)))
        self.max_b.setToolTip("Restore" if big else "Maximise")

    def drag_at(self, x, y):
        """True where a press should move the window: the bar's empty space, the logo and the title."""
        w = self.win.childAt(QtCore.QPoint(int(x), int(y)))
        return w is None or w in (self, self.logo, self.title)


# ------------------------------------------------------------------------------ help: logs, feedback

def redacted_log(ctx):
    """The end of the logs with every username the app knows replaced by @user."""
    names = set()
    if ctx.account:
        names = set(ctx.done()) | (ctx.safe.all_for() if ctx.safe else set())
        if ctx.snap:
            names |= ctx.snap.known_usernames()
    return crashlog.bug_report(ctx.account, names)


def _issue_url(title, body, label_name):
    q = urllib.parse.urlencode({"title": title, "body": body[:6000], "labels": label_name})
    return f"{NEW_ISSUE}?{q}"


def _system_line():
    return f"SlowUnfollow {__version__}, Windows {platform.release()} ({platform.version()})"


def report_problem(win):
    text = redacted_log(win.ctx)
    QtWidgets.QApplication.clipboard().setText(text)
    k = ask(win, "Report a problem",
            f"The end of SlowUnfollow's logs ({len(text.splitlines())} lines) is on your clipboard, with every "
            "username replaced by @user. GitHub's bug form opens next: read the log, then paste it there. "
            "You need a free GitHub account; nothing is sent from the app.",
            [("cancel", "Cancel", None), ("open", "Open the bug form", "primary")], icon="warn")
    if k == "open":
        open_url(f"{NEW_ISSUE}?template=bug_report.md")


class FeedbackDialog(QtWidgets.QDialog):
    KINDS = [("idea", "An idea"), ("problem", "A problem"), ("other", "Something else")]
    LABELS = {"idea": "idea", "problem": "bug", "other": "feedback"}

    def __init__(self, win):
        super().__init__(win)
        self.win = win
        self.setWindowTitle("Send feedback")
        self.setMinimumWidth(520)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)
        lay.addWidget(label("Send feedback", "h2"))
        lay.addWidget(label("What's on your mind? Every idea and complaint is read.", "muted", wrap=True))
        self.kind = Segmented(self.KINDS)
        self.kind.set_value("idea")
        lay.addWidget(self.kind, 0, Qt.AlignLeft)
        self.title = QtWidgets.QLineEdit()
        self.title.setPlaceholderText("In a few words")
        lay.addWidget(self.title)
        self.text = QtWidgets.QPlainTextEdit()
        self.text.setPlaceholderText("Tell us more. Please no usernames, yours or other people's.")
        self.text.setMinimumHeight(160)
        lay.addWidget(self.text)
        self.log = QtWidgets.QCheckBox("Also copy the log to paste in (usernames hidden)")
        lay.addWidget(self.log)
        lay.addWidget(label("This opens a GitHub issue with your text filled in, for you to check and post "
                            "(free GitHub account). Nothing is sent from the app.", "rowHint", wrap=True))
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button("Cancel", None, self.reject))
        self.go_b = button("Continue on GitHub", "primary", self.send)
        row.addWidget(self.go_b)
        lay.addLayout(row)
        self.title.textChanged.connect(self._check)
        self.text.textChanged.connect(self._check)
        self._check()

    def _check(self):
        self.go_b.setEnabled(bool(self.title.text().strip() or self.text.toPlainText().strip()))

    def _kind(self):
        v = self.kind.value()
        return v if v in self.LABELS else "idea"

    def send(self):
        kind = self._kind()
        if self.log.isChecked():
            QtWidgets.QApplication.clipboard().setText(redacted_log(self.win.ctx))
        body = self.text.toPlainText().strip() + f"\n\n---\n{_system_line()}"
        if self.log.isChecked():
            body += "\n\n**Log** (usernames hidden; paste it below, after reading it):\n\n"
        open_url(_issue_url(self.title.text().strip() or dict(self.KINDS)[kind], body, self.LABELS[kind]))
        self.accept()


def about(win):
    ask(win, f"SlowUnfollow {__version__}",
        "Free and open source (MIT). It works from Instagram's own data download and never sees your "
        "password. Everything stays on this PC.<br><br>"
        f"<a href='{SITE}'>Website</a> · <a href='{updates.REPO_URL}'>Source code</a> · <a href='{PRIVACY}'>Privacy</a> · "
        f"<a href='{updates.REPO_URL}/blob/main/LICENSE'>License</a><br><br>"
        "Not affiliated with Instagram or Meta.",
        [("ok", "Close", "primary")], icon="info")


# ------------------------------------------------------------------------------------------ updates

def headline(notes, limit=110):
    """The first bold phrase of the release notes ("**The cleanup works again.**"), for the bar."""
    m = re.search(r"\*\*(.+?)\*\*", notes or "")
    text = m.group(1).strip() if m else ""
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


class UpdateBar(QtWidgets.QFrame):
    """Along the bottom of the window while a new version is out: which one, what it brings, What's
    new, Update (installs at once) and × (hides the bar for this version; the small button in the top
    bar then stays as the reminder)."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.setObjectName("updateBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(16, 8, 10, 8)
        lay.setSpacing(12)
        lay.addWidget(IconChip("download", 0, 30))
        self.title = label("", "rowTitle")
        self.detail = label("", "muted", plain=True)
        self.detail.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)   # never widens the window
        lay.addWidget(self.title)
        lay.addWidget(self.detail, 1)
        lay.addWidget(button("What's new", "link", lambda: win.updater.show_dialog()))
        lay.addWidget(button("Update", "primary", lambda: win.updater.show_dialog(install=True),
                             "Download and install it now; SlowUnfollow opens again by itself"))
        self.close_b = button("", "icon", self.dismiss, "Hide until the next version (the Update button "
                                                         "stays in the top bar)")
        self.close_b.setIconSize(QtCore.QSize(14, 14))
        lay.addWidget(self.close_b)
        self.restyle()
        self.hide()

    def restyle(self):
        self.close_b.setIcon(QtGui.QIcon(theme.glyph_pixmap("close", theme.P["muted"], 14)))

    def show_for(self, info):
        self.title.setText(f"SlowUnfollow {info['version']} is out")
        line = headline(info.get("notes"))
        self.detail.setText(f"{line}  ·  you have {__version__}" if line else f"You have {__version__}.")
        self.show()

    def dismiss(self):
        self.win.updater.dismiss_bar()


class Updater(QtCore.QObject):
    """Checks GitHub once a day (in a thread: the window never waits) and shows the bar at the bottom
    (or, once that's hidden for this version, the small button in the top bar)."""
    _result = QtCore.Signal(object, str)              # (release or None, error text)

    def __init__(self, win, pill, bar):
        super().__init__(win)
        self.win, self.pill, self.bar = win, pill, bar
        self.info = None
        self.busy = False
        self.manual = False
        self._result.connect(self._done)
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.check_if_due)
        self.timer.start(60 * 60 * 1000)
        QtCore.QTimer.singleShot(90 * 1000, self.check_if_due)   # not while the app is starting

    def check_if_due(self):
        # only the installed app checks by itself (a source checkout, the preview and tests never do)
        if updates.installed() and updates.due(self.win.ctx.app_settings()):
            self.check(manual=False)

    def check(self, manual):
        self.manual = self.manual or manual
        if self.busy:
            return
        self.busy = True
        threading.Thread(target=self._work, daemon=True, name="update-check").start()

    def _work(self):
        try:
            self._result.emit(updates.latest(), "")
        except urllib.error.HTTPError as e:
            self._result.emit(None, "" if e.code == 404 else f"GitHub answered {e.code}")   # 404: none published
        except Exception as e:                        # offline, timeout, odd answer: try again tomorrow
            self._result.emit(None, f"{type(e).__name__}: {e}")

    def _done(self, info, error):
        manual, self.manual, self.busy = self.manual, False, False
        if error:
            if manual:
                k = ask(self.win, "Couldn't check for updates",
                        f"GitHub couldn't be reached ({error}). Try again later, or look at the releases page.",
                        [("ok", "OK", None), ("page", "Open the releases page", "primary")], icon="warn")
                if k == "page":
                    open_url(updates.RELEASES_URL)
            return
        self.win.ctx.set_app_setting("update_checked_at", time.time())
        if info and updates.is_newer(info["version"]):
            self.offer(info)
            told = self.win.ctx.app_settings().get("update_told")
            tray = getattr(QtWidgets.QApplication.instance(), "tray", None)
            if told != info["version"] and tray and not manual:
                tray.showMessage("SlowUnfollow", f"Version {info['version']} is out. Open SlowUnfollow to update.")
                self.win.ctx.set_app_setting("update_told", info["version"])
            if manual:
                self.show_dialog()
        else:
            self.info = None
            self.pill.hide()
            self.bar.hide()
            if manual:
                ask(self.win, "You're up to date", f"SlowUnfollow {__version__} is the newest version.",
                    [("ok", "OK", "primary")], icon="check")

    def offer(self, info):
        """A newer version: the bar, unless it was hidden for this version (then the top-bar button)."""
        self.info = info
        self.pill.setText(f"Update to {info['version']}")
        hidden = self.win.ctx.app_settings().get("update_bar_hidden") == info["version"]
        if hidden:
            self.bar.hide()
        else:
            self.bar.show_for(info)
        self.pill.setVisible(hidden)

    def dismiss_bar(self):
        if self.info:
            self.win.ctx.set_app_setting("update_bar_hidden", self.info["version"])
            self.offer(self.info)

    def show_dialog(self, install=False):
        if self.info:
            dlg = UpdateDialog(self.win, self.info)
            if install and updates.installed():
                QtCore.QTimer.singleShot(0, dlg.install)      # the bar's Update: straight to downloading
            dlg.exec()


class UpdateDialog(QtWidgets.QDialog):
    _progress = QtCore.Signal(int, int)
    _finished = QtCore.Signal(str, str)               # (installer path, error)

    def __init__(self, win, info):
        super().__init__(win)
        self.info = info
        self.setWindowTitle("Update SlowUnfollow")
        self.setMinimumWidth(540)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(24, 20, 24, 20)
        lay.setSpacing(12)
        head = QtWidgets.QHBoxLayout()
        head.setSpacing(14)
        head.addWidget(IconChip("download", 0, 48))
        t = QtWidgets.QVBoxLayout()
        t.setSpacing(2)
        t.addWidget(label(f"SlowUnfollow {info['version']} is out", "h2"))
        t.addWidget(label(f"You have {__version__}. Your lists, settings and sign-in stay as they are.", "muted",
                          wrap=True))
        head.addLayout(t, 1)
        lay.addLayout(head)
        if info.get("notes"):
            notes = label(info["notes"], None, wrap=True)
            notes.setTextFormat(Qt.MarkdownText)
            notes.setAlignment(Qt.AlignTop | Qt.AlignLeft)
            box = QtWidgets.QScrollArea()
            box.setWidgetResizable(True)
            box.setWidget(notes)
            box.setMaximumHeight(240)
            lay.addWidget(box, 1)
        self.bar = QtWidgets.QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.hide()
        lay.addWidget(self.bar)
        self.status = label("", "rowHint", wrap=True)
        lay.addWidget(self.status)
        row = QtWidgets.QHBoxLayout()
        if updates.installed():
            row.addWidget(button("Release page", "link", lambda: open_url(info.get("page") or updates.RELEASES_URL)))
        row.addStretch(1)
        self.later_b = button("Later", None, self.reject)
        row.addWidget(self.later_b)
        if updates.installed():
            self.go_b = button("Install now", "primary", self.install)
            self.status.setText("The cleanup pauses for the update and carries on after it. SlowUnfollow closes "
                                "and opens again by itself.")
        else:                                         # run from source: the user updates the checkout
            self.go_b = button("Open the release page", "primary",
                               lambda: (open_url(info.get("page") or updates.RELEASES_URL), self.accept()))
        row.addWidget(self.go_b)
        lay.addLayout(row)
        self._progress.connect(self._show_progress)
        self._finished.connect(self._downloaded)

    def install(self):
        self.go_b.setEnabled(False)
        self.later_b.setEnabled(False)
        self.bar.setRange(0, 0)
        self.bar.show()
        self.status.setText("Downloading…")
        threading.Thread(target=self._work, daemon=True, name="update-download").start()

    def _work(self):
        try:
            path = updates.download(self.info, progress=lambda got, total: self._progress.emit(got, total))
            self._finished.emit(path, "")
        except Exception as e:
            self._finished.emit("", str(e) if isinstance(e, ValueError) else f"{type(e).__name__}: {e}")

    def _show_progress(self, got, total):
        if total:
            self.bar.setRange(0, 1000)
            self.bar.setValue(int(1000 * got / total))
        self.status.setText(f"Downloading… {got / 1e6:.0f} of {total / 1e6:.0f} MB" if total else "Downloading…")

    def _downloaded(self, path, error):
        if error:
            self.bar.hide()
            self.status.setText(f"The update didn't download: {error}")
            self.go_b.setEnabled(True)
            self.later_b.setEnabled(True)
            return
        self.status.setText("Installing… SlowUnfollow closes and opens again by itself.")
        try:
            updates.run_installer(path)
        except OSError as e:
            self.status.setText(f"The installer didn't start: {e}")
            self.go_b.setEnabled(True)
            self.later_b.setEnabled(True)
