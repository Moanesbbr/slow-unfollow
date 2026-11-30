"""Choosing which download to read, and Google Chrome on the sign-in screens.

A friend's test: an older download (June) and a newer one (November) side by side in Downloads.
The lists must come from exactly one download, the newest unless the user says otherwise, and the
app must say which one it read. Without Chrome, the sign-in says so instead of failing vaguely."""

import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

from slowunfollow import snapshot  # noqa: E402
from tests import fake_export as fx  # noqa: E402
from tests.isolate import set_home  # noqa: E402

DAY = 86400
OLD = {f"old{i}": fx.T0 - (2000 + i) * DAY for i in range(20)}       # followers since long ago: All time


def old_file(path, seconds=600):
    """Make a zip look finished downloading (the scan skips files changed in the last 2 minutes)."""
    t = time.time() - seconds
    os.utime(path, (t, t))
    return path


class DownloadsInFolder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.d = self.tmp.name

    def test_grouped_newest_first_with_kind(self):
        june = old_file(fx.make(fx.named(self.d, "me.account", "2026-06-14"), followers=OLD))
        nov = old_file(fx.make(fx.named(self.d, "me.account", "2026-11-28"), followers=OLD))
        part2 = fx.named(self.d, "me.account", "2026-11-28").replace("abc123", "def456")
        with open(part2, "wb") as fh:                               # a second part without the lists
            import zipfile
            with zipfile.ZipFile(fh, "w") as z:
                z.writestr("media/posts/x.jpg", b"x")
        old_file(part2)
        fresh = fx.make(fx.named(self.d, "me.account", "2026-11-30"), followers=OLD)   # still downloading
        found = snapshot.downloads_in(self.d)
        self.assertEqual([(x.date, x.kind) for x in found], [("2026-11-28", "json"), ("2026-06-14", "json")])
        self.assertEqual(found[0].parts, sorted([nov, part2]))
        self.assertEqual(found[1].parts, [june])
        self.assertNotIn(fresh, [p for x in found for p in x.parts])

    def test_mixed_downloads_are_named(self):
        a = fx.named(self.d, "me.account", "2026-06-14")
        b = fx.named(self.d, "me.account", "2026-11-28")
        self.assertEqual(snapshot.mixed_downloads([b, a]), [("me.account", "2026-06-14"), ("me.account", "2026-11-28")])
        self.assertEqual(snapshot.mixed_downloads([a, a.replace("abc123", "zz")]), [])     # parts of one download
        self.assertEqual(snapshot.mixed_downloads([a, os.path.join(self.d, "renamed.zip")]), [])

    def test_summary_counts_and_range(self):
        p = old_file(fx.make(fx.named(self.d, "me.account", "2026-11-28"), followers=OLD, following={"x": fx.T0}))
        s = snapshot.summary([p])
        self.assertEqual((s["followers"], s["following"], s["range"]), (20, 1, ""))
        self.assertEqual(s["first"][:4], snapshot.day(min(OLD.values()))[:4])
        self.assertEqual(snapshot.pretty_day("2026-06-14"), "14 Jun 2026")


class ImportRefusals(unittest.TestCase):
    """The lists never mix two downloads, and an older download never replaces newer lists."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        set_home(self, os.path.join(self.tmp.name, "home"))
        try:
            from slowunfollow.app.context import Context
        except ImportError:
            self.skipTest("PySide6 not installed")
        self.Context = Context

    def make(self, date, followers):
        return fx.make(fx.named(self.tmp.name, "me.account", date), followers=followers, following={"friend": fx.T0})

    def test_two_downloads_together_are_refused(self):
        from slowunfollow import store
        june = self.make("2026-06-14", OLD)
        nov = self.make("2026-11-28", {**OLD, "friend": fx.T0 + 9 * DAY})
        ctx = self.Context()
        snap, msg = ctx.import_paths([june, nov])
        self.assertIsNone(snap)
        self.assertEqual(ctx.import_problem, "mixed")
        self.assertIn("14 Jun 2026 and 28 Nov 2026", msg)
        self.assertEqual(store.accounts(), [])

    def test_the_newer_download_is_what_the_lists_show(self):
        """The friend's case: someone followed back between June and November."""
        june = self.make("2026-06-14", OLD)
        nov = self.make("2026-11-28", {**OLD, "friend": fx.T0 + 9 * DAY})
        ctx = self.Context()
        self.assertIsNotNone(ctx.import_paths([nov])[0])
        self.assertIn("friend", ctx.snap.mutuals)
        snap, msg = ctx.import_paths([june])                        # the older zip, picked by mistake
        self.assertIsNone(snap)
        self.assertEqual(ctx.import_problem, "older")
        self.assertIn("older than the lists you already have (28 Nov 2026)", msg)
        self.assertEqual(ctx.snap.taken_at, "2026-11-28")
        self.assertIn("friend", ctx.snap.mutuals)


class PickerRules(unittest.TestCase):
    """What each row of the picker says (no Qt needed for the rules)."""

    def setUp(self):
        try:
            from slowunfollow.app.import_picker import describe
        except ImportError:
            self.skipTest("PySide6 not installed")
        self.describe = describe

    def dl(self, date, kind="json", owner="me.account"):
        return snapshot.Download(owner, date, [f"instagram-{owner}-{date}-x.zip"], kind)

    def test_rows(self):
        info = {"followers": 3, "following": 2, "first": "2016-01-01", "range": ""}
        d = self.describe
        self.assertEqual(d(self.dl("2026-11-28"), info, "2026-11-28", "", None, True), (True, "", ""))
        usable, warning, tone = d(self.dl("2026-06-14"), info, "2026-11-28", "", None, True)
        self.assertTrue(usable)
        self.assertIn("older download", warning)
        self.assertFalse(d(self.dl("2026-06-14", "html"), {}, "2026-11-28", "", None, True)[0])
        self.assertFalse(d(self.dl("2026-10-01"), info, "2026-11-28", "2026-11-01", "me.account", False)[0])
        self.assertFalse(d(self.dl("2026-11-01"), info, "2026-11-28", "2026-11-01", "me.account", False)[0])
        self.assertFalse(d(self.dl("2026-11-28", owner="someone"), info, "2026-11-28", "", "me.account", False)[0])
        usable, warning, _ = d(self.dl("2026-11-28"), dict(info, range="maybe", first="2025-12-01"),
                               "2026-11-28", "", None, True)
        self.assertTrue(usable)
        self.assertIn("Last year", warning)


class ChromeChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    @unittest.skipUnless(os.name == "nt", "Windows install paths")
    def test_found_where_the_installer_puts_it(self):
        from slowunfollow import browser
        exe = os.path.join(self.tmp.name, "Google", "Chrome", "Application", "chrome.exe")
        os.makedirs(os.path.dirname(exe))
        open(exe, "w").close()
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": self.tmp.name}):
            self.assertTrue(browser.chrome_path())

    def test_sign_in_says_chrome_is_missing(self):
        from slowunfollow import browser, session, store
        set_home(self, os.path.join(self.tmp.name, "home"))
        store.account_dir("me.account")
        with mock.patch.object(session, "engine_running", lambda: False), \
                mock.patch.object(browser.Instagram, "start", side_effect=RuntimeError("no chrome binary")), \
                mock.patch.object(browser, "chrome_path", lambda: ""):
            self.assertEqual(session.sign_in("me.account", say=lambda *a: None), "no_chrome")
        self.assertEqual(session.status("me.account")["state"], "no_chrome")
        self.assertEqual(session.step("me.account")["step"], "starting")
        self.assertFalse(os.path.exists(store.file_in("me.account", "LOGIN_IN_PROGRESS")))

    def test_engine_error_names_the_missing_chrome(self):
        from slowunfollow import browser, engine

        class SessionNotCreatedException(Exception):
            pass
        with mock.patch.object(browser, "chrome_path", lambda: ""):
            self.assertIn("isn't installed", engine.explain_error(SessionNotCreatedException("x")))
        with mock.patch.object(browser, "chrome_path", lambda: "C:/chrome.exe"):
            self.assertIn("did not start", engine.explain_error(SessionNotCreatedException("x")))


try:
    from PySide6 import QtWidgets  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class ChromeScreens(unittest.TestCase):
    def setUp(self):
        from PySide6 import QtWidgets
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        set_home(self, os.path.join(self.tmp.name, "home"))

    def test_card_shows_while_missing_and_says_when_installed(self):
        from slowunfollow.app import chrome
        with mock.patch.object(chrome, "chrome_path", lambda: ""):
            card = chrome.ChromeCard()
            self.assertFalse(card.check())
            self.assertFalse(card.isHidden())
            self.assertTrue(card.timer.isActive())
        ready = []
        card.ready.connect(lambda: ready.append(1))
        with mock.patch.object(chrome, "chrome_path", lambda: "C:/chrome.exe"):
            self.assertTrue(card.check())
        self.assertTrue(card.isHidden())
        self.assertEqual(ready, [1])
        card.deleteLater()

    def test_overlay_covers_the_window_until_chrome_is_open(self):
        from PySide6 import QtWidgets
        from slowunfollow import session, store
        from slowunfollow.app import chrome
        store.account_dir("me.account")
        win = QtWidgets.QWidget()
        win.resize(900, 600)
        win.show()
        op = chrome.ChromeOpening(win, "me.account")
        ends = []
        op.finished.connect(ends.append)
        op.start()
        self.assertTrue(op.overlay.isVisible())
        self.assertEqual(op.overlay.geometry(), win.rect())
        self.assertIn("Opening Google Chrome", op.overlay.title.text())
        session._step("me.account", "waiting_engine")
        op.poll()
        self.assertIn("letting go", op.overlay.text.text())
        session._step("me.account", "open")
        op.poll()
        self.assertEqual(ends, ["open"])
        self.assertFalse(op.overlay.isVisible())
        op.start()                                              # a failed start ends it too
        session._write("me.account", "no_chrome")
        op.poll()
        self.assertEqual(ends, ["open", "no_chrome"])
        win.deleteLater()


if __name__ == "__main__":
    unittest.main()


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class ImportStepScreen(unittest.TestCase):
    """Settings → Import when the lists already come from the newest download (a real screenshot:
    rows squashed together, "Nothing here can be used")."""

    def test_up_to_date_and_rows_readable(self):
        import random
        from PySide6 import QtWidgets
        from slowunfollow.app import preview
        from slowunfollow.app.context import Context
        from slowunfollow.app.setup import Setup
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = os.path.join(tmp.name, "home")
        set_home(self, home)
        acc = preview.demo_account(home, random.Random(7))
        have = Context(acc).snap.taken_at
        found = [snapshot.Download(acc, have, ["a"], "json"), snapshot.Download(acc, "2026-01-02", ["b", "c"], "json")]
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(Context, "downloads", lambda self: found).start()
        mock.patch.object(Context, "download_summary", staticmethod(
            lambda dl: {"followers": 9, "following": 8, "first": "2015-01-01", "range": ""})).start()
        s = Setup(Context(acc), mode="import")
        s.resize(1100, 640)                                     # shorter than the page: it scrolls
        s.show()
        s.scan_downloads()                                      # a rescan must not add the rows again
        app.processEvents()
        self.assertEqual(s.height(), 640)
        self.assertEqual(s.picker.title.text(), "Your lists are up to date")
        self.assertFalse(s.picker.go.isVisible())
        rows = [r for r in s.picker.rows if r.isVisible()]
        self.assertEqual(len(rows), 2)
        self.assertEqual(s.picker.list.count(), 2)
        for r in rows:
            self.assertGreaterEqual(r.height(), r.minimumSizeHint().height())
        s.deleteLater()
