"""Signing in: a normal, visible Chrome window on Instagram's own login page.

The app never sees or stores the password: the user types it into instagram.com, Instagram sets
its cookies in the app's own browser profile, and only those cookies stay on this PC. When the
page shows the user's profile link, the sign-in is done. If a different account is signed in,
that is reported and nothing will run.

Result in login.json: {"state": "ok" | "other_account" | "closed" | "timeout" | "error" | "no_chrome",
                       "user": <account signed in, if known>, "at": <time>}
Progress in login_step.json while it starts, so the app can say what it waits for:
                      {"step": "waiting_engine" | "starting" | "open", "at": <time>}
"""

from __future__ import annotations

import os
import time

from . import config, store
from .engine import engine_running


def status(account):
    return store.read_json(store.file_in(account, "login.json"), {}) or {}


def step(account):
    """{"step", "at"} of the sign-in that is starting, or {}."""
    return store.read_json(store.file_in(account, "login_step.json"), {}) or {}


def _step(account, name):
    store.write_json(store.file_in(account, "login_step.json"), {"step": name, "at": time.time()})


def signed_in(account):
    """True when the last sign-in check (this window's or the cleanup's) found this account signed in
    and the cleanup hasn't seen it signed out since."""
    s = status(account)
    if s.get("state") != "ok" or s.get("user") != account:
        return False
    return store.read_state(account).get("needs_human") not in ("login", "challenge", "other_account")


def confirm(account):
    """The cleanup's own check found the account signed in: say so (written only when it changes)."""
    s = status(account)
    if s.get("state") != "ok" or s.get("user") != account:
        _write(account, "ok", account)


def _write(account, state, user=""):
    store.write_json(store.file_in(account, "login.json"), {"state": state, "user": user, "at": time.time()})


def sign_in(account, timeout=900, say=print):
    flag = store.file_in(account, "LOGIN_IN_PROGRESS")
    open(flag, "w").close()                      # asks a running engine to let go of the browser
    # closing this window doesn't sign anyone out: a sign-in that was fine before stays fine
    was_in = signed_in(account)
    try:
        if engine_running():
            _step(account, "waiting_engine")
            say("Waiting for the cleanup to release the browser...")
            time.sleep(20)
        from .browser import Instagram, chrome_path
        _step(account, "starting")
        ig = Instagram(account, config.load(account), log=say, hidden=False)
        try:
            ig.start()
        except Exception:
            if not chrome_path():
                _write(account, "no_chrome")
                say("Google Chrome isn't installed. Install it from google.com/chrome, then sign in again.")
                return "no_chrome"
            raise
        _step(account, "open")                   # the window is on screen (the page may still load)
        try:
            ig.d.get("https://www.instagram.com/accounts/login/")
            say("Sign in on Instagram's page in the window that opened (finish any code step there).")
            end = time.time() + timeout
            while time.time() < end:
                time.sleep(2)
                if not ig.alive():
                    if was_in:
                        _write(account, "ok", account)
                        say(f"The window was closed; @{account} is still signed in from before.")
                        return "ok"
                    _write(account, "closed")
                    say("The window was closed before the sign-in finished.")
                    return "closed"
                try:
                    r = ig.signed_in_as()
                except Exception:
                    continue
                user = r.get("user")
                if user == account:
                    _write(account, "ok", user)
                    say(f"Signed in as @{account}. The session is kept in the app's own browser profile.")
                    time.sleep(2)
                    return "ok"
                if user and "/accounts/" not in ig.d.current_url:
                    _write(account, "other_account", user)
                    say(f"This window is signed in as @{user}, not @{account}. Log out there and sign in "
                        f"as @{account}.")
                    # keep waiting: the user can switch accounts in the same window
            if was_in:
                _write(account, "ok", account)
                return "ok"
            _write(account, "timeout")
            return "timeout"
        finally:
            ig.quit()
    except Exception as e:
        _write(account, "error")
        say(f"Sign-in failed: {e}")
        return "error"
    finally:
        if os.path.exists(flag):
            os.remove(flag)
