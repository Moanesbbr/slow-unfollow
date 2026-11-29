"""P2: details found by driving the real app (tests/qa/app_walkthrough.py).

- Home showed two different "left" numbers after a mid-run star: the engine dropped a starred person
  only when they reached the front of its list, the workflow count never did
- the removal dialog's "Type N to confirm" was invisible: Qt hides the placeholder of a centred box
  while it has focus, and that box has the focus from the start
- Start with Windows failed silently when the Startup folder didn't exist
"""

import os
import unittest
from unittest import mock

from ._base import DAY, ME, QAEngineBase, item, store


class LeftCountTests(QAEngineBase):
    def test_a_star_counts_at_once_everywhere(self):
        from slowunfollow import workflow
        self.queue([item(u, "remove") for u in self.fans[:40]])
        eng = self.make()
        self.run_until(eng, lambda: len(self.ig.clicks) >= 2)
        deep = eng.st["queue"][20]["u"]                     # far from the front of the list
        before = len(eng.st["queue"])
        safe = self.safe()
        safe.add(deep)
        safe.save()
        eng.next_item()
        self.assertEqual(len(eng.st["queue"]), before - 1)
        self.assertNotIn(deep, {i["u"] for i in eng.st["queue"]})
        self.assertNotIn(deep, {i["u"] for i in workflow.items(ME, workflow.CLEANUP)})
        self.assertEqual(len(workflow.items(ME, workflow.CLEANUP)), len(eng.st["queue"]))
        self.run_for(eng, 2 * DAY)
        self.assertNotIn(deep, self.clicked())

    def test_a_per_feature_star_only_hides_that_feature(self):
        from slowunfollow import workflow
        self.queue([item("fan0001", "remove"), item("nfb001", "unfollow")])
        safe = self.safe()
        safe.add("fan0001", feature="unfollow")             # safe from unfollowing only: still removed
        safe.save()
        self.assertEqual({i["u"] for i in workflow.items(ME, workflow.CLEANUP)}, {"fan0001", "nfb001"})

    def test_an_oddly_written_name_in_done_txt_still_counts_as_done(self):
        with open(store.done_path(ME), "w", encoding="utf-8") as fh:
            fh.write("@Fan0003   # removed by hand\n")
        self.queue([item("Fan0003", "remove"), item("fan0004", "remove")])
        eng = self.make()
        eng.load_queue_if_changed()
        self.assertEqual(eng.next_item()["u"], "fan0004")


class AlertTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6 import QtWidgets
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_the_number_to_type_is_shown_on_its_own_line(self):
        from PySide6 import QtWidgets
        from slowunfollow.app.widgets import Alert
        a = Alert(None, "Removals can't be undone", "This removes 247 followers.",
                  [("no", "Cancel", None), ("yes", "Remove 247 followers", "primary")], number=247)
        self.assertIn("Type 247 to confirm", [lbl.text() for lbl in a.findChildren(QtWidgets.QLabel)])
        self.assertFalse(a.main.isEnabled())
        a.input.setText("2,47")
        self.assertTrue(a.main.isEnabled())
        plain = Alert(None, "Stop", "Sure?", [("ok", "OK", "primary")])
        self.assertFalse(any("to confirm" in lbl.text() for lbl in plain.findChildren(QtWidgets.QLabel)))


class StartupTests(QAEngineBase):
    def test_start_with_windows_creates_a_missing_startup_folder(self):
        from slowunfollow.app import procs
        appdata = os.path.join(self.tmp.name, "appdata")
        with mock.patch.dict(os.environ, {"APPDATA": appdata}):
            self.assertFalse(procs.startup_installed())
            procs.install_startup()
            self.assertEqual(procs.startup_installed(), os.name == "nt")
            self.assertTrue(procs.startup_path().endswith(".lnk"))     # a shortcut, never a script
            target, args = procs.startup_command()
            self.assertTrue(target.lower().endswith(".exe"))
            self.assertEqual(args, "-m slowunfollow app --hidden")
            procs.uninstall_startup()
            self.assertFalse(os.path.exists(procs.startup_path()))

    def test_an_old_startup_script_becomes_a_shortcut(self):
        from slowunfollow.app import procs
        appdata = os.path.join(self.tmp.name, "appdata")
        with mock.patch.dict(os.environ, {"APPDATA": appdata}):
            os.makedirs(os.path.dirname(procs.startup_path()))
            for name in procs.LEGACY_STARTUP_NAMES:
                open(procs.startup_path(name), "w").close()
            procs.migrate_startup()
            self.assertTrue(procs.startup_installed())
            self.assertFalse(any(os.path.exists(procs.startup_path(n)) for n in procs.LEGACY_STARTUP_NAMES))


class QuitTests(QAEngineBase):
    """Quit stops the cleanup for good (the app leaves a "stopped" engine alone, also after a
    reboot); the installer's stop for an update doesn't (the updated app starts it again)."""

    def stop_with(self, text):
        self.queue([item(u, "remove") for u in self.fans[:10]])
        eng = self.make()
        self.run_for(eng, 600)
        with open(store.file_in(ME, "STOP"), "w", encoding="utf-8") as fh:
            fh.write(text)
        eng.loop()
        self.assertFalse(os.path.exists(store.file_in(ME, "STOP")))
        return store.read_json(store.file_in(ME, "state.json"))["status"]

    def test_quit_stops_for_good(self):
        self.assertEqual(self.stop_with(""), "stopped")

    def test_an_update_only_pauses(self):
        self.assertNotEqual(self.stop_with("update"), "stopped")


if __name__ == "__main__":
    unittest.main()
