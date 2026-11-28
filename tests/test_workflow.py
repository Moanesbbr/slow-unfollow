"""Two workflows, one at a time: the cleanup (unfollow, remove) and the requests (cancel, accept,
decline). Only the running one is handed to the engine; the other waits with its place kept."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from isolate import set_home  # noqa: E402

from fake_export import T0, make, named  # noqa: E402

from slowunfollow import engine, store, workflow  # noqa: E402
from slowunfollow.snapshot import load  # noqa: E402

ME = "me.account"


def item(u, kind):
    return {"u": u, "kind": kind, "since": "", "reason": "", "live": [], "even_mutual": False, "tries": 0}


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        set_home(self, os.path.join(self.tmp.name, "home"))
        os.environ["SLOWUNFOLLOW_NO_FSYNC"] = "1"
        self.snap = load(make(named(self.tmp.name, ME, "2026-01-01"), followers={"a": T0}, following={"a": T0}))
        self.cleanup = [item("r1", "remove"), item("r2", "remove"), item("u1", "unfollow")]
        self.requests = [item("c1", "cancel_request"), item("c2", "cancel_request")]

    def tearDown(self):
        self.tmp.cleanup()

    def kinds_in_queue(self):
        return {i["kind"] for i in engine.read_queue(ME)}

    def test_only_one_list_reaches_the_engine(self):
        workflow.set_items(ME, workflow.CLEANUP, self.cleanup, self.snap)
        workflow.set_items(ME, workflow.REQUESTS, self.requests, self.snap)     # waits: the cleanup runs
        self.assertEqual(workflow.active(ME), workflow.CLEANUP)
        self.assertEqual(self.kinds_in_queue(), {"remove", "unfollow"})
        self.assertEqual([i["u"] for i in workflow.items(ME, workflow.REQUESTS)], ["c1", "c2"])

    def test_switching_keeps_each_place(self):
        workflow.set_items(ME, workflow.CLEANUP, self.cleanup, self.snap)
        workflow.set_items(ME, workflow.REQUESTS, self.requests, self.snap)
        store.append_line(store.done_path(ME), "r1   # removed follower 2026-01-02 10:00")
        workflow.switch(ME, workflow.REQUESTS, self.snap)
        self.assertEqual(workflow.active(ME), workflow.REQUESTS)
        self.assertEqual(self.kinds_in_queue(), {"cancel_request"})
        self.assertEqual([i["u"] for i in workflow.items(ME, workflow.CLEANUP)], ["r2", "u1"])   # done stays done
        workflow.switch(ME, workflow.CLEANUP, self.snap)
        self.assertEqual(self.kinds_in_queue(), {"remove", "unfollow"})
        self.assertEqual([i["u"] for i in workflow.items(ME, workflow.REQUESTS)], ["c1", "c2"])

    def test_the_waiting_one_starts_when_the_first_is_done(self):
        workflow.set_items(ME, workflow.CLEANUP, self.cleanup[:1], self.snap)
        workflow.set_items(ME, workflow.REQUESTS, self.requests, self.snap)
        self.assertIsNone(workflow.switch_if_finished(ME, self.snap))           # the cleanup isn't done yet
        store.append_line(store.done_path(ME), "r1   # removed follower 2026-01-02 10:00")
        self.assertEqual(workflow.switch_if_finished(ME, self.snap), workflow.REQUESTS)
        self.assertEqual(self.kinds_in_queue(), {"cancel_request"})
        self.assertIsNone(workflow.switch_if_finished(ME, self.snap))           # nothing waits any more

    def test_starting_with_nothing_running_runs_right_away(self):
        workflow.set_items(ME, workflow.REQUESTS, self.requests, self.snap)
        self.assertEqual(workflow.active(ME), workflow.REQUESTS)
        self.assertEqual(self.kinds_in_queue(), {"cancel_request"})

    def test_an_old_mixed_list_is_split(self):
        engine.write_queue(ME, self.cleanup + self.requests[:1], self.snap.mutuals, self.snap.taken_at)
        workflow.normalize(ME, self.snap)
        self.assertEqual(self.kinds_in_queue(), {"remove", "unfollow"})
        self.assertEqual([i["u"] for i in workflow.items(ME, workflow.REQUESTS)], ["c1"])
        workflow.normalize(ME, self.snap)                                       # running it again changes nothing
        self.assertEqual(len(engine.read_queue(ME)), 3)


if __name__ == "__main__":
    unittest.main()
