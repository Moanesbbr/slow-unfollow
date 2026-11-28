"""Shared set-up for the QA tests: a throwaway data folder (inside SLOWUNFOLLOW_HOME when the QA
session set one, so nothing ever lands in the real %APPDATA%), a pretend Instagram and a simulated
clock. Unlike tests/test_engine.py, the environment is restored after each test, never just popped."""

import os
import random
import sys
import tempfile
import unittest
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.dirname(HERE)
sys.path.insert(0, os.path.dirname(TESTS))
sys.path.insert(0, TESTS)

from fake_instagram import Clock, FakeInstagram  # noqa: E402

from slowunfollow import config, engine, store  # noqa: E402
from slowunfollow.notify import SilentNotifier  # noqa: E402
from slowunfollow.pace import DAY, HOUR  # noqa: E402
from slowunfollow.safelist import SafeList  # noqa: E402

ME = "me.account"
START = datetime(2026, 1, 5, 7, 0).timestamp()       # a Monday, 07:00 local


def item(u, kind, **kw):
    d = {"u": u, "kind": kind, "since": "", "reason": "", "live": [], "even_mutual": False, "tries": 0}
    d.update(kw)
    return d


def read(path):
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class QAEngineBase(unittest.TestCase):
    """A fresh account folder, 20 mutuals, 1500 fans (follow you, you don't follow them back) and
    300 non-followers (you follow them, they don't follow back)."""

    def setUp(self):
        # set-up may run again inside a subTest: the first call's environment is the one to restore
        if not hasattr(self, "_env"):
            self._env = {k: os.environ.get(k) for k in ("SLOWUNFOLLOW_HOME", "SLOWUNFOLLOW_NO_FSYNC")}
            self.addCleanup(self._restore_env)
        # each test gets its own folder in the system temp folder, like the existing tests. Not inside
        # the session's SLOWUNFOLLOW_HOME (.qa_home): in the workspace, something on this PC (virus
        # scanner / editor file watcher) briefly locks new files, and os.replace then fails at random
        # (see QA_REPORT.md, P2-1; test_p2_robustness.py injects that failure on purpose instead).
        self.tmp = tempfile.TemporaryDirectory(prefix="slowunfollow-qa-")
        self.addCleanup(self.tmp.cleanup)
        os.environ["SLOWUNFOLLOW_HOME"] = self.tmp.name
        os.environ["SLOWUNFOLLOW_NO_FSYNC"] = "1"
        self.clock = Clock(START)
        self.mutuals = [f"mutual{i}" for i in range(20)]
        self.fans = [f"fan{i:04d}" for i in range(1500)]
        self.nfb = [f"nfb{i:03d}" for i in range(300)]
        self.ig = self.make_ig()
        self.settings({"notify": {"windows": False, "discord_webhook": ""}})

    def _restore_env(self):
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def make_ig(self, cls=FakeInstagram):
        return cls(ME, self.mutuals + self.fans, self.mutuals + self.nfb, clock=self.clock)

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

    def run_until(self, eng, cond, limit=2 * DAY):
        """Step until cond() is true; fails the test if it never is within `limit` simulated seconds."""
        end = self.clock() + limit
        while not cond():
            self.assertLess(self.clock(), end, "the condition never came true")
            s = eng.step()
            self.assertIsNotNone(s, "the engine stopped")
            self.clock.sleep(max(1, min(s, 60)))

    def clicked(self):
        return [u for _, _, u in self.ig.clicks]

    def safe(self):
        return SafeList(store.safe_list_path(ME))

    def lists(self):
        ig = self.ig
        return (set(ig.followers), set(ig.following), set(ig.requested), set(ig.received))


__all__ = ["DAY", "HOUR", "ME", "START", "Clock", "FakeInstagram", "QAEngineBase", "SafeList", "config",
           "engine", "item", "read", "store"]
