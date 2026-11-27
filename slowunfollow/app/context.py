"""What every page shares: the current account, its snapshots, settings and safe list."""

from __future__ import annotations

import os
import time

from .. import config, engine, store
from ..safelist import SafeList
from ..snapshot import FILE_DATE_RE, load, looks_like_export, norm


class Context:
    def __init__(self, account=None):
        self.account = None
        self.snap = None
        self.prev = None
        self.cfg = None
        self.safe = None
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

    def save_cfg(self):
        config.save(self.account, self.cfg)

    def save_safe(self):
        self.safe.save(store.safe_list_path(self.account))

    def done(self):
        return store.read_names(store.done_path(self.account)) if self.account else set()

    def state(self):
        """The engine's state (cached: files are parsed again only when they change). Read-only."""
        return store.read_state(self.account) if self.account else {}

    def queue(self):
        return engine.read_queue(self.account) if self.account else []

    # ---- exports
    def import_paths(self, paths):
        """Read an export (zip parts or a folder), save its snapshot, switch to its account.
        Returns (snapshot, message)."""
        useful = [p for p in paths if looks_like_export(p)]
        if not useful:
            return None, ("These files have no followers/following lists. Request the download again "
                          "in JSON format with 'Followers and following' selected, for All time. "
                          "(Big exports come in several parts: add the part that has the lists.)")
        snap = load(paths)
        if not snap.owner:
            return None, "Couldn't tell which account this export belongs to."
        other = next((a for a in store.accounts() if a != snap.owner and store.list_snapshots(a)), None)
        if other:
            return None, (f"This export is from @{snap.owner}, but SlowUnfollow is set up for @{other} on this PC. "
                          f"SlowUnfollow handles one Instagram account per install: to switch, first use Settings → "
                          f"“Delete everything for this account” for @{other}.")
        store.save_snapshot(snap)
        self.set_account(snap.owner)
        return snap, f"Imported @{snap.owner}, export of {snap.taken_at or 'unknown date'}."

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

    def days_since_export(self):
        if not self.snap or not self.snap.taken_at:
            return None
        return int((time.time() - time.mktime(time.strptime(self.snap.taken_at, "%Y-%m-%d"))) // 86400)
