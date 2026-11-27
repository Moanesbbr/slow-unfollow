"""The app's window, offscreen: every page builds and renders in both themes with demo data (made-up
names), and the theme can be switched while the window is open. No browser, no real account."""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

try:
    from PySide6 import QtWidgets  # noqa: F401
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class UiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.old_home = os.environ.get("SLOWUNFOLLOW_HOME")

    def tearDown(self):
        from slowunfollow.app import theme
        theme.set_mode("dark")
        if self.old_home is None:
            os.environ.pop("SLOWUNFOLLOW_HOME", None)
        else:
            os.environ["SLOWUNFOLLOW_HOME"] = self.old_home
        self.tmp.cleanup()

    def test_every_page_renders_in_both_themes(self):
        from slowunfollow.app import preview
        from slowunfollow.app.main import NAV
        files = preview.render(os.path.join(self.tmp.name, "shots"), ("dark", "light"))
        self.assertEqual(len(files), 2 * (len(NAV) + 1))
        for f in files:
            self.assertGreater(os.path.getsize(f), 10_000, os.path.basename(f))

    def test_theme_switch_while_open(self):
        from PySide6 import QtWidgets
        from slowunfollow.app import preview, procs, theme
        from slowunfollow.app.context import Context
        from slowunfollow.app.main import Window
        import random
        home = os.path.join(self.tmp.name, "home")
        acc = preview.demo_account(home, random.Random(1))
        procs.running_for = lambda a: False
        app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        win = Window(Context(acc))
        win.apply_theme("light")
        self.assertEqual(theme.MODE, "light")
        self.assertIn(theme.PALETTES["light"]["bg"], app.styleSheet())
        win.toggle_side()
        self.assertEqual(win.side.width(), 68)
        win.apply_theme("dark")
        self.assertIn(theme.PALETTES["dark"]["bg"], app.styleSheet())
        win.deleteLater()


if __name__ == "__main__":
    unittest.main()
