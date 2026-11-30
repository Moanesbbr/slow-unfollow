"""Crash log and bug-report text.

The app runs under pythonw (no console), and the engine and the sign-in window run as background
processes, so an uncaught error would otherwise vanish. install(name) sends every uncaught error
(main thread, other threads, Qt slots) to logs/<name>.log in the data folder, and hard crashes
(the interpreter itself dying) to logs/<name>-fatal.log.

bug_report() builds the text behind Settings → "Copy log for a bug report": versions plus the end
of each log, with every username replaced by @user and the Windows user folder by ~, so it can be
pasted into a public GitHub issue. Nothing is ever sent anywhere by SlowUnfollow itself.
"""

from __future__ import annotations

import faulthandler
import logging
import logging.handlers
import os
import platform
import re
import sys
import threading
import traceback
from collections import deque

from . import __version__, store

LOG_NAMES = ("app", "engine", "login")
WORD_RE = re.compile(r"@?[A-Za-z0-9._]+")
_fatal_files = []


def logs_dir():
    d = os.path.join(store.home(), "logs")
    os.makedirs(d, exist_ok=True)
    return d


def install(name, on_error=None):
    """Log uncaught errors of this process to logs/<name>.log. on_error(summary, path) is called
    after logging (the app uses it to show a message box). Returns the logger."""
    path = os.path.join(logs_dir(), f"{name}.log")
    lg = logging.getLogger(f"slowunfollow.crash.{name}")
    lg.setLevel(logging.INFO)
    lg.propagate = False
    if not lg.handlers:
        h = logging.handlers.RotatingFileHandler(path, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S"))
        lg.addHandler(h)
    lg.info(f"{name} started: SlowUnfollow {__version__}, Python {platform.python_version()}, {platform.platform()}")

    def hook(etype, value, tb):
        if issubclass(etype, KeyboardInterrupt):
            return sys.__excepthook__(etype, value, tb)
        lg.error("uncaught error:\n" + "".join(traceback.format_exception(etype, value, tb)).rstrip())
        if on_error:
            try:
                on_error(f"{etype.__name__}: {value}", path)
            except Exception:
                lg.error("the error message itself failed:\n" + traceback.format_exc().rstrip())

    sys.excepthook = hook
    threading.excepthook = lambda a: hook(a.exc_type, a.exc_value, a.exc_traceback)
    try:
        fh = open(os.path.join(logs_dir(), f"{name}-fatal.log"), "a", encoding="utf-8")
        faulthandler.enable(fh)
        _fatal_files.append(fh)                # must stay open for the life of the process
    except (OSError, RuntimeError, ValueError):
        pass
    return lg


def release():
    """Close this process's log files (Start over deletes the folder they're in). install() opens
    them again."""
    for name, lg in list(logging.Logger.manager.loggerDict.items()):
        if name.startswith("slowunfollow.crash.") and isinstance(lg, logging.Logger):
            for h in list(lg.handlers):
                lg.removeHandler(h)
                h.close()
    try:
        faulthandler.disable()
    except (RuntimeError, ValueError):
        pass
    while _fatal_files:
        _fatal_files.pop().close()


def redact(text, names):
    """Replace every @mention and every word that is a known username with '@user'.
    Over-redacting a common word that happens to be someone's username is fine; leaking one isn't."""
    names = {n.lower() for n in names if n}

    def sub(m):
        w = m.group(0)
        if w.startswith("@") or w.lower().strip(".") in names or w.lower() in names:
            return "@user"
        return w
    text = text.replace(os.path.expanduser("~"), "~")
    return WORD_RE.sub(sub, text)


def _tail(path, n):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return [line.rstrip("\n") for line in deque(fh, n)]
    except OSError:
        return []


def _versions():
    from importlib import metadata
    out = []
    for pkg in ("selenium", "PySide6"):
        try:
            out.append(f"{pkg} {metadata.version(pkg)}")
        except metadata.PackageNotFoundError:
            out.append(f"{pkg} missing")
    return ", ".join(out)


def log_handled(name, what):
    """Inside an `except`: log the error being handled to logs/<name>.log, for errors the app
    catches to keep going. Quiet when install(name) didn't run in this process (tests, previews)."""
    lg = logging.getLogger(f"slowunfollow.crash.{name}")
    if lg.handlers:
        lg.error(f"{what}:\n" + traceback.format_exc().rstrip())


def bug_report(account=None, names=(), lines=120):
    """Redacted text for a bug report: versions + the end of the app, engine, login and activity logs."""
    parts = [f"SlowUnfollow {__version__} · Python {platform.python_version()} · {platform.platform()} · {_versions()}"]
    files = [(f"{n}.log", os.path.join(logs_dir(), f"{n}.log")) for n in LOG_NAMES]
    if account:
        files.append(("activity.log", os.path.join(store.home(), account, "activity.log")))
    for title, path in files:
        got = _tail(path, lines)
        if got:
            parts.append(f"\n----- {title} (last {len(got)} lines) -----")
            parts.extend(got)
    return redact("\n".join(parts), set(names) | ({account} if account else set()))
