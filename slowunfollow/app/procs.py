"""Starting the background engine and the sign-in window as separate processes, and starting with
Windows. Separate processes, so closing the app window never stops a running cleanup."""

from __future__ import annotations

import os
import subprocess
import sys

from .. import engine, store

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STARTUP_NAME = "SlowUnfollow.vbs"
LEGACY_STARTUP_NAME = "Mutuals.vbs"          # the app's earlier name


def python(windowed=True):
    exe = sys.executable
    if windowed:
        w = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.exists(w):
            return w
    return exe


def _env():
    env = dict(os.environ)
    env["PYTHONPATH"] = ROOT + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return env


def _spawn(args):
    flags = 0
    if os.name == "nt":
        flags = subprocess.CREATE_NO_WINDOW | getattr(subprocess, "DETACHED_PROCESS", 0)
    return subprocess.Popen([python(), "-m", "slowunfollow", *args], cwd=ROOT, env=_env(), creationflags=flags,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def engine_running():
    return engine.engine_running()


def running_for(account):
    """True when the engine runs and works for this account. An engine that doesn't say whose it is
    runs from another data folder (a test copy): not ours."""
    return engine.running_account() == account


def start_engine(account):
    """Start the engine for `account`. Returns (state, message), state being:
    'started'   a new engine process was launched
    'running'   it already runs for this account (it picks up a new queue within a minute)
    'other'     it runs for another account: nothing started, the message says which"""
    other = engine.running_account()
    if other == account:
        return "running", "The cleanup is already running; it picks up the new list within a minute."
    if other == "?":                                    # it runs from another data folder (a test copy)
        return "other", ("A cleanup is already running on this PC, from another SlowUnfollow data folder. Only "
                         "one runs at a time (one action stream per PC): stop that one first.")
    if other is not None:
        return "other", (f"The cleanup is running for @{other}, not @{account}. Only one account can run "
                         f"on this PC at a time: stop it first (Settings → Stop the cleanup).")
    stop = store.file_in(account, "STOP")
    if os.path.exists(stop):
        os.remove(stop)
    _spawn(["--account", account, "run"])
    return "started", "The cleanup started. It works at a human pace in the background."


def stop_engine(account):
    """Ask the running engine to stop, whichever account it works for. False when none runs."""
    running = engine.running_account()
    if running is None or running == "?":             # none, or another data folder's: not ours to stop
        return False
    target = running
    open(store.file_in(target, "STOP"), "w").close()
    return True


def start_login(account):
    return _spawn(["--account", account, "login"])


def startup_path(name=STARTUP_NAME):
    return os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup", name)


def startup_installed():
    return os.name == "nt" and os.path.exists(startup_path())


def install_startup():
    vbs = (f'Set sh = CreateObject("Wscript.Shell")\r\n'
           f'sh.CurrentDirectory = "{ROOT}"\r\n'
           # style 1, not 0: a hidden start makes Windows swallow the window's first show later
           f'sh.Run """{python()}"" -m slowunfollow app --hidden", 1, False\r\n')
    os.makedirs(os.path.dirname(startup_path()), exist_ok=True)     # missing on some redirected profiles
    with open(startup_path(), "w", encoding="mbcs") as fh:
        fh.write(vbs)


def uninstall_startup():
    if os.path.exists(startup_path()):
        os.remove(startup_path())


def migrate_startup():
    """An old "Mutuals.vbs" start-up entry runs a module that no longer exists: replace it."""
    old = startup_path(LEGACY_STARTUP_NAME)
    if os.name == "nt" and os.path.exists(old):
        try:
            os.remove(old)
            install_startup()
        except OSError:
            pass
