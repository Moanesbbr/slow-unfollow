"""A newer download comes in: the lists are brought up to date safely (refresh.py). Who no longer
fits comes off; who newly fits is only offered; nothing is added without the user."""

import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from isolate import set_home  # noqa: E402

from fake_export import DAY, T0, lv, make, named  # noqa: E402

from slowunfollow import config, engine, refresh, rules, store, workflow  # noqa: E402
from slowunfollow.snapshot import load  # noqa: E402

ME = "me.account"


class RefreshTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        set_home(self, os.path.join(self.dir, "home"))
        os.environ["SLOWUNFOLLOW_NO_FSYNC"] = "1"
        # before: fan1, fan2 follow you (you don't follow them); nofb1, nofb2 don't follow you back
        self.old = load(make(named(self.dir, ME, "2026-01-01"),
                             followers={"friend": T0, "fan1": T0, "fan2": T0},
                             following={"friend": T0, "nofb1": T0, "nofb2": T0},
                             requests_sent=lv("pending1", "pending2")))
        cfg = config.load(ME)
        cfg["rules"].update({"preset": "keep-mutuals", "limit": 2})          # a limit: the rest comes later
        config.save(ME, cfg)
        plan = rules.build_plan(self.old, dict(cfg["rules"], limit=0))
        workflow.set_items(ME, workflow.CLEANUP, plan.actions, self.old)
        reqs = [rules.Action(kind="cancel_request", username=u).to_item() for u in ("pending1", "pending2")]
        workflow.set_items(ME, workflow.REQUESTS, reqs, self.old)

    def tearDown(self):
        self.tmp.cleanup()

    def new_snapshot(self):
        # after: nofb1 followed you back, fan2 left, newfan and nofb3 are new, pending1 accepted
        return load(make(named(self.dir, ME, "2026-01-09"),
                         followers={"friend": T0, "fan1": T0, "nofb1": T0 + DAY, "newfan": T0 + 5 * DAY},
                         following={"friend": T0, "nofb1": T0, "nofb2": T0, "nofb3": T0 + 6 * DAY,
                                    "pending1": T0 + 7 * DAY},
                         requests_sent=lv("pending2")))

    def test_who_no_longer_fits_comes_off_newcomers_are_only_offered(self):
        before = {i["u"] for i in workflow.items(ME, workflow.CLEANUP)}
        self.assertEqual(before, {"fan1", "fan2", "nofb1", "nofb2"})
        new = self.new_snapshot()
        rep = refresh.after_import(ME, new, self.old)
        left = [i["u"] for i in workflow.items(ME, workflow.CLEANUP)]
        self.assertEqual(sorted(left), ["fan1", "nofb2"])                # order kept, nobody new added
        why = {u: w for u, _, w in rep.dropped}
        self.assertEqual(why["nofb1"], "they follow you back now")
        self.assertEqual(why["fan2"], "they don't follow you any more")
        self.assertEqual(why["pending1"], "they accepted your request")
        # pending1 accepted: you follow them now and they don't follow back, so keep-mutuals offers them too
        self.assertEqual({a.username for a in rep.offered}, {"newfan", "nofb3", "pending1"})
        self.assertEqual([i["u"] for i in workflow.items(ME, workflow.REQUESTS)], ["pending2"])
        self.assertIn("3 new to clean up", rep.headline())
        self.assertEqual(rep.changes["new_followers"], ["newfan", "nofb1"])
        # yes: they go at the end
        refresh.add_offered(ME, new, rep.offered)
        self.assertEqual({i["u"] for i in workflow.items(ME, workflow.CLEANUP)[2:]}, {"newfan", "nofb3", "pending1"})
        self.assertEqual(len(workflow.items(ME, workflow.CLEANUP)), 5)

    def test_the_limit_doesnt_make_people_look_unfit(self):
        rep = refresh.after_import(ME, self.old, self.old)                 # same download again
        self.assertEqual(rep.dropped, [])
        self.assertEqual(rep.offered, [])
        self.assertEqual(rep.headline(), "Nothing changed")

    def test_done_people_are_never_offered_again(self):
        store.append_line(store.done_path(ME), "fan1   # removed follower 2026-01-02 10:00")
        rep = refresh.after_import(ME, self.new_snapshot(), self.old)
        self.assertNotIn("fan1", {a.username for a in rep.offered})
        self.assertNotIn("fan1", {i["u"] for i in workflow.items(ME, workflow.CLEANUP)})

    def test_reminder(self):
        now = time.mktime(time.strptime("2026-01-09", "%Y-%m-%d"))
        self.assertTrue(refresh.reminder_due(ME, self.old, now))                     # 8 days old, default 7
        self.assertFalse(refresh.reminder_due(ME, self.old, now, last_reminded=now - DAY))
        self.assertFalse(refresh.reminder_due(ME, self.old, now - 3 * DAY))
        cfg = config.load(ME)
        cfg["fresh_reminder_days"] = 0
        config.save(ME, cfg)
        self.assertFalse(refresh.reminder_due(ME, self.old, now))


if __name__ == "__main__":
    unittest.main()
