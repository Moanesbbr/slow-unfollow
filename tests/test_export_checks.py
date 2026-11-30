"""Downloads SlowUnfollow must not use: Instagram's HTML format (its default) and a download limited to
a date range ("Last year" is the default), where older followers are missing and would look like
people who don't follow back."""

import os
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from slowunfollow import snapshot  # noqa: E402
from tests import fake_export as fx  # noqa: E402

DAY = 86400
TAKEN = "2026-11-27"
T_TAKEN = 1_795_737_600          # 2026-11-27 00:00 UTC


def html_zip(path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("connections/followers_and_following/followers_1.html", "<html></html>")
        z.writestr("connections/followers_and_following/following.html", "<html></html>")
        z.writestr("index.html", "<html></html>")
    return path


class HtmlTests(unittest.TestCase):
    def test_html_download_is_recognised(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(snapshot.is_html_export(html_zip(os.path.join(d, "a.zip"))))
            self.assertFalse(snapshot.looks_like_export(os.path.join(d, "a.zip")))
            json_zip = fx.make(os.path.join(d, "b.zip"), followers={"amy": fx.T0})
            self.assertFalse(snapshot.is_html_export(json_zip))
            self.assertFalse(snapshot.is_html_export(os.path.join(d, "missing.zip")))


class DateRangeTests(unittest.TestCase):
    def snap(self, folder, followers, following=None, date=TAKEN):
        return snapshot.load(fx.make(fx.named(folder, "me.account", date), followers=followers,
                                     following=following or {}))

    def test_all_time_download_looks_complete(self):
        with tempfile.TemporaryDirectory() as d:
            s = self.snap(d, {"old": T_TAKEN - 2000 * DAY, "new": T_TAKEN - 5 * DAY})
            self.assertEqual(snapshot.date_limited(s), ("", ""))

    def test_last_year_download_is_a_maybe_without_an_earlier_one(self):
        with tempfile.TemporaryDirectory() as d:
            s = self.snap(d, {"a": T_TAKEN - 300 * DAY, "b": T_TAKEN - 5 * DAY}, {"c": T_TAKEN - 200 * DAY})
            verdict, first = snapshot.date_limited(s)
            self.assertEqual(verdict, "maybe")
            self.assertEqual(first, snapshot.day(T_TAKEN - 300 * DAY))

    def test_earlier_download_with_older_followers_makes_it_sure(self):
        with tempfile.TemporaryDirectory() as d:
            old = {f"f{i}": T_TAKEN - (1000 + i) * DAY for i in range(12)}
            prev = self.snap(d, {**old, "x": T_TAKEN - 20 * DAY}, date="2026-11-01")
            new = self.snap(d, {"x": T_TAKEN - 20 * DAY, "y": T_TAKEN - 3 * DAY})
            self.assertEqual(snapshot.date_limited(new, prev)[0], "sure")
            # the same people removed by SlowUnfollow: they're gone for a reason
            self.assertEqual(snapshot.date_limited(new, prev, removed=set(old))[0], "")
            # an All-time download still has them
            full = self.snap(d, {**old, "y": T_TAKEN - 3 * DAY})
            self.assertEqual(snapshot.date_limited(full, prev)[0], "")

    def test_a_few_old_followers_leaving_is_normal(self):
        with tempfile.TemporaryDirectory() as d:
            old = {f"f{i}": T_TAKEN - (1000 + i) * DAY for i in range(5)}
            prev = self.snap(d, {**old, "x": T_TAKEN - 20 * DAY}, date="2026-11-01")
            new = self.snap(d, {"x": T_TAKEN - 20 * DAY})
            self.assertEqual(snapshot.date_limited(new, prev)[0], "")


class AppImportTests(unittest.TestCase):
    """Context.import_paths refuses them with a plain message and changes nothing."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_home = os.environ.get("SLOWUNFOLLOW_HOME")
        os.environ["SLOWUNFOLLOW_HOME"] = os.path.join(self.tmp.name, "home")

    def tearDown(self):
        if self.old_home is None:
            os.environ.pop("SLOWUNFOLLOW_HOME", None)
        else:
            os.environ["SLOWUNFOLLOW_HOME"] = self.old_home
        self.tmp.cleanup()

    def ctx(self):
        try:
            from slowunfollow.app.context import Context
        except ImportError:
            self.skipTest("PySide6 not installed")
        return Context()

    def test_html_is_refused_and_says_json(self):
        from slowunfollow import store
        ctx = self.ctx()
        snap, msg = ctx.import_paths([html_zip(fx.named(self.tmp.name, "me.account", TAKEN))])
        self.assertIsNone(snap)
        self.assertEqual(ctx.import_problem, "html")
        self.assertIn("JSON", msg)
        self.assertEqual(store.accounts(), [])

    def test_recent_only_lists_ask_first_then_can_be_used(self):
        from slowunfollow import store
        ctx = self.ctx()
        p = fx.make(fx.named(self.tmp.name, "me.account", TAKEN), followers={"a": T_TAKEN - 100 * DAY})
        snap, msg = ctx.import_paths([p])
        self.assertIsNone(snap)
        self.assertEqual(ctx.import_problem, "range_maybe")
        self.assertIn("All time", msg)
        self.assertEqual(store.list_snapshots("me.account"), [])
        snap, msg = ctx.import_paths([p], allow_recent=True)        # "My account is that new: use it"
        self.assertIsNotNone(snap)
        self.assertEqual(ctx.import_problem, "")

    def test_newer_download_for_last_year_is_refused(self):
        from slowunfollow import store
        ctx = self.ctx()
        old = {f"f{i}": T_TAKEN - (1000 + i) * DAY for i in range(12)}
        first = fx.make(fx.named(self.tmp.name, "me.account", "2026-11-01"), followers={**old, "x": T_TAKEN - 20 * DAY})
        self.assertIsNotNone(ctx.import_paths([first])[0])
        newer = fx.make(fx.named(self.tmp.name, "me.account", TAKEN), followers={"x": T_TAKEN - 20 * DAY})
        snap, msg = ctx.import_paths([newer])
        self.assertIsNone(snap)
        self.assertEqual(ctx.import_problem, "range_sure")
        self.assertIn("Nothing was changed", msg)
        self.assertEqual(len(store.list_snapshots("me.account")), 1)


if __name__ == "__main__":
    unittest.main()
