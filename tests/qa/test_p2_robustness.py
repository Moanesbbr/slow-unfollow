"""P2: robustness on a real Windows PC: files briefly locked by other programs, damaged files,
the one-engine-per-PC lock. Pretend Instagram + simulated clock."""

import gc
import os
import socket
import unittest
import warnings
from unittest import mock

from ._base import DAY, HOUR, ME, START, QAEngineBase, engine, item, store


class LockedFileTests(QAEngineBase):
    def test_a_briefly_locked_state_file_never_repeats_an_action(self):
        """On Windows a virus scanner, indexer or backup tool can hold a just-written file for a
        moment, and os.replace then fails (seen for real while running these tests in the workspace).
        Every 7th write of state.json fails here: the engine must carry on without acting twice on
        anyone and without losing a counted action."""
        real = os.replace
        calls = {"n": 0}

        def flaky(src, dst):
            if dst.endswith("state.json"):
                calls["n"] += 1
                if calls["n"] % 7 == 0:
                    raise PermissionError(5, "Access is denied", dst)
            return real(src, dst)

        self.queue([item(u, "remove") for u in self.fans[:80]])
        eng = self.make()
        end = self.clock() + 2 * DAY

        def sleep(s):
            self.clock.sleep(s)
            if self.clock() >= end:
                open(store.file_in(ME, "STOP"), "w").close()
        eng._sleep = sleep
        with mock.patch.object(store.os, "replace", side_effect=flaky):
            eng.loop()
        clicked = self.clicked()
        self.assertGreater(calls["n"] // 7, 3, "the failure was never triggered")
        # (store.replace now tries again, so here every 7th call fails only once and is absorbed)
        self.assertGreater(len(clicked), 40, "it stopped working")
        self.assertEqual(len(clicked), len(set(clicked)), "someone was acted on twice")
        self.assertTrue(set(clicked) <= store.read_names(store.file_in(ME, "done.txt")))
        saved = store.read_json(store.file_in(ME, "state.json"), {})
        self.assertGreaterEqual(saved["total"].get("actions", 0), len(clicked), "a counted action was lost")


def _held(times):
    """os.replace that says 'access denied' the first `times` calls (a scanner holding the file)."""
    real = os.replace
    left = {"n": times}

    def replace(src, dst):
        if left["n"]:
            left["n"] -= 1
            raise PermissionError(5, "Access is denied", dst)
        return real(src, dst)
    return replace


class RetryTests(QAEngineBase):
    def test_a_file_held_for_a_moment_is_still_saved(self):
        p = store.file_in(ME, "x.json")
        with mock.patch.object(store.os, "replace", side_effect=_held(3)), mock.patch.object(store.time, "sleep"):
            store.write_json(p, {"a": 1})
        self.assertEqual(store.read_json(p), {"a": 1})

    def test_a_file_held_for_good_still_fails_loudly(self):
        p = store.file_in(ME, "x.json")
        with mock.patch.object(store.os, "replace", side_effect=PermissionError(5, "Access is denied")), \
                mock.patch.object(store.time, "sleep"):
            with self.assertRaises(PermissionError):
                store.write_json(p, {"a": 1})

    def test_the_keep_list_survives_a_held_file(self):
        from slowunfollow.safelist import SafeList
        s = SafeList(store.safe_list_path(ME))
        s.add("bestie")
        with mock.patch.object(store.os, "replace", side_effect=_held(2)), mock.patch.object(store.time, "sleep"):
            s.save()
        self.assertTrue(SafeList(store.safe_list_path(ME)).protects("bestie"))


class DamagedFileTests(QAEngineBase):
    def test_done_list_with_hand_edits_is_still_respected(self):
        with open(store.file_in(ME, "done.txt"), "w", encoding="utf-8") as fh:
            fh.write("# my notes\n\n@Fan0001   # removed by hand\n  FAN0002\nfan0003#no space\n﻿\n")
        self.queue([item(u, "remove") for u in self.fans[:6]])
        self.run_for(self.make(), DAY)
        self.assertEqual(sorted(self.clicked()), ["fan0000", "fan0004", "fan0005"])

    def test_a_state_file_with_wrong_types_never_leads_to_a_click(self):
        store.write_json(store.file_in(ME, "state.json"), {"actions": None, "window": "x", "total": []})
        self.queue([item(u, "remove") for u in self.fans[:10]])
        try:
            eng = self.make()
            end = self.clock() + 6 * HOUR

            def sleep(s):
                self.clock.sleep(s)
                if self.clock() >= end:
                    open(store.file_in(ME, "STOP"), "w").close()
            eng._sleep = sleep
            eng.loop()
        except Exception:
            pass                                       # refusing to start is fine too
        self.assertEqual(self.ig.clicks, [])

    def test_a_state_file_with_wrong_types_counts_as_damaged(self):
        from slowunfollow.state import State, sane
        p = store.file_in(ME, "state.json")
        store.write_json(p, {"actions": None, "window": "x", "total": []})
        self.assertFalse(sane(store.read_json(p)))
        self.assertEqual(State(p).recovered, "lost")
        eng = self.make()                                  # the safe answer: wait a day, then start fresh
        self.assertGreater(eng.st["paused_until"], self.clock() + 23 * HOUR)
        self.queue([item(u, "remove") for u in self.fans[:5]])
        self.run_for(eng, 2 * DAY)
        self.assertEqual(len(self.clicked()), 5, "it never recovered")

    def test_a_damaged_state_file_falls_back_to_its_backup(self):
        from slowunfollow.state import State
        p = store.file_in(ME, "state.json")
        store.write_json(p, {"actions": "x"})
        store.write_json(p + ".bak", {"actions": [START + 1, START + 2], "total": {"removed": 2}})
        st = State(p)
        self.assertEqual((st.recovered, st["total"]), ("backup", {"removed": 2}))

    def test_a_working_state_file_is_never_refused(self):
        """A state the engine wrote itself (after real work) must read back as it was."""
        from slowunfollow.state import State, sane
        self.queue([item(u, "remove") for u in self.fans[:40]])
        eng = self.make()
        self.run_for(eng, DAY)
        eng.save()
        p = store.file_in(ME, "state.json")
        self.assertTrue(sane(store.read_json(p)))
        self.assertIsNone(State(p).recovered)
        legacy = dict(store.read_json(p), alive_at=None, since_break=3.0)   # shapes older versions wrote
        self.assertTrue(sane(legacy))

    def test_damaged_settings_fall_back_to_the_defaults(self):
        with open(store.file_in(ME, "settings.json"), "w", encoding="utf-8") as fh:
            fh.write('{"pace": "fa')                   # cut off
        from slowunfollow import config
        cfg = config.load(ME)
        self.assertEqual(cfg["pace"], "normal")
        self.assertEqual(cfg["limits"]["per_day"], [150, 200])


class EngineLockTests(unittest.TestCase):
    def test_only_one_engine_per_pc(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        try:
            self.assertTrue(engine.engine_running(port))
            self.assertIsNone(engine.single_instance(port))
        finally:
            s.close()
        mine = engine.single_instance(port)
        self.assertIsNotNone(mine)
        mine.close()

    def test_asking_whether_an_engine_runs_leaks_nothing(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        try:
            with warnings.catch_warnings(record=True) as seen:
                warnings.simplefilter("always", ResourceWarning)
                for _ in range(5):
                    engine.engine_running(port)    # the app's tray asks this every few seconds
                gc.collect()
            self.assertEqual([w for w in seen if issubclass(w.category, ResourceWarning)], [])
        finally:
            s.close()


if __name__ == "__main__":
    unittest.main()
