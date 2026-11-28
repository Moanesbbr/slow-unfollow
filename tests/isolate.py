"""Point SLOWUNFOLLOW_HOME at a throwaway folder for one test (or one test class), and put back what
was there before when it ends. Never just remove it: a session may have set its own isolated folder,
and a later test would then fall back to the real %APPDATA%\\SlowUnfollow."""

import os


def set_home(test, path):
    """test: a TestCase instance (from setUp) or class (from setUpClass)."""
    before = os.environ.get("SLOWUNFOLLOW_HOME")
    os.environ["SLOWUNFOLLOW_HOME"] = path
    add = test.addClassCleanup if isinstance(test, type) else test.addCleanup
    add(_restore, before)


def _restore(before):
    if before is None:
        os.environ.pop("SLOWUNFOLLOW_HOME", None)
    else:
        os.environ["SLOWUNFOLLOW_HOME"] = before
