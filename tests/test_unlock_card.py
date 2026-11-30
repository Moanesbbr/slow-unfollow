"""'Unlock with your full download' says why it's locked, gives the steps, and its video tile shows a
real frame of the video (testers asked "what's that, why can't I open it?")."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6 import QtWidgets
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class UnlockCardTests(unittest.TestCase):
    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_every_video_has_its_still(self):
        from slowunfollow.app.download_guide import VIDEOS, VideoCard
        for which in VIDEOS:
            with self.subTest(which=which):
                self.assertFalse(VideoCard(which).still.isNull())       # shipped next to the video

    def test_says_why_then_how(self):
        from slowunfollow.app import unlock

        class Ctx:
            account = "me.account"

            def full_download_in_downloads(self):
                return []
        from unittest import mock
        with mock.patch.object(unlock.activity, "stale_sources", lambda acc: []):
            c = unlock.UnlockCard(Ctx(), "Your chats are in the full download.")
            c.refresh()
        self.assertIn("Why it's locked", unlock.WHY)
        self.assertEqual(len(unlock.STEPS), 3)
        self.assertTrue(c.request_b.isVisibleTo(c))                     # nothing found: ask Instagram for it
        self.assertFalse(c.read_b.isVisibleTo(c))
        self.assertFalse(c.watch_b.isVisibleTo(c))                      # the video tile shows instead
        compact = unlock.UnlockCard(Ctx(), "x", compact=True)
        self.assertTrue(compact.watch_b.isVisibleTo(compact))


if __name__ == "__main__":
    unittest.main()
