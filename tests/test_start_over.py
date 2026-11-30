"""Settings → Start over removes everything, and the sign-in isn't reported lost when it isn't.

Never touches a real engine: the engine checks are replaced (the developer's own cleanup may be
running on this PC, on the shared engine port)."""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from slowunfollow import engine, reset, session, store  # noqa: E402
from tests.isolate import set_home  # noqa: E402


class StartOver(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = os.path.join(self.tmp.name, "home")
        set_home(self, self.home)
        self.addCleanup(store.forget)

    def fill(self):
        for rel in ("me.account/snapshots/2026-11-28.json", "me.account/done.txt", "me.account/safe_list.json",
                    "me.account/browser/Default/Cookies", "logs/app.log", "app.json", "engine.json"):
            p = os.path.join(self.home, *rel.split("/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w") as fh:
                fh.write("{}")
        os.chmod(os.path.join(self.home, "me.account", "browser", "Default", "Cookies"), 0o444)   # read-only

    def test_everything_goes(self):
        self.fill()
        store.read_json_cached(os.path.join(self.home, "app.json"))
        with mock.patch.object(reset, "kill_own_browsers", lambda prof: 0):
            self.assertEqual(reset.wipe(), [])
        self.assertFalse(os.path.exists(self.home))
        self.assertEqual(store.accounts(), [])
        self.assertTrue(os.path.isdir(store.account_dir("new.account")))    # folders are made again on use

    def test_the_engine_is_stopped_first(self):
        self.fill()
        running = iter([True, True, False])
        with mock.patch.object(engine, "running_account", lambda: "me.account"), \
                mock.patch.object(engine, "engine_running", lambda: next(running)):
            self.assertTrue(reset.stop_engine(sleep=lambda s: None))
        self.assertTrue(os.path.exists(store.file_in("me.account", "STOP")))
        with mock.patch.object(engine, "running_account", lambda: None):
            self.assertTrue(reset.stop_engine())

    def test_an_engine_from_another_data_folder_is_left_alone(self):
        with mock.patch.object(engine, "running_account", lambda: "?"):
            self.assertFalse(reset.stop_engine())


class FakeBrowser:
    """Instagram stand-in for the sign-in window: closed by the user at once."""

    def __init__(self, *a, **k):
        self.d = mock.Mock()

    def start(self):
        pass

    def alive(self):
        return False

    def quit(self):
        pass


class SignIn(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        set_home(self, os.path.join(self.tmp.name, "home"))
        self.addCleanup(store.forget)
        from slowunfollow import browser
        mock.patch.object(session, "engine_running", lambda: False).start()
        mock.patch.object(browser, "Instagram", FakeBrowser).start()
        mock.patch.object(session.time, "sleep", lambda s: None).start()
        self.addCleanup(mock.patch.stopall)

    def test_closing_the_window_keeps_an_earlier_sign_in(self):
        session._write("me.account", "ok", "me.account")
        self.assertEqual(session.sign_in("me.account", say=lambda *a: None), "ok")
        self.assertTrue(session.signed_in("me.account"))

    def test_closing_the_window_without_an_earlier_sign_in(self):
        self.assertEqual(session.sign_in("me.account", say=lambda *a: None), "closed")
        self.assertFalse(session.signed_in("me.account"))

    def test_signed_out_by_instagram_is_not_kept(self):
        session._write("me.account", "ok", "me.account")
        store.write_json(store.file_in("me.account", "state.json"), {"needs_human": "login"})
        self.assertFalse(session.signed_in("me.account"))
        self.assertEqual(session.sign_in("me.account", say=lambda *a: None), "closed")

    def test_the_cleanup_confirms_the_sign_in_once(self):
        session.confirm("me.account")
        self.assertTrue(session.signed_in("me.account"))
        path = store.file_in("me.account", "login.json")
        before = os.stat(path).st_mtime_ns
        session.confirm("me.account")                       # already known: no write
        self.assertEqual(os.stat(path).st_mtime_ns, before)




try:
    from PySide6 import QtWidgets  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class StartOverWindow(unittest.TestCase):
    """The whole flow in the window: blurred while it works, then the first-run screens."""

    def test_window_goes_back_to_first_run(self):
        import random
        import time
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6 import QtWidgets
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = os.path.join(tmp.name, "home")
        set_home(self, home)
        self.addCleanup(store.forget)
        from slowunfollow import crashlog
        from slowunfollow.app import main, preview, procs
        from slowunfollow.app.context import Context
        acc = preview.demo_account(home, random.Random(5))
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(reset, "stop_engine", lambda: True).start()
        mock.patch.object(reset, "kill_own_browsers", lambda prof: 0).start()
        mock.patch.object(crashlog, "install", lambda *a, **k: None).start()
        removed = mock.patch.object(procs, "uninstall_startup").start()
        win = main.Window(Context(acc))
        win.show()
        win.go("settings")
        win.start_over()
        overlays = [w for w in win.findChildren(QtWidgets.QWidget) if type(w).__name__ == "BusyOverlay"]
        self.assertTrue(any(o.isVisible() for o in overlays))
        end = time.time() + 10
        while win.onboarding is None and time.time() < end:
            app.processEvents()
            time.sleep(0.05)
        self.assertIsNotNone(win.onboarding)
        self.assertEqual(win.onboarding.mode, "first")
        self.assertIsNone(win.ctx.account)
        self.assertEqual(store.accounts(), [])
        self.assertFalse(os.path.exists(os.path.join(home, acc)))
        removed.assert_not_called()                    # a test copy never removes the real start-up shortcut
        win.hide()
        win.deleteLater()


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class OneAppPerPC(unittest.TestCase):
    """A second start while the first is still opening must not become a second app (three tray
    icons on a friend's PC)."""

    def test_second_start_cannot_claim_the_window(self):
        import socket
        import time
        from PySide6 import QtWidgets
        from PySide6.QtNetwork import QTcpServer
        from slowunfollow.app import main
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        port = 47797
        first = main.claim_window(port)
        self.assertIsNotNone(first)
        self.assertIsNone(main.claim_window(port))               # the second (and third) start
        got = []
        server = QTcpServer()
        self.assertTrue(server.setSocketDescriptor(first.detach()))
        self.addCleanup(server.close)

        def on_connection():
            sock = server.nextPendingConnection()
            sock.waitForReadyRead(500)
            got.append(bytes(sock.readAll().data()))
            sock.close()
        server.newConnection.connect(on_connection)
        with socket.create_connection(("127.0.0.1", port), timeout=1) as s:
            s.sendall(b"show")
        end = time.time() + 5
        while not got and time.time() < end:
            app.processEvents()
            time.sleep(0.02)
        self.assertEqual(got, [b"show"])
        self.assertIsNone(main.claim_window(port))               # still held while the app runs
