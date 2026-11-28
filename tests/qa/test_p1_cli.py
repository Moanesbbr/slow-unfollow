"""P1: the command line (README "Command line") on made-up exports from tests/fake_export.py.

Before this, the CLI was only tested on a real export (tests/test_real_export.py), so it had no
test at all without one. `run`, `login` and `app` are left out on purpose: they would start the
engine's browser or the app. The engine lock is pinned to "not running" so the tests don't depend
on a SlowUnfollow running on this PC."""

import csv
import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from ._base import ME, QAEngineBase, engine, store
from fake_export import DAY, T0, lv, make, named
from slowunfollow.__main__ import main
from slowunfollow.safelist import SafeList

MUTUALS = {f"pal{i}": T0 + i * DAY for i in range(5)}
FANS = {f"fan{i}": T0 + (10 + i) * DAY for i in range(8)}          # follow you, you don't follow them
NFB = {f"nfb{i}": T0 + (20 + i) * DAY for i in range(6)}           # you follow them, they don't follow back


class CliBase(QAEngineBase):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(engine, "engine_running", return_value=False)
        p.start()
        self.addCleanup(p.stop)
        self.dl = os.path.join(self.tmp.name, "downloads")
        os.makedirs(self.dl)
        self.zip1 = make(named(self.dl, ME, "2026-11-01"), followers={**MUTUALS, **FANS},
                         following={**MUTUALS, **NFB}, close_friends=lv("fan0"),
                         requests_sent=lv("old.request", ts=T0 - 400 * DAY))
        self.zip2 = make(named(self.dl, ME, "2026-11-20"), followers={**MUTUALS, **{k: v for k, v in FANS.items()
                                                                                      if k != "fan7"}, "newbie": T0},
                         following={**MUTUALS, **NFB}, close_friends=lv("fan0"))

    def cli(self, *argv, code=None):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            if code is None:
                main(list(argv))
            else:
                with self.assertRaises(SystemExit) as e:
                    main(list(argv))
                self.assertEqual(e.exception.code, code, err.getvalue())
        return out.getvalue(), err.getvalue()


class ImportReportTests(CliBase):
    def test_import_saves_a_snapshot_and_reports_the_counts(self):
        out, err = self.cli("import", self.zip1)
        self.assertEqual(err, "")
        self.assertEqual(len(store.list_snapshots(ME)), 1)
        self.assertIn(f"@{ME}", out)
        r = json.loads(self.cli("report", "--json")[0])
        self.assertEqual((r["followers"], r["following"], r["mutuals"]), (13, 11, 5))
        self.assertEqual((r["fans"], r["not_following_back"], r["requests_sent_pending"]), (8, 6, 1))

    def test_a_media_only_part_is_noted_and_a_list_less_export_refused(self):
        media = os.path.join(self.dl, "media.zip")
        make(os.path.join(self.dl, "unused.zip"), media_only_part=media)
        out, err = self.cli("import", self.zip1, media)
        self.assertIn("has no followers/following lists", err)
        self.cli("import", media, code=2)

    def test_nothing_saved_yet_says_what_to_do(self):
        out, err = self.cli("report", code=2)
        self.assertIn("import", err)


class PlanTests(CliBase):
    def setUp(self):
        super().setUp()
        self.cli("import", self.zip1)

    def test_plan_counts_kept_reasons_and_csv(self):
        path = os.path.join(self.tmp.name, "plan.csv")
        out, _ = self.cli("plan", "--preset", "keep-mutuals", "--csv", path)
        self.assertIn("unfollow 6", out)
        self.assertIn("remove 7", out)                    # 8 fans, one is a close friend
        self.assertRegex(out, r"kept\s+1\s+close friend")
        with open(path, encoding="utf-8-sig") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(rows[0][:2], ["action", "username"])
        self.assertEqual(len(rows) - 1, 13)
        self.assertNotIn("fan0", {r[1] for r in rows[1:]})
        self.assertTrue(all(r[5] == f"https://www.instagram.com/{r[1]}/" for r in rows[1:]))

    def test_filters(self):
        out, _ = self.cli("plan", "--preset", "remove-fans", "--keep-keyword", "fan1", "--limit", "3", "--show", "50")
        lines = [ln for ln in out.splitlines() if ln.strip().startswith("remove ")]
        self.assertEqual(len(lines), 3)
        self.assertNotIn("@fan1 ", out)
        out, _ = self.cli("plan", "--preset", "unfollow-non-followers", "--order", "newest", "--show", "1")
        self.assertIn("@nfb5", out)                       # the newest follow first
        out, _ = self.cli("plan", "--preset", "cancel-requests")
        self.assertIn("cancel_request 1", out)

    def test_keep_list_and_done_list_are_respected(self):
        self.cli("safe", "add", "@NFB0", "--tag", "family")
        with open(store.done_path(ME), "a", encoding="utf-8") as fh:
            fh.write("nfb1   # unfollowed 2026-11-02 10:00\n")
        out, _ = self.cli("plan", "--preset", "unfollow-non-followers", "--show", "50")
        self.assertNotIn("@nfb0 ", out)
        self.assertNotIn("@nfb1 ", out)
        self.assertIn("unfollow 4", out)
        self.assertIn("@nfb0  [family]", self.cli("safe", "list")[0])

    def test_start_needs_the_risk_accepted_and_then_queues_exactly_the_plan(self):
        _, err = self.cli("plan", "--start", code=2)
        self.assertIn("own risk", err)
        self.assertEqual(engine.read_queue(ME), [])
        out, _ = self.cli("plan", "--preset", "remove-fans", "--start", "--yes")
        self.assertIn("queued 7 actions", out)
        self.assertEqual({i["kind"] for i in engine.read_queue(ME)}, {"remove"})
        self.assertEqual(len(engine.read_queue(ME)), 7)
        from slowunfollow import config
        self.assertTrue(config.load(ME)["accepted_risk"])

    def test_an_unknown_preset_is_refused(self):
        self.cli("plan", "--preset", "everything", code=2)


class SafeCompareControlTests(CliBase):
    def setUp(self):
        super().setUp()
        self.cli("import", self.zip1)

    def test_safe_list_commands(self):
        self.cli("safe", "add", "a.one", "b.two")
        self.cli("safe", "add", "c.three", "--feature", "unfollow")
        names = os.path.join(self.tmp.name, "names.txt")
        with open(names, "w", encoding="utf-8") as fh:
            fh.write("# keep these\n@d.four, e.five\n")
        self.assertIn("added 2", self.cli("safe", "import", names)[0])
        self.assertIn("added 1", self.cli("safe", "import", "close-friends")[0])
        self.cli("safe", "remove", "b.two")
        s = SafeList(store.safe_list_path(ME))
        self.assertEqual(set(s.global_), {"a.one", "d.four", "e.five", "fan0"})
        self.assertTrue(s.protects("c.three", "unfollow"))
        self.assertFalse(s.protects("c.three", "remove"))
        out, _ = self.cli("safe", "suggest", "pal")
        self.assertIn("@pal0", out)
        self.cli("safe", "import", code=2)

    def test_compare_two_downloads(self):
        self.cli("import", self.zip2)
        c = json.loads(self.cli("compare", "--json")[0])
        self.assertEqual(c["lost_followers"], ["fan7"])
        self.assertEqual(c["new_followers"], ["newbie"])
        self.assertIn("stopped following you (1): fan7", self.cli("compare")[0])

    def test_pause_resume_status_and_stop(self):
        self.cli("pause", "2")
        with open(store.file_in(ME, "PAUSE"), encoding="utf-8") as fh:
            self.assertGreater(float(fh.read()), 0)
        self.assertIn("PAUSED    by you", self.cli("status")[0])
        self.cli("resume")
        self.assertFalse(os.path.exists(store.file_in(ME, "PAUSE")))
        self.cli("pause")
        with open(store.file_in(ME, "PAUSE"), encoding="utf-8") as fh:
            self.assertEqual(fh.read(), "")              # until resumed
        out, _ = self.cli("status")
        self.assertIn("engine not running", out)
        self.assertIn("signed in never", out)
        self.assertIn("The engine isn't running.", self.cli("stop")[0])

    def test_stop_never_pretends_to_stop_another_data_folders_engine(self):
        with mock.patch.object(engine, "running_account", return_value="?"):
            out, _ = self.cli("stop")
        self.assertIn("another SlowUnfollow data folder", out)
        self.assertFalse(os.path.exists(store.file_in(ME, "STOP")))
        with mock.patch.object(engine, "running_account", return_value=ME):
            self.assertIn("stops within a minute", self.cli("stop")[0])
        self.assertTrue(os.path.exists(store.file_in(ME, "STOP")))

    def test_presets_lists_every_preset(self):
        from slowunfollow import rules
        out, _ = self.cli("presets")
        for name in rules.PRESETS:
            self.assertIn(name, out)


if __name__ == "__main__":
    unittest.main()
