"""P0: the engine never acts on the account when it shouldn't. Pretend Instagram + simulated clock.

Claims checked (README "How it stays safe", engine.py's docstring, Settings → Test mode):
- Test mode looks everything up and clicks nothing, for as long as it runs
- the keep list is re-read before every action, even mid-cleanup ("Your keep list wins, always")
- every browser session is checked first: right account, Instagram in English; otherwise no click
- two checks must agree: the download says the account qualifies, and a live check right before
  the action agrees; a follower is removed only when the live check says you don't follow them
- each action is recorded before the click (it survives the PC switching off)
"""

import json
import unittest

from ._base import DAY, HOUR, ME, FakeInstagram, QAEngineBase, item, read, store


class RecordingInstagram(FakeInstagram):
    """FakeInstagram that also notes, at the moment of every click, what the account looked like
    and what the engine had written to state.json just before it."""

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.at_click = []            # (kind, user, follows_me, i_follow, pending on disk)
        self.calls = []               # (method, user, dry, everyone)

    def _click(self, kind, u):
        st = store.read_json(store.file_in(ME, "state.json"), {}) or {}
        self.at_click.append((kind, u, u in self.followers, u in self.following, st.get("pending")))
        return super()._click(kind, u)

    def unfollow(self, u, dry):
        self.calls.append(("unfollow", u, dry, False))
        return super().unfollow(u, dry)

    def unfollow_everyone(self, u, dry):
        self.calls.append(("unfollow_everyone", u, dry, True))
        return super().unfollow_everyone(u, dry)

    def remove(self, u, dry, everyone=False):
        self.calls.append(("remove", u, dry, everyone))
        return super().remove(u, dry, everyone)


# ------------------------------------------------------------------------------------------ test mode

class TestModeTests(QAEngineBase):
    def test_a_week_of_test_mode_clicks_nothing_and_changes_nothing(self):
        self.settings({"dry_run": True})
        self.ig = self.make_ig(RecordingInstagram)
        self.ig.requested = {f"req{i}" for i in range(40)}
        self.ig.received = {f"asker{i}" for i in range(10)}
        before = self.lists()
        self.queue([item(u, "remove") for u in self.fans] + [item(u, "unfollow") for u in self.nfb] +
                   [item(f"req{i}", "cancel_request") for i in range(40)] +
                   [item(f"asker{i}", "accept_request") for i in range(5)] +
                   [item(f"asker{i}", "decline_request") for i in range(5, 10)] +
                   [item("mutual0", "remove", even_mutual=True), item("mutual1", "unfollow", even_mutual=True)])
        eng = self.make()
        self.run_for(eng, 7 * DAY)
        self.assertEqual(self.ig.clicks, [], "Test mode clicked")
        self.assertEqual(self.lists(), before, "Test mode changed the account")
        dry = sum(v for k, v in eng.st["total"].items() if k.startswith("dry_"))
        self.assertGreater(dry, 600, "Test mode didn't look much up in a week")
        self.assertTrue(all(c[2] for c in self.ig.calls), "an action was called without dry=True")
        self.assertEqual(read(store.file_in(ME, "done.txt")).count("removed"), 0)
        self.assertNotIn("pending", eng.st, "a pending click was recorded in Test mode")
        for line in read(store.file_in(ME, "days.log")).splitlines():  # the limits apply to look-ups too
            if line.startswith("window"):
                self.assertLessEqual(int(line.split("actions=")[1].split()[0]), 200)

    def test_switching_test_mode_off_starts_the_real_cleanup(self):
        """README: 'start with Test mode, which looks everything up and clicks nothing'. Turning it
        off afterwards should run the real cleanup of the same list."""
        self.settings({"dry_run": True})
        self.queue([item(u, "remove") for u in self.fans[:30]])
        eng = self.make()
        self.run_for(eng, DAY)                         # Test mode works through all 30
        self.assertEqual(self.ig.clicks, [])
        self.assertIn("SlowUnfollow: Test mode finished", [t for t, _, _ in eng.notify.sent])
        self.assertNotIn("SlowUnfollow: all done", [t for t, _, _ in eng.notify.sent])
        self.settings({"dry_run": False})              # Settings → Test mode off (the app only saves this)
        self.run_for(eng, 2 * DAY)
        self.assertEqual(sorted(self.clicked()), sorted(self.fans[:30]), "the real cleanup didn't run the list")
        self.assertIn("SlowUnfollow: all done", [t for t, _, _ in eng.notify.sent])

    def test_test_mode_switched_off_while_the_engine_was_stopped(self):
        """The same, when the engine process starts again (PC restarted) after the switch."""
        self.settings({"dry_run": True})
        self.queue([item(u, "remove") for u in self.fans[:10]])
        eng = self.make()
        self.run_for(eng, DAY)
        eng.st.save(force_queue=True)
        self.settings({"dry_run": False})
        self.clock.sleep(HOUR)
        self.run_for(self.make(), 2 * DAY)                # a new engine process
        self.assertEqual(sorted(self.clicked()), sorted(self.fans[:10]))

    def test_switching_test_mode_on_mid_cleanup_never_repeats_what_was_done(self):
        self.queue([item(u, "remove") for u in self.fans[:30]])
        eng = self.make()
        self.run_until(eng, lambda: len(self.ig.clicks) >= 5)
        done = set(self.clicked())
        self.settings({"dry_run": True})
        self.run_for(eng, DAY)
        self.settings({"dry_run": False})
        self.run_for(eng, 2 * DAY)
        clicked = self.clicked()
        self.assertEqual(len(clicked), len(set(clicked)), "someone was removed twice")
        self.assertEqual(set(clicked), set(self.fans[:30]))
        self.assertTrue(done <= set(clicked))


# ------------------------------------------------------------------------------------------ keep list

class KeepListMidRunTests(QAEngineBase):
    def test_starring_the_next_person_mid_run_skips_them_at_the_next_step(self):
        self.queue([item(u, "remove") for u in self.fans[:30]])
        eng = self.make()
        self.run_until(eng, lambda: len(self.ig.clicks) >= 3)
        nxt = eng.st["queue"][0]["u"]
        safe = self.safe()
        safe.add(f"  @{nxt.upper()} ")                 # typed by hand: '@', capitals, spaces
        safe.save()
        n = len(self.ig.clicks)
        self.run_until(eng, lambda: len(self.ig.clicks) > n)
        self.assertNotIn(nxt, self.clicked())
        self.assertTrue(any(f"skip {nxt}" in str(m) for m in self.logs))
        self.queue([item(u, "remove") for u in self.fans[:30]])   # a new list with them in it again
        self.run_for(eng, DAY)
        self.assertNotIn(nxt, self.clicked())

    def test_keep_lists_per_feature_protect_only_that_feature(self):
        self.ig.received = {"asker1", "asker2"}
        safe = self.safe()
        safe.add("fan0001", feature="remove")          # never removed
        safe.add("fan0002", feature="unfollow")        # only safe from unfollowing: may be removed
        safe.add("nfb001", feature="remove")           # only safe from removing: may be unfollowed
        safe.add("asker1", feature="requests_received")
        safe.save()
        self.queue([item("fan0001", "remove"), item("fan0002", "remove"), item("nfb001", "unfollow"),
                    item("asker1", "accept_request"), item("asker2", "decline_request")])
        self.run_for(self.make(), DAY)
        self.assertEqual(sorted(self.clicked()), ["asker2", "fan0002", "nfb001"])

    def test_a_damaged_keep_list_stops_every_action(self):
        """If safe_list.json can't be read, nobody may be treated as unprotected."""
        self.queue([item(u, "remove") for u in self.fans[:40]])
        eng = self.make()
        self.run_until(eng, lambda: len(self.ig.clicks) >= 2)
        with open(store.safe_list_path(ME), "w", encoding="utf-8") as fh:
            fh.write('{"global": {"fan0010": []')     # cut off mid-write
        n = len(self.ig.clicks)
        end = self.clock() + 6 * HOUR

        def sleep(s):                                  # the real loop, ended by a STOP file
            self.clock.sleep(s)
            if self.clock() >= end:
                open(store.file_in(ME, "STOP"), "w").close()
        eng._sleep = sleep
        eng.loop()
        self.assertEqual(len(self.ig.clicks), n, "acted while the keep list was unreadable")
        self.assertGreater(eng.st["total"].get("errors", 0), 0)


# ------------------------------------------------------------------------------------------ session check

class SessionCheckTests(QAEngineBase):
    def _no_clicks_and_waits(self, setup, expect, hours=6):
        setup(self.ig)
        self.queue([item(u, "remove") for u in self.fans[:20]] + [item(u, "unfollow") for u in self.nfb[:20]])
        eng = self.make()
        self.run_for(eng, hours * HOUR)
        self.assertEqual(self.ig.clicks, [])
        return eng

    def test_other_languages_stop_before_any_click(self):
        for lang in ("fr", "fr-fr", "ar", "es-419", "de", "pt-br", "zh-hans"):
            with self.subTest(lang=lang):
                self.setUp()
                eng = self._no_clicks_and_waits(lambda ig: setattr(ig, "lang", lang), "language")
                self.assertEqual(eng.st["needs_human"], "language")
                self.assertEqual(eng.st["status"], "waiting for you: language")
                self.assertTrue(any(lvl == "urgent" for _, _, lvl in eng.notify.sent))

    def test_english_variants_and_an_unknown_language_go_on(self):
        for lang in ("en", "en-us", "en-gb", ""):        # '' = the page doesn't say: the button checks still fail safe
            with self.subTest(lang=lang):
                self.setUp()
                self.ig.lang = lang
                self.queue([item(u, "remove") for u in self.fans[:5]])
                self.run_for(self.make(), 4 * HOUR)
                self.assertEqual(len(self.ig.clicks), 5)

    def test_wrong_account_signed_out_and_security_check_never_click(self):
        class Challenged(FakeInstagram):
            def session_check(self):
                self.session_checks += 1
                return "challenge"
        cases = [("other_account", lambda ig: setattr(ig, "user", "someone.else")),
                 ("login", lambda ig: setattr(ig, "signed_in", False))]
        for want, setup in cases:
            with self.subTest(want=want):
                self.setUp()
                eng = self._no_clicks_and_waits(setup, want)
                self.assertEqual(eng.st["needs_human"], want)
        self.setUp()
        self.ig = self.make_ig(Challenged)
        eng = self._no_clicks_and_waits(lambda ig: None, "challenge", hours=24)
        self.assertEqual(eng.st["needs_human"], "challenge")
        self.assertGreater(self.ig.session_checks, 1, "it should look again every few minutes")

    def test_a_block_seen_at_the_session_check_pauses_48_h(self):
        class Blocked(FakeInstagram):
            def session_check(self):
                return "block"
        self.ig = self.make_ig(Blocked)
        self.queue([item(u, "remove") for u in self.fans[:20]])
        eng = self.make()
        self.run_for(eng, 47 * HOUR)
        self.assertEqual(self.ig.clicks, [])
        self.assertGreater(eng.st["paused_until"], self.clock())
        self.assertEqual(eng.st["total"].get("blocks"), 1)

    def test_switching_account_while_the_browser_is_closed_is_caught_at_the_next_start(self):
        self.queue([item(u, "remove") for u in self.fans[:200]])
        eng = self.make()
        self.run_until(eng, lambda: len(self.ig.clicks) >= 5)
        self.run_until(eng, lambda: self.ig.d is None, limit=3 * DAY)   # a long break: the browser closes
        self.ig.user = "someone.else"
        n = len(self.ig.clicks)
        self.run_for(eng, DAY)
        self.assertEqual(len(self.ig.clicks), n)
        self.assertEqual(eng.st["needs_human"], "other_account")


# ------------------------------------------------------------------------------------------ live check

class LiveCheckTests(QAEngineBase):
    def setUp(self):
        super().setUp()
        self.ig = self.make_ig(RecordingInstagram)

    def test_only_accounts_the_live_check_agrees_on_are_touched(self):
        ig = self.ig
        followed_back = self.nfb[:10]                  # follow you now: must not be unfollowed
        ig.followers.update(followed_back)
        you_unfollowed = self.nfb[10:20]               # you unfollowed them by hand since
        ig.following.difference_update(you_unfollowed)
        you_followed = self.fans[:10]                  # you followed them since: must not be removed
        ig.following.update(you_followed)
        they_left = self.fans[10:20]                   # stopped following you since
        ig.followers.difference_update(they_left)
        self.queue([item(u, "remove") for u in self.fans[:60]] + [item(u, "unfollow") for u in self.nfb[:60]] +
                   [item("mutual0", "remove"), item("mutual1", "unfollow")])   # never in a real plan
        self.run_for(self.make(), 2 * DAY)

        touched = set(self.clicked())
        for u in followed_back + you_unfollowed + you_followed + they_left + ["mutual0", "mutual1"]:
            self.assertNotIn(u, touched)
        self.assertEqual(touched, set(self.fans[20:60]) | set(self.nfb[20:60]))
        for kind, u, follows_me, i_follow, _ in ig.at_click:
            if kind == "remove":
                self.assertTrue(follows_me and not i_follow, u)
            else:
                self.assertTrue(i_follow and not follows_me, u)
        self.assertFalse(any(c[3] for c in ig.calls), "a plain removal was sent as 'remove everyone'")
        done = read(store.file_in(ME, "done.txt"))
        for u in followed_back + you_followed:
            self.assertRegex(done, rf"{u}\s+# kept \(mutual now")
        for u in you_unfollowed + they_left:
            self.assertRegex(done, rf"{u}\s+# nothing to do")
        live = read(store.file_in(ME, "live_mutuals.txt"))
        self.assertEqual(sorted(line.split()[0] for line in live.splitlines()),
                         sorted(followed_back + you_followed + ["mutual0", "mutual1"]))

    def test_remove_everyone_is_the_only_way_a_followed_follower_is_removed(self):
        self.queue([item("mutual2", "remove", even_mutual=True), item("mutual3", "remove")])
        self.run_for(self.make(), DAY)
        self.assertEqual(self.clicked(), ["mutual2"])
        self.assertIn(("remove", "mutual2", False, True), self.ig.calls)

    def test_a_live_check_that_cannot_tell_never_clicks(self):
        class Unsure(RecordingInstagram):
            def remove(self, u, dry, everyone=False):
                return "unknown" if u == "fan0003" else super().remove(u, dry, everyone)
        self.ig = self.make_ig(Unsure)
        self.queue([item(u, "remove") for u in self.fans[:6]])
        eng = self.make()
        self.run_for(eng, 2 * DAY)
        self.assertNotIn("fan0003", self.clicked())
        self.assertIn("fan0003", read(store.file_in(ME, "gave_up.txt")))
        self.assertNotIn("fan0003", store.read_names(store.file_in(ME, "done.txt")),
                         "an account that was never checked must not count as done")

    def test_famous_check_without_a_follower_count_never_guesses(self):
        class NoCount(RecordingInstagram):
            def profile(self, u):
                return {"buttons": [], "verified": False, "followers": None, "private": False}
        self.ig = self.make_ig(NoCount)
        self.queue([item("fan0001", "remove", live=["followers<5000"])])
        self.run_for(self.make(), 2 * DAY)
        self.assertEqual(self.ig.clicks, [])


# ------------------------------------------------------------------------------------------ crash safety

class RecordedBeforeTheClickTests(QAEngineBase):
    def test_every_click_has_a_pending_record_on_disk_first(self):
        self.ig = self.make_ig(RecordingInstagram)
        self.ig.requested = {"req1"}
        self.queue([item(u, "remove") for u in self.fans[:15]] + [item(u, "unfollow") for u in self.nfb[:15]] +
                   [item("req1", "cancel_request")])
        eng = self.make()
        self.run_for(eng, DAY)
        self.assertEqual(len(self.ig.at_click), 31)
        for kind, u, _, _, pending in self.ig.at_click:
            self.assertIsNotNone(pending, f"no pending record before clicking {u}")
            self.assertEqual(pending["u"], u)
        self.assertNotIn("pending", json.loads(read(store.file_in(ME, "state.json"))))


if __name__ == "__main__":
    unittest.main()
