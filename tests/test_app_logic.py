"""Tests for the app-side safety logic: one account per install, truthful Start/Stop, the typed
confirmation before removals, and the crash log / redacted bug report. No window is opened."""

import logging
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fake_export import make, named  # noqa: E402

from slowunfollow import crashlog, engine, rules, store  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        os.environ["SLOWUNFOLLOW_HOME"] = os.path.join(self.dir, "home")
        os.environ["SLOWUNFOLLOW_NO_FSYNC"] = "1"

    def tearDown(self):
        os.environ.pop("SLOWUNFOLLOW_HOME", None)
        self.tmp.cleanup()


class OneAccountTests(Base):
    def test_a_second_account_is_refused(self):
        from slowunfollow.app.context import Context
        ctx = Context()
        a = make(named(self.dir, "first.account", "2026-01-01"), owner="first.account",
                 followers={"x": 1_700_000_000}, following={"x": 1_700_000_000})
        snap, msg = ctx.import_paths([a])
        self.assertIsNotNone(snap, msg)
        newer = make(named(self.dir, "first.account", "2026-02-01"), owner="first.account",
                     followers={"x": 1_700_000_000}, following={"y": 1_700_000_000})
        self.assertIsNotNone(ctx.import_paths([newer])[0])          # a newer export of the same account: fine
        b = make(named(self.dir, "second.account", "2026-01-01"), owner="second.account",
                 followers={"x": 1_700_000_000}, following={"x": 1_700_000_000})
        snap, msg = ctx.import_paths([b])
        self.assertIsNone(snap)
        self.assertIn("one Instagram account per install", msg)
        self.assertIn("@first.account", msg)
        self.assertEqual(ctx.account, "first.account")
        self.assertEqual(store.list_snapshots("second.account"), [])


class RenameTests(Base):
    def test_old_data_folder_is_moved_once_and_never_lost(self):
        old, new = os.path.join(self.dir, "Mutuals"), os.path.join(self.dir, "SlowUnfollow")
        os.makedirs(os.path.join(old, "me.account", "snapshots"))
        with open(os.path.join(old, "me.account", "done.txt"), "w") as fh:
            fh.write("someone   # removed follower\n")
        self.assertEqual(store.migrate_home(old, new), new)
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(os.path.join(new, "me.account", "done.txt")))
        os.makedirs(old)                                            # both exist: the new one wins, nothing moves
        self.assertEqual(store.migrate_home(old, new), new)
        self.assertTrue(os.path.isdir(old))

    def test_old_environment_variables_still_work(self):
        os.environ.pop("SLOWUNFOLLOW_HOME", None)
        os.environ["MUTUALS_HOME"] = os.path.join(self.dir, "legacy")
        try:
            self.assertEqual(store.home(), os.path.join(self.dir, "legacy"))
        finally:
            os.environ.pop("MUTUALS_HOME", None)


class EngineOwnerTests(Base):
    def test_running_account_is_reported_truthfully(self):
        from slowunfollow.app import procs
        with mock.patch.object(engine, "engine_running", return_value=False):
            self.assertIsNone(engine.running_account())
            self.assertFalse(procs.stop_engine("me"))
        engine.claim_owner("someone")
        with mock.patch.object(engine, "engine_running", return_value=True), \
                mock.patch.object(procs, "_spawn") as spawn:
            self.assertEqual(engine.running_account(), "someone")
            state, msg = procs.start_engine("me")
            self.assertEqual(state, "other")
            self.assertIn("@someone", msg)
            self.assertEqual(procs.start_engine("someone")[0], "running")
            spawn.assert_not_called()
            self.assertTrue(procs.stop_engine("me"))                # stops the one that runs...
            self.assertTrue(os.path.exists(store.file_in("someone", "STOP")))
            self.assertFalse(os.path.exists(store.file_in("me", "STOP")))
        engine.release_owner()
        with mock.patch.object(engine, "engine_running", return_value=False), \
                mock.patch.object(procs, "_spawn") as spawn:
            self.assertEqual(procs.start_engine("me")[0], "started")
            spawn.assert_called_once()


class RemovalConfirmTests(unittest.TestCase):
    def test_typed_number_must_match_the_removals(self):
        from slowunfollow.app.pages import removal_check
        acts = [rules.Action("remove", f"f{i}") for i in range(1234)] + [rules.Action("unfollow", "u")]
        self.assertEqual(removal_check(acts, ""), 1234)
        self.assertEqual(removal_check(acts, "1233"), 1234)
        self.assertIsNone(removal_check(acts, "1234"))
        self.assertIsNone(removal_check(acts, " 1,234 "))
        self.assertIsNone(removal_check([rules.Action("unfollow", "u")], ""))   # nothing to confirm


class CrashLogTests(Base):
    def test_uncaught_error_is_logged_and_reported(self):
        import faulthandler
        import threading
        seen = []
        old_hook, old_thread_hook = sys.excepthook, threading.excepthook
        try:
            crashlog.install("app", on_error=lambda summary, path: seen.append((summary, path)))
            try:
                raise ValueError("boom")
            except ValueError:
                sys.excepthook(*sys.exc_info())
        finally:
            sys.excepthook, threading.excepthook = old_hook, old_thread_hook
            faulthandler.disable()
            while crashlog._fatal_files:
                crashlog._fatal_files.pop().close()
            lg = logging.getLogger("slowunfollow.crash.app")
            for h in list(lg.handlers):
                h.close()
                lg.removeHandler(h)
        self.assertEqual(seen[0][0], "ValueError: boom")
        with open(seen[0][1], encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn("Traceback", text)
        self.assertIn("ValueError: boom", text)

    def test_redact_hides_every_username(self):
        names = {"anna.k", "bob_99", "me.account"}
        text = ("12:00 unfollow @someone (since 2020-01-01)\n12:01 skip anna.k (safe list)\n"
                "12:02 self-test with @bob_99: ok\nC:\\Users\\Me\\AppData\\Roaming\\SlowUnfollow\\me.account\\shots")
        out = crashlog.redact(text, names)
        for n in ("someone", "anna.k", "bob_99", "me.account"):
            self.assertNotIn(n, out)
        self.assertIn("unfollow @user", out)
        self.assertIn("self-test with", out)

    def test_bug_report_contains_logs_but_no_usernames(self):
        acc = "me.account"
        store.append_line(store.file_in(acc, "activity.log"), "2026-01-05 10:00:00  INFO  remove @fan0001 -> done")
        store.append_line(store.file_in(acc, "activity.log"), "2026-01-05 10:01:00  INFO  skip fan0002 (safe list)")
        out = crashlog.bug_report(acc, {"fan0001", "fan0002"})
        self.assertIn("activity.log", out)
        self.assertIn("-> done", out)
        for n in ("fan0001", "fan0002", acc):
            self.assertNotIn(n, out)


if __name__ == "__main__":
    unittest.main()
