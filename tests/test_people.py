"""The simple app: people rows in plain words, stars that keep people, the first-run setup, the goal
switch on People, and Start with Windows on by default. Offscreen, demo data, nothing installed."""

import os
import random
import sys
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from isolate import set_home  # noqa: E402
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

from fake_export import T0, DAY, lv, make, named  # noqa: E402

from slowunfollow import engine, rules, store  # noqa: E402
from slowunfollow.app import people_data as pd  # noqa: E402
from slowunfollow.safelist import SafeList  # noqa: E402
from slowunfollow.snapshot import load  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        set_home(self, os.path.join(self.tmp.name, "home"))
        os.environ["SLOWUNFOLLOW_NO_FSYNC"] = "1"

    def tearDown(self):
        self.tmp.cleanup()


class PlainWords(Base):
    def test_done_list_becomes_plain_words(self):
        p = os.path.join(self.tmp.name, "done.txt")
        now = datetime(2026, 11, 27, 14, 0)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("# header\n"
                     "old1   # removed follower 2026-11-21 (old bot)\n"
                     "gone1   # nothing to do (skip_gone) 2026-11-27 13:00\n"
                     "uf1   # unfollowed 2026-11-27 13:30\n"
                     "rm1   # removed follower 2026-11-27 13:55\n"
                     "kp1   # kept (verified)\n"
                     "nf1   # nothing to do (skip_not_following) 2026-11-27 13:10\n"
                     "x1   # nothing to do (something new) 2026-11-27 13:11\n")
        done = pd.read_done(p)
        self.assertEqual([d[1] for d in done], ["Removed", "Account gone", "Unfollowed", "Removed", "Kept",
                                                "Not followed any more", "Skipped"])
        recent = pd.recent_rows(done, 3, now)
        self.assertEqual([r["u"] for r in recent], ["kp1", "rm1", "uf1"])     # newest first, nothing skipped
        self.assertEqual(recent[1]["sub"], "Removed · 5 min ago")
        self.assertEqual(pd.ago(now - timedelta(days=1), now), "yesterday")
        self.assertTrue(all(not r["can_star"] for r in recent))

    def test_people_rows_cover_everyone_with_a_reason(self):
        d = self.tmp.name
        old = load(make(named(d, "me.account", "2026-01-01"), followers={"anna": T0, "fan1": T0, "leaver": T0 + 5 * DAY},
                        following={"anna": T0, "nofb": T0}))
        snap = load(make(named(d, "me.account", "2026-02-01"),
                         followers={"anna": T0, "fan1": T0 + DAY, "cf": T0 + 9 * DAY},
                         following={"anna": T0, "nofb": T0, "star_me": T0},
                         close_friends=lv("cf"), requests_sent=lv("pending1")))
        safe = SafeList()
        safe.add("star_me")
        plan = rules.build_plan(snap, {"preset": "keep-mutuals"}, safe, set())
        rows = {r["u"]: r for r in pd.people_rows(snap, plan, [("done1", "Removed", 1, None)], safe, old)}
        from slowunfollow.app.people_data import live_note, read_done
        # someone the download said doesn't follow back, but the live check found in the Followers list
        import tempfile
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        p = os.path.join(d.name, "done-live.txt")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("friend.x   # kept (mutual now: skip_follows_you) 2026-11-30 10:00\n"
                     "other.y   # kept (25000 followers) 2026-11-30 10:05\n")
        self.assertEqual([(u, pill) for u, pill, _, _ in read_done(p)],
                         [("friend.x", "Follows you now"), ("other.y", "Kept")])
        self.assertEqual(live_note(["followers<30000"]), " · stays if 30,000+ followers (checked first)")
        self.assertEqual(live_note(["not_verified", "followers<5000"]),
                         " · stays if verified or 5,000+ followers (checked first)")
        self.assertEqual(live_note([]), "")
        self.assertEqual((rows["fan1"]["cat"], rows["fan1"]["pill"]), ("remove", "Will remove"))
        self.assertEqual((rows["nofb"]["cat"], rows["nofb"]["pill"]), ("unfollow", "Will unfollow"))
        self.assertEqual(rows["anna"]["sub"], "You follow each other")
        self.assertEqual(rows["cf"]["sub"], "Close friend")
        self.assertTrue(rows["star_me"]["star"])
        self.assertEqual(rows["star_me"]["cat"], "kept")
        self.assertEqual(rows["pending1"]["pill"], "Waiting")
        self.assertIn("Waiting since", rows["pending1"]["sub"])
        self.assertEqual((rows["done1"]["cat"], rows["done1"]["can_star"]), ("done", False))
        self.assertEqual(rows["leaver"]["cat"], "left")
        self.assertEqual(len(rows), len(set(rows)))


class RequestFilters(unittest.TestCase):
    def test_every_filter(self):
        import time
        from slowunfollow.app import requests as req
        from slowunfollow.snapshot import Entry, Snapshot
        now = time.time()
        s = Snapshot()
        s.requests_sent = {"old": Entry("old", int(now - 4 * 365 * DAY)), "new": Entry("new", int(now - 10 * DAY)),
                           "fan": Entry("fan", int(now - 400 * DAY)),
                           "user12345678": Entry("user12345678", int(now - 800 * DAY)),
                           "accepted": Entry("accepted", int(now - 900 * DAY))}
        s.followers = {"fan": Entry("fan", 1)}
        s.following = {"accepted": Entry("accepted", 1)}               # accepted since: not waiting any more
        recs = req.sent_records(s, [("old", "Cancelled", 3, None)], [{"u": "new", "kind": "cancel_request"}])
        state = {r["u"]: r["state"] for r in recs}
        self.assertEqual(state, {"old": "done", "new": "queued", "fan": "waiting", "user12345678": "waiting"})

        def f(**k):
            return sorted(r["u"] for r in req.filter_records(recs, now=now, **k))
        self.assertEqual(f(older_than_days=365), ["fan", "old", "user12345678"])
        self.assertEqual(f(who="follows_you"), ["fan"])
        self.assertEqual(f(who="not_follows_you", bots=True), ["user12345678"])
        self.assertEqual(f(words=["ol"]), ["old"])
        year = datetime.fromtimestamp(now - 400 * DAY).strftime("%Y")
        self.assertIn("fan", f(years=[year]))


class SimpleApp(Base):
    def demo(self):
        from slowunfollow.app import preview
        acc = preview.demo_account(os.environ["SLOWUNFOLLOW_HOME"], random.Random(2))
        os.remove(store.file_in(acc, "queue.json"))       # a fresh install: nothing planned yet
        quiet = mock.patch.object(engine, "running_account", return_value=None)   # not whatever runs on this PC
        quiet.start()
        self.addCleanup(quiet.stop)
        from PySide6 import QtWidgets
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        from slowunfollow.app.context import Context
        return Context(acc)

    def test_setup_writes_the_chosen_goal_and_turns_on_start_with_windows(self):
        from slowunfollow.app import setup as setup_mod
        ctx = self.demo()
        s = setup_mod.Setup(ctx)
        s.show_page("goal")
        s._pick("remove-fans")
        s.show_page("keep")
        keep = next(r for r in s.keep_list.view.model_.rows if r["cat"] == "remove")["u"]
        s._star(keep, True)
        s.show_page("ready")
        with mock.patch.object(setup_mod, "confirm_removals", return_value=True), \
                mock.patch.object(setup_mod.procs, "install_startup") as install, \
                mock.patch.object(setup_mod.procs, "startup_installed", return_value=False), \
                mock.patch.object(setup_mod.procs, "start_engine", return_value=("started", "")) as start:
            s.finish(start=True)
        items = engine.read_queue(ctx.account)
        self.assertTrue(items)
        self.assertEqual({i["kind"] for i in items}, {"remove"})
        self.assertNotIn(keep, {i["u"] for i in items}, "a starred person was queued")
        self.assertIn(keep, SafeList(store.safe_list_path(ctx.account)).all_for())
        install.assert_called_once()
        start.assert_called_once()
        self.assertEqual(ctx.cfg["rules"]["preset"], "remove-fans")
        self.assertTrue(ctx.cfg["accepted_risk"])

    def test_people_star_keeps_and_goal_switch_applies(self):
        from slowunfollow.app import people as people_mod
        ctx = self.demo()
        page = people_mod.PeoplePage(ctx, go=lambda *a: None)
        page.refresh()
        self.assertTrue(page.apply_b.isVisibleTo(page))                        # nothing running yet: Start shows
        first = next(r for r in page.list.view.model_.rows if r["cat"] == "remove")["u"]
        page.star(first, True)
        row = next(r for r in page.list.view.model_.rows if r["u"] == first)
        self.assertEqual((row["cat"], row["star"]), ("kept", True))
        self.assertTrue(page.goal.cards["keep-mutuals"].count.text())          # each goal says how many
        page.goal._pick("unfollow-non-followers")
        page.rebuild()
        with mock.patch.object(people_mod, "ask", return_value="now") as ask, \
                mock.patch.object(people_mod, "ensure_risk_accepted", return_value=True), \
                mock.patch.object(people_mod.procs, "start_engine", return_value=("started", "")):
            page.apply()
        self.assertIn("Start the cleanup?", ask.call_args_list[0].args[1])
        self.assertEqual({i["kind"] for i in engine.read_queue(ctx.account)}, {"unfollow"})
        self.assertFalse(page.changed)
        page.rebuild()
        self.assertFalse(page.apply_b.isVisibleTo(page), "Update shows although nothing changed")
        self.assertIn("running", page.summary.text())
        page.goal._pick("keep-mutuals")                                          # a change: Update shows again
        page.rebuild()
        self.assertTrue(page.apply_b.isVisibleTo(page))
        self.assertEqual(page.apply_b.text(), "Save and update cleanup")
        with mock.patch.object(people_mod, "ask", return_value="now") as ask, \
                mock.patch.object(people_mod, "ensure_risk_accepted", return_value=True), \
                mock.patch.object(people_mod.procs, "start_engine", return_value=("started", "")):
            page.apply()
        title = ask.call_args_list[0].args[1]
        self.assertEqual(title, "Update your cleanup?")
        from PySide6 import QtWidgets
        recap = " ".join(lb.text() for lb in ask.call_args_list[0].kwargs["extra"].findChildren(QtWidgets.QLabel))
        self.assertIn("Before this change:", recap)
        self.assertIsNotNone(ask.call_args_list[0].kwargs.get("number"))     # removals: the number is typed

    def test_filters_show_their_input_only_when_on(self):
        from slowunfollow.app import people as people_mod
        ctx = self.demo()
        page = people_mod.PeoplePage(ctx, go=lambda *a: None)
        page.show()
        page.refresh()
        self.assertFalse(page.new_days.isVisible())
        page.t_new.switch.setChecked(True)
        self.assertTrue(page.new_days.isVisible())
        page.new_days.setValue(45)
        self.assertEqual(page.settings["keep_newer_than_days"], 45)
        page.t_new.switch.setChecked(False)
        self.assertEqual(page.settings["keep_newer_than_days"], 0)
        page.t_years.switch.setChecked(True)
        year = next(iter(page.years.buttons))
        page.years.buttons[year].click()
        self.assertEqual(page.settings["only_years"], [year])
        page.rebuild()
        self.assertTrue(all(r["sub"].endswith(year) for r in page.list.view.model_.rows
                            if r["cat"] in ("remove", "unfollow")))
        page.hide()

    def test_requests_wait_for_the_cleanup_or_switch(self):
        from slowunfollow import workflow
        from slowunfollow.app import requests as req
        ctx = self.demo()
        workflow.set_items(ctx.account, workflow.CLEANUP,
                           rules.build_plan(ctx.snap, {"preset": "keep-mutuals"}).actions, ctx.snap)
        page = req.RequestsPage(ctx, go=lambda *a: None)
        page.refresh()
        page.quick_sent(1095)                                                    # waiting more than 3 years
        shown = page.shown()
        self.assertTrue(shown)
        starred = shown[0]
        page.star(starred, True)
        shown = page.shown()
        self.assertNotIn(starred, shown)
        with mock.patch.object(req, "ensure_risk_accepted", return_value=True), \
                mock.patch.object(req.procs, "start_engine", return_value=("started", "")):
            with mock.patch.object(req, "ask", return_value="after") as ask:     # run after the cleanup
                page.cancel_shown()
            self.assertIn("The cleanup is running", ask.call_args_list[0].args[2])
            self.assertEqual(workflow.active(ctx.account), workflow.CLEANUP)
            self.assertEqual({i["kind"] for i in engine.read_queue(ctx.account)}, {"remove", "unfollow"})
            waiting = [i["u"] for i in workflow.items(ctx.account, workflow.REQUESTS)]
            self.assertEqual(sorted(waiting), sorted(shown))
            with mock.patch.object(req, "ask", return_value="yes"):
                page.stop_cancelling()
            self.assertFalse(workflow.items(ctx.account, workflow.REQUESTS))
            page.set_view("received")
            page.quick_received("you_follow", None)
            self.assertTrue(set(page.shown()) <= set(ctx.snap.following))
            page.quick_received(None, None)
            with mock.patch.object(req, "ask", return_value="now"):              # switch now
                page.answer_shown(False)
            self.assertEqual(workflow.active(ctx.account), workflow.REQUESTS)
            self.assertEqual({i["kind"] for i in engine.read_queue(ctx.account)}, {"decline_request"})
            self.assertTrue(workflow.items(ctx.account, workflow.CLEANUP), "the cleanup lost its place")

    def test_home_shows_the_running_workflow_and_the_sent_requests(self):
        from slowunfollow import workflow
        from slowunfollow.app import home as home_mod
        ctx = self.demo()
        pending = pd.pending_requests(ctx.snap)
        self.assertGreater(len(pending), 0)
        self.assertEqual(pd.waiting(datetime(2016, 3, 1).timestamp(), datetime(2026, 11, 27)),
                         "Waiting since Mar 2016 · 10 years")
        workflow.set_items(ctx.account, workflow.CLEANUP,
                           rules.build_plan(ctx.snap, {"preset": "keep-mutuals"}).actions, ctx.snap)
        went = []
        page = home_mod.HomePage(ctx, go=lambda *a: went.append(a))
        page.refresh()
        self.assertEqual(page.req_count.text(), f"{len(pending):,}")
        self.assertIn("you sent, still waiting", page.req_title.text())
        self.assertIn("no screen for this list", page.req_text.text())
        self.assertIn("Now: <b>Cleanup</b>", page.wf_line.text())
        page.cancel_requests()
        self.assertEqual(went, [("requests", "cancel_all")])
        workflow.set_items(ctx.account, workflow.REQUESTS,
                           [{"u": pending[0][0], "kind": "cancel_request"}], ctx.snap)
        page.refresh()
        self.assertIn("Waiting: Requests (1)", page.wf_line.text())
        self.assertIn("start when the cleanup is done", page.req_text.text())
        with mock.patch.object(home_mod, "ask", return_value="yes"), \
                mock.patch.object(home_mod.procs, "start_engine", return_value=("started", "")):
            page.switch_workflow()
        self.assertEqual(workflow.active(ctx.account), workflow.REQUESTS)

    def test_start_with_windows_is_on_by_default_once(self):
        from slowunfollow.app import main
        ctx = self.demo()
        with mock.patch.object(main.procs, "install_startup") as install, \
                mock.patch.object(main.procs, "startup_installed", return_value=False):
            main._start_with_windows_by_default(ctx)
            main._start_with_windows_by_default(ctx)          # the user turned it off since: stays off
        install.assert_called_once()

    def test_an_engine_from_another_data_folder_is_said_before_anything_is_queued(self):
        # a running engine that doesn't say whose it is ('?') runs from another data folder: the page
        # must say so up front, not save a list that never starts
        from slowunfollow import workflow
        from slowunfollow.app import people as people_mod
        from slowunfollow.app import requests as req_mod
        ctx = self.demo()
        page = people_mod.PeoplePage(ctx, go=lambda *a: None)
        page.refresh()
        with mock.patch.object(engine, "running_account", return_value="?"), \
                mock.patch.object(people_mod, "ensure_risk_accepted", return_value=True), \
                mock.patch.object(people_mod, "ask") as ask, \
                mock.patch.object(people_mod.QtWidgets.QMessageBox, "warning") as warn:
            page.apply()
        ask.assert_not_called()
        self.assertIn("another SlowUnfollow data folder", warn.call_args.args[2])
        self.assertEqual(engine.read_queue(ctx.account), [])

        rpage = req_mod.RequestsPage(ctx, go=lambda *a: None)
        item = rules.Action("cancel_request", "someone", reason="chosen on Requests").to_item()
        with mock.patch.object(engine, "running_account", return_value="?"), \
                mock.patch.object(req_mod, "ask") as ask:
            self.assertFalse(rpage._queue("Cancel 1 follow request?", "", [item], {"cancel_request"},
                                          "Cancel", "x", 3))
        self.assertEqual(ask.call_count, 1)
        self.assertEqual(ask.call_args.args[1], "Another cleanup is running")
        self.assertIn("another SlowUnfollow data folder", ask.call_args.args[2])
        self.assertEqual(workflow.items(ctx.account, workflow.REQUESTS), [])

    def test_setup_says_when_the_cleanup_cannot_start_yet(self):
        from slowunfollow.app import setup as setup_mod
        ctx = self.demo()
        s = setup_mod.Setup(ctx)
        s.show_page("goal")
        s._pick("remove-fans")
        s.show_page("ready")
        with mock.patch.object(setup_mod, "confirm_removals", return_value=True), \
                mock.patch.object(setup_mod.procs, "install_startup"), \
                mock.patch.object(setup_mod.procs, "startup_installed", return_value=True), \
                mock.patch.object(setup_mod.procs, "start_engine", return_value=("other", "stop that one first")), \
                mock.patch.object(setup_mod.QtWidgets.QMessageBox, "warning") as warn:
            s.finish(start=True)
        self.assertEqual(warn.call_args.args[2], "stop that one first")
        self.assertTrue(engine.read_queue(ctx.account), "the chosen list is kept for when it can start")


if __name__ == "__main__":
    unittest.main()
