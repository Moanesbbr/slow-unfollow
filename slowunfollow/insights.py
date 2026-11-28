"""Year by year and the security & privacy check-up, from the snapshot and the full download's
activity summary (activity.py). No Qt here, so it is easy to test."""

from __future__ import annotations

import os
import time
from collections import Counter, defaultdict
from datetime import datetime

from .words import plural

DAY = 86400

# metric -> (title, from where)
METRICS = [
    ("followers", "New followers"), ("following", "People you followed"), ("likes", "Posts you liked"),
    ("story_likes", "Stories you liked"), ("comments", "Comments you wrote"), ("messages", "Messages"),
    ("stories", "Stories you posted"), ("posts", "Posts you shared"),
    ("stickers", "Polls & quizzes you answered"),
]
NEEDS_DOWNLOAD = {"likes", "story_likes", "comments", "messages", "stories", "posts", "stickers"}

LINKS = {
    "two_factor": "https://accountscenter.instagram.com/password_and_security/two_factor/",
    "password": "https://accountscenter.instagram.com/password_and_security/password/change/",
    "logins": "https://accountscenter.instagram.com/password_and_security/login_activity/",
    "contacts": "https://www.instagram.com/accounts/contact_history/",
    "ads": "https://accountscenter.instagram.com/ads/",
    "apps": "https://www.instagram.com/accounts/manage_access/",
    "privacy": "https://www.instagram.com/accounts/who_can_see_your_content/",
    "location": "https://accountscenter.instagram.com/info_and_permissions/",
    "activity": "https://www.instagram.com/your_activity/",
}


def _y(ts):
    return datetime.fromtimestamp(ts).year if ts else None


# ---------------------------------------------------------------- year by year

def yearly(snap, act=None):
    """{metric: {year: n}} for every metric there is data for."""
    out = defaultdict(Counter)
    if snap is not None:
        for key, group in (("followers", snap.followers), ("following", snap.following)):
            for e in group.values():
                if e.timestamp:
                    out[key][_y(e.timestamp)] += 1
    for key, per_year in ((act or {}).get("yearly") or {}).items():
        for y, n in per_year.items():
            if str(y).isdigit():
                out[key][int(y)] += n
    return {k: dict(v) for k, v in out.items()}


def years(data):
    """Every year with something in it, oldest first."""
    return sorted({y for per in data.values() for y in per})


def year_card(data, year):
    """[(metric, title, n, change vs the year before or None)] for one year (None: all years)."""
    rows = []
    for key, title in METRICS:
        per = data.get(key)
        if per is None:
            continue
        if year is None:
            rows.append((key, title, sum(per.values()), None))
            continue
        n, before = per.get(year, 0), per.get(year - 1, 0)
        change = round((n - before) / before * 100) if before else None
        rows.append((key, title, n, change))
    return rows


def busiest(data, key):
    """(year, n) of the biggest year for a metric, or None."""
    per = data.get(key) or {}
    return max(per.items(), key=lambda kv: kv[1]) if per else None


def top_people(act, n=5, field="messages"):
    """The accounts you engage with most: [(username, count)] (field: messages, likes, comments...)."""
    from .activity import ENG_FIELDS
    i = ENG_FIELDS.index(field)
    eng = (act or {}).get("engagement") or {}
    return sorted(((u, v[i]) for u, v in eng.items() if len(v) > i and v[i]), key=lambda kv: -kv[1])[:n]


def lost_touch(act, now=None, min_messages=50, quiet_days=365, n=30):
    """People you used to message a lot (one-to-one) and haven't for a year or more:
    [(username, messages, last message)], most messages first."""
    now = now or time.time()
    out = [(r[2], r[5], r[7]) for r in (act or {}).get("threads") or []
           if r[1] == "inbox" and r[4] <= 2 and r[5] >= min_messages and r[7] and now - r[7] >= quiet_days * DAY]
    return sorted(out, key=lambda x: -x[1])[:n]


def tracked(act):
    """What Instagram logs about what you look at, in plain words: [{key, title, text, url}]."""
    t = (act or {}).get("tracked") or {}
    out = []

    def span(row):
        if not row[1] or not row[2]:
            return ""
        a, b = datetime.fromtimestamp(row[1]), datetime.fromtimestamp(row[2])
        return f" between {a:%b %Y} and {b:%b %Y}" if (a.year, a.month) != (b.year, b.month) else f" in {b:%B %Y}"

    if t.get("suggested"):
        r = t["suggested"]
        out.append({"key": "suggested", "title": f"{r[0]:,} suggested profiles you opened",
                    "text": "Instagram logs each suggested account you look at" + span(r) + ", to suggest more.",
                    "url": LINKS["activity"]})
    seen = [k for k in ("posts_viewed", "videos_watched") if t.get(k)]
    if seen:
        bits = [f"{t[k][0]:,} {'posts' if k == 'posts_viewed' else 'videos'}" for k in seen]
        out.append({"key": "viewed", "title": " and ".join(bits) + " logged as seen",
                    "text": "What you watch shapes your feed and the ads you get" + span(t[seen[0]]) + ".",
                    "url": LINKS["activity"]})
    if t.get("ads_viewed"):
        r = t["ads_viewed"]
        who = ", ".join(n for n, _ in r[3][:3])
        out.append({"key": "ads_viewed", "title": f"{r[0]:,} ads you saw",
                    "text": (f"Most from {who}" if who else "Logged") + span(r) + ".", "url": LINKS["ads"]})
    if t.get("links"):
        r = t["links"]
        sites = ", ".join(n for n, _ in r[3][:3])
        out.append({"key": "links", "title": f"{r[0]:,} websites you opened from Instagram",
                    "text": (f"Most often {sites}" if sites else "Instagram's browser keeps a link history") + span(r)
                            + ". You can clear it.", "url": LINKS["activity"]})
    told = [(k, t[k][0]) for k in ("not_interested", "see_less") if t.get(k)]
    if told:
        words = {"not_interested": "posts marked “not interested”", "see_less": "topics set to “see less”"}
        out.append({"key": "told", "title": " · ".join(f"{n:,} {words[k]}" for k, n in told),
                    "text": "Your choices about what to see less of. Review them any time.",
                    "url": LINKS["ads"]})
    return out


def top_for_year(act, field, year=None, n=30):
    """Who you messaged (field 'messages', one-to-one chats) or whose posts you liked ('likes') most
    in a year, or over all years (year None): [(username, count)]."""
    if year is None:
        return top_people(act, n, field)
    per = (((act or {}).get("top") or {}).get(field) or {}).get(str(year)) or []
    return [(u, c) for u, c in per[:n]]


def engagement_line(act, u, field, n, year=None):
    """The line under a name: 'Liked 412 posts · 38 story likes · last Mar 2026'."""
    from .activity import engagement
    e = engagement(act, u) or {}
    bits = []
    if field == "stickers":
        bits.append(f"{n:,} {plural(n, 'poll')} or {plural(n, 'quiz', 'quizzes')} answered"
                    + (f" in {year}" if year else ""))
        if e.get("story_likes"):
            bits.append(f"{e['story_likes']:,} story {plural(e['story_likes'], 'like')}")
        last = e.get("last_sticker")
        if last:
            bits.append(f"last {datetime.fromtimestamp(last):%b %Y}")
        return " · ".join(bits)
    if field == "messages":
        bits.append(f"{n:,} {plural(n, 'message')}" + (f" in {year}" if year else ""))
        if year and e.get("messages") and e["messages"] != n:
            bits.append(f"{e['messages']:,} in all")
        if e.get("likes"):
            bits.append(f"liked {e['likes']:,} of their posts")
        last = e.get("last_message")
    else:
        bits.append(f"liked {n:,} {plural(n, 'post')}" + (f" in {year}" if year else ""))
        if e.get("story_likes"):
            bits.append(f"{e['story_likes']:,} story {plural(e['story_likes'], 'like')}")
        if e.get("comments"):
            bits.append(f"{e['comments']:,} {plural(e['comments'], 'comment')}")
        last = e.get("last_like")
    if last:
        bits.append(f"last {datetime.fromtimestamp(last):%b %Y}")
    return " · ".join(bits)


def profile_events(act, year=None):
    """Profile history in plain words: [(ts, text)], oldest first."""
    prof = (act or {}).get("profile") or {}
    out = []
    if prof.get("created"):
        out.append((prof["created"], "You joined Instagram"))
    for ts, field, prev, new in prof.get("changes") or []:
        f = field or "Profile"
        out.append((ts, f"Changed your {f.lower()}" + (f": {prev} → {new}" if prev and new else
                                                       f" to {new}" if new else "")))
    for ts, title in prof.get("privacy") or []:
        out.append((ts, f"Account set to {title.lower()}" if title else "Changed who can see your account"))
    out = [e for e in out if e[0] and (year is None or _y(e[0]) == year)]
    return sorted(out)


# ---------------------------------------------------------------- security & privacy

def download_date(act):
    """When the full download was made (from its file name), or None."""
    from .snapshot import FILE_DATE_RE
    for p in (act or {}).get("sources") or []:
        m = FILE_DATE_RE.search(os.path.basename(p))
        if m:
            return m.group(2)
    return None


def devices(act):
    """[{device, logins, first, last, ips}] busiest first."""
    by = {}
    for ts, dev, ip, _ in ((act or {}).get("security") or {}).get("logins") or []:
        d = by.setdefault(dev or "Unknown", {"device": dev or "Unknown", "logins": 0, "first": 0, "last": 0,
                                              "ips": set()})
        d["logins"] += 1
        if ts:
            d["first"] = min(d["first"] or ts, ts)
            d["last"] = max(d["last"], ts)
        if ip:
            d["ips"].add(ip)
    out = sorted(by.values(), key=lambda d: -d["logins"])
    for d in out:
        d["ips"] = len(d["ips"])
    return out


def logins_per_year(act):
    return dict(sorted(Counter(_y(ts) for ts, *_ in ((act or {}).get("security") or {}).get("logins") or []
                               if ts).items()))


def checkup(act, now=None):
    """The check-up: [{key, tone: good|warn|info, title, text, fix, url}] worst first."""
    now = now or time.time()
    sec = (act or {}).get("security") or {}
    out = []

    tf = sec.get("two_factor") or []
    out.append({"key": "two_factor", "tone": "good" if tf else "warn",
                "title": "Two-factor sign-in is on" if tf else "Two-factor sign-in is off",
                "text": (f"{len(tf)} {plural(len(tf), 'way')} to confirm a new sign-in." if tf else
                         "Anyone with your password can sign in. A code from an app or text stops that."),
                "fix": "Manage" if tf else "Turn it on", "url": LINKS["two_factor"]})

    pw = sec.get("password_changes") or []
    if pw:
        age = (now - pw[-1]) / DAY
        out.append({"key": "password", "tone": "warn" if age > 730 else "good",
                    "title": f"Password last changed {datetime.fromtimestamp(pw[-1]):%b %Y}",
                    "text": (f"Changed {len(pw)} {plural(len(pw), 'time')} in total. "
                             + ("Over two years ago: a new one lowers the risk if it leaked somewhere."
                                if age > 730 else "Recent enough.")),
                    "fix": "Change password", "url": LINKS["password"]})
    else:
        out.append({"key": "password", "tone": "info", "title": "No password change in your download",
                    "text": "Your download lists none. If you use this password elsewhere too, change it.",
                    "fix": "Change password", "url": LINKS["password"]})

    devs = devices(act)
    newest = max((d["last"] for d in devs), default=0)
    new = [d for d in devs if d["first"] and newest - d["first"] <= 30 * DAY]
    if devs:
        out.append({"key": "logins", "tone": "warn" if new else "good",
                    "title": (f"{len(new)} new {plural(len(new), 'device')} in the last 30 days" if new
                              else f"{len(devs)} kinds of device signed in over the years"),
                    "text": (("New: " + ", ".join(d["device"] for d in new[:3]) + ". Not you? Sign it out and "
                              "change your password.") if new else
                             f"{sum(d['logins'] for d in devs):,} sign-ins from "
                             f"{len({l[2] for l in sec.get('logins') or [] if l[2]}):,} internet addresses."),
                    "fix": "See where you're signed in", "url": LINKS["logins"]})

    n = sec.get("contacts_synced") or 0
    out.append({"key": "contacts", "tone": "warn" if n else "good",
                "title": f"{n:,} phone contacts uploaded" if n else "No phone contacts uploaded",
                "text": ("Instagram keeps them to suggest accounts. You can delete them and stop syncing."
                         if n else "Instagram has none of your phone contacts."),
                "fix": "Manage contacts" if n else "", "url": LINKS["contacts"]})

    loc = sec.get("precise_location") or 0
    if loc:
        out.append({"key": "location", "tone": "warn", "title": "Instagram has a precise location of you",
                    "text": "Your download includes an exact GPS position. Check your phone's location access "
                            "for Instagram.", "fix": "Your information", "url": LINKS["location"]})

    adv = sec.get("advertisers") or {}
    total = sum(adv.values())
    if adv:
        out.append({"key": "ads", "tone": "info" if total < 1000 else "warn",
                    "title": f"{total:,} advertisers used your information",
                    "text": "Mostly from customer lists they uploaded (your email or phone matched).",
                    "fix": "Ad preferences", "url": LINKS["ads"]})

    apps = sec.get("apps") or []
    if apps:
        out.append({"key": "apps", "tone": "info",
                    "title": f"{len(apps)} {plural(len(apps), 'app')} or {plural(len(apps), 'website')} "
                             f"connected to your account",
                    "text": ", ".join(a[0] for a in apps[:3] if a[0]) or "Apps you signed into with Instagram.",
                    "fix": "Review", "url": LINKS["apps"]})

    priv = ((act or {}).get("profile") or {}).get("privacy") or []
    if priv:
        last = priv[-1][1].lower()
        out.append({"key": "privacy", "tone": "info", "title": f"Your account is {last or 'unknown'}",
                    "text": f"Last changed {datetime.fromtimestamp(priv[-1][0]):%b %Y}"
                            f" ({len(priv)} {plural(len(priv), 'change')} in total).",
                    "fix": "Account privacy", "url": LINKS["privacy"]})

    rank = {"warn": 0, "info": 1, "good": 2}
    return sorted(out, key=lambda x: rank[x["tone"]])
