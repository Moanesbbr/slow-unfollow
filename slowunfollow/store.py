"""Where SlowUnfollow keeps its data, and the compact snapshot files.

Data lives outside the program folder so the code can be shared (open source) without anyone's
personal data in it:

    %APPDATA%\\SlowUnfollow\\<account>\\            (Windows)   or  ~/.slowunfollow/<account>/
        snapshots/2026-11-17.json            the lists from one export, a few hundred KB
        settings.json                        pace, hours, rules, notifications
        safe_list.json
        done.txt                             every account already handled (one per line, # note)
        queue.json                           what the cleanup will do, in order (written by the app)
        state.json (+ .bak)                  counters and limits of the running cleanup
        activity.log                         every event
        uptime.json                          when this PC is usually on (learned)
        browser/                             the app's own Chrome profile (your Instagram session)
        shots/                               screenshots of anything unexpected

Set SLOWUNFOLLOW_HOME to use another folder (tests do). The app was called "Mutuals" before
2026-11-27: its %APPDATA%\\Mutuals folder is moved here once, and the old MUTUALS_* variables still work.
"""

from __future__ import annotations

import json
import os
import shutil
import time

from .snapshot import LIST_FILES, Entry, Snapshot, norm

FORMAT = 1


def write_json(path, data, indent=1):
    """Write atomically and flush to disk first (the PC can lose power mid-write).
    SLOWUNFOLLOW_NO_FSYNC=1 skips the disk flush (tests simulate days and save thousands of times)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    text = json.dumps(data, indent=indent, ensure_ascii=False, separators=None if indent else (",", ":"))
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)                  # dumps (C encoder) + one write: much faster than json.dump
        fh.flush()
        if not env("NO_FSYNC"):
            os.fsync(fh.fileno())
    replace(tmp, path)
    _cache.pop(path, None)              # never serve this process its own old copy of a file it just wrote


def replace(src, dst, tries=6):
    """os.replace, tried again for about a second when Windows says "access denied": a virus scanner,
    the search indexer or a backup tool can hold a file that was just written for a moment."""
    for i in range(tries):
        try:
            return os.replace(src, dst)
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.05 * (i + 1))


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def read_text(path, default=None):
    try:
        with open(path, encoding="utf-8") as fh:
            return fh.read()
    except (OSError, ValueError):
        return default


_cache = {}


def read_json_cached(path, default=None):
    """read_json, but parsed again only when the file changed (the app polls the engine's files;
    the result is shared, so don't modify it)."""
    try:
        st = os.stat(path)
    except OSError:
        _cache.pop(path, None)
        return default
    key = (st.st_mtime_ns, st.st_size)
    hit = _cache.get(path)
    if hit and hit[0] == key:
        return hit[1]
    data = read_json(path, default)
    _cache[path] = (key, data)
    return data


def read_state(account):
    """The engine's state as the app and `status` see it: state.json plus the work queue."""
    st = read_json_cached(file_in(account, "state.json"), {}) or {}
    if "queue" not in st:
        st = dict(st)
        st["queue"] = read_json_cached(file_in(account, "work_queue.json"), []) or []
    return st


def append_line(path, line):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(line.rstrip("\n") + "\n")


def file_in(account, name):
    return os.path.join(account_dir(account), name)


def browser_profile(account):
    return file_in(account, "browser")


def delete_account(account):
    """Remove everything saved for one account (snapshots, settings, browser session)."""
    d = os.path.join(home(), norm(account) or "_unknown")
    if os.path.isdir(d):
        shutil.rmtree(d)
    _made.discard(d)


def env(name):
    """SLOWUNFOLLOW_<name>, or the old MUTUALS_<name> (the app's earlier name)."""
    return os.environ.get(f"SLOWUNFOLLOW_{name}") or os.environ.get(f"MUTUALS_{name}")


_home = None


def home():
    h = env("HOME")
    if h:
        return h
    global _home
    if _home is None:
        _home = _default_home()
    return _home


def _default_home():
    """%APPDATA%\\SlowUnfollow; moves the old %APPDATA%\\Mutuals folder there the first time.
    If the move fails (files in use), the old folder keeps being used: nothing is ever lost."""
    if os.name == "nt" and os.environ.get("APPDATA"):
        new = os.path.join(os.environ["APPDATA"], "SlowUnfollow")
        old = os.path.join(os.environ["APPDATA"], "Mutuals")
    else:
        new = os.path.join(os.path.expanduser("~"), ".slowunfollow")
        old = os.path.join(os.path.expanduser("~"), ".mutuals")
    return migrate_home(old, new)


def migrate_home(old, new):
    """The folder to use: `new`, after moving `old` there if only `old` exists."""
    if os.path.isdir(old) and not os.path.exists(new):
        try:
            os.replace(old, new)
        except OSError:
            return old
    return new


_made = set()


def account_dir(account):
    d = os.path.join(home(), norm(account) or "_unknown")
    if d not in _made or not os.path.isdir(d):
        os.makedirs(os.path.join(d, "snapshots"), exist_ok=True)
        _made.add(d)
    return d


def safe_list_path(account):
    return os.path.join(account_dir(account), "safe_list.json")


def done_path(account):
    return os.path.join(account_dir(account), "done.txt")


def read_names(path):
    if not path or not os.path.exists(path):
        return set()
    out = set()
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            words = line.split("#", 1)[0].split()
            if words and norm(words[0]):
                out.add(norm(words[0]))
    return out


# ---------------------------------------------------------------- compact snapshots

def to_dict(snap: Snapshot):
    lists = {}
    for fld in LIST_FILES.values():
        lists[fld] = {u: [e.timestamp, e.name, e.fbid] if (e.name or e.fbid) else e.timestamp
                      for u, e in sorted(getattr(snap, fld).items())}
    return {"format": FORMAT, "owner": snap.owner, "taken_at": snap.taken_at, "lists": lists,
            "deleted": snap.deleted, "profile_changes": snap.profile_changes,
            "privacy": snap.privacy}


def from_dict(d) -> Snapshot:
    snap = Snapshot(owner=d.get("owner", ""), taken_at=d.get("taken_at", ""),
                    deleted=d.get("deleted") or {}, profile_changes=d.get("profile_changes") or [],
                    privacy=[tuple(p) for p in d.get("privacy") or []])
    for fld, items in (d.get("lists") or {}).items():
        if fld not in LIST_FILES.values():
            continue
        target = getattr(snap, fld)
        for u, v in items.items():
            if isinstance(v, list):
                target[u] = Entry(u, v[0], v[1] or "", v[2] or "")
            else:
                target[u] = Entry(u, v)
    return snap


def save_snapshot(snap: Snapshot):
    """Write snapshots/<date>.json for the snapshot's account; returns the path."""
    if not snap.owner:
        raise ValueError("the export doesn't say which account it belongs to")
    path = os.path.join(account_dir(snap.owner), "snapshots", f"{snap.taken_at or 'undated'}.json")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(to_dict(snap), fh, ensure_ascii=False, separators=(",", ":"))
    replace(tmp, path)
    return path


def list_snapshots(account):
    d = os.path.join(account_dir(account), "snapshots")
    return sorted(os.path.join(d, f) for f in os.listdir(d) if f.endswith(".json"))


def load_snapshot_file(path) -> Snapshot:
    with open(path, encoding="utf-8") as fh:
        return from_dict(json.load(fh))


def accounts():
    h = home()
    if not os.path.isdir(h):
        return []
    return sorted(a for a in os.listdir(h) if os.path.isdir(os.path.join(h, a, "snapshots")))
