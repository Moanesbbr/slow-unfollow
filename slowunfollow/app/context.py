"""What every page shares: the current account, its snapshots, settings and safe list."""

from __future__ import annotations

import os
import time

from .. import activity, config, engine, store
from ..safelist import SafeList
from ..snapshot import FILE_DATE_RE, date_limited, is_html_export, load, looks_like_export, norm

HTML_MSG = ("This is the <b>HTML</b> version of your Instagram download (Instagram's default). SlowUnfollow "
            "needs the <b>JSON</b> one. Request it again: Create export → your account → Export to device → "
            "Customize information: only “Followers and following” · Date range: <b>All time</b> · Format: "
            "<b>JSON</b> → Start export.")
RANGE_MAYBE_MSG = ("Your lists only go back to {first}. If the download was requested for a date range "
                   "(Instagram picks “Last year” by default), older followers are missing and SlowUnfollow "
                   "would take them for people who don't follow you back. Request it again with Date range "
                   "<b>All time</b>, unless your account really is that new.")


class Context:
    def __init__(self, account=None):
        self.account = None
        self.snap = None
        self.prev = None
        self.cfg = None
        self.safe = None
        self.activity = None
        self.skipped_downloads = set()     # dates of newer downloads the user said "Later" to (this session)
        self.import_problem = ""           # why the last import_paths refused ("html", "range_sure", ...)
        self._done_log = (None, [])        # (done.txt path and mtime, its entries)
        accs = store.accounts()
        last = (store.read_json(os.path.join(store.home(), "app.json"), {}) or {}).get("account")
        account = account or (last if last in accs else (accs[0] if accs else None))
        if account:
            self.set_account(account)

    # ---- account
    def set_account(self, account):
        self.account = norm(account)
        self.set_app_setting("account", self.account)
        self.reload()

    @staticmethod
    def app_settings():
        """Settings that belong to the app, not to an account (last account, theme)."""
        return store.read_json(os.path.join(store.home(), "app.json"), {}) or {}

    def set_app_setting(self, key, value):
        d = self.app_settings()
        d[key] = value
        store.write_json(os.path.join(store.home(), "app.json"), d)

    def reload(self):
        a = self.account
        if not a:
            return
        files = store.list_snapshots(a)
        self.snapshot_files = files
        self.snap = store.load_snapshot_file(files[-1]) if files else None
        self.prev = store.load_snapshot_file(files[-2]) if len(files) > 1 else None
        self.cfg = config.load(a)
        self.safe = SafeList(store.safe_list_path(a))
        self.activity = activity.load(a)                  # from a full download; None until there is one

    def save_cfg(self):
        config.save(self.account, self.cfg)

    def save_safe(self):
        self.safe.save(store.safe_list_path(self.account))

    def done(self):
        return store.read_names(store.done_path(self.account)) if self.account else set()

    def done_log(self):
        """done.txt as [(username, pill, colour, when)] in the order done; read again only when it changed."""
        from .people_data import read_done
        p = store.done_path(self.account)
        try:
            key = (p, os.stat(p).st_mtime_ns)
        except OSError:
            return []
        if key != self._done_log[0]:
            self._done_log = (key, read_done(p))
        return self._done_log[1]

    def state(self):
        """The engine's state (cached: files are parsed again only when they change). Read-only."""
        return store.read_state(self.account) if self.account else {}

    def queue(self):
        return engine.read_queue(self.account) if self.account else []

    # ---- exports
    def import_paths(self, paths, allow_recent=False):
        """Read an export (zip parts or a folder), save its snapshot, switch to its account.
        Returns (snapshot, message). On refusal `self.import_problem` says why ("html", "range_sure",
        "range_maybe": the last one the user may override with allow_recent=True)."""
        self.import_problem = ""
        useful = [p for p in paths if looks_like_export(p)]
        if not useful:
            if any(is_html_export(p) for p in paths):
                self.import_problem = "html"
                return None, HTML_MSG
            return None, ("These files have no followers/following lists. Request the download again: "
                          "Customize information → only “Followers and following”, Date range "
                          "<b>All time</b>, Format <b>JSON</b>. (Big exports come in several parts: add the "
                          "part that has the lists.)")
        snap = load(paths)
        if not snap.owner:
            return None, "Couldn't tell which account this export belongs to."
        other = next((a for a in store.accounts() if a != snap.owner and store.list_snapshots(a)), None)
        if other:
            return None, (f"This export is from @{snap.owner}, but SlowUnfollow is set up for @{other} on this PC. "
                          f"SlowUnfollow handles one Instagram account per install: to switch, first use Settings → "
                          f"“Delete everything for this account” for @{other}.")
        prev = self.snap if self.snap is not None and self.account == snap.owner else None
        verdict, first = date_limited(snap, prev, self.done() if prev is not None else ())
        if verdict == "sure":
            self.import_problem = "range_sure"
            return None, (f"This download only goes back to {first}: it was requested for a date range, not "
                          "All time (Instagram picks “Last year” by default). Older followers aren't in it, so "
                          "SlowUnfollow would take them for people who don't follow you back. Nothing was "
                          "changed. Request it again with Date range <b>All time</b>.")
        if verdict == "maybe" and not allow_recent:
            self.import_problem = "range_maybe"
            return None, RANGE_MAYBE_MSG.format(first=first)
        store.save_snapshot(snap)
        self.set_account(snap.owner)
        msg = f"Imported @{snap.owner}, export of {snap.taken_at or 'unknown date'}."
        if activity.has_activity(paths):                  # a full download: read the rest too (a few seconds)
            self.read_activity(paths)
            msg += " Your full download was read too: everything is unlocked."
        return snap, msg

    def read_activity(self, paths, progress=None):
        """Read a full download's activity (likes, chats as counts, logins, media...) and keep it."""
        act = activity.read(paths, progress)
        activity.save(self.account, act)
        self.activity = act
        return act

    def full_download_in_downloads(self):
        """All parts of a full download of this account waiting in Downloads, or []."""
        return activity.find_full_download(os.path.expanduser("~/Downloads"), self.account) if self.account else []

    def exports_in_downloads(self):
        """Export zips in ~/Downloads that aren't imported yet: [(path, owner, date)]."""
        d = os.path.expanduser("~/Downloads")
        if not os.path.isdir(d):
            return []
        have = {(a, os.path.basename(f)[:-5]) for a in store.accounts() for f in store.list_snapshots(a)}
        out = []
        for f in sorted(os.listdir(d)):
            m = FILE_DATE_RE.search(f)
            if not (f.lower().endswith(".zip") and m):
                continue
            owner, date = norm(m.group(1)), m.group(2)
            if (owner, date) in have:
                continue
            p = os.path.join(d, f)
            if time.time() - os.path.getmtime(p) < 120:     # still downloading
                continue
            if looks_like_export(p):
                out.append((p, owner, date))
        return out

    def html_downloads(self):
        """Instagram downloads in ~/Downloads in HTML format (unreadable here), newest first:
        [(path, owner, date)]. Shown so the user isn't left waiting for a zip that never works."""
        d = os.path.expanduser("~/Downloads")
        if not os.path.isdir(d):
            return []
        out = []
        for f in os.listdir(d):
            m = FILE_DATE_RE.search(f)
            p = os.path.join(d, f)
            if f.lower().endswith(".zip") and m and time.time() - os.path.getmtime(p) >= 120 and is_html_export(p):
                out.append((p, norm(m.group(1)), m.group(2)))
        return sorted(out, key=lambda x: x[2], reverse=True)

    def days_since_export(self):
        if not self.snap or not self.snap.taken_at:
            return None
        return int((time.time() - time.mktime(time.strptime(self.snap.taken_at, "%Y-%m-%d"))) // 86400)
