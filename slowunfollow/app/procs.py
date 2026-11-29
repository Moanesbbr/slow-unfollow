"""Starting the background engine and the sign-in window as separate processes, and starting with
Windows. Separate processes, so closing the app window never stops a running cleanup."""

from __future__ import annotations

import os
import subprocess
import sys

from .. import engine, store

FROZEN = bool(getattr(sys, "frozen", False))  # the packaged SlowUnfollow.exe (PyInstaller)
ROOT = (os.path.dirname(sys.executable) if FROZEN
        else os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
# Start with Windows = a plain shortcut in the Startup folder, made with Windows' own shortcut API.
# Not a .vbs script (the app's earlier entry): a new program writing a script into Startup is what
# malware does, and antivirus behaviour checks (Kaspersky, seen 2026-11-29) kill the app for it.
STARTUP_NAME = "SlowUnfollow.lnk"
LEGACY_STARTUP_NAMES = ("SlowUnfollow.vbs", "Mutuals.vbs")


def command(*args):
    """The command line that runs `slowunfollow <args>`: the .exe itself when packaged (it takes the
    same arguments as `python -m slowunfollow`), else Python without a console."""
    if FROZEN:
        return [sys.executable, *args]
    return [python(), "-m", "slowunfollow", *args]


def python(windowed=True):
    exe = sys.executable
    if windowed:
        w = os.path.join(os.path.dirname(exe), "pythonw.exe")
        if os.path.exists(w):
            return w
    return exe


def _env():
    env = dict(os.environ)
    if not FROZEN:
        env["PYTHONPATH"] = ROOT + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    return env


def _spawn(args):
    flags = 0
    if os.name == "nt":
        flags = subprocess.CREATE_NO_WINDOW | getattr(subprocess, "DETACHED_PROCESS", 0)
    return subprocess.Popen(command(*args), cwd=ROOT, env=_env(), creationflags=flags,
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
    """A shortcut that opens the app in the tray (`app --hidden`). The window shows normally (not
    minimized/hidden): a hidden start makes Windows swallow the window's first show later."""
    import pythoncom
    from win32com.shell import shell
    target, *args = command("app", "--hidden")
    os.makedirs(os.path.dirname(startup_path()), exist_ok=True)     # missing on some redirected profiles
    pythoncom.CoInitialize()
    try:
        link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER,
                                          shell.IID_IShellLink)
        link.SetPath(target)
        link.SetArguments(subprocess.list2cmdline(args))
        link.SetWorkingDirectory(ROOT)
        link.SetDescription("SlowUnfollow (opens in the tray)")
        if FROZEN:
            link.SetIconLocation(sys.executable, 0)
        link.QueryInterface(pythoncom.IID_IPersistFile).Save(startup_path(), 0)
    except pythoncom.com_error as e:                # callers handle OSError (a message, or nothing)
        raise OSError(f"Couldn't create the start-up shortcut: {e}") from e
    finally:
        pythoncom.CoUninitialize()


def startup_command():
    """(target, arguments) of the installed start-up shortcut, or None."""
    if not startup_installed():
        return None
    import pythoncom
    from win32com.shell import shell
    pythoncom.CoInitialize()
    try:
        link = pythoncom.CoCreateInstance(shell.CLSID_ShellLink, None, pythoncom.CLSCTX_INPROC_SERVER,
                                          shell.IID_IShellLink)
        link.QueryInterface(pythoncom.IID_IPersistFile).Load(startup_path())
        return link.GetPath(0)[0], link.GetArguments()
    finally:
        pythoncom.CoUninitialize()


def uninstall_startup():
    for name in (STARTUP_NAME, *LEGACY_STARTUP_NAMES):
        if os.path.exists(startup_path(name)):
            os.remove(startup_path(name))


def migrate_startup():
    """An older start-up script (.vbs) becomes the shortcut. "Mutuals.vbs" also ran a module that no
    longer exists."""
    if os.name != "nt":
        return
    old = [startup_path(n) for n in LEGACY_STARTUP_NAMES if os.path.exists(startup_path(n))]
    if not old:
        return
    try:
        for p in old:
            os.remove(p)
        install_startup()
    except Exception:                               # a start-up entry must never stop the app
        pass
