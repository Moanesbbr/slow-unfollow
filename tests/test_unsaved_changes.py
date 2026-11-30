"""People page: changed filters that weren't saved are said plainly (Save / Revert), and leaving the
page asks. Also the big-accounts picker and the active-hours default."""

import os
import random
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from slowunfollow import config, engine, store, workflow  # noqa: E402
from tests.isolate import set_home  # noqa: E402

try:
    from PySide6 import QtWidgets
    HAVE_QT = True
except ImportError:
    HAVE_QT = False


class ActiveHours(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        set_home(self, os.path.join(self.tmp.name, "home"))
        self.addCleanup(store.forget)

    def test_default_runs_past_midnight(self):
        from slowunfollow import pace
        from datetime import datetime
        cfg = config.load("me.account")
        self.assertEqual(cfg["active_hours"], ["08:00", "02:00"])
        at = lambda h, m=0: datetime(2026, 12, 1, h, m).timestamp()       # noqa: E731
        self.assertTrue(pace.in_active_hours(cfg, at(1, 30)))
        self.assertTrue(pace.in_active_hours(cfg, at(23, 45)))
        self.assertFalse(pace.in_active_hours(cfg, at(4)))

    def test_old_untouched_default_moves_but_a_choice_stays(self):
        store.write_json(config.path("me.account"), {"active_hours": ["08:00", "23:30"]})
        self.assertEqual(config.load("me.account")["active_hours"], ["08:00", "02:00"])
        store.write_json(config.path("me.account"), {"active_hours": ["08:00", "23:30"], "active_hours_set": True})
        self.assertEqual(config.load("me.account")["active_hours"], ["08:00", "23:30"])
        store.write_json(config.path("me.account"), {"active_hours": ["09:00", "22:00"]})
        self.assertEqual(config.load("me.account")["active_hours"], ["09:00", "22:00"])


@unittest.skipUnless(HAVE_QT, "PySide6 not installed")
class PeopleUnsaved(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        home = os.path.join(self.tmp.name, "home")
        set_home(self, home)
        self.addCleanup(store.forget)
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(engine, "running_account", return_value=None).start()
        self.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
        from slowunfollow.app import preview
        from slowunfollow.app.context import Context
        self.acc = preview.demo_account(home, random.Random(2))      # a cleanup is already planned
        self.ctx = Context(self.acc)

    def page(self):
        from slowunfollow.app.people import PeoplePage
        p = PeoplePage(self.ctx, lambda *a: None)
        p.refresh()
        return p

    def test_a_change_is_said_and_can_be_reverted(self):
        self.assertTrue(workflow.items(self.acc, workflow.CLEANUP))
        p = self.page()
        self.assertFalse(p.dirty())
        self.assertFalse(p.revert_b.isVisibleTo(p))
        was = p.t_ver.on()
        p.t_ver.switch.setChecked(not was)
        p.rebuild()
        self.assertTrue(p.dirty())
        self.assertIn("Unsaved changes", p.summary.text())
        self.assertIn("still uses your previous choices", p.summary.text())
        self.assertTrue(p.revert_b.isVisibleTo(p))
        self.assertEqual(p.apply_b.text(), "Save and update cleanup")
        p.t_ver.switch.setChecked(was)                  # back as it was: not a change
        p.rebuild()
        self.assertFalse(p.dirty())
        p.t_ver.switch.setChecked(not was)
        p.revert()
        self.assertFalse(p.dirty())
        self.assertEqual(p.t_ver.on(), was)
        self.assertNotIn("Unsaved", p.summary.text())

    def test_big_accounts_are_a_few_choices(self):
        p = self.page()
        p.t_big.switch.setChecked(True)
        p.big.buttons["100000"].click()
        self.assertEqual(p.settings["keep_min_followers"], 100_000)
        p.big.setValue(25_000)                            # an older saved value: the nearest choice
        self.assertEqual(p.big.value(), 30_000)

    def test_leaving_asks_and_each_answer_does_what_it_says(self):
        from slowunfollow.app import main
        win = main.Window(self.ctx)
        self.addCleanup(win.deleteLater)
        win.show()
        win.go("people")
        people = win.page("people")
        people.t_ver.switch.setChecked(not people.t_ver.on())
        self.assertTrue(people.dirty())
        with mock.patch.object(main, "ask", return_value="stay") as ask:
            win.go("home")
        ask.assert_called_once()
        self.assertEqual(win.current_key(), "people")             # stayed
        with mock.patch.object(main, "ask", return_value="discard"):
            win.go("home")
        self.assertEqual(win.current_key(), "home")
        self.assertFalse(people.dirty())                          # reverted
        win.go("people")
        with mock.patch.object(main, "ask") as ask:               # nothing changed: no question
            win.go("home")
        ask.assert_not_called()
        win.hide()


if __name__ == "__main__":
    unittest.main()
