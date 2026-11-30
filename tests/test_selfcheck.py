"""The install check and the plain error messages (0.1.0/0.1.1 shipped without Selenium's Chrome modules)."""

import os
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from slowunfollow import engine, selfcheck  # noqa: E402


class SelfCheckTests(unittest.TestCase):
    def test_nothing_missing_from_source(self):
        self.assertEqual(selfcheck.problems(), [])

    def test_a_missing_module_is_reported(self):
        old = list(selfcheck.MODULES)
        selfcheck.MODULES.append("selenium.webdriver.no_such_part")
        try:
            found = selfcheck.problems()
        finally:
            selfcheck.MODULES[:] = old
        self.assertEqual(len(found), 1)
        self.assertIn("no_such_part", found[0])

    def test_command_writes_ok_and_exits_0(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "r.txt")
            env = dict(os.environ, SLOWUNFOLLOW_HOME=d, PYTHONPATH=ROOT)
            r = subprocess.run([sys.executable, "-m", "slowunfollow", "selfcheck", "--out", out],
                               env=env, cwd=ROOT, timeout=120)
            self.assertEqual(r.returncode, 0)
            with open(out, encoding="utf-8") as fh:
                self.assertEqual(fh.read(), "ok\n")

    def test_browser_imports_chrome_by_full_path(self):
        # `from selenium import webdriver` + `webdriver.Chrome` is the lazy import PyInstaller misses
        with open(os.path.join(ROOT, "slowunfollow", "browser.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotRegex(src, r"from selenium import webdriver\b")
        self.assertNotRegex(src, r"webdriver\.(Chrome|ChromeOptions)\(")

    def test_every_selenium_import_is_checked(self):
        with open(os.path.join(ROOT, "slowunfollow", "browser.py"), encoding="utf-8") as fh:
            used = set(re.findall(r"from (selenium[\w.]*) import", fh.read()))
        self.assertTrue(used)
        self.assertEqual(used - set(selfcheck.MODULES), set())


class ExplainErrorTests(unittest.TestCase):
    def test_missing_part_says_update(self):
        msg = engine.explain_error(ModuleNotFoundError("No module named 'selenium.webdriver.chrome.options'"))
        self.assertIn("missing one of its own parts", msg)
        self.assertIn("Check for updates", msg)
        self.assertNotIn("ModuleNotFoundError", msg)

    def test_chrome_not_starting(self):
        SessionNotCreatedException = type("SessionNotCreatedException", (Exception,), {})
        self.assertIn("Google Chrome did not start", engine.explain_error(SessionNotCreatedException("x")))

    def test_no_internet(self):
        self.assertIn("no internet", engine.explain_error(Exception("net::ERR_INTERNET_DISCONNECTED")))

    def test_anything_else_names_the_error_and_the_way_to_report_it(self):
        msg = engine.explain_error(KeyError("x"))
        self.assertIn("3 times in a row (KeyError)", msg)
        self.assertIn("Report a problem", msg)


if __name__ == "__main__":
    unittest.main()
