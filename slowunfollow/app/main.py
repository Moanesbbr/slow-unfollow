"""The main window: a sidebar of pages, the account name and the tray icon.
One Instagram account per install (see Context.import_paths).

    pythonw -m slowunfollow app            open the window
    pythonw -m slowunfollow app --hidden   tray icon only (used when starting with Windows)

Closing the window keeps SlowUnfollow in the tray; the cleanup runs in its own background process
either way. "Quit" in the tray menu closes the app; the cleanup keeps running until it's done
or you press "Stop the cleanup".
"""

from __future__ import annotations

import os
import socket
import sys

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from .. import __version__, crashlog, store
from . import procs
from .context import Context
from .onboarding import Onboarding
from .pages import (ActivityPage, ChangesPage, CleanupPage, HomePage, InsightsPage, RequestsPage, SafePage,
                    SettingsPage, status_of)
from . import theme
from .theme import TONES
from .widgets import button, label

GUI_PORT = 47714                     # one app window per PC; a second start just shows the first
NAV = [("home", "Home"), ("insights", "Insights"), ("cleanup", "Cleanup"), ("requests", "Requests"),
       ("changes", "Changes"), ("safe", "Safe list"), ("activity", "Activity"), ("settings", "Settings")]
LIVE = {"home", "activity"}
SIDE_WIDE, SIDE_NARROW = 224, 68


def logo_pixmap(size=64, tone=None):
    """The app mark: two overlapping rings ("mutual") on a violet tile; a status dot when `tone`."""
    pm = QtGui.QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    s = size / 64
    grad = QtGui.QLinearGradient(0, 0, size, size)
    grad.setColorAt(0, QtGui.QColor("#a092ff"))
    grad.setColorAt(1, QtGui.QColor("#6d5dfc"))
    p.setBrush(grad)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(QtCore.QRectF(2 * s, 2 * s, 60 * s, 60 * s), 16 * s, 16 * s)
    p.setPen(QtGui.QPen(QtGui.QColor("#ffffff"), 5 * s))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QtCore.QRectF(12 * s, 20 * s, 24 * s, 24 * s))
    p.drawEllipse(QtCore.QRectF(28 * s, 20 * s, 24 * s, 24 * s))
    if tone:
        p.setPen(QtGui.QPen(QtGui.QColor("#08090b"), 3 * s))
        p.setBrush(QtGui.QColor(TONES[tone]))
        p.drawEllipse(QtCore.QRectF(43 * s, 3 * s, 18 * s, 18 * s))
    p.end()
    return pm


def make_icon(tone):
    return QtGui.QIcon(logo_pixmap(64, tone))


def trim_memory():
    """Give memory the hidden app isn't using back to Windows (what Task Manager shows drops; the
    pages come back by themselves when the window is opened again). No-op elsewhere."""
    if os.name != "nt":
        return
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.GetCurrentProcess.restype = wintypes.HANDLE          # 64-bit handle: declare the types
        k32.SetProcessWorkingSetSize.argtypes = [wintypes.HANDLE, ctypes.c_size_t, ctypes.c_size_t]
        k32.SetProcessWorkingSetSize.restype = wintypes.BOOL
        return bool(k32.SetProcessWorkingSetSize(k32.GetCurrentProcess(), ctypes.c_size_t(-1).value,
                                                 ctypes.c_size_t(-1).value))
    except (OSError, AttributeError):
        return False


class Window(QtWidgets.QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("root")
        self.setWindowTitle("SlowUnfollow")
        self.setWindowIcon(make_icon("blue"))
        self.resize(1180, 800)
        self.setMinimumSize(980, 640)
        root = QtWidgets.QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        side = self.side = QtWidgets.QWidget()
        side.setObjectName("side")
        side.setAttribute(Qt.WA_StyledBackground, True)
        side.setFixedWidth(SIDE_WIDE)
        sl = QtWidgets.QVBoxLayout(side)
        sl.setContentsMargins(14, 18, 14, 14)
        sl.setSpacing(10)
        head = QtWidgets.QHBoxLayout()
        head.setSpacing(10)
        self.logo = QtWidgets.QLabel()
        self.logo.setPixmap(logo_pixmap(34))
        self.brand = label("SlowUnfollow", "brand")
        head.addWidget(self.logo)
        head.addWidget(self.brand)
        head.addStretch(1)
        sl.addLayout(head)
        sl.addSpacing(8)
        self.nav = QtWidgets.QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setIconSize(QtCore.QSize(20, 20))
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        for key, text in NAV:
            it = QtWidgets.QListWidgetItem(theme.glyph_icon(key), text)
            it.setData(Qt.UserRole, key)
            it.setToolTip(text)
            self.nav.addItem(it)
        self.nav.currentRowChanged.connect(self._show)
        sl.addWidget(self.nav, 1)
        status = self.side_card = QtWidgets.QFrame()       # the account and what the cleanup is doing
        status.setObjectName("sideCard")
        stl = QtWidgets.QVBoxLayout(status)
        stl.setContentsMargins(12, 10, 12, 10)
        stl.setSpacing(2)
        self.account = label("", "rowTitle")                # one account per install: shown, not switched
        self.side_status = label("", "small", wrap=True)
        stl.addWidget(self.account)
        stl.addWidget(self.side_status)
        sl.addWidget(status)
        foot = QtWidgets.QHBoxLayout()
        self.version = label(f"v{__version__} · open source", "small")
        self.collapse_b = button("", "icon", self.toggle_side, "Collapse the sidebar")
        self.collapse_b.setIconSize(QtCore.QSize(16, 16))
        foot.addWidget(self.version)
        foot.addStretch(1)
        foot.addWidget(self.collapse_b)
        sl.addLayout(foot)
        root.addWidget(side)
        self.narrow = False
        self._side_icons()
        self.stack = QtWidgets.QStackedWidget()
        root.addWidget(self.stack, 1)
        self.pages = {}
        self.onboarding = None
        self.build_pages()
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(3000)
        self.downloads_timer = QtCore.QTimer(self)
        self.downloads_timer.timeout.connect(self.check_downloads)
        self.downloads_timer.start(10 * 60 * 1000)
        self.offered = set()

    PAGE_CLASSES = {"home": HomePage, "insights": InsightsPage, "cleanup": CleanupPage, "requests": RequestsPage,
                    "changes": ChangesPage, "safe": SafePage, "activity": ActivityPage}
    RELEASE_AFTER_MS = 10 * 60 * 1000              # pages freed this long after the window went to the tray

    def build_pages(self):
        """Pages are built the first time they're shown (a start from the tray builds none: about 90 MB
        less), and freed again 10 minutes after the window goes back to the tray."""
        self.release_pages()
        self.ready = bool(self.ctx.account and self.ctx.snap)
        if not self.ready:
            self.show_onboarding(first_run=True)
            return
        self.fill_accounts()
        self.nav.setEnabled(True)
        self.nav.setCurrentRow(0)
        self._show(0)

    def page(self, key):
        """The page widget, built now if it isn't yet."""
        p = self.pages.get(key)
        if p is None:
            p = (SettingsPage(self.ctx, self.go, self.account_changed, on_theme=self.apply_theme)
                 if key == "settings" else self.PAGE_CLASSES[key](self.ctx, self.go))
            self.pages[key] = p
            self.stack.addWidget(p)
        return p

    def release_pages(self):
        for p in list(self.pages.values()):
            self.stack.removeWidget(p)
            p.deleteLater()
        self.pages = {}

    def _release_if_hidden(self):
        if self.isVisible():
            return
        if self.pages:
            self.release_pages()
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
            import gc
            gc.collect()
        trim_memory()

    def fill_accounts(self):
        self.account.setText(f"@{self.ctx.account}" if self.ctx.account else "")

    # ---- look
    def _side_icons(self):
        for i in range(self.nav.count()):
            it = self.nav.item(i)
            it.setIcon(theme.glyph_icon(it.data(Qt.UserRole)))
        self.collapse_b.setIcon(QtGui.QIcon(theme.glyph_pixmap(
            "chevron_right" if self.narrow else "chevron_left", theme.P["muted"], 16)))

    def toggle_side(self):
        """Wide sidebar with labels, or a narrow rail of icons (labels move to tooltips)."""
        self.narrow = not self.narrow
        self.side.setFixedWidth(SIDE_NARROW if self.narrow else SIDE_WIDE)
        for i, (_, text) in enumerate(NAV):
            self.nav.item(i).setText("" if self.narrow else text)
        for w in (self.brand, self.side_card, self.version):
            w.setVisible(not self.narrow)
        self.collapse_b.setToolTip("Expand the sidebar" if self.narrow else "Collapse the sidebar")
        self._side_icons()

    def apply_theme(self, mode):
        """Switch dark/light everywhere: stylesheet, icons, and every custom-painted widget."""
        theme.set_mode(mode)
        app = QtWidgets.QApplication.instance()
        if app:
            app.setStyleSheet(theme.qss())
        self._side_icons()
        for w in self.findChildren(QtWidgets.QWidget):
            w.update()
        self.tick()

    def show_onboarding(self, first_run):
        if self.onboarding:
            self.stack.removeWidget(self.onboarding)
            self.onboarding.deleteLater()
        self.onboarding = Onboarding(self.ctx, first_run=first_run)
        self.onboarding.finished.connect(self.onboarding_done)
        self.stack.addWidget(self.onboarding)
        self.stack.setCurrentWidget(self.onboarding)
        self.nav.setEnabled(False)
        self.side.setVisible(not first_run)          # first run: nothing to navigate to yet

    def onboarding_done(self):
        self.stack.removeWidget(self.onboarding)
        self.onboarding.deleteLater()
        self.onboarding = None
        self.side.setVisible(True)
        self.ctx.reload()
        self.build_pages()
        if self.ctx.snap:
            self.go("cleanup")

    def account_changed(self, deleted=False):
        if deleted:
            accs = store.accounts()
            self.ctx = Context(accs[0] if accs else None)
            if not accs:
                self.ctx.account = None
        else:
            self.ctx.reload()
        self.build_pages()

    def go(self, key, focus=None):
        if key == "import":
            self.show_onboarding(first_run=False)
            return
        keys = [k for k, _ in NAV]
        if key in keys:
            self.nav.setCurrentRow(keys.index(key))
            if focus and key == "settings":
                self.page("settings").refresh(focus)

    def _show(self, row):
        if row < 0 or not getattr(self, "ready", False) or not self.isVisible():
            return                                  # hidden in the tray: build nothing
        key = NAV[row][0]
        page = self.page(key)
        self.stack.setCurrentWidget(page)
        try:
            page.refresh()
        except Exception as e:                      # a page must never take the app down
            QtWidgets.QMessageBox.warning(self, "SlowUnfollow", f"Couldn't show {key}: {e}")

    def current_key(self):
        row = self.nav.currentRow()
        return NAV[row][0] if 0 <= row < len(NAV) and getattr(self, "ready", False) else None

    def tick(self):
        # every 3 s while the window is open, every 15 s from the tray: nobody watches the dot that closely
        want = 3000 if self.isVisible() else 15000
        if self.timer.interval() != want:
            self.timer.setInterval(want)
        if not self.ctx.account or not getattr(self, "ready", False):
            return
        key = self.current_key()
        if key in LIVE and self.isVisible() and key in self.pages:
            self.pages[key].refresh()
        tone, head, detail = status_of(self.ctx)
        self.side_status.setText(f"<span style='color:{TONES[tone]}'>●</span>&nbsp; {head}")
        self.logo.setPixmap(logo_pixmap(34, tone))
        app = QtWidgets.QApplication.instance()
        if getattr(app, "tray", None):
            app.tray.setIcon(make_icon(tone))
            app.tray.setToolTip(f"SlowUnfollow: {head}. {detail}")

    def check_downloads(self):
        """A new export in Downloads: offer to import it (once per file)."""
        if not self.ctx.account:
            return
        for path, owner, date in self.ctx.exports_in_downloads():
            if path in self.offered:
                continue
            self.offered.add(path)
            app = QtWidgets.QApplication.instance()
            if getattr(app, "tray", None):
                app.tray.showMessage("SlowUnfollow", f"New export of @{owner} ({date}) in Downloads. Open SlowUnfollow → "
                                     "Changes to import it and see what changed.")

    def closeEvent(self, e):
        app = QtWidgets.QApplication.instance()
        if getattr(app, "tray", None) and app.tray.isVisible():
            e.ignore()
            self.hide()
            QtCore.QTimer.singleShot(self.RELEASE_AFTER_MS, self._release_if_hidden)
        else:
            e.accept()

    def showEvent(self, e):
        super().showEvent(e)
        if getattr(self, "ready", False):           # build the current page now that it can be seen
            self._show(self.nav.currentRow())

    def bring_up(self):
        self.show()
        self.setWindowState((self.windowState() & ~Qt.WindowMinimized) | Qt.WindowActive)
        self.raise_()
        self.activateWindow()


def _already_open():
    """If another app is running, ask it to show its window and return True."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.settimeout(1)
        s.connect(("127.0.0.1", GUI_PORT))
        s.sendall(b"show")
        s.close()
        return True
    except OSError:
        return False


def _show_error(summary, path):
    """Called by the crash log after an uncaught error: tell the user instead of failing silently."""
    if QtWidgets.QApplication.instance() is None:
        return
    QtWidgets.QMessageBox.warning(
        None, "SlowUnfollow hit an unexpected error",
        f"{summary}\n\nThe details are saved in {path}. Settings → “Copy log for a bug report” copies them "
        "with usernames hidden. The cleanup itself runs in its own process and isn't affected.")


def run(account=None, hidden=False):
    crashlog.install("app", on_error=_show_error)
    if _already_open():
        return
    QtWidgets.QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QtWidgets.QApplication(sys.argv)
    app.setApplicationName("SlowUnfollow")
    app.setStyle("Fusion")
    theme.set_mode((store.read_json(os.path.join(store.home(), "app.json"), {}) or {}).get("theme", "dark"))
    app.setStyleSheet(theme.qss())
    app.setQuitOnLastWindowClosed(False)
    ctx = Context(account)
    win = Window(ctx)
    from PySide6.QtNetwork import QHostAddress, QTcpServer
    server = QTcpServer()                             # a second start sends "show" here
    server.listen(QHostAddress(QHostAddress.LocalHost), GUI_PORT)
    win._server = server
    server.newConnection.connect(lambda: (server.nextPendingConnection(), win.bring_up()))
    app.tray = None
    if QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
        tray = QtWidgets.QSystemTrayIcon(make_icon("blue"))
        menu = QtWidgets.QMenu()
        menu.addAction("Open SlowUnfollow", win.bring_up)
        menu.addAction("Pause 1 hour", lambda: _pause(win.ctx, 1))
        menu.addAction("Resume", lambda: _resume(win.ctx))
        menu.addSeparator()
        menu.addAction("Quit (the cleanup keeps running)", app.quit)
        tray.setContextMenu(menu)
        tray.activated.connect(lambda r: win.bring_up() if r in (QtWidgets.QSystemTrayIcon.Trigger,
                                                                  QtWidgets.QSystemTrayIcon.DoubleClick) else None)
        tray.show()
        app.tray = tray
    procs.migrate_startup()
    _keep_engine_alive(win)
    if not hidden:
        win.bring_up()
    else:                                            # started from the tray: give start-up memory back
        QtCore.QTimer.singleShot(60 * 1000, win._release_if_hidden)
    win.tick()
    sys.exit(app.exec())


def _pause(ctx, hours):
    if ctx.account:
        import time
        with open(store.file_in(ctx.account, "PAUSE"), "w", encoding="utf-8") as fh:
            fh.write(str(time.time() + hours * 3600))


def _resume(ctx):
    if ctx.account:
        p = store.file_in(ctx.account, "PAUSE")
        if os.path.exists(p):
            os.remove(p)


def _keep_engine_alive(win):
    """If a cleanup was started and the engine isn't running (e.g. after a reboot), start it again."""
    def check():
        ctx = win.ctx
        if ctx.account and ctx.queue() and ctx.cfg and ctx.cfg.get("accepted_risk") \
                and not os.path.exists(store.file_in(ctx.account, "STOP")) and not procs.engine_running():
            st = ctx.state()
            if st.get("status") != "stopped":
                procs.start_engine(ctx.account)
    t = QtCore.QTimer(win)
    t.timeout.connect(check)
    t.start(60 * 1000)
    QtCore.QTimer.singleShot(5000, check)
    win._engine_timer = t
