"""Read Meta's Instagram export (JSON) into one Snapshot.

An export can be one .zip, several .zip parts (big accounts get "File 1 of 2", "File 2 of 2"),
or an unzipped folder. Only these files are read; everything else in the export is ignored:

    connections/followers_and_following/*      who follows whom, requests, blocked, ...
    personal_information/personal_information/personal_information.json   the account's username
    personal_information/personal_information/profile_changes.json        username/bio history
    security_and_login_information/.../profile_privacy_changes.json       public/private history

Two shapes exist in the 2026 exports and both are handled:
    string_list_data  [{"href", "value", "timestamp"}]                  followers, following
    label_values      [{"label": "Username", "value"}, ...] + timestamp  everything else
"""

from __future__ import annotations

import json
import os
import re
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone

USER_RE = re.compile(r"instagram\.com/(?:_u/)?([A-Za-z0-9._]+)")
FILE_DATE_RE = re.compile(r"instagram-(.+?)-(\d{4}-\d{2}-\d{2})")
DELETED_PREFIX = "__deleted__"
# Raise when the reader learns something that changes what an export gives (2: any language, 0.1.9).
# Saved lists made by an older reader are read again from the same download if it is still there.
READER = 2

# file name (without .json, lower case, numeric part suffix removed) -> Snapshot field
LIST_FILES = {
    "followers": "followers",
    "following": "following",
    "close_friends": "close_friends",
    "pending_follow_requests": "requests_sent",
    "recent_follow_requests": "requests_sent_recent",
    "follow_requests_you've_received": "requests_received",
    "recently_unfollowed_profiles": "recently_unfollowed",
    "blocked_profiles": "blocked",
    "restricted_profiles": "restricted",
    "hide_story_from": "hide_story_from",
    "profiles_you've_favorited": "favorites",
    "removed_suggestions": "removed_suggestions",
}


def norm(u):
    """Lower-case username without '@' and spaces, or None."""
    if not isinstance(u, str):
        return None
    u = u.strip().lstrip("@").lower()
    return u or None


def fix_text(s):
    """Meta's JSON export stores UTF-8 text as if each byte were a Latin-1 character
    ("RawaaÃ­" instead of "Rawaaí"). Undo that; leave text that isn't affected alone."""
    if not isinstance(s, str) or not s:
        return s or ""
    try:
        return s.encode("latin-1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


def to_seconds(ts):
    try:
        ts = int(ts)
    except (TypeError, ValueError):
        return None
    if ts <= 0:
        return None
    return ts // 1000 if ts > 1e12 else ts


def day(ts):
    """'YYYY-MM-DD' (UTC) for a timestamp, '' when unknown."""
    ts = to_seconds(ts)
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%d") if ts else ""


@dataclass
class Entry:
    """One account in one list: when it got there, plus whatever the export says about it."""
    username: str
    timestamp: int | None = None      # seconds; when they followed / you followed / the request was sent
    name: str = ""                    # display name (only in label_values files)
    fbid: str = ""                    # stable account id (only in label_values files; survives renames)


@dataclass
class Snapshot:
    owner: str = ""                   # the account the export belongs to
    taken_at: str = ""                # 'YYYY-MM-DD', the day Meta made the export
    sources: list = field(default_factory=list)
    followers: dict = field(default_factory=dict)        # username -> Entry
    following: dict = field(default_factory=dict)
    close_friends: dict = field(default_factory=dict)
    requests_sent: dict = field(default_factory=dict)    # your follow requests, still pending
    requests_sent_recent: dict = field(default_factory=dict)
    requests_received: dict = field(default_factory=dict)
    recently_unfollowed: dict = field(default_factory=dict)
    blocked: dict = field(default_factory=dict)
    restricted: dict = field(default_factory=dict)
    hide_story_from: dict = field(default_factory=dict)
    favorites: dict = field(default_factory=dict)
    removed_suggestions: dict = field(default_factory=dict)
    deleted: dict = field(default_factory=dict)          # list name -> count of deleted accounts skipped
    profile_changes: list = field(default_factory=list)  # [{"what", "old", "new", "date"}]
    privacy: list = field(default_factory=list)          # [(timestamp, "public"|"private")], newest first
    files_read: dict = field(default_factory=dict)       # field -> number of files
    reader: int = READER              # version of this reader that made it (saved lists: see READER)

    # ---- relationships
    @property
    def mutuals(self):
        return set(self.followers) & set(self.following)

    @property
    def not_following_back(self):
        """You follow them, they don't follow you."""
        return set(self.following) - set(self.followers)

    @property
    def fans(self):
        """They follow you, you don't follow them."""
        return set(self.followers) - set(self.following)

    @property
    def is_private(self):
        return bool(self.privacy) and self.privacy[0][1] == "private"

    def has_lists(self):
        return bool(self.followers) and bool(self.following)

    def relation(self, u):
        """Short label for how an account relates to the owner."""
        f, g = u in self.followers, u in self.following
        if f and g:
            return "mutual"
        if g:
            return "you follow"
        if f:
            return "follows you"
        if u in self.requests_sent:
            return "you requested"
        if u in self.requests_received:
            return "requested you"
        return ""

    def known_usernames(self):
        out = set()
        for name in LIST_FILES.values():
            out.update(getattr(self, name))
        return out


# ---------------------------------------------------------------- reading files

class _Source:
    """Read access to one .zip or one folder."""

    def __init__(self, path):
        self.path = path
        self.zf = zipfile.ZipFile(path) if os.path.isfile(path) and zipfile.is_zipfile(path) else None
        if not self.zf and not os.path.isdir(path):
            raise ValueError(f"not a .zip or folder: {path}")

    def names(self):
        if self.zf:
            return [n for n in self.zf.namelist() if n.lower().endswith(".json")]
        out = []
        for root, _, files in os.walk(self.path):
            for f in files:
                if f.lower().endswith(".json"):
                    out.append(os.path.relpath(os.path.join(root, f), self.path).replace("\\", "/"))
        return out

    def load(self, name):
        if self.zf:
            raw = self.zf.read(name)
        else:
            with open(os.path.join(self.path, name), "rb") as fh:
                raw = fh.read()
        return json.loads(raw.decode("utf-8", "replace"))

    def made_on(self, name):
        """Date the file was written into the zip (Meta's export time), or ''."""
        if self.zf:
            y, m, d = self.zf.getinfo(name).date_time[:3]
            return f"{y:04d}-{m:02d}-{d:02d}"
        return ""

    def close(self):
        if self.zf:
            self.zf.close()


def list_field(name):
    """Snapshot field for an export file path, or None."""
    n = name.lower().replace("\\", "/")
    if "followers_and_following/" not in n:
        return None
    base = n.rsplit("/", 1)[-1][:-5]           # drop .json
    base = re.sub(r"_\d+$", "", base)           # followers_1 -> followers
    return LIST_FILES.get(base)


USERNAME_RE = re.compile(r"[a-z0-9._]{1,30}")


def _lv_user(lv):
    """(username, display name) from one label_values list, or (None, ""). Meta translates the labels
    into the account's language ("Nom d'utilisateur", "Benutzername", ...), so when there's no English
    "Username": take the username from an instagram.com link if there is one (the URL value is usually
    empty), else from Meta's fixed order URL, Name, Username: the last value, if it looks like one."""
    items = [i for i in lv if isinstance(i, dict)]
    vals = {i.get("label"): i.get("value") for i in items}
    u = norm(vals.get("Username"))
    if u:
        return u, vals.get("Name") or ""
    values = [i.get("value") if isinstance(i.get("value"), str) else "" for i in items]
    links = [norm(m.group(1)) for v in values if (m := USER_RE.search(v))]
    last = norm(values[-1]) if values else None
    u = links[0] if links else last if last and USERNAME_RE.fullmatch(last) else None
    return (u, values[-2] if len(values) == 3 else "") if u else (None, "")


def entries(node):
    """Yield Entry objects from any of the export's list shapes. Recurses, because the wrapper
    key changes between files (relationships_following, a bare list, a single dict, ...)."""
    if isinstance(node, dict):
        lv = node.get("label_values")
        if isinstance(lv, list):
            u, name = _lv_user(lv)
            if u:
                # fix first, strip after: in Meta's mojibake a UTF-8 continuation byte 0xA0 looks like a
                # no-break space, and stripping it first breaks a name's last character (à, some Arabic)
                yield Entry(u, to_seconds(node.get("timestamp")), fix_text(name or "").strip(),
                            str(node.get("fbid") or ""))
        sld = node.get("string_list_data")
        if isinstance(sld, list):
            title = norm(node.get("title"))
            for item in sld:
                if not isinstance(item, dict):
                    continue
                u = norm(item.get("value")) or title
                if not u or "/" in u:
                    m = USER_RE.search(item.get("href") or "")
                    u = norm(m.group(1)) if m else None
                if u:
                    yield Entry(u, to_seconds(item.get("timestamp")))
        for k, v in node.items():
            if k not in ("string_list_data", "label_values"):
                yield from entries(v)
    elif isinstance(node, list):
        for v in node:
            yield from entries(v)


# "Switched to Private" in the account's language; private is checked first ("非公開" holds "公開")
PRIVATE_WORDS = ("priv", "gizli", "خاص", "закрыт", "非公開", "비공개", "ส่วนตัว")
PUBLIC_WORDS = ("publi", "públic", "pubblic", "öffentlich", "openbaar", "herkese", "عام", "общедоступ",
                "открыт", "公開", "공개", "สาธารณะ")


def privacy_kind(title):
    """'private' | 'public' | '' for a privacy-history entry's title, in any language seen so far."""
    t = fix_text(title or "").lower()
    if any(w in t for w in PRIVATE_WORDS):
        return "private"
    return "public" if any(w in t for w in PUBLIC_WORDS) else ""


def _string_map(node, key):
    v = (node.get("string_map_data") or {}).get(key) or {}
    return fix_text(v.get("value") or ""), to_seconds(v.get("timestamp"))


def load(paths) -> Snapshot:
    """Build a Snapshot from one path or a list of paths (zip parts or folders)."""
    if isinstance(paths, (str, os.PathLike)):
        paths = [paths]
    snap = Snapshot(sources=[os.fspath(p) for p in paths])
    name_dates, zip_dates = [], []          # Meta's file name is the best source; zip entry time is the fallback
    for p in snap.sources:
        m = FILE_DATE_RE.search(os.path.basename(p))
        if m:
            snap.owner = snap.owner or norm(m.group(1)) or ""
            name_dates.append(m.group(2))
        src = _Source(p)
        try:
            for name in src.names():
                low = name.lower()
                fld = list_field(name)
                if fld:
                    data = src.load(name)
                    target = getattr(snap, fld)
                    for e in entries(data):
                        if e.username.startswith(DELETED_PREFIX):
                            snap.deleted[fld] = snap.deleted.get(fld, 0) + 1
                            continue
                        old = target.get(e.username)
                        if old is None or (e.timestamp and (not old.timestamp or e.timestamp < old.timestamp)):
                            target[e.username] = e
                    snap.files_read[fld] = snap.files_read.get(fld, 0) + 1
                    if fld == "followers" and src.made_on(name):
                        zip_dates.append(src.made_on(name))
                elif low.endswith("personal_information/personal_information.json"):
                    for node in src.load(name).get("profile_user") or []:
                        u, _ = _string_map(node, "Username")
                        if norm(u):
                            snap.owner = norm(u)
                elif low.endswith("profile_changes.json"):
                    for node in src.load(name).get("profile_profile_change") or []:
                        if "Changed" in (node.get("string_map_data") or {}):
                            what, _ = _string_map(node, "Changed")
                            old, _ = _string_map(node, "Previous value")
                            new, _ = _string_map(node, "New value")
                            _, ts = _string_map(node, "Change date")
                        else:                   # keys in the account's language, same order
                            vals = [v for v in (node.get("string_map_data") or {}).values() if isinstance(v, dict)]
                            what, old, new = (fix_text(v.get("value") or "") for v in (vals + [{}] * 3)[:3])
                            ts = to_seconds(vals[3].get("timestamp")) if len(vals) > 3 else None
                        snap.profile_changes.append({"what": what, "old": old, "new": new, "date": day(ts)})
                elif low.endswith("profile_privacy_changes.json"):
                    for node in src.load(name).get("account_history_account_privacy_history") or []:
                        ts = next((to_seconds(i.get("timestamp")) for i in node.get("string_list_data") or []), None)
                        kind = privacy_kind(node.get("title"))
                        if ts and kind:
                            snap.privacy.append((ts, kind))
        finally:
            src.close()
    snap.privacy.sort(reverse=True)
    snap.profile_changes.sort(key=lambda c: c["date"], reverse=True)
    dates = name_dates or zip_dates
    snap.taken_at = max(dates) if dates else ""
    return snap


def is_html_export(path):
    """True for Instagram's HTML download (its default format): it has the lists, but as web pages,
    which SlowUnfollow doesn't read. The user has to request the JSON one."""
    try:
        if os.path.isfile(path) and zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as zf:
                names = zf.namelist()
        elif os.path.isdir(path):
            names = [os.path.relpath(os.path.join(r, f), path).replace("\\", "/")
                     for r, _, fs in os.walk(path) for f in fs]
        else:
            return False
    except (OSError, zipfile.BadZipFile):
        return False
    low = [n.lower() for n in names]
    return (any("followers_and_following/" in n and n.endswith(".html") for n in low)
            and not any("followers_and_following/" in n and n.endswith(".json") for n in low))


DAY_S = 86400


def date_limited(snap, prev=None, removed=()):
    """Was this download made for a date range ("Last year" is Instagram's default) instead of All
    time? Then the followers list only holds people who followed in that range: everyone older would
    look like they don't follow back, and the cleanup would unfollow them. Only the followers count:
    Instagram cuts that list to the range but still gives the whole following list (a tester's
    "Last year" download had followers from the last 12 months and following back to 2017).
    Returns (verdict, first_day), first_day = the oldest follower:
      "sure"   an earlier download of the same account has followers older than this one starts,
               who aren't in it and weren't removed by SlowUnfollow (at least 10 of them); or no
               follower is older than about 13 months while you've followed 50+ people for longer
               (some of them would follow you back);
      "maybe"  no earlier download, and no follower older than about 13 months (a new account
               looks the same, so the user decides);
      ""       it looks complete."""
    ts = [e.timestamp for e in snap.followers.values() if e.timestamp]
    if not ts:
        return "", ""
    oldest = min(ts)
    first = day(oldest)
    if prev is not None:
        gone = [u for u, e in prev.followers.items()
                if e.timestamp and e.timestamp < oldest - 30 * DAY_S and u not in removed and u not in snap.followers]
        if len(gone) >= 10:
            return "sure", first
    try:
        taken = datetime.strptime(snap.taken_at, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp()
    except (TypeError, ValueError):
        return "", ""
    if oldest <= taken - 400 * DAY_S:
        return "", ""
    older = sum(1 for e in snap.following.values() if e.timestamp and e.timestamp < oldest - 30 * DAY_S)
    if older >= 50:
        return "sure", first
    return ("", "") if prev is not None else ("maybe", first)


def looks_like_export(path):
    """True if a .zip or folder contains the followers/following lists."""
    try:
        src = _Source(path)
    except (ValueError, OSError, zipfile.BadZipFile):
        return False
    try:
        return any(list_field(n) in ("followers", "following") for n in src.names())
    finally:
        src.close()


# ---------------------------------------------------------------- downloads in a folder

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def pretty_day(d):
    """'2026-11-28' -> '28 Nov 2026' ('' stays '')."""
    try:
        y, m, dd = (int(x) for x in d.split("-"))
        return f"{dd} {MONTHS[m - 1]} {y}"
    except (ValueError, IndexError, AttributeError):
        return d or ""


def download_key(path):
    """(account, day) from Meta's file name ('instagram-name-2026-11-28-x.zip'), or None. Parts of one
    download share it; two different downloads never do."""
    m = FILE_DATE_RE.search(os.path.basename(os.fspath(path)))
    return (norm(m.group(1)) or "", m.group(2)) if m else None


def mixed_downloads(paths):
    """The different downloads among these files, oldest first, when there is more than one, else [].
    Reading two downloads as one would mix their lists: someone who followed you in June and left
    since would still count as a follower, someone you unfollowed since would still be in Following."""
    keys = sorted({k for k in map(download_key, paths) if k}, key=lambda k: (k[1], k[0]))
    return keys if len(keys) > 1 else []


_KIND = {}          # (path, size, mtime) -> "json" | "html" | "": a zip is opened once, not every scan


def export_kind(path):
    """'json' (has the lists SlowUnfollow reads), 'html' (Instagram's default format) or ''."""
    try:
        st = os.stat(path)
    except OSError:
        return ""
    key = (os.fspath(path), st.st_size, st.st_mtime_ns)
    if key not in _KIND:
        _KIND[key] = "json" if looks_like_export(path) else ("html" if is_html_export(path) else "")
    return _KIND[key]


@dataclass
class Download:
    """One Instagram download in a folder: all its zip parts (same account, same day)."""
    owner: str
    date: str
    parts: list
    kind: str = ""                    # "json" if a part has the lists, else "html" or ""


def downloads_in(folder, settle=120, now=None):
    """Instagram downloads in a folder (Downloads), newest first. Zips changed in the last `settle`
    seconds are left out: they may still be downloading."""
    import time
    now = time.time() if now is None else now
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    groups = {}
    for f in names:
        key = download_key(f)
        p = os.path.join(folder, f)
        if not (key and f.lower().endswith(".zip")):
            continue
        try:
            if now - os.path.getmtime(p) < settle:
                continue
        except OSError:
            continue
        groups.setdefault(key, []).append(p)
    out = []
    for (owner, date), parts in groups.items():
        kinds = {export_kind(p) for p in parts}
        kind = "json" if "json" in kinds else ("html" if "html" in kinds else "")
        out.append(Download(owner, date, sorted(parts), kind))
    return sorted(out, key=lambda d: (d.date, d.owner), reverse=True)


_SUMMARY = {}


def summary(paths):
    """What a download holds, for choosing one: {followers, following, first (oldest follow day),
    range ('' | 'maybe' | 'sure': see date_limited)}. Cached per file version."""
    try:
        key = tuple((os.fspath(p), os.path.getsize(p), os.path.getmtime(p)) for p in paths)
    except OSError:
        return {}
    if key not in _SUMMARY:
        try:
            snap = load(list(paths))
        except Exception:                       # a broken zip: the picker says it can't be read
            _SUMMARY[key] = {}
        else:
            verdict, first = date_limited(snap)
            ts = [e.timestamp for e in snap.followers.values() if e.timestamp]
            _SUMMARY[key] = {"followers": len(snap.followers), "following": len(snap.following),
                             "first": day(min(ts)) if ts else "", "range": verdict, "owner": snap.owner}
    return _SUMMARY[key]
