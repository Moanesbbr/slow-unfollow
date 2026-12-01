"""The GitHub star popup: once, only after the cleanup has clearly helped, only over Home with
nothing more important on it, and gone for good after either button, Esc, or Help → Star."""

import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from PySide6 import QtWidgets
    HAVE_QT = True
except ImportError:
    HAVE_QT = False

DAY = 86400
ACC = "demo.account"


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class StarPromptTests(unittest.TestCase):
    def setUp(self):
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = mock.patch.dict(os.environ, {"SLOWUNFOLLOW_HOME": self.tmp.name})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_when_it_asks(self):
        from slowunfollow.app import star
        self.assertFalse(star.due(ACC, 0, now=1000))                      # nothing done yet
        self.assertFalse(star.due(ACC, 5, now=1000))                      # the first one: the week starts
        self.assertFalse(star.due(ACC, 99, now=1000 + 6 * DAY))
        self.assertTrue(star.due(ACC, 100, now=1000 + DAY))               # 100 done
        self.assertTrue(star.due(ACC, 5, now=1000 + 7 * DAY))             # or a week later
        star.answer(ACC, "no")
        self.assertFalse(star.due(ACC, 5000, now=1000 + 99 * DAY))        # never again

    def _prompt(self):
        from slowunfollow.app import star

        class Ctx:
            account = ACC
        page = QtWidgets.QWidget()
        page.show()
        self.addCleanup(page.deleteLater)
        return star, page, star.StarPrompt(page, Ctx())

    def test_each_answer_ends_it_and_only_star_opens_a_link(self):
        for key, expect in (("star", "star"), ("no", "no"), (None, "no")):     # None: closed with Esc
            with self.subTest(key=key):
                star, page, p = self._prompt()
                star.store.write_json(star.store.file_in(ACC, star.FILE), {})
                opened, asked = [], []
                with mock.patch.object(star, "open_url", opened.append), \
                        mock.patch.object(star, "ask", lambda *a, **k: asked.append(a[1]) or key), \
                        mock.patch.object(star.QtCore.QTimer, "singleShot", lambda ms, fn: fn()):
                    p.refresh(250, quiet=True)                            # a banner or a problem comes first
                    self.assertEqual(asked, [])
                    p.refresh(250)
                    p.refresh(5000)
                self.assertEqual(asked, [star.TITLE])                     # once
                self.assertEqual(star.state(ACC)["answered"], expect)
                self.assertEqual(opened, [star.updates.REPO_URL] if key == "star" else [])

    def test_waits_while_home_is_hidden(self):
        star, page, p = self._prompt()
        page.hide()                                                       # in the tray, or another page
        asked = []
        with mock.patch.object(star, "ask", lambda *a, **k: asked.append(1)), \
                mock.patch.object(star.QtCore.QTimer, "singleShot", lambda ms, fn: fn()):
            p.refresh(250)
            self.assertEqual(asked, [])
            self.assertFalse(star.state(ACC).get("answered"))             # still to ask, later
            page.show()
            p.refresh(250)
        self.assertEqual(asked, [1])

    def test_the_help_menu_counts_as_an_answer(self):
        from slowunfollow.app import star
        with mock.patch.object(star, "open_url", lambda url: None):
            star.star_on_github(ACC, "menu")
        self.assertFalse(star.due(ACC, 500))


if __name__ == "__main__":
    unittest.main()
