"""Start over: remove everything SlowUnfollow saved on this PC, as if it had just been installed.

Settings → Start over. Everything in the data folder goes (every account's lists, cleanup, done
list, stars, settings, counters, logs, and the app's own Chrome profile with the Instagram
sign-in); the app opens on its first-run screens. Nothing on Instagram changes.

Order matters on Windows, where open files can't be deleted:
1. the engine is asked to stop (it finishes its step, closes its Chrome) and waited for; one that
   doesn't stop in time is ended (`stop_engine`)
2. the app's own Chrome windows are closed (never the user's normal Chrome), this process lets go
   of its log files, then the folder is deleted, trying again for a few seconds while Windows
   releases files (`wipe`)
No Qt here: the app shows a waiting screen around it.
"""

from __future__ import annotations

import os
import shutil
import stat
import time

from . import crashlog, engine, store
from .browser import kill_own_browsers


def stop_engine(wait=75, poll=1.0, sleep=time.sleep):
    """Stop the engine, whichever account it works for. True when none runs any more."""
    acc = engine.running_account()
    if acc is None:
        return True
    if acc == "?":                              # it runs from another data folder: not ours to stop
        return False
    open(store.file_in(acc, "STOP"), "w").close()
    end = time.time() + wait
    while time.time() < end:
        if not engine.engine_running():
            return True
        sleep(poll)
    pid = (store.read_json(engine.owner_path(), {}) or {}).get("pid")
    if pid:
        try:
            import psutil
            p = psutil.Process(int(pid))
            if "slowunfollow" in " ".join(p.cmdline()).lower() or p.name().lower().startswith("slowunfollow"):
                p.kill()
                p.wait(10)
        except Exception:                       # gone already, or not ours: checked below
            pass
    return not engine.engine_running()


def _unlock(func, path, _exc):
    """rmtree's onerror: a read-only file (some Chrome files are) is made writable and tried again."""
    try:
        os.chmod(path, stat.S_IWRITE)
        func(path)
    except OSError:
        pass


def wipe(tries=10, pause=0.5):
    """Delete the whole data folder. Returns what couldn't be deleted (files still in use), [] when
    everything is gone. Stop the engine first."""
    home = store.home()
    if not os.path.isdir(home):
        return []
    for name in os.listdir(home):
        prof = os.path.join(home, name, "browser")
        if os.path.isdir(prof):
            kill_own_browsers(prof)
    crashlog.release()
    left = []
    for _ in range(tries):
        shutil.rmtree(home, onerror=_unlock)
        if not os.path.exists(home):
            break
        time.sleep(pause)                       # Chrome and virus scanners let go of files a moment later
    if os.path.exists(home):
        left = [os.path.join(r, f) for r, _, fs in os.walk(home) for f in fs]
    store.forget()
    return left
