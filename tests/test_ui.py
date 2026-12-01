"""The app's window, offscreen: every page builds and renders in both themes with demo data (made-up
names), and the theme can be switched while the window is open. No browser, no real account."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

try:
    from PySide6 import QtWidgets  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


def QtCore_Qt():
    from PySide6.QtCore import Qt
    return Qt


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class UiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_home = os.environ.get("SLOWUNFOLLOW_HOME")

    def tearDown(self):
        from slowunfollow.app import theme
        theme.set_mode("dark")
        if self.old_home is None:
            os.environ.pop("SLOWUNFOLLOW_HOME", None)
        else:
            os.environ["SLOWUNFOLLOW_HOME"] = self.old_home
        self.tmp.cleanup()

    def test_every_page_renders_in_both_themes(self):
        from slowunfollow.app import preview
        from slowunfollow.app.main import NAV
        files = preview.render(os.path.join(self.tmp.name, "shots"), ("dark", "light"))
        self.assertEqual(len(files), 2 * (len(NAV) + 4 + 6 + 2))   # pages, received requests, update bar, narrow sidebar,
        # star popup, setup, sign in without Chrome / while Chrome opens
        for f in files:
            self.assertGreater(os.path.getsize(f), 10_000, os.path.basename(f))

    def test_theme_switch_while_open(self):
        from PySide6 import QtWidgets
        from slowunfollow.app import preview, procs, theme
        from slowunfollow.app.context import Context
        from slowunfollow.app.main import Window
        import random
        home = os.path.join(self.tmp.name, "home")
        acc = preview.demo_account(home, random.Random(1))
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        from unittest import mock
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(procs, "running_for", return_value=False).start()
        win = Window(Context(acc))
        win.apply_theme("light")
        self.assertEqual(theme.MODE, "light")
        self.assertIn(theme.PALETTES["light"]["bg"], app.styleSheet())
        win.toggle_side()
        self.assertEqual(win.side.width(), 68)
        win.apply_theme("dark")
        self.assertIn(theme.PALETTES["dark"]["bg"], app.styleSheet())
        win.deleteLater()

    def test_update_bar(self):
        """A new version: the bar at the bottom (not the top-bar button); × hides it for that version
        only, the top-bar button takes over; up to date: neither."""
        from PySide6 import QtWidgets
        from slowunfollow import __version__
        from slowunfollow.app import menus, preview, procs
        from slowunfollow.app.context import Context
        from slowunfollow.app.main import Window
        import random
        from unittest import mock
        acc = preview.demo_account(os.path.join(self.tmp.name, "home"), random.Random(1))
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(procs, "running_for", return_value=False).start()
        win = Window(Context(acc))
        win.show()
        bar, pill = win.update_bar, win.updater.pill
        self.assertFalse(bar.isVisible())
        notes = "### Fixed\n- **Chrome starts again.** Details."
        win.updater.offer({"version": "9.9.0", "notes": notes})
        self.assertTrue(bar.isVisible())
        self.assertFalse(pill.isVisible())
        self.assertEqual(bar.title.text(), "SlowUnfollow 9.9.0 is out")
        self.assertIn("Chrome starts again.", bar.detail.text())
        self.assertIn(__version__, bar.detail.text())
        bar.close_b.click()
        self.assertFalse(bar.isVisible())
        self.assertTrue(pill.isVisible())
        self.assertEqual(pill.text(), "Update to 9.9.0")
        self.assertEqual(win.ctx.app_settings().get("update_bar_hidden"), "9.9.0")
        win.updater.offer({"version": "9.9.1", "notes": ""})            # the next version shows the bar again
        self.assertTrue(bar.isVisible())
        self.assertFalse(pill.isVisible())
        self.assertEqual(bar.detail.text(), f"You have {__version__}.")
        with mock.patch.object(menus, "UpdateDialog") as dlg, \
                mock.patch.object(menus.updates, "installed", return_value=True):
            win.updater.show_dialog(install=True)                    # the bar's Update
            dlg.return_value.exec.assert_called_once()
        win.updater._done(None, "")                                     # up to date
        self.assertFalse(bar.isVisible())
        self.assertFalse(pill.isVisible())
        self.assertEqual(menus.headline("x **" + "a" * 200 + "**")[-1], "…")
        win.hide()
        win.deleteLater()

    def test_people_says_who_stays_and_who_goes(self):
        """A tester read "Keep only mutuals 1,306" as 1,306 kept: the page now says stay / go in words,
        and a click on either half shows those people."""
        from PySide6 import QtWidgets
        from slowunfollow.app import preview
        from slowunfollow.app.context import Context
        from slowunfollow.app.people import PeoplePage
        import random
        acc = preview.demo_account(os.path.join(self.tmp.name, "home"), random.Random(1))
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        page = PeoplePage(Context(acc), lambda *a: None)
        page.refresh()
        c = page.plan.counts()
        goes = c.get("unfollow", 0) + c.get("remove", 0)
        self.assertGreater(goes, 0)
        self.assertEqual(page.stay_go.go_.head.text(), f"{goes:,} go")
        self.assertIn(" stay", page.stay_go.stay.head.text())
        self.assertIn("mutual", page.stay_go.stay.text.text())
        self.assertTrue(page.goal.cards["keep-mutuals"].count.text().endswith(" go"))
        asof = page.stay_go.asof.text()                # a snapshot, checked live before acting
        self.assertIn(f"your download of {page.ctx.snap.taken_at}", asof)
        self.assertIn("skips anyone who follows you now", asof)
        # no "All" / "Goes" tab mixing kinds: each chip is one kind, and it opens on one that has people
        self.assertEqual(list(page.list.chips), ["unfollow", "remove", "kept", "done", "left"])
        self.assertEqual(page.list.chips["left"].text().split("  ")[0], "Unfollowed you")
        first = next(k for k, b in page.list.chips.items() if b.isChecked())
        proxy = page.list.view.proxy

        def shown():
            return [proxy.sourceModel().rows[proxy.mapToSource(proxy.index(i, 0)).row()]
                    for i in range(proxy.rowCount())]
        self.assertTrue(shown())
        self.assertEqual({r["cat"] for r in shown()}, {first})
        self.assertFalse(any(r["cat"] == "kept" for r in shown()))
        page.stay_go.picked.emit("kept")
        self.assertTrue(page.list.chips["kept"].isChecked())
        self.assertEqual({r["pill"] for r in shown()}, {"Stays"})
        page.stay_go.picked.emit("go")
        self.assertTrue(page.list.chips["unfollow"].isChecked() or page.list.chips["remove"].isChecked())
        # a goal with only removals doesn't open on an empty "Will unfollow"
        page.goal._pick("remove-fans")
        page.rebuild()
        self.assertTrue(page.list.chips["remove"].isChecked() or page.list.chips["kept"].isChecked())
        self.assertTrue(shown())
        # starring: the list says what it means and where the person went
        u = shown()[0]["u"]
        page.list.view.starToggled.emit(u, True)
        self.assertFalse(page.list.notice.isHidden())
        self.assertIn(f"@{u} is starred", page.list.notice.text())
        self.assertIn("never", page.list.notice.text())
        self.assertIn("href='kept'", page.list.notice.text())
        self.assertIn("Starred: never unfollowed or removed",
                      next(r["sub"] for r in page.list.view.model_.rows if r["u"] == u))
        page.list.view.starToggled.emit(u, False)
        self.assertIn("no longer starred", page.list.notice.text())
        page.deleteLater()

    def test_names_open_the_profile(self):
        """Every list: the @name (and the icon after it) is a link; one click opens the profile."""
        from PySide6 import QtCore, QtGui, QtWidgets
        from slowunfollow.app.people_list import PeopleDelegate, PeopleList
        from unittest import mock
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        lst = PeopleList((("all", "All"),))
        lst.resize(800, 400)
        lst.set_rows([{"u": "someone", "sub": "x", "pill": "Stays", "tone": 4, "cat": "kept", "star": False}])
        lst.show()
        QtWidgets.QApplication.processEvents()
        view = lst.view
        ix = view.model().index(0, 0)
        rect = view.visualRect(ix)
        name = PeopleDelegate.name_rect(rect, "someone", view.font())
        self.assertEqual(view._hit(name.center())[1], "link")
        self.assertEqual(view._hit(PeopleDelegate.star_rect(rect).center())[1], "star")
        self.assertIsNone(view._hit(QtCore.QPoint(rect.center().x(), rect.bottom() - 4))[1])
        with mock.patch.object(QtGui.QDesktopServices, "openUrl") as open_url:
            view._open(ix)
            open_url.assert_called_once()
            self.assertEqual(open_url.call_args[0][0].toString(), "https://www.instagram.com/someone/")
        lst.deleteLater()

    def test_one_top_bar(self):
        """Menus live in the window's own title bar; its empty parts drag the window, the menus don't."""
        from PySide6 import QtWidgets
        from slowunfollow.app import preview, procs
        from slowunfollow.app.context import Context
        from slowunfollow.app.main import Window
        import random
        from unittest import mock
        acc = preview.demo_account(os.path.join(self.tmp.name, "home"), random.Random(1))
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(procs, "running_for", return_value=False).start()
        win = Window(Context(acc))
        win.resize(1180, 800)
        win.show()
        QtWidgets.QApplication.processEvents()
        tb = win.titlebar
        self.assertTrue(win.windowFlags() & QtCore_Qt().FramelessWindowHint)
        bar = tb.findChild(QtWidgets.QMenuBar, "topbar")
        self.assertEqual([a.text() for a in bar.actions()], ["&File", "&View", "&Help"])
        title_c = tb.title.mapTo(win, tb.title.rect().center())
        menu_c = bar.mapTo(win, bar.rect().center())
        close_c = tb.close_b.mapTo(win, tb.close_b.rect().center())
        self.assertTrue(tb.drag_at(title_c.x(), title_c.y()))
        self.assertFalse(tb.drag_at(menu_c.x(), menu_c.y()))
        self.assertFalse(tb.drag_at(close_c.x(), close_c.y()))
        self.assertEqual(tb.max_b.toolTip(), "Maximise")
        win.apply_theme("light")
        win.apply_theme("dark")
        win.hide()
        win.deleteLater()

    def test_pc_rhythm_card(self):
        """Home shows what the engine learned about the PC's hours, and hides the card until it has."""
        from PySide6 import QtWidgets
        from slowunfollow.app import preview
        from slowunfollow.app.context import Context
        from slowunfollow.app.home import HomePage
        import random
        acc = preview.demo_account(os.path.join(self.tmp.name, "home"), random.Random(1))
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        page = HomePage(Context(acc), lambda *a: None)
        page.fill_rhythm({}, False)
        self.assertTrue(page.rhythm_card.isHidden())
        plan = {"at": 1_795_737_600, "left": 61, "hours": 7.5, "rate": 17.2, "factor": 1.0, "days": 13.4,
                "usual": "07:00-23:00", "by_hour": [0.1] * 7 + [0.9] * 16 + [0.1]}
        page.fill_rhythm({"plan": plan}, True)
        self.assertFalse(page.rhythm_card.isHidden())
        self.assertEqual(page.rhythm_badge.text(), "Learned over 13 days")
        self.assertEqual(page.rhythm_rate.text(), "~17 actions an hour")
        self.assertIn("7.5 h more", page.rhythm_plan.text())
        self.assertIn("61 actions left", page.rhythm_plan.text())
        self.assertNotIn("Not running", page.rhythm_plan.text())
        page.fill_rhythm({"plan": dict(plan, days=0.5, left=0)}, False)
        self.assertIn("Still learning", page.rhythm_badge.text())
        self.assertIn("used up", page.rhythm_plan.text())
        self.assertIn("Not running", page.rhythm_plan.text())
        page.deleteLater()

    def test_how_to_videos_ship_and_open(self):
        """Both recordings are in the app and the player dialog builds for each (no internet involved)."""
        from PySide6 import QtWidgets
        from slowunfollow.app import download_guide as dg
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.assertEqual(set(dg.VIDEOS), {"followers", "all"})
        for which in dg.VIDEOS:
            path = dg.video_path(which)
            self.assertTrue(os.path.isfile(path), path)
            self.assertGreater(os.path.getsize(path), 500_000, path)
            dlg = dg.VideoDialog(None, which)
            self.assertIn("JSON", dlg.findChildren(QtWidgets.QLabel)[1].text())
            if dlg.player is not None:
                self.assertTrue(dlg.player.source().toLocalFile().endswith(dg.VIDEOS[which][0]))
            dlg.done(0)
            dlg.deleteLater()

    def test_full_download_pages_with_and_without_it(self):
        """Year by year, Security and Memories explain how to unlock them until the full download is
        read, then show it; People's 'engage with' switch is off and unlockable without it."""
        from PySide6 import QtWidgets
        from slowunfollow import activity
        from slowunfollow.app import preview
        from slowunfollow.app.context import Context
        from slowunfollow.app.memories_page import MemoriesPage
        from slowunfollow.app.messages_page import MessagesPage
        from slowunfollow.app.people import PeoplePage
        from slowunfollow.app.security import SecurityPage
        from slowunfollow.app.years import YearsPage, share_image
        from slowunfollow.app import unlock
        import random
        from unittest import mock
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        home = os.path.join(self.tmp.name, "home")
        acc = preview.demo_account(home, random.Random(2))
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(Context, "full_download_in_downloads", lambda self: []).start()
        full = activity.load(acc)
        self.assertTrue(full and full["media"])
        ctx = Context(acc)
        ctx.activity = None
        pages = [cls(ctx, lambda *a: None) for cls in (YearsPage, SecurityPage, MemoriesPage, MessagesPage)]
        for p in pages:
            p.resize(1000, 800)
            p.refresh()
            self.assertFalse(p.unlock.isHidden(), type(p).__name__)
        self.assertTrue(pages[1].body.isHidden())
        people = PeoplePage(ctx, lambda *a: None)
        people.refresh()
        self.assertFalse(people.t_eng.isEnabled())
        self.assertFalse(people.eng_unlock.isHidden())

        ctx.activity = full
        for p in pages:
            p.refresh()
            self.assertTrue(p.unlock.isHidden(), type(p).__name__)
        self.assertGreater(pages[2].model.rowCount(), 0)
        # thumbnails come from the background thread
        import time as _t
        mem = pages[2]
        mem.show()
        for i in range(6):
            mem.model.data(mem.model.index(i), 1)             # DecorationRole asks for it
        end = _t.time() + 5
        while (mem.busy() or not mem.model.cache) and _t.time() < end:
            app.processEvents()
            _t.sleep(0.02)
        app.processEvents()
        self.assertTrue(any(mem.model.cache.values()), "no thumbnail was made")
        # the viewer opens over the page and closes with Esc
        from PySide6 import QtCore, QtGui
        from slowunfollow.app.media_view import Lightbox
        box = Lightbox(mem, mem.source, mem.model.items, 0)
        self.assertIsNotNone(box.image)
        box.step(1)
        self.assertEqual(box.i, 1)
        box.keyPressEvent(QtGui.QKeyEvent(QtCore.QEvent.KeyPress, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
        # saved posts: a second view on Memories
        mem.view_pick.set_value("saved")
        mem.set_view("saved")
        self.assertGreater(mem.saved_model.rowCount(), 0)
        mem.saved_find.setText("zzzz-nothing")
        self.assertEqual(mem.saved_model.rowCount(), 0)
        mem.view_pick.set_value("mine")
        mem.set_view("mine")
        # year by year: four lists; Security: what Instagram tracks
        yp = pages[0]
        self.assertGreater(len(yp.msg_list.rows) + len(yp.like_list.rows) + len(yp.st_list.rows), 0)
        self.assertFalse(pages[1].track_card.isHidden())
        # messages: the top chat opens, filters narrow it, search finds it everywhere
        msg = pages[3]
        self.assertIsNotNone(msg.current)
        n = len(msg.all_msgs)
        self.assertEqual(msg.chat_model.rowCount(), n)
        msg.who.set_value("me")
        msg.apply_filters()
        self.assertLess(msg.chat_model.rowCount(), n)
        self.assertTrue(all(m.me for m in msg.chat_model.msgs))
        msg.clear_filters()
        self.assertEqual(msg.chat_model.rowCount(), n)
        msg.search_all_e.setText("concert")
        msg.search_everywhere()
        end = _t.time() + 10
        while not msg.res_model.rows and _t.time() < end:
            app.processEvents()
            _t.sleep(0.02)
        self.assertTrue(msg.res_model.rows)
        t, m = msg.res_model.rows[0]
        msg.open_result(t, m)
        self.assertEqual(msg.chat_model.flash, msg.chat_model.msgs.index(m))
        self.assertGreater(pages[1].check_l.count(), 3)
        people.refresh()
        self.assertTrue(people.t_eng.isEnabled())
        people.t_eng.switch.setChecked(True)
        people.read_panel()
        self.assertEqual(people.settings["keep_engaged_months"], 6)
        img = share_image(pages[0].data, full, None, names=False)
        self.assertEqual((img.width(), img.height()), (1080, 1350))
        # another account's download is refused before anything is read
        with mock.patch.object(unlock, "ask") as ask, mock.patch.object(ctx, "read_activity") as read:
            self.assertFalse(unlock.read_download(None, ctx, [os.path.join(home, "instagram-other.one-2026-11-01-x.zip")]))
            read.assert_not_called()
            ask.assert_called_once()
        for p in pages + [people]:
            if hasattr(p, "release"):
                p.release()
            p.deleteLater()


    def test_fresh_lists_banner(self):
        """Home's banner: what a new download changed (with newcomers to add), waiting for the download,
        and lists getting old."""
        import random
        import time as _t
        from unittest import mock
        from PySide6 import QtWidgets
        from slowunfollow import store
        from slowunfollow.app import fresh, preview
        from slowunfollow.app.context import Context
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        home = os.path.join(self.tmp.name, "home")
        acc = preview.demo_account(home, random.Random(3))
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(Context, "exports_in_downloads", lambda self: []).start()
        ctx = Context(acc)
        b = fresh.FreshBanner(ctx, lambda: None)
        b.refresh()
        self.assertEqual(b.mode, "offer")                        # the demo has 14 newcomers to offer
        self.assertIn("Add the 14", b.main_b.text())
        b._side()                                                # Not now
        self.assertIsNone(b.mode)
        fresh.save_state(acc, requested_at=_t.time())
        b.refresh()
        self.assertEqual(b.mode, "waiting")
        fresh.save_state(acc, requested_at=0, report={})
        mock.patch.object(Context, "days_since_export", lambda self: 9).start()
        b.refresh()
        self.assertEqual(b.mode, "old")
        self.assertIn("9 days old", b.title.text())
        ctx.cfg["fresh_reminder_days"] = 0                        # Settings: Off
        b.refresh()
        self.assertIsNone(b.mode)
        b.deleteLater()


    def test_download_guide_plays_and_steps(self):
        from PySide6 import QtWidgets
        from slowunfollow.app.download_guide import STEPS, DownloadGuide
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        g = DownloadGuide(autoplay=False)
        g.resize(760, 520)
        g.show()
        for i in range(len(STEPS)):                    # every step draws
            g.go(i)
            g.show_end()
            self.assertFalse(g.grab().isNull())
            self.assertIn(f"Step {i + 1} of {len(STEPS)}", g.step_l.text())
        self.assertEqual(g.next_b.text(), "Again")
        g.next_b.click()
        self.assertEqual(g.i, 0)
        g.toggle()                                     # play
        self.assertTrue(g.timer.isActive())
        g.toggle()
        self.assertFalse(g.timer.isActive())
        g.deleteLater()



@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class ExitTests(unittest.TestCase):
    def test_windows_left_open_are_deleted_before_the_exit_handlers(self):
        """PySide6 6.12 crashed while Python exited with windows still alive (CI, 2026-11-29): the app
        package deletes them first, before every atexit handler (PySide's own destroys the
        QApplication). The package is imported before the QApplication exists, as in the tests."""
        import subprocess
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        code = "\n".join([
            "import atexit, shiboken6",
            "from slowunfollow.app.widgets import Alert",
            "from PySide6 import QtWidgets",
            "app = QtWidgets.QApplication([])",
            "keep = Alert(None, 'Stop', 'Sure?', [('ok', 'OK', 'primary')], number=5)",
            "atexit.register(lambda: print('alive' if shiboken6.isValid(keep) else 'deleted'))"])
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", SLOWUNFOLLOW_HOME=home)
            r = subprocess.run([sys.executable, "-c", code], cwd=root, env=env, capture_output=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr.decode(errors="replace")[-500:])
        self.assertEqual(r.stdout.decode().strip(), "deleted")


if __name__ == "__main__":
    unittest.main()
