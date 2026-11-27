"""Signing in: a normal, visible Chrome window on Instagram's own login page.

The app never sees or stores the password: the user types it into instagram.com, Instagram sets
its cookies in the app's own browser profile, and only those cookies stay on this PC. When the
page shows the user's profile link, the sign-in is done. If a different account is signed in,
that is reported and nothing will run.

Result in login.json: {"state": "ok" | "other_account" | "closed" | "timeout" | "error",
                       "user": <account signed in, if known>, "at": <time>}
"""

from __future__ import annotations

import os
import time

from . import config, store
from .engine import engine_running




def status(account):
    return store.read_json(store.file_in(account, "login.json"), {}) or {}


def _write(account, state, user=""):
    store.write_json(store.file_in(account, "login.json"), {"state": state, "user": user, "at": time.time()})


def sign_in(account, timeout=900, say=print):
    flag = store.file_in(account, "LOGIN_IN_PROGRESS")
    open(flag, "w").close()                      # asks a running engine to let go of the browser
    try:
        if engine_running():
            say("Waiting for the cleanup to release the browser...")
            time.sleep(20)
        from .browser import Instagram
        ig = Instagram(account, config.load(account), log=say, hidden=False)
        ig.start()
        try:
            ig.d.get("https://www.instagram.com/accounts/login/")
            say("Sign in on Instagram's page in the window that opened (finish any code step there).")
            end = time.time() + timeout
            while time.time() < end:
                time.sleep(4)
                if not ig.alive():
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
