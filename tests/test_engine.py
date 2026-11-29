"""Engine tests on a simulated clock and a pretend Instagram (no browser, no network)."""

import os
import random
import sys
import tempfile
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from isolate import set_home  # noqa: E402

from fake_instagram import Clock, FakeInstagram  # noqa: E402

from slowunfollow import config, engine, store  # noqa: E402
from slowunfollow.notify import SilentNotifier  # noqa: E402
from slowunfollow.pace import DAY, HOUR  # noqa: E402
from slowunfollow.safelist import SafeList  # noqa: E402

ME = "me.account"
START = datetime(2026, 1, 5, 7, 0).timestamp()       # a Monday, 07:00 local


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def item(u, kind, **kw):
    d = {"u": u, "kind": kind, "since": "", "reason": "", "live": [], "even_mutual": False, "tries": 0}
    d.update(kw)
    return d


class EngineBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        set_home(self, self.tmp.name)
        os.environ["SLOWUNFOLLOW_NO_FSYNC"] = "1"
        self.clock = Clock(START)
        self.mutuals = [f"mutual{i}" for i in range(20)]
        self.fans = [f"fan{i:04d}" for i in range(1500)]
        self.nfb = [f"nfb{i:03d}" for i in range(300)]
        self.ig = FakeInstagram(ME, self.mutuals + self.fans, self.mutuals + self.nfb, clock=self.clock)
        self.settings({"notify": {"windows": False, "discord_webhook": ""}})

    def tearDown(self):
        self.tmp.cleanup()

    def settings(self, extra):
        cfg = config.load(ME)
        cfg.update(extra)
        config.save(ME, cfg)

    def queue(self, items):
        engine.write_queue(ME, items, self.mutuals)
        os.utime(store.file_in(ME, "queue.json"), (self.clock(), self.clock()))

    def make(self, seed=1):
        self.logs = []
        return engine.Engine(ME, driver=self.ig, clock=self.clock, sleep=self.clock.sleep,
                             rng=random.Random(seed), notifier=SilentNotifier({}, self.logs.append),
                             log=self.logs.append)

    def run_for(self, eng, seconds):
        end = self.clock() + seconds
        while self.clock() < end:
            s = eng.step()
            if s is None:
                return
            self.clock.sleep(max(1, min(s, 60)))


class LimitsTests(EngineBase):
    def test_three_days_respect_every_limit(self):
        self.queue([item(u, "remove") for u in self.fans] + [item(u, "unfollow") for u in self.nfb])
        eng = self.make()
        self.run_for(eng, 3 * DAY)
        clicks = [t for t, _, _ in self.ig.clicks]
        self.assertGreater(len(clicks), 300)                       # it does real work...
        for t in clicks:                                           # ...never more than 50 in any hour
            self.assertLessEqual(sum(t <= x < t + HOUR for x in clicks), 50)
        for line in read(store.file_in(ME, "days.log")).splitlines():
            n = int(line.split("actions=")[1].split()[0])
            self.assertLessEqual(n, 200)                           # ...nor 200 in a 24 h window
        for t in clicks:                                           # only inside active hours (08:00-23:30)
            h = datetime.fromtimestamp(t)
            self.assertTrue(h.hour >= 8 and (h.hour, h.minute) <= (23, 30), h)
        touched = {u for _, _, u in self.ig.clicks}
        self.assertFalse(touched & set(self.mutuals))              # mutuals never touched
        done = store.read_names(store.file_in(ME, "done.txt"))
        self.assertTrue(touched <= done)

    def test_gaps_are_irregular(self):
        self.queue([item(u, "remove") for u in self.fans[:200]])
        eng = self.make()
        self.run_for(eng, DAY)
        ts = [t for t, _, _ in self.ig.clicks]
        gaps = [b - a for a, b in zip(ts, ts[1:])]
        self.assertGreater(len(set(round(g) for g in gaps)), len(gaps) * 0.6)   # rarely the same gap twice
        self.assertGreater(max(gaps), 15 * 60)                     # breaks happen
        self.assertGreater(min(gaps), 20)


class SafetyTests(EngineBase):
    def test_safe_list_added_while_running(self):
        self.queue([item(u, "remove") for u in self.fans[:30]])
        eng = self.make()
        self.run_for(eng, 2 * HOUR)
        safe = SafeList(store.safe_list_path(ME))
        rest = [u for u in self.fans[:30] if u not in {x for _, _, x in self.ig.clicks}]
        safe.add_many(rest)
        safe.save()
        before = len(self.ig.clicks)
        self.run_for(eng, DAY)
        self.assertEqual(len(self.ig.clicks), before)

    def test_live_mutual_is_skipped(self):
        self.ig.followers.add("nfb000")                            # followed back since the export
        self.queue([item("nfb000", "unfollow")])
        self.run_for(self.make(), 3 * HOUR)
        self.assertEqual(self.ig.clicks, [])
        self.assertIn("nfb000", read(store.file_in(ME, "live_mutuals.txt")))

    def test_pending_action_counts_after_crash(self):
        st = store.file_in(ME, "state.json")
        store.write_json(st, {"pending": {"u": "fan0001", "kind": "remove", "at": self.clock() - 30}})
        eng = self.make()
        self.assertEqual(eng.st["total"].get("unconfirmed"), 1)
        self.assertEqual(len(eng.st["actions"]), 1)

    def test_lost_state_pauses_a_day(self):
        p = store.file_in(ME, "state.json")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        for f in (p, p + ".bak"):
            with open(f, "w") as fh:
                fh.write("{broken")
        eng = self.make()
        self.assertGreater(eng.st["paused_until"], self.clock() + 23 * HOUR)

    def test_block_pauses_and_slows_down(self):
        self.ig.block_on_click = 5
        self.queue([item(u, "remove") for u in self.fans[:100]])
        eng = self.make()
        self.run_for(eng, DAY)
        self.assertEqual(len(self.ig.clicks), 5)
        self.assertGreater(eng.st["paused_until"], self.clock())
        self.assertGreater(eng.st["slow_until"], eng.st["paused_until"])
        self.ig.block_on_click = None
        self.run_for(eng, 2 * DAY)                                 # after the 48 h pause: half speed
        self.assertEqual(eng.pacer.slowdown(), 0.5)
        self.assertGreater(len(self.ig.clicks), 5)

    def test_two_clicks_without_effect_is_a_block(self):
        self.ig.no_effect = {"fan0000", "fan0001"}
        self.queue([item(u, "remove") for u in self.fans[:10]])
        eng = self.make()
        self.run_for(eng, 3 * HOUR)
        self.assertEqual(eng.st["total"].get("blocks"), 1)
        self.assertEqual(eng.st["total"].get("unconfirmed"), 2)

    def test_signed_out_waits_for_the_user(self):
        self.queue([item(u, "remove") for u in self.fans[:50]])
        eng = self.make()
        self.run_for(eng, 2 * HOUR)
        n = len(self.ig.clicks)
        self.ig.signed_in = False
        self.run_for(eng, 2 * HOUR)
        self.assertEqual(eng.st["needs_human"], "login")
        self.assertEqual(len(self.ig.clicks), n)
        self.ig.signed_in = True
        self.run_for(eng, 2 * HOUR)
        self.assertIsNone(eng.st["needs_human"])
        self.assertGreater(len(self.ig.clicks), n)

    def test_wrong_account_is_never_acted_on(self):
        self.ig.user = "someone.else"                               # browser signed in as another account
        self.queue([item(u, "unfollow") for u in self.nfb[:20]])
        eng = self.make()
        self.run_for(eng, 3 * HOUR)
        self.assertEqual(self.ig.clicks, [])
        self.assertEqual(eng.st["needs_human"], "other_account")
        self.ig.user = ME                                           # the user signs in again as themselves
        self.run_for(eng, 3 * HOUR)
        self.assertIsNone(eng.st["needs_human"])
        self.assertGreater(len(self.ig.clicks), 0)

    def test_non_english_instagram_stops_with_a_clear_reason(self):
        self.ig.lang = "fr"
        self.queue([item(u, "remove") for u in self.fans[:20]])
        eng = self.make()
        self.run_for(eng, 3 * HOUR)
        self.assertEqual(self.ig.clicks, [])
        self.assertEqual(eng.st["needs_human"], "language")
        self.assertTrue(any("language (fr)" in m and "English" in m for _, m, _ in eng.notify.sent))
        self.ig.lang = "en-gb"                                      # switched to English
        self.run_for(eng, 3 * HOUR)
        self.assertIsNone(eng.st["needs_human"])
        self.assertGreater(len(self.ig.clicks), 0)

    def test_every_new_browser_session_is_checked(self):
        self.queue([item(u, "remove") for u in self.fans[:50]])
        eng = self.make()
        self.run_for(eng, 2 * HOUR)
        first = self.ig.session_checks
        self.assertGreaterEqual(first, 1)
        self.clock.sleep(5 * HOUR)                                  # PC off: the browser is closed
        self.ig.user = "someone.else"
        n = len(self.ig.clicks)
        self.run_for(eng, 2 * HOUR)
        self.assertGreater(self.ig.session_checks, first)
        self.assertEqual(len(self.ig.clicks), n)

    def test_self_test_catches_undone_removal(self):
        self.settings({"sanity_check_every_actions": 1})      # self-test before every action
        self.queue([item(u, "remove") for u in self.fans[:60]])
        eng = self.make()
        self.run_for(eng, 4 * HOUR)
        first = self.ig.clicks[0][2]
        self.ig.followers.add(eng.st["last_done"]["followers"]["u"])  # Instagram puts it back
        self.run_for(eng, 2 * HOUR)
        self.assertTrue(any("back in your followers" in str(l) for l in self.logs), first)

    def test_offline_gap_waits_before_acting(self):
        self.queue([item(u, "remove") for u in self.fans[:50]])
        eng = self.make()
        self.run_for(eng, 2 * HOUR)
        self.clock.sleep(5 * HOUR)                                  # PC off
        n = len(self.ig.clicks)
        eng.step()
        self.assertGreater(eng.st["next_action_at"], self.clock() + 110)
        self.assertEqual(len(self.ig.clicks), n)


class FeatureTests(EngineBase):
    def test_famous_accounts_are_kept_by_live_check(self):
        self.ig.verified = {"fan0001"}
        self.ig.counts = {"fan0002": 250_000}
        live = ["not_verified", "followers<5000"]
        self.queue([item(u, "remove", live=live) for u in ("fan0001", "fan0002", "fan0003")])
        self.run_for(self.make(), 3 * HOUR)
        self.assertEqual([u for _, _, u in self.ig.clicks], ["fan0003"])
        kept = read(store.file_in(ME, "kept_live.txt"))
        self.assertIn("fan0001   # verified", kept)
        self.assertIn("fan0002   # 250000 followers", kept)

    def test_cancel_requests(self):
        self.ig.requested = {"r1", "r2"}
        self.ig.following.add("r3")                                 # accepted since the export
        self.queue([item(u, "cancel_request") for u in ("r1", "r2", "r3", "r4")])
        eng = self.make()
        self.run_for(eng, 3 * HOUR)
        self.assertEqual({u for _, _, u in self.ig.clicks}, {"r1", "r2"})
        self.assertEqual(eng.st["total"].get("cancelled"), 2)
        self.assertIn("r3", self.ig.following)

    def test_fresh_start_can_touch_mutuals(self):
        self.queue([item("mutual0", "remove", even_mutual=True), item("mutual1", "unfollow", even_mutual=True)])
        self.run_for(self.make(), 3 * HOUR)
        self.assertNotIn("mutual0", self.ig.followers)
        self.assertNotIn("mutual1", self.ig.following)

    def test_the_removed_test_mode_setting_is_ignored(self):
        self.settings({"dry_run": True})                # left in settings.json by 0.1.0
        self.queue([item(u, "remove") for u in self.fans[:20]])
        eng = self.make()
        self.run_for(eng, 8 * HOUR)
        self.assertEqual(len(self.ig.clicks), 20)
        self.assertNotIn("dry_run", eng.cfg)

    def test_new_queue_replaces_old_and_done_is_never_repeated(self):
        self.queue([item(u, "remove") for u in self.fans[:10]])
        eng = self.make()
        self.run_for(eng, 2 * HOUR)
        done_before = {u for _, _, u in self.ig.clicks}
        self.clock.sleep(5)
        self.queue([item(u, "remove") for u in self.fans[:15]])
        self.run_for(eng, 4 * HOUR)
        counts = {}
        for _, _, u in self.ig.clicks:
            counts[u] = counts.get(u, 0) + 1
        self.assertTrue(all(v == 1 for v in counts.values()))
        self.assertTrue(done_before < set(counts))

    def test_new_list_keeps_failed_accounts_at_the_end(self):
        self.ig.no_effect = {"fan0000"}                            # its click has no visible effect
        self.queue([item(u, "remove") for u in self.fans[:6]])
        eng = self.make()
        self.run_for(eng, 2 * HOUR)
        self.assertEqual(eng.st["queue"][-1]["u"], "fan0000")
        self.assertEqual(eng.st["queue"][-1]["tries"], 1)
        self.ig.no_effect = set()
        self.clock.sleep(5)
        self.queue([item(u, "remove") for u in self.fans[:12]])   # the user starts a new list
        eng.step()
        q = eng.st["queue"]
        self.assertEqual((q[-1]["u"], q[-1]["tries"]), ("fan0000", 1))
        self.assertNotEqual(q[0]["u"], "fan0000")

    def test_pause_file_and_stop(self):
        self.queue([item(u, "remove") for u in self.fans[:50]])
        eng = self.make()
        open(store.file_in(ME, "PAUSE"), "w").close()
        self.run_for(eng, 3 * HOUR)
        self.assertEqual(self.ig.clicks, [])
        self.assertEqual(eng.st["status"], "paused by you")
        os.remove(store.file_in(ME, "PAUSE"))
        open(store.file_in(ME, "STOP"), "w").close()
        self.assertIsNone(eng.step())


if __name__ == "__main__":
    unittest.main()
