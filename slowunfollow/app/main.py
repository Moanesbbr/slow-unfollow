"""The main window: a sidebar of pages, the account name and the tray icon.
One Instagram account per install (see Context.import_paths).

    pythonw -m slowunfollow app            open the window
    pythonw -m slowunfollow app --hidden   tray icon only (used when starting with Windows)

Closing the window keeps SlowUnfollow in the tray (said once, in a tray notice); the cleanup runs
in its own background process. "Quit" in the tray menu stops everything: the cleanup (it closes
its Chrome and exits within a minute, and stays stopped until Start on Home) and the app. Nothing
runs in the background without the tray icon showing it. Without a tray, closing the window quits.
"""

from __future__ import annotations

import os
import time
import socket
import sys

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from .. import __version__, crashlog, store, workflow
from . import menus, procs
from .context import Context
from .home import HomePage
from .memories_page import MemoriesPage
from .messages_page import MessagesPage
from .pages import SettingsPage, status_of
from .people import PeoplePage
from .requests import RequestsPage
from .security import SecurityPage
from .setup import Setup
from . import theme, winframe
from .theme import TONES
from .widgets import ask, button, label
from .years import YearsPage

# one app window per PC; a second start just shows the first. SLOWUNFOLLOW_GUI_PORT: a test copy next
# to the real app (its own data folder). The engine's lock stays shared: still one action stream per PC.
GUI_PORT = int(store.env("GUI_PORT") or 47714)
NAV = [("home", "Home"), ("people", "People"), ("requests", "Requests"), ("years", "Year by year"),
       ("messages", "Messages"), ("memories", "Memories"), ("security", "Security"), ("settings", "Settings")]
LIVE = {"home"}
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
        # one bar at the top: the app draws the title bar (menus in it); winframe gives the window back
        # Windows' frame behaviour (snap, resize, shadow). Without Windows' API it's a plain borderless bar.
        self.setWindowFlags(self.windowFlags() | Qt.FramelessWindowHint)
        self.own_frame = False
        self.resize(1180, 800)
        self.setMinimumSize(980, 640)
        outer = QtWidgets.QVBoxLayout(self)              # menu bar, then sidebar + pages, then the update bar
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        root = QtWidgets.QHBoxLayout()
        root.setSpacing(0)
        outer.addLayout(root, 1)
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
        self.brand = label("", "brand")
        self._brand_text()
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
        bar = menus.build(self, lambda: quit_all(self.ctx))     # File, View, Help in the window's own top bar
        self.titlebar = menus.TitleBar(self, bar, logo_pixmap(18))
        outer.insertWidget(0, self.titlebar)
        self.update_bar = menus.UpdateBar(self)                  # shown only while a new version is out
        outer.addWidget(self.update_bar)
        self.updater = menus.Updater(self, bar.update_button, self.update_bar)
        self.pages = {}
        self.onboarding = None
        self.build_pages()
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(3000)
        self.downloads_timer = QtCore.QTimer(self)
        self.downloads_timer.timeout.connect(self.check_downloads)
        self.downloads_timer.start(2 * 60 * 1000)              # a directory listing: costs nothing
        QtCore.QTimer.singleShot(20 * 1000, self.check_downloads)
        self.offered = set()

    PAGE_CLASSES = {"home": HomePage, "people": PeoplePage, "requests": RequestsPage, "years": YearsPage,
                    "security": SecurityPage, "memories": MemoriesPage, "messages": MessagesPage}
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
            p = (SettingsPage(self.ctx, self.go, self.account_changed, on_theme=self.apply_theme,
                              on_start_over=self.start_over)
                 if key == "settings" else self.PAGE_CLASSES[key](self.ctx, self.go))
            self.pages[key] = p
            self.stack.addWidget(p)
        return p

    def release_pages(self):
        for p in list(self.pages.values()):
            if hasattr(p, "release"):
                p.release()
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
        pad = (SIDE_NARROW - 34) // 2                # logo, icons and button share one center line
        self.side.layout().setContentsMargins(pad if self.narrow else 14, 18, pad if self.narrow else 14, 14)
        if self.narrow:                              # an icon grid centers each icon in its cell
            self.nav.setViewMode(QtWidgets.QListView.IconMode)
            self.nav.setFlow(QtWidgets.QListView.TopToBottom)
            self.nav.setMovement(QtWidgets.QListView.Static)
            self.nav.setWrapping(False)
            self.nav.setGridSize(QtCore.QSize(SIDE_NARROW - 2 * pad, 44))
            self.collapse_b.setFixedWidth(SIDE_NARROW - 2 * pad)
        else:
            self.nav.setViewMode(QtWidgets.QListView.ListMode)
            self.nav.setGridSize(QtCore.QSize())
            self.collapse_b.setMinimumWidth(0)
            self.collapse_b.setMaximumWidth(16777215)
        self.nav.setProperty("narrow", "true" if self.narrow else "false")
        self.nav.style().unpolish(self.nav)
        self.nav.style().polish(self.nav)
        for i, (_, text) in enumerate(NAV):
            it = self.nav.item(i)
            it.setText("" if self.narrow else text)
            # in the icon grid each item must fill its cell, or Qt left-aligns a narrower one
            it.setSizeHint(QtCore.QSize(SIDE_NARROW - 2 * pad, 44) if self.narrow else QtCore.QSize())
        for w in (self.brand, self.side_card, self.version):
            w.setVisible(not self.narrow)
        self.collapse_b.setToolTip("Expand the sidebar" if self.narrow else "Collapse the sidebar")
        self._side_icons()

    def _brand_text(self):
        """The wordmark: "slow" light, "unfollow" bold, lower case."""
        self.brand.setText(f"<span style='font-weight:400; color:{theme.P['muted']}'>slow</span>"
                           f"<span style='font-weight:700'>unfollow</span>")

    def set_theme(self, mode):
        """From View → Dark/Light theme: saved like the Settings switch, which shows it next time."""
        self.ctx.set_app_setting("theme", mode)
        self.apply_theme(mode)
        if "settings" in self.pages:
            self.pages["settings"].refresh()

    def apply_theme(self, mode):
        """Switch dark/light everywhere: stylesheet, icons, title bar, and every custom-painted widget."""
        theme.set_mode(mode)
        app = QtWidgets.QApplication.instance()
        if app:
            app.setStyleSheet(theme.qss())
        self._brand_text()
        winframe.style(self)
        self._side_icons()
        self.update_bar.restyle()
        self.titlebar.restyle()
        for w in self.findChildren(QtWidgets.QWidget):
            w.update()
        self.tick()

    def show_onboarding(self, first_run):
        if self.onboarding:
            self.stack.removeWidget(self.onboarding)
            self.onboarding.deleteLater()
        self.onboarding = Setup(self.ctx, mode="first" if first_run else "import")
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
            self.go("home")

    def account_changed(self, deleted=False):
        if deleted:
            accs = store.accounts()
            self.ctx = Context(accs[0] if accs else None)
            if not accs:
                self.ctx.account = None
        else:
            self.ctx.reload()
        self.build_pages()

    def start_over(self):
        """Settings → Start over (confirmed there): stop the cleanup, delete the whole data folder
        (reset.py), then show the first-run screens, as after a fresh install. The window waits
        behind a blurred screen; the slow part (up to a minute for the engine) runs in a thread."""
        import threading
        from .. import reset
        from .widgets import BusyOverlay
        self.timer.stop()                           # nothing reads (and so recreates) the folder meanwhile
        self.downloads_timer.stop()
        self.ready = False
        overlay = BusyOverlay(self)
        overlay.start("Starting over…", "Stopping the cleanup and closing its Chrome window, then removing "
                      "everything. This can take up to a minute.", can_hide=False)
        self.release_pages()
        if self.onboarding:
            self.stack.removeWidget(self.onboarding)
            self.onboarding.deleteLater()
            self.onboarding = None
        out = {}

        def work():
            try:
                if not reset.stop_engine():
                    out["error"] = "The cleanup didn't stop, so nothing was removed. Quit SlowUnfollow, open it again "                                    "and try once more."
                    return
                out["left"] = reset.wipe()
            except Exception as e:                   # shown below; the app keeps going
                out["error"] = f"Starting over failed: {e}"

        worker = threading.Thread(target=work, name="start-over", daemon=True)
        worker.start()
        poll = QtCore.QTimer(self)

        def finish():
            if worker.is_alive():
                return
            poll.stop()
            poll.deleteLater()
            crashlog.install("app", on_error=_show_error)
            try:
                if not store.env("HOME"):           # a test copy of the data: the real shortcut isn't its own
                    procs.uninstall_startup()
            except OSError:
                crashlog.log_handled("app", "removing the start-up shortcut failed")
            overlay.stop()
            overlay.deleteLater()
            self.offered = set()
            self.ctx = Context(None)
            self.ctx.account = None
            self.account.setText("")
            self.build_pages()                      # no account: the first-run screens
            self.timer.start(3000)
            self.downloads_timer.start(2 * 60 * 1000)
            if out.get("error"):
                ask(self, "Couldn't start over", out["error"], [("ok", "OK", "primary")], icon="flag", color=4)
            elif out.get("left"):
                ask(self, "Almost everything is gone",
                    f"{len(out['left'])} files were still in use and stay in {store.home()}. Quit SlowUnfollow "
                    "and delete that folder to remove them too.", [("ok", "OK", "primary")], icon="flag", color=2)

        poll.timeout.connect(finish)
        poll.start(300)

    def go(self, key, focus=None):
        if key == "import":
            self.show_onboarding(first_run=False)
            return
        keys = [k for k, _ in NAV]
        if key in keys:
            self.nav.setCurrentRow(keys.index(key))
            if focus and key == "settings":
                self.page("settings").refresh(focus)
            elif focus and key == "messages":
                self.page("messages").open_handle(focus)
            elif focus and key == "people":
                self.page("people").list.select(focus)
            elif focus == "cancel_all" and key == "requests":
                page = self.page("requests")
                page.set_view("sent")
                page.quick_sent(0)
                page.cancel_shown()

    def _leave_people(self):
        """Leaving People with choices that aren't saved while a cleanup runs: people thought the
        cleanup had changed. Ask: save (the usual recap), discard, or stay. True = go on."""
        people = self.pages.get("people")
        if people is None or not people.dirty() or not workflow.items(self.ctx.account, workflow.CLEANUP):
            return True
        k = ask(self, "Save your changes?", "You changed who the cleanup keeps or acts on, but it still uses your "
                "previous choices.", [("stay", "Stay", None), ("discard", "Discard changes", None),
                                      ("save", "Save…", "primary")], icon="warn", color=3)
        if k == "discard":
            people.revert()
            return True
        if k == "save":
            QtCore.QTimer.singleShot(0, people.apply)     # the recap; it goes to Home once saved
        return False

    def _show(self, row):
        if row < 0 or not getattr(self, "ready", False) or not self.isVisible():
            return                                  # hidden in the tray: build nothing
        key = NAV[row][0]
        keys = [k for k, _ in NAV]
        if getattr(self, "_shown", None) == "people" and key != "people" and not self._leave_people():
            self.nav.blockSignals(True)
            self.nav.setCurrentRow(keys.index("people"))
            self.nav.blockSignals(False)
            return
        self._shown = key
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
        """Every 2 minutes: a newer download of this account in Downloads is imported by itself and the
        lists are brought up to date (fresh.py / refresh.py); otherwise, once the lists are older than
        the reminder setting, say so once in the tray."""
        if not self.ctx.account or not self.ctx.snap or self.onboarding is not None:
            return
        from . import fresh
        from .. import refresh
        app = QtWidgets.QApplication.instance()
        tray = getattr(app, "tray", None)
        found = [(d, p) for d, p in fresh.newer_downloads(self.ctx) if d not in self.offered]
        if found:
            date, paths = found[-1]
            self.offered.add(date)
            try:
                rep, msg = fresh.import_new(self.ctx, paths)
            except Exception as e:                   # a half-downloaded or broken zip: say so, try again later
                rep, msg = None, f"Couldn't read the new download yet: {e}"
                self.offered.discard(date)
            if tray:
                tray.showMessage("SlowUnfollow", msg)
            if rep is not None:
                self.refresh_pages()
            return
        st = fresh.state(self.ctx.account)
        if tray and refresh.reminder_due(self.ctx.account, self.ctx.snap, time.time(), st.get("last_reminded", 0)):
            fresh.save_state(self.ctx.account, last_reminded=time.time())
            tray.showMessage("SlowUnfollow", f"Your lists are {self.ctx.days_since_export()} days old. Home → "
                             "Get fresh lists takes about 2 minutes, and keeps the cleanup accurate.")

    def refresh_pages(self):
        """After new data: every page that's built shows it."""
        for key, p in list(self.pages.items()):
            try:
                p.refresh()
            except Exception:                       # a page must never take the app down
                crashlog.log_handled("app", f"refreshing the {key} page failed")

    def closeEvent(self, e):
        app = QtWidgets.QApplication.instance()
        if getattr(app, "tray", None) and app.tray.isVisible():
            e.ignore()
            self.hide()
            QtCore.QTimer.singleShot(self.RELEASE_AFTER_MS, self._release_if_hidden)
            if not self.ctx.app_settings().get("tray_hint_shown"):
                app.tray.showMessage("SlowUnfollow is still running", "It's in the tray, and the cleanup goes on. "
                                     "To stop everything, right-click the icon → Quit.")
                self.ctx.set_app_setting("tray_hint_shown", True)
        else:                                       # no tray: nothing would show the cleanup is running
            quit_all(self.ctx)
            e.accept()

    def showEvent(self, e):
        super().showEvent(e)
        if not getattr(self, "_framed", False):     # Windows' frame back around our own title bar, once
            self._framed = True
            if QtGui.QGuiApplication.platformName() == "windows":
                self.own_frame = True                # before: Windows asks for the frame at once
                self.own_frame = winframe.own_title_bar(self)
            winframe.style(self)                    # dark / light frame border
        if getattr(self, "ready", False):           # build the current page now that it can be seen
            self._show(self.nav.currentRow())

    def nativeEvent(self, event_type, message):
        """Our own title bar inside Windows' frame: which parts drag the window, where the edges resize."""
        if getattr(self, "own_frame", False) and bytes(event_type) == b"windows_generic_MSG":
            try:
                r = winframe.native_event(self, message, self.titlebar.height(), self.titlebar.drag_at)
            except Exception:                       # never let a frame detail break the window
                r = None
            if r is not None:
                return r
        return super().nativeEvent(event_type, message)

    def changeEvent(self, e):
        if e.type() == QtCore.QEvent.WindowStateChange:
            self.titlebar.update_max()
        super().changeEvent(e)

    def bring_up(self):
        self.show()
        self.setWindowState((self.windowState() & ~Qt.WindowMinimized) | Qt.WindowActive)
        self.raise_()
        self.activateWindow()


def claim_window(port=None):
    """Become THE app: bind the window port before anything else is built. Returns the listening
    socket, or None when another copy has it. Checking first and listening only once the window was
    built (a few seconds later) let a second click, or the start-with-Windows shortcut plus a click,
    open two or three copies, each with its own tray icon."""
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name == "nt":                              # nobody else may bind it, not even with SO_REUSEADDR
        s.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    try:
        s.bind(("127.0.0.1", GUI_PORT if port is None else port))
        s.listen(8)
        return s
    except OSError:
        s.close()
        return None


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
    lock = claim_window()
    if lock is None:                                  # already open (or opening): show that one
        _already_open()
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
    from PySide6.QtNetwork import QTcpServer
    server = QTcpServer()                             # a second start sends "show"; `slowunfollow quit` sends "quit"
    server.setSocketDescriptor(lock.detach())         # the port claimed above (its early callers waited in the queue)
    win._server = server

    def on_connection():
        sock = server.nextPendingConnection()
        sock.waitForReadyRead(500)
        msg = bytes(sock.readAll().data())
        sock.close()
        sock.deleteLater()
        if msg.startswith(b"quit-update"):           # the installer stops the cleanup itself, for an update
            app.quit()
        elif msg.startswith(b"quit"):
            quit_all(win.ctx)
        else:
            win.bring_up()
    server.newConnection.connect(on_connection)
    app.tray = None
    if QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
        tray = QtWidgets.QSystemTrayIcon(make_icon("blue"))
        menu = QtWidgets.QMenu()
        menu.addAction("Open SlowUnfollow", win.bring_up)
        menu.addAction("Pause 1 hour", lambda: _pause(win.ctx, 1))
        menu.addAction("Resume", lambda: _resume(win.ctx))
        menu.addSeparator()
        menu.addAction("Quit (stops the cleanup)", lambda: quit_all(win.ctx))
        tray.setContextMenu(menu)
        tray.activated.connect(lambda r: win.bring_up() if r in (QtWidgets.QSystemTrayIcon.Trigger,
                                                                  QtWidgets.QSystemTrayIcon.DoubleClick) else None)
        tray.show()
        app.tray = tray
    procs.migrate_startup()
    _start_with_windows_by_default(ctx)
    _keep_engine_alive(win)
    if not hidden:
        win.bring_up()
    else:                                            # started from the tray: give start-up memory back
        QtCore.QTimer.singleShot(60 * 1000, win._release_if_hidden)
    win.tick()
    sys.exit(app.exec())


def quit_all(ctx):
    """Quit means everything stops: the cleanup engine (it finishes the step it's on, closes its
    Chrome and exits within a minute; it stays stopped, also after a reboot, until Start on Home)
    and then the app."""
    try:
        procs.stop_engine(ctx.account)
    except OSError:
        crashlog.log_handled("app", "stopping the cleanup on quit failed")
    QtWidgets.QApplication.instance().quit()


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


def _start_with_windows_by_default(ctx):
    """Start with Windows is on by default: turned on once, the first time the app runs with an
    account set up. Turning it off in Settings is remembered."""
    if not ctx.account or ctx.app_settings().get("startup_default_done"):
        return
    try:
        if not procs.startup_installed():
            procs.install_startup()
    except OSError:
        return
    ctx.set_app_setting("startup_default_done", True)


def _keep_engine_alive(win):
    """If a cleanup was started and the engine isn't running (e.g. after a reboot), start it again."""
    def check():
        ctx = win.ctx
        if ctx.account and ctx.snap:
            try:
                workflow.normalize(ctx.account, ctx.snap)          # older lists mixed both workflows
                nxt = workflow.switch_if_finished(ctx.account, ctx.snap)
            except (OSError, ValueError):
                nxt = None
            app = QtWidgets.QApplication.instance()
            if nxt and getattr(app, "tray", None):
                app.tray.showMessage("SlowUnfollow", "The cleanup is done: now the requests run." if
                                     nxt == workflow.REQUESTS else "The requests are done: now the cleanup runs.")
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
