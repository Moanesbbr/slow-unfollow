"""A download requested for "Last year" instead of All time (a tester's case, 0.1.6).

Instagram cuts the followers list to the date range but still gives the whole following list. The
old check looked at the oldest date in both lists, saw follows from years ago and took the download
for complete: hundreds of mutuals then showed as "Doesn't follow you back · since 2017". Now only
followers count, such a download is refused, lists already made from one are flagged on Home, and
a complete download of the same day may replace them."""

import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from slowunfollow import snapshot  # noqa: E402
from tests import fake_export as fx  # noqa: E402
from tests.isolate import set_home  # noqa: E402

DAY = 86400
TAKEN = "2026-11-30"
T = 1_795_996_800                     # 2026-11-30 00:00 UTC
FOLLOWING = {f"f{i}": T - (3000 - 10 * i) * DAY for i in range(200)}           # since 2018, for years
RECENT = {f"f{i}": T - (300 - i) * DAY for i in range(150, 200)}              # who followed in the last year
ALL_TIME = {**RECENT, **{f"f{i}": T - (2900 - 10 * i) * DAY for i in range(0, 150, 2)}}   # and the older ones


def old_file(path):
    t = time.time() - 600
    os.utime(path, (t, t))
    return path


class Verdicts(unittest.TestCase):
    def snap(self, d, followers, following=FOLLOWING, date=TAKEN, name="abc123"):
        path = fx.named(d, "me.account", date).replace("abc123", name)
        return snapshot.load(fx.make(path, followers=followers, following=following))

    def test_last_year_with_years_of_following_is_sure(self):
        with tempfile.TemporaryDirectory() as d:
            verdict, first = snapshot.date_limited(self.snap(d, RECENT))
            self.assertEqual(verdict, "sure")
            self.assertEqual(first, snapshot.day(min(RECENT.values())))    # the oldest follower, not following

    def test_all_time_is_complete(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(snapshot.date_limited(self.snap(d, ALL_TIME)), ("", ""))

    def test_a_young_account_is_still_only_a_maybe(self):
        with tempfile.TemporaryDirectory() as d:
            young = {u: t for u, t in FOLLOWING.items() if t > T - 380 * DAY}
            self.assertEqual(snapshot.date_limited(self.snap(d, RECENT, young))[0], "maybe")
            few_old = {**young, **{f"old{i}": T - 2000 * DAY for i in range(10)}}     # a handful of old follows
            self.assertEqual(snapshot.date_limited(self.snap(d, RECENT, few_old))[0], "maybe")

    def test_sure_even_after_an_earlier_download(self):
        with tempfile.TemporaryDirectory() as d:
            prev = self.snap(d, RECENT, date="2026-11-01")
            self.assertEqual(snapshot.date_limited(self.snap(d, RECENT), prev)[0], "sure")
            self.assertEqual(snapshot.date_limited(self.snap(d, ALL_TIME), prev)[0], "")

    def test_summary_says_sure(self):
        with tempfile.TemporaryDirectory() as d:
            p = fx.make(fx.named(d, "me.account", TAKEN), followers=RECENT, following=FOLLOWING)
            s = snapshot.summary([p])
            self.assertEqual((s["range"], s["first"]), ("sure", snapshot.day(min(RECENT.values()))))


class InTheApp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        set_home(self, os.path.join(self.tmp.name, "home"))
        self.dl_dir = os.path.join(self.tmp.name, "Downloads")
        os.makedirs(self.dl_dir)
        try:
            from slowunfollow.app.context import Context
        except ImportError:
            self.skipTest("PySide6 not installed")
        self.Context = Context
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(Context, "downloads", lambda c: snapshot.downloads_in(self.dl_dir)).start()

    def zip(self, followers, name="abc123"):
        path = fx.named(self.dl_dir, "me.account", TAKEN).replace("abc123", name)
        return old_file(fx.make(path, followers=followers, following=FOLLOWING))

    def test_import_refuses_it(self):
        from slowunfollow import store
        ctx = self.Context()
        snap, msg = ctx.import_paths([self.zip(RECENT)])
        self.assertIsNone(snap)
        self.assertEqual(ctx.import_problem, "range_sure")
        self.assertIn("All time", msg)
        self.assertEqual(store.accounts(), [])

    def test_picker_row(self):
        from slowunfollow.app.import_picker import describe
        dl = snapshot.Download("me.account", TAKEN, ["x.zip"], "json")
        info = {"followers": 50, "following": 200, "first": "2025-12-05", "range": "sure"}
        usable, warning, tone = describe(dl, info, TAKEN, "", None, True)
        self.assertEqual((usable, tone), (False, "bad"))
        self.assertIn("5 Dec 2025", warning)
        complete = dict(info, range="", first="2018-01-01")
        self.assertFalse(describe(dl, complete, TAKEN, TAKEN, "me.account", False)[0])          # already in use
        self.assertTrue(describe(dl, complete, TAKEN, TAKEN, "me.account", False, True)[0])     # replaces bad lists

    def test_lists_made_before_are_flagged_and_replaced_by_a_complete_download(self):
        """The tester's state after updating: lists already imported from a Last-year download."""
        from PySide6 import QtWidgets
        from slowunfollow import store
        from slowunfollow.app import fresh
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        bad = snapshot.load(self.zip(RECENT))
        store.save_snapshot(bad)                           # imported by 0.1.6, which didn't notice
        ctx = self.Context("me.account")
        self.assertTrue(ctx.lists_limited())
        self.assertNotIn("f0", ctx.snap.mutuals)
        b = fresh.FreshBanner(ctx, lambda: None)
        b.refresh()
        self.assertEqual(b.mode, "limited")
        self.assertIn("All time", b.text.text())
        self.assertFalse(b.side_b.isVisible())

        self.zip(ALL_TIME, name="zzz999")                  # the complete one, downloaded the same day
        self.assertEqual([d for d, _ in fresh.newer_downloads(ctx)], [TAKEN])
        b.refresh()
        self.assertEqual(b.mode, "found")
        b._main()                                          # Update my lists
        self.assertFalse(ctx.lists_limited())
        self.assertIn("f0", ctx.snap.mutuals)
        self.assertEqual(fresh.state("me.account")["report"]["new_followers"], 0)   # not "new": they were missing
        b.refresh()
        self.assertNotEqual(b.mode, "limited")
        self.assertEqual(fresh.newer_downloads(ctx), [])
        b.deleteLater()


if __name__ == "__main__":
    unittest.main()
