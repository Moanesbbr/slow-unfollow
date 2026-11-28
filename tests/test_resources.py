"""Budgets that keep SlowUnfollow unnoticeable while it runs, measured on a demo account the size of
a big real one (3,700 followers, a 4,000-action queue) over simulated days:

- disk: the engine writes a few tens of MB a day, not a GB (the queue has its own, rarely written file)
- CPU: a few milliseconds per loop turn; the app's tray refresh re-reads nothing that didn't change
- memory: no growth from one day to the next
- crash safety of the rarely written queue: after a crash, nothing is ever done twice

Live numbers for the real processes (app, engine, Chrome): tests/measure_footprint.py, and with
SLOWUNFOLLOW_RESOURCE_LIVE=1 the live budgets at the bottom run too.
"""

import os
import random
import sys
import tempfile
import time
import tracemalloc
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from isolate import set_home  # noqa: E402

from fake_instagram import Clock, FakeInstagram  # noqa: E402

from slowunfollow import config, engine, rules, store  # noqa: E402
from slowunfollow import state as state_mod  # noqa: E402
from slowunfollow.app import preview  # noqa: E402
from slowunfollow.notify import SilentNotifier  # noqa: E402

DAY = 86400
BUDGET_DISK_MB_PER_DAY = 80          # measured ~26 MB (was 1,100 MB before the queue got its own file)
BUDGET_STATE_KB = 32                 # measured ~6 KB
BUDGET_MS_PER_TURN = 15              # measured ~2 ms
BUDGET_TICK_MS = 10                  # measured ~0.7 ms
BUDGET_GROWTH_MB_PER_DAY = 5
BUDGET_CHROME_HOURS_PER_DAY = 6      # measured 4.5 h (was 8.3 h before Chrome closed during long breaks)


class Big(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        set_home(self, self.tmp.name)
        os.environ["SLOWUNFOLLOW_NO_FSYNC"] = "1"
        self.snap = preview.demo_snapshot(random.Random(3), n_followers=3700, n_following=1225, n_mutual=376)
        store.save_snapshot(self.snap)
        self.me = self.snap.owner
        cfg = config.load(self.me)
        cfg["notify"]["windows"] = False
        config.save(self.me, cfg)
        self.clock = Clock(datetime(2026, 1, 5, 7, 0).timestamp())
        self.plan = rules.build_plan(self.snap, {"preset": "keep-mutuals"})
        engine.write_queue(self.me, self.plan.actions, self.snap.mutuals, self.snap.taken_at)
        os.utime(store.file_in(self.me, "queue.json"), (self.clock(), self.clock()))
        self.ig = FakeInstagram(self.me, self.snap.followers, self.snap.following, clock=self.clock)

    def tearDown(self):
        self.tmp.cleanup()

    def engine(self, seed=1):
        return engine.Engine(self.me, driver=self.ig, clock=self.clock, sleep=self.clock.sleep,
                             rng=random.Random(seed), notifier=SilentNotifier({}), log=lambda *a: None)

    def run_like_the_loop(self, eng, seconds, on_turn=None):
        """What Engine.loop does each turn (step, then save), on the simulated clock."""
        end = self.clock() + seconds
        turns = 0
        while self.clock() < end:
            s = eng.step()
            eng.save()
            turns += 1
            if on_turn:
                on_turn()
            self.clock.sleep(max(1, min(s, 60)))
        return turns


class EngineFootprint(Big):
    def test_disk_writes_and_cpu_per_day(self):
        written = {"bytes": 0}
        real = store.write_json

        def counting(path, data, indent=1):
            real(path, data, indent)
            written["bytes"] += os.path.getsize(path)
        old = (store.write_json, state_mod.write_json)
        store.write_json = state_mod.write_json = counting
        try:
            eng = self.engine()
            cpu0 = time.process_time()
            turns = self.run_like_the_loop(eng, DAY)
            cpu = time.process_time() - cpu0
        finally:
            store.write_json, state_mod.write_json = old
        mb = written["bytes"] / 1e6
        state_kb = os.path.getsize(store.file_in(self.me, "state.json")) / 1024
        ms = cpu / turns * 1000
        print(f"\n  [engine, 1 day, {len(self.plan.actions)}-action queue] {len(self.ig.clicks)} actions, "
              f"{mb:.0f} MB written, state.json {state_kb:.0f} KB, {ms:.1f} ms CPU per loop turn")
        self.assertGreater(len(self.ig.clicks), 50, "the simulation should do real work")
        self.assertLess(mb, BUDGET_DISK_MB_PER_DAY)
        self.assertLess(state_kb, BUDGET_STATE_KB)
        self.assertLess(ms, BUDGET_MS_PER_TURN)

    def test_memory_does_not_grow_day_after_day(self):
        eng = self.engine()
        self.run_like_the_loop(eng, DAY)                  # first day: caches and the queue settle
        tracemalloc.start()
        try:
            base = tracemalloc.get_traced_memory()[0]
            self.run_like_the_loop(eng, DAY)
            grown = (tracemalloc.get_traced_memory()[0] - base) / 1e6
        finally:
            tracemalloc.stop()
        print(f"\n  [engine memory] {grown:+.1f} MB over 1 more simulated day")
        self.assertLess(grown, BUDGET_GROWTH_MB_PER_DAY)


class ChromeHours(Big):
    def test_chrome_is_open_only_while_working(self):
        """Chrome is the only heavy part (~650 MB, a few % CPU while open): it must be closed during
        long breaks, not only at night."""
        eng = self.engine()
        self.run_like_the_loop(eng, 3 * DAY)
        per_day = self.ig.hours_open() / 3
        actions = len(self.ig.clicks) / 3
        print(f"\n  [chrome] open {per_day:.1f} h a day for {actions:.0f} actions a day "
              f"({self.ig.started / 3:.0f} starts a day)")
        self.assertLess(per_day, BUDGET_CHROME_HOURS_PER_DAY)
        self.assertGreaterEqual(getattr(self.ig, "parked", 0), len(self.ig.clicks),
                                "between actions Chrome must wait on a blank page, not on Instagram")


class CrashSafety(Big):
    def test_a_crash_never_repeats_an_action(self):
        eng = self.engine(1)
        self.run_like_the_loop(eng, 8 * 3600)             # a working morning
        before = len(self.ig.clicks)
        self.assertGreater(before, 20)
        del eng                                           # power cut: no clean exit, queue file minutes old
        eng = self.engine(2)
        self.run_like_the_loop(eng, DAY)
        users = [u for _, _, u in self.ig.clicks]
        self.assertGreater(len(users), before)
        self.assertEqual(len(users), len(set(users)), "an account was acted on twice after the crash")

    def test_old_state_file_with_the_queue_inside_is_migrated(self):
        items = [a.to_item() for a in self.plan.actions[:50]]
        store.write_json(store.file_in(self.me, "state.json"), {"queue": items, "total": {"removed": 3},
                                                                 "queue_mtime": os.path.getmtime(
                                                                     store.file_in(self.me, "queue.json"))})
        eng = self.engine()
        self.assertEqual(len(eng.st["queue"]), 50)
        eng.st.save(force_queue=True)
        small = store.read_json(store.file_in(self.me, "state.json"))
        self.assertNotIn("queue", small)
        self.assertEqual(small["queue_left"], 50)
        self.assertEqual(len(store.read_json(store.file_in(self.me, "work_queue.json"))), 50)
        self.assertEqual(eng.st["total"]["removed"], 3)


class AppFootprint(Big):
    def test_tray_refresh_is_cheap_and_parses_nothing_unchanged(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from slowunfollow.app import pages, procs
        from slowunfollow.app.context import Context
        eng = self.engine()
        self.run_like_the_loop(eng, 3 * 3600)
        eng.st.save(force_queue=True)
        store.write_json(store.file_in(self.me, "login.json"), {"state": "ok", "user": self.me, "at": self.clock()})
        from unittest import mock
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(procs, "running_for", return_value=True).start()
        ctx = Context(self.me)
        pages.status_of(ctx)                              # first read parses the files
        parsed = {"n": 0}
        real = store.read_json

        def counting(path, default=None):
            parsed["n"] += 1
            return real(path, default)
        store.read_json = counting
        try:
            t0 = time.perf_counter()
            for _ in range(50):
                tone, head, detail = pages.status_of(ctx)
            ms = (time.perf_counter() - t0) / 50 * 1000
        finally:
            store.read_json = real
        print(f"\n  [app tray refresh] {ms:.2f} ms each, {parsed['n']} JSON files parsed in 50 refreshes")
        self.assertIn("left", detail)
        self.assertLess(ms, BUDGET_TICK_MS)
        self.assertEqual(parsed["n"], 0, "unchanged files are parsed again on every refresh")


@unittest.skipUnless(os.environ.get("SLOWUNFOLLOW_RESOURCE_LIVE"), "set SLOWUNFOLLOW_RESOURCE_LIVE=1 to run")
class LiveFootprint(unittest.TestCase):
    """The real processes, 30 s each (about two minutes in all)."""

    def test_app_and_engine_in_the_background(self):
        import measure_footprint as m
        home, acc = m.demo_home()
        try:
            app = m.measure_app(home, acc, 30)
            eng = m.measure_engine_idle(home, acc, 30)
        finally:
            import shutil
            shutil.rmtree(home, ignore_errors=True)
        print("\n" + m.table([("App, hidden in the tray", app), ("Engine, between actions", eng)]))
        self.assertLess(app["rss_mb"], 60, "RAM in use by the app in the tray (Task Manager's figure)")
        self.assertLess(app["peak_private_mb"], 250)
        self.assertLess(app["cpu_pct"], 1.0)
        self.assertLess(eng["peak_private_mb"], 120)
        self.assertLess(eng["cpu_pct"], 0.5)


if __name__ == "__main__":
    unittest.main()
