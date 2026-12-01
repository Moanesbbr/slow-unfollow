"""Read the rest of a full Instagram download ("All information") into one compact summary, saved
as activity.json in the account's data folder. Used for: keeping people you engage with, Year by
year, Security & privacy, Memories.

What is kept (all local, never sent anywhere):
- engagement per account: likes on their posts, story likes, comments, messages, with the last date
- counts per year: likes, story likes, comments, messages, stories and posts you made
- security: logins (time, device, IP), logouts, password changes, two-factor devices, how many
  phone contacts were synced, advertisers using your info (counts), connected apps
- media: where each of your stories and posts is inside the zip, and when, for Memories

Chats are read for counts and dates only: message text is never stored or shown.
Only the user's own actions are in a download (who you liked, not who liked you).
"""

from __future__ import annotations

import json
import os
import re
import zipfile
from collections import Counter, defaultdict
from datetime import datetime

from .snapshot import USERNAME_RE, _lv_user, fix_text

FORMAT = 3                      # 2: chat index, top people per year; 3: story stickers, saved posts, tracking
# per account, in (count, last date) pairs: see _bump
ENG_FIELDS = ("likes", "last_like", "story_likes", "last_story_like", "comments", "last_comment",
              "messages", "last_message", "stickers", "last_sticker")
# story stickers you answered: polls, quizzes, emoji sliders, questions, countdowns, reactions
STICKER_FILES = ("polls", "quizzes", "emoji_sliders", "questions", "countdowns",
                 "story_reaction_sticker_reactions", "question_music_response")
MEDIA_KINDS = {"stories": "story", "posts_1": "post", "posts": "post", "reels": "reel",
               "archived_posts": "archived", "profile_photos": "profile", "other_content": "other"}
MEDIA_EXT = (".jpg", ".jpeg", ".png", ".webp", ".heic", ".mp4", ".mov")
PROFILE_FIELDS_SHOWN = {"username", "name", "bio", "website", "pronouns", "category"}
PLURAL = {"story": "stories", "post": "posts", "reel": "reels"}
THREAD_RE = re.compile(r"your_instagram_activity/messages/(inbox|message_requests)/([^/]+)/message_\d+\.json$")
TOP_N = 30


def _secs(ts):
    try:
        ts = float(ts)
    except (TypeError, ValueError):
        return None
    if ts <= 0:
        return None
    return int(ts / 1000) if ts > 1e12 else int(ts)


def _year(ts):
    return str(datetime.fromtimestamp(ts).year) if ts else ""


class _Parts:
    """All .json and media names across the zip parts (or folders) of one download."""

    def __init__(self, paths):
        self.paths = list(paths)
        self.where = {}
        self.zips = []
        for i, p in enumerate(self.paths):
            if os.path.isdir(p):
                for root, _, files in os.walk(p):
                    for f in files:
                        rel = os.path.relpath(os.path.join(root, f), p).replace("\\", "/")
                        self.where[rel] = (i, None)
                self.zips.append(None)
            else:
                z = zipfile.ZipFile(p)
                self.zips.append(z)
                for n in z.namelist():
                    if not n.endswith("/"):
                        self.where[n] = (i, z)

    def names(self):
        return self.where.keys()

    def load(self, name):
        i, z = self.where[name]
        raw = z.read(name) if z else open(os.path.join(self.paths[i], name), "rb").read()
        return json.loads(raw.decode("utf-8", "replace"))

    def part_of(self, name):
        return self.where[name][0] if name in self.where else None

    def close(self):
        for z in self.zips:
            if z:
                z.close()


def inside(folder, name):
    """folder/name, for a name read from the export itself: one that leads outside the folder
    ('..', an absolute path, another drive) raises KeyError, as a file not in the download does."""
    root = os.path.abspath(folder)
    path = os.path.abspath(os.path.join(root, name))
    try:
        if os.path.commonpath([root, path]) == root:
            return path
    except ValueError:                              # another drive
        pass
    raise KeyError(name)


class PartReader:
    """Reads single files from the zip parts (or folders) of the download an activity summary was
    made from. Each zip is opened once, on first use; close() when done."""

    def __init__(self, act):
        self.paths = list((act or {}).get("sources") or [])
        self._zips = {}

    def missing(self):
        """True when the download was moved or deleted since it was read."""
        return not self.paths or not all(os.path.exists(p) for p in self.paths)

    def zip_part(self, part):
        z = self._zips.get(part)
        if z is None:
            z = self._zips[part] = zipfile.ZipFile(self.paths[part])
        return z

    def read_bytes(self, name, part):
        """The bytes of one file. Raises IndexError, KeyError, TypeError, OSError or BadZipFile when
        it isn't in that part."""
        p = self.paths[part]
        if os.path.isdir(p):
            with open(inside(p, name), "rb") as fh:
                return fh.read()
        return self.zip_part(part).read(name)

    def close(self):
        for z in self._zips.values():
            z.close()
        self._zips = {}


def has_activity(paths):
    """True when a download contains more than the follower lists (a full download)."""
    try:
        parts = _Parts(paths)
    except (OSError, zipfile.BadZipFile, ValueError):
        return False
    try:
        return any(n.startswith("your_instagram_activity/") for n in parts.names())
    finally:
        parts.close()


def _owner(item):
    """The account a liked post or story belongs to (2026 export shape: section 'Owner' → 'Username').
    Meta translates the section titles and labels into the account's language; then the owner is the
    first section holding a URL, Name, Username entry (they come Hashtags, Owner, Brand partner)."""
    sections = [lv for lv in item.get("label_values") or [] if isinstance(lv, dict) and "dict" in lv]
    for lv in sections:
        if (lv.get("title") or "").lower() in ("owner", "media owner"):
            for d in lv["dict"] or []:
                for x in d.get("dict") or []:
                    if (x.get("label") or "").lower() == "username" and x.get("value"):
                        return str(x["value"]).strip().lstrip("@").lower()
    for lv in sections:
        for d in lv["dict"] or []:
            inner = d.get("dict") if isinstance(d, dict) else None
            if isinstance(inner, list) and len(inner) == 3:
                u, _ = _lv_user(inner)
                if u:
                    return u
    return None


def _sm(sm, key, pos, what="value"):
    """A string_map_data field by its English key, else by its place (the keys are translated too)."""
    v = sm.get(key)
    if v is None:
        vals = list(sm.values())
        v = vals[pos] if -len(vals) <= pos < len(vals) else None
    return (v or {}).get(what) if isinstance(v, dict) else None


def _items(data):
    """The list of records in a file (a bare list, or the first list inside a dict)."""
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
        lst = next((v for v in data.values() if isinstance(v, list)), None)
        return [x for x in lst if isinstance(x, dict)] if lst is not None else ([data] if data.get("label_values") else [])
    return []


def _label(item, name):
    """A label_values value (or href for links) by label name, as text."""
    for lv in item.get("label_values") or []:
        if isinstance(lv, dict) and lv.get("label") == name:
            return fix_text(str(lv.get("value") or lv.get("href") or ""))
    return ""


def _file_no(name):
    m = re.search(r"message_(\d+)\.json$", name)
    return int(m.group(1)) if m else 0


def _bump(eng, u, what, ts, n=1):
    """n more `what` (likes, story_likes, comments, messages, stickers) with account u; keeps the latest date."""
    e = eng[u]
    i = ENG_FIELDS.index(what)
    e[i] += n
    e[i + 1] = max(e[i + 1], ts or 0)


def _media(node, kind, part, out):
    if isinstance(node, dict):
        if node.get("uri") and node.get("creation_timestamp"):
            out.append([kind, _secs(node["creation_timestamp"]), node["uri"], part])
        for v in node.values():
            if isinstance(v, (dict, list)):
                _media(v, kind, part, out)
    elif isinstance(node, list):
        for v in node:
            _media(v, kind, part, out)


def _device(ua):
    """A short, human name for a user agent."""
    ua = ua or ""
    app = "Instagram app" if "Instagram" in ua else "Browser"
    for key, name in (("iPhone", "iPhone"), ("iPad", "iPad"), ("Android", "Android"), ("Windows", "Windows PC"),
                      ("Macintosh", "Mac"), ("Mac OS", "Mac"), ("Linux", "Linux"), ("CrOS", "Chromebook")):
        if key in ua:
            m = re.search(r"Android[^;]*;[^;]*;[^;]*;\s*([^;/)]+)", ua) if key == "Android" else None
            model = f" ({m.group(1).strip()})" if m else ""
            return f"{app} · {name}{model}"
    return app


def read(paths, progress=None):
    """Read a full download into the activity summary (a dict ready for json). progress(done, total)
    is called now and then (the chats are most of the work)."""
    parts = _Parts([os.fspath(p) for p in ([paths] if isinstance(paths, (str, os.PathLike)) else paths)])
    eng = defaultdict(lambda: [0] * len(ENG_FIELDS))
    yearly = defaultdict(Counter)
    top = {"messages": defaultdict(Counter), "likes": defaultdict(Counter), "stickers": defaultdict(Counter)}
    saved = []
    tracked = {}
    sec = {"logins": [], "logouts": 0, "password_changes": [], "two_factor": [], "contacts_synced": 0,
           "advertisers": {}, "apps": [], "precise_location": 0}
    media = []
    chats = {"threads": 0, "messages": 0}
    profile = {"created": 0, "changes": [], "privacy": []}
    names = list(parts.names())
    thread_files = [n for n in names if THREAD_RE.match(n)]
    total, done = len(thread_files) + 6, 0     # a tick per chat file, plus 6: 2 like files, comments,
                                               # stickers/saved/tracking, media, security/profile

    def tick(n=1):
        nonlocal done
        done += n
        if progress:
            progress(done, total)

    def load(name, default=None):
        try:
            return parts.load(name)
        except (KeyError, ValueError, OSError):
            return default

    try:
        # likes on posts and stories: owner, date, hashtags
        for name, ykey in (("your_instagram_activity/likes/liked_posts.json", "likes"),
                           ("your_instagram_activity/story_interactions/story_likes.json", "story_likes")):
            for item in _items(load(name, [])):
                ts = _secs(item.get("timestamp"))
                u = _owner(item)
                if ts:
                    yearly[ykey][_year(ts)] += 1
                if u:
                    _bump(eng, u, ykey, ts)
                    if ykey == "likes" and ts:
                        top["likes"][_year(ts)][u] += 1
            tick()
        # comments
        for name in [n for n in names if n.startswith("your_instagram_activity/comments/") and n.endswith(".json")]:
            for item in _items(load(name, [])):
                sm = item.get("string_map_data") or {}
                u = str(_sm(sm, "Media Owner", 1) or "").strip().lstrip("@").lower()     # Comment, Media Owner, Time
                if u and not USERNAME_RE.fullmatch(u):
                    u = ""
                ts = _secs(_sm(sm, "Time", -1, "timestamp"))
                if ts:
                    yearly["comments"][_year(ts)] += 1
                if u:
                    _bump(eng, u, "comments", ts)
        tick()
        # chats: an index of every conversation (where it is in the zip, how many messages, first and
        # last date) and counts per person and year. The text is never kept: Messages reads it
        # from the zip while a chat is open.
        threads = {}
        names_seen = Counter()
        for name in thread_files:
            m = THREAD_RE.match(name)
            folder, key = m.group(1), m.group(2)
            data = load(name, {})
            if not isinstance(data, dict):
                data = {}
            t = threads.get(key)
            if t is None:
                people = [fix_text(p.get("name") or "") for p in data.get("participants") or [] if isinstance(p, dict)]
                names_seen.update(set(people))
                t = threads[key] = {"key": key, "folder": folder, "handle": re.sub(r"_\d+$", "", key).lower(),
                                    "title": fix_text(data.get("title") or ""), "people": people, "n": 0,
                                    "first": 0, "last": 0, "files": []}
            t["files"].append([name, parts.part_of(name)])
            group = len(t["people"]) > 2
            for msg in data.get("messages") or []:
                if not isinstance(msg, dict):
                    continue
                ts = _secs(msg.get("timestamp_ms"))
                t["n"] += 1
                if ts:
                    t["last"] = max(t["last"], ts)
                    t["first"] = min(t["first"] or ts, ts)
                    yearly["messages"][_year(ts)] += 1
                    if not group and folder == "inbox":
                        top["messages"][_year(ts)][t["handle"]] += 1
            tick()
        me = names_seen.most_common(1)[0][0] if names_seen else ""
        index = []
        for t in threads.values():
            group = len(t["people"]) > 2
            others = [p for p in t["people"] if p != me]
            index.append([t["key"], t["folder"], t["handle"], t["title"] or ", ".join(others), len(t["people"]),
                          t["n"], t["first"], t["last"], sorted(t["files"], key=lambda f: _file_no(f[0]))])
            if not group and t["folder"] == "inbox":
                _bump(eng, t["handle"], "messages", t["last"], t["n"])
        index.sort(key=lambda r: -r[5])
        chats["threads"] = len(index)
        chats["messages"] = sum(r[5] for r in index)
        chats["me"] = me
        # story stickers you answered (polls, quizzes, sliders...): whose story, when
        for kind in STICKER_FILES:
            for item in _items(load(f"your_instagram_activity/story_interactions/{kind}.json", [])):
                ts = _secs(item.get("timestamp"))
                u = _owner(item) or _label(item, "Username").lstrip("@").lower()
                if ts:
                    yearly["stickers"][_year(ts)] += 1
                if u:
                    _bump(eng, u, "stickers", ts)
                    if ts:
                        top["stickers"][_year(ts)][u] += 1
        # saved posts: whose, when, the link, the start of the caption
        for item in _items(load("your_instagram_activity/saved/saved_posts.json", [])):
            saved.append([_secs(item.get("timestamp")) or 0, _owner(item) or _label(item, "Username").lower(),
                          _label(item, "URL"), _label(item, "Caption")[:140]])
        saved.sort(key=lambda x: -x[0])
        # what Instagram logs about what you look at (counts, dates, the most common names / sites)
        base_ads = "ads_information/ads_and_topics/"
        for key, name, who in (("suggested", base_ads + "suggested_profiles_viewed.json", None),
                               ("posts_viewed", base_ads + "posts_viewed.json", None),
                               ("videos_watched", base_ads + "videos_watched.json", None),
                               ("ads_viewed", base_ads + "ads_viewed.json", "Username"),
                               ("not_interested", base_ads + "posts_you're_not_interested_in.json", None),
                               ("see_less", "preferences/your_topics/your_ads_see_more/see_less_topics.json", None),
                               ("links", "logged_information/link_history/link_history.json", "link")):
            items = _items(load(name, []))
            if not items:
                continue
            stamps = [t for t in (_secs(i.get("timestamp")) for i in items) if t]
            common = Counter()
            for i in items:
                if who == "link":
                    host = re.sub(r"^www\.", "", re.sub(r"^https?://", "", _label(i, "Website link you visited")).split("/")[0])
                    if host:
                        common[host.lower()] += 1
                elif who:
                    v = _label(i, who)
                    if v:
                        common[v] += 1
            tracked[key] = [len(items), min(stamps, default=0), max(stamps, default=0), common.most_common(5)]
        tick()
        # your own stories, posts, reels: where they are in the zip, and when
        for name in names:
            m = re.match(r"your_instagram_activity/media/([a-z_0-9]+)\.json$", name)
            if m and m.group(1) in MEDIA_KINDS:
                found = []
                _media(load(name, {}), MEDIA_KINDS[m.group(1)], None, found)
                for kind, ts, uri, _ in found:
                    media.append([kind, ts, uri, parts.part_of(uri)])
                    if ts and kind in PLURAL:
                        yearly[PLURAL[kind]][_year(ts)] += 1
        tick()
        # security
        base = "security_and_login_information/login_and_profile_creation/"
        for item in (load(base + "login_activity.json", {}) or {}).get("account_history_login_history", []):
            sm = item.get("string_map_data") or {}
            ts = _secs((sm.get("Time") or {}).get("timestamp"))
            ua = (sm.get("User Agent") or {}).get("value") or ""
            sec["logins"].append([ts, _device(ua), (sm.get("IP Address") or {}).get("value") or "", ua])
        sec["logins"].sort(key=lambda x: x[0] or 0)
        lo = load(base + "logout_activity.json", {}) or {}
        sec["logouts"] = sum(len(v) for v in lo.values() if isinstance(v, list))
        pw = load(base + "password_change_activity.json", {}) or {}
        found = []
        _collect_ts(pw, found)
        sec["password_changes"] = sorted(set(found))
        tf = load("personal_information/device_information/two-factor_authentication.json", [])
        for item in (tf if isinstance(tf, list) else [tf]) if tf else []:
            labels = {x.get("label"): x.get("value") for x in item.get("label_values") or [] if isinstance(x, dict)}
            sec["two_factor"].append([_secs(item.get("timestamp")), labels.get("Device name") or labels.get("Nickname") or ""])
        contacts = load("connections/contacts/synced_contacts.json", {}) or {}
        sec["contacts_synced"] = sum(len(v) for v in contacts.values() if isinstance(v, list))
        adv = load("ads_information/instagram_ads_and_businesses/advertisers_using_your_activity_or_information.json", {})
        for lv in (adv or {}).get("label_values") or []:
            if isinstance(lv, dict) and lv.get("label"):
                sec["advertisers"][lv["label"]] = len(lv.get("vec") or [])
        apps = load("apps_and_websites_off_of_instagram/apps_and_websites/expired_apps.json", [])
        for item in (apps if isinstance(apps, list) else [apps]) if apps else []:
            labels = {x.get("label"): x for x in item.get("label_values") or [] if isinstance(x, dict)}
            sec["apps"].append([(labels.get("Name") or {}).get("value") or "",
                                _secs((labels.get("Added on") or {}).get("timestamp_value")),
                                _secs((labels.get("Last active time") or {}).get("timestamp_value"))])
        # profile history: what you changed and when (contact details: the date only, never the value)
        for item in (load("personal_information/personal_information/profile_changes.json", {}) or {}).get(
                "profile_profile_change", []):
            sm = item.get("string_map_data") or {}
            field = str((sm.get("Changed") or {}).get("value") or "").strip()
            ts = _secs((sm.get("Change date") or {}).get("timestamp"))
            keep = field.lower() in PROFILE_FIELDS_SHOWN
            profile["changes"].append([ts, field, (sm.get("Previous value") or {}).get("value", "") if keep else "",
                                       (sm.get("New value") or {}).get("value", "") if keep else ""])
        profile["changes"].sort(key=lambda x: x[0] or 0)
        for item in (load(base + "profile_privacy_changes.json", {}) or {}).get("account_history_account_privacy_history", []):
            for x in item.get("string_list_data") or []:
                profile["privacy"].append([_secs(x.get("timestamp")), str(item.get("title") or "")])
        profile["privacy"].sort(key=lambda x: x[0] or 0)
        for item in (load(base + "signup_details.json", {}) or {}).get("account_history_registration_info", []):
            profile["created"] = _secs(((item.get("string_map_data") or {}).get("Time") or {}).get("timestamp")) or 0
        for item in (load(base + "last_known_location.json", {}) or {}).get(
                "account_history_imprecise_last_known_location", []):
            sm = item.get("string_map_data") or {}
            if (sm.get("Precise Latitude") or {}).get("value"):      # only *that* it is there, never where
                sec["precise_location"] = _secs((sm.get("GPS Time Uploaded") or {}).get("timestamp")) or 1
        tick()
    finally:
        parts.close()
    media.sort(key=lambda m: m[1] or 0)
    return {"format": FORMAT, "sources": parts.paths,
            "engagement": {u: v for u, v in eng.items() if any(v)},
            "yearly": {k: dict(sorted(v.items())) for k, v in yearly.items()},
            "security": sec, "chats": chats, "profile": profile, "threads": index, "saved": saved,
            "tracked": tracked,
            "top": {k: {y: c.most_common(TOP_N) for y, c in sorted(v.items())} for k, v in top.items()},
            "media": [m for m in media if m[3] is not None and m[2].lower().endswith(MEDIA_EXT)]}


def _collect_ts(node, out):
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ("timestamp", "timestamp_value") and _secs(v):
                out.append(_secs(v))
            elif isinstance(v, (dict, list)):
                _collect_ts(v, out)
    elif isinstance(node, list):
        for v in node:
            _collect_ts(v, out)


def find_full_download(folder, owner):
    """All parts of the newest full download of `owner` in a folder (e.g. Downloads), or []."""
    from .snapshot import FILE_DATE_RE, norm
    groups = {}
    try:
        files = os.listdir(folder)
    except OSError:
        return []
    for f in files:
        m = FILE_DATE_RE.search(f)
        if m and f.lower().endswith(".zip") and norm(m.group(1)) == owner:
            groups.setdefault(m.group(2), []).append(os.path.join(folder, f))
    for date in sorted(groups, reverse=True):
        if has_activity(groups[date]):
            return sorted(groups[date])
    return []


def save(account, act):
    from . import store
    store.write_json(store.file_in(account, "activity.json"), act, indent=None)


def load(account):
    from . import store
    act = store.read_json(store.file_in(account, "activity.json"))
    return act if isinstance(act, dict) and act.get("format") == FORMAT else None


def stale_sources(account):
    """The zip parts of a summary saved by an older version, when they're still there (read them
    again to get what's new), or []."""
    from . import store
    act = store.read_json(store.file_in(account, "activity.json"))
    if not isinstance(act, dict) or act.get("format") == FORMAT:
        return []
    paths = act.get("sources") or []
    return paths if paths and all(os.path.exists(p) for p in paths) else []


def engagement(act, username):
    """{likes, last_like, ...} for one account, or None."""
    v = (act or {}).get("engagement", {}).get(username)
    return dict(zip(ENG_FIELDS, list(v) + [0] * (len(ENG_FIELDS) - len(v)))) if v else None


def last_engaged(act, username):
    """The most recent like, story like, comment or message with this account (seconds), or 0."""
    e = engagement(act, username)
    return max(e["last_like"], e["last_story_like"], e["last_comment"], e["last_message"], e["last_sticker"]) if e else 0
