"""Lists saved by 0.1.8 or older from a download in another language (a tester's French account, 0.1.9).

0.1.8 only knew Meta's English labels: a French download gave 0 sent requests and an empty Close
Friends list, so "keep Close Friends" protected no one. Updating the app isn't enough, because the
lists were saved when they were read. Saved lists remember which reader made them; when an older
reader made them and the same download is still in Downloads, it is read again by itself and the
cleanup is brought up to date: a close friend queued for unfollowing comes off."""

import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from slowunfollow import config, rules, snapshot, store, workflow  # noqa: E402
from tests import fake_export as fx  # noqa: E402
from tests.isolate import set_home  # noqa: E402

ME = "me.account"
TAKEN = "2026-11-30"


class RereadOldLists(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        set_home(self, os.path.join(self.tmp.name, "home"))
        os.environ["SLOWUNFOLLOW_NO_FSYNC"] = "1"
        self.dl_dir = os.path.join(self.tmp.name, "Downloads")
        os.makedirs(self.dl_dir)
        try:
            from PySide6 import QtWidgets
            from slowunfollow.app.context import Context
        except ImportError:
            self.skipTest("PySide6 not installed")
        QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.Context = Context
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(Context, "downloads", lambda c: snapshot.downloads_in(self.dl_dir)).start()
        # a French download: the close friend doesn't follow back, two requests are waiting
        self.zip = fx.make(fx.named(self.dl_dir, ME, TAKEN), owner=ME, lang="fr",
                           followers={"friend": fx.T0, "fan": fx.T0},
                           following={"friend": fx.T0, "close.one": fx.T0, "nofb": fx.T0},
                           close_friends=fx.lv("close.one"), requests_sent=fx.lv("pending1", "pending2"))
        t = time.time() - 600
        os.utime(self.zip, (t, t))

    def save_as_0_1_8(self):
        """What 0.1.8 saved from this download: no Close Friends, no requests, no reader version."""
        snap = snapshot.load([self.zip])
        snap.close_friends, snap.requests_sent = {}, {}
        path = store.save_snapshot(snap)
        with open(path, encoding="utf-8") as fh:
            d = json.load(fh)
        del d["reader"]
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(d, fh)
        old = store.load_snapshot_file(path)
        self.assertEqual(old.reader, 1)
        cfg = config.load(ME)
        cfg["rules"].update({"preset": "keep-mutuals"})
        config.save(ME, cfg)
        workflow.set_items(ME, workflow.CLEANUP, rules.build_plan(old, dict(cfg["rules"], limit=0)).actions, old)
        return old

    def test_old_lists_are_read_again_and_the_close_friend_comes_off(self):
        from slowunfollow.app import fresh
        self.save_as_0_1_8()
        self.assertIn("close.one", {i["u"] for i in workflow.items(ME, workflow.CLEANUP)})   # the harm
        ctx = self.Context(ME)
        self.assertEqual([d for d, _ in fresh.newer_downloads(ctx)], [TAKEN])
        b = fresh.FreshBanner(ctx, lambda: None)
        b.refresh()
        self.assertEqual(b.mode, "found")
        self.assertIn("read again", b.title.text())
        rep, msg = fresh.import_new(ctx, fresh.newer_downloads(ctx)[-1][1])      # what the app does by itself
        self.assertIsNotNone(rep, msg)
        self.assertEqual(set(ctx.snap.close_friends), {"close.one"})
        self.assertEqual(set(ctx.snap.requests_sent), {"pending1", "pending2"})
        self.assertEqual(ctx.snap.reader, snapshot.READER)
        left = {i["u"] for i in workflow.items(ME, workflow.CLEANUP)}
        self.assertNotIn("close.one", left)
        self.assertIn("nofb", left)
        self.assertEqual(fresh.newer_downloads(ctx), [])                # once is enough
        self.assertEqual(self.Context(ME).snap.reader, snapshot.READER)   # and it was saved
        b.deleteLater()

    def test_nothing_happens_without_the_download_or_with_new_lists(self):
        from slowunfollow.app import fresh
        self.save_as_0_1_8()
        os.remove(self.zip)
        self.assertEqual(fresh.newer_downloads(self.Context(ME)), [])     # gone: nothing to read again
        fx.make(fx.named(self.dl_dir, ME, TAKEN), owner=ME, lang="fr", followers={"friend": fx.T0},
                following={"friend": fx.T0})
        os.utime(self.zip, (time.time() - 600,) * 2)
        store.save_snapshot(snapshot.load([self.zip]))                   # read by this version
        self.assertEqual(fresh.newer_downloads(self.Context(ME)), [])


if __name__ == "__main__":
    unittest.main()
