"""Who always stays is asked before the cleanup starts.

Testers kept asking how to keep famous accounts: the switches (verified, big accounts, Close Friends...)
were only in the People page's side panel, which first-run users never open. Now the "Who stays"
setup step shows them, the Ready step says when famous accounts aren't kept (with a one-click fix),
and the People page's "Start the cleanup?" says what stays."""

import os
import random
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from slowunfollow import engine, store  # noqa: E402
from tests.isolate import set_home  # noqa: E402

try:
    from PySide6 import QtWidgets
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


class Summary(unittest.TestCase):
    def test_kept_summary(self):
        try:
            from slowunfollow.app.keep_card import kept_summary
        except ImportError:
            self.skipTest("PySide6 not installed")
        bits, famous_unkept = kept_summary({"keep_close_friends": True, "keep_min_followers": 30000})
        self.assertEqual(bits, ["Close Friends", "accounts with 30,000+ followers"])
        self.assertFalse(famous_unkept)
        self.assertTrue(kept_summary({"keep_close_friends": True})[1])
        self.assertFalse(kept_summary({"keep_verified": True})[1])


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class BeforeTheStart(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        home = os.path.join(self.tmp.name, "home")
        set_home(self, home)
        self.addCleanup(store.forget)
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(engine, "running_account", return_value=None).start()
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        from slowunfollow.app import preview
        from slowunfollow.app.context import Context
        self.acc = preview.demo_account(home, random.Random(2))
        os.remove(store.file_in(self.acc, "queue.json"))      # a fresh install: nothing planned yet
        self.ctx = Context(self.acc)

    def test_card_round_trip(self):
        from slowunfollow.app.keep_card import KeepCard
        k = KeepCard()
        seen = []
        k.changed.connect(lambda: seen.append(1))
        s = {"keep_verified": False, "keep_min_followers": 0, "keep_close_friends": True, "keep_favorites": True,
             "keep_requested": True, "keep_newer_than_days": 0}
        k.load(s, self.ctx.snap)
        self.assertEqual(k.values(), s)
        self.assertEqual(seen, [])                             # loading isn't a change
        k.t_ver.switch.setChecked(True)
        k.t_big.switch.setChecked(True)
        self.assertEqual(seen, [1, 1])
        self.assertEqual((k.values()["keep_verified"], k.values()["keep_min_followers"]), (True, 30_000))
        self.assertTrue(k.big.isVisibleTo(k))

    def test_setup_asks_and_saves(self):
        from slowunfollow.app import setup as setup_mod
        s = setup_mod.Setup(self.ctx)
        s.show_page("goal")
        s.show_page("keep")
        self.assertTrue(s.keep_card.isVisibleTo(s.pages["keep"].widget()))
        s.show_page("ready")
        texts = [s.ready_rows.itemAt(i).layout().itemAt(1).widget().text() for i in range(s.ready_rows.count())]
        self.assertTrue(any("Famous accounts aren't kept" in t for t in texts), texts)
        s.keep_famous()                                        # "Keep them"
        texts = [s.ready_rows.itemAt(i).layout().itemAt(1).widget().text() for i in range(s.ready_rows.count())]
        self.assertFalse(any("Famous" in t for t in texts), texts)
        self.assertTrue(any("verified accounts" in t and "30,000+" in t for t in texts), texts)
        with mock.patch.object(setup_mod, "confirm_removals", return_value=True), \
                mock.patch.object(setup_mod.procs, "install_startup"), \
                mock.patch.object(setup_mod.procs, "startup_installed", return_value=True), \
                mock.patch.object(setup_mod.procs, "start_engine", return_value=("started", "")):
            s.finish(start=True)
        rules = store.read_json(store.file_in(self.acc, "config.json"), {}).get("rules") or self.ctx.cfg["rules"]
        self.assertTrue(rules["keep_verified"])
        self.assertEqual(rules["keep_min_followers"], 30_000)
        s.deleteLater()

    def test_start_dialog_says_who_stays_and_offers_famous(self):
        from slowunfollow.app import people as people_mod
        page = people_mod.PeoplePage(self.ctx, go=lambda *a: None)
        page.refresh()
        asked = []

        def fake_ask(parent, title, text, buttons, **k):
            recap = " ".join(lb.text() for lb in k["extra"].findChildren(QtWidgets.QLabel))
            asked.append((recap, [b[0] for b in buttons]))
            return "keep"
        mock.patch.object(people_mod, "ensure_risk_accepted", return_value=True).start()
        mock.patch.object(people_mod, "ask", fake_ask).start()
        start = mock.patch.object(people_mod.procs, "start_engine").start()
        page.keep_sec.head.setChecked(False)
        page.apply()
        text, keys = asked[-1]
        self.assertIn("WHO STAYS", text)
        self.assertIn("Your mutuals", text)
        self.assertIn("Famous accounts aren't kept", text)
        self.assertIn("keep", keys)
        start.assert_not_called()                               # "Keep famous accounts": nothing started
        self.assertTrue(page.keep_sec.head.isChecked())         # the section is opened for them
        page.t_ver.switch.setChecked(True)
        page.apply()
        text, keys = asked[-1]
        self.assertNotIn("Famous accounts aren't kept", text)
        self.assertNotIn("keep", keys)
        self.assertIn("Verified accounts", text)
        page.deleteLater()


if __name__ == "__main__":
    unittest.main()
