"""Cleanup rules: from a Snapshot + settings + safe list to an ordered list of actions.

Presets pick which directions are cleaned; filters keep or select accounts within that.
Some rules need information the export doesn't have (verified badge, follower count). Those are
attached to each action as `live_checks` and are decided by the browser part right before acting.

Every account that is *not* acted on gets a reason, so the preview can show
"kept 85: close friend", "kept 12: followed less than 14 days ago", and so on.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field

from .activity import last_engaged
from .snapshot import day, norm

PRESETS = {
    # unfollow: who to unfollow ('non-followers' | 'everyone' | None)
    # remove:   which followers to remove ('fans' = you don't follow them | 'everyone' | None)
    "keep-mutuals": dict(unfollow="non-followers", remove="fans"),
    "unfollow-non-followers": dict(unfollow="non-followers", remove=None),
    "remove-fans": dict(unfollow=None, remove="fans"),
    "fresh-start": dict(unfollow="everyone", remove="everyone"),
    "unfollow-everyone": dict(unfollow="everyone", remove=None),
    "remove-everyone": dict(unfollow=None, remove="everyone"),
    "cancel-requests": dict(unfollow=None, remove=None, cancel_requests=True),
}

DEFAULTS = {
    "preset": "keep-mutuals",
    "cancel_requests": False,          # also cancel follow requests you sent that are still pending
    "keep_close_friends": True,
    "keep_favorites": True,
    "keep_requested": True,            # a fan you sent a follow request to is not removed
    "keep_newer_than_days": 0,         # don't touch follows younger than this (they may follow back)
    "only_before": "",                 # 'YYYY-MM-DD': only follows that started before this day
    "only_after": "",                  # 'YYYY-MM-DD': only follows that started on/after this day
    "keep_keywords": [],               # keep usernames containing any of these
    "keep_verified": False,            # live check: keep accounts with the verified badge
    "keep_min_followers": 0,           # live check: keep accounts with at least this many followers
    "keep_famous_applies_to": ["unfollow", "remove"],
    "only_bot_like": False,            # only act on usernames that look generated
    "only_years": [],                  # only follows that started in these years ('2016', '2017', ...)
    "only_waves": False,               # only followers who came in a follow wave (a day with unusually many)
    "keep_engaged_months": 0,          # keep people you liked, commented on or messaged in the last N months
    "order": "oldest",                 # 'oldest' | 'newest'
    "limit": 0,                        # 0 = no limit
}

BOT_PATTERNS = [
    re.compile(r"\d{5,}$"),                          # long number at the end: anna83920193
    re.compile(r"^[a-z]{1,3}\d{6,}"),                # few letters + many digits
    re.compile(r"(?:[bcdfghjklmnpqrstvwxz]{6,})"),   # 6+ consonants in a row: xkqzvrt
    re.compile(r"^(?:user|insta|ig)[._]?\d{3,}"),
]


def bot_like(username):
    u = norm(username) or ""
    return any(p.search(u) for p in BOT_PATTERNS)


@dataclass
class Action:
    kind: str                       # 'unfollow' | 'remove' | 'cancel_request'
    username: str
    since: str = ""                 # day the relation started ('YYYY-MM-DD')
    reason: str = ""                # why it is acted on
    live_checks: list = field(default_factory=list)   # e.g. ['not_verified', 'followers<5000']
    even_mutual: bool = False       # 'everyone' presets: act although you follow each other

    def to_item(self):
        """The form the engine's queue uses."""
        return {"u": self.username, "kind": self.kind, "since": self.since, "reason": self.reason,
                "live": list(self.live_checks), "even_mutual": self.even_mutual, "tries": 0}

    @classmethod
    def from_item(cls, i):
        """Back from the queue's form (to_item)."""
        return cls(kind=i["kind"], username=i["u"], since=i.get("since", ""), reason=i.get("reason", ""),
                   live_checks=list(i.get("live") or []), even_mutual=bool(i.get("even_mutual")))


@dataclass
class Plan:
    actions: list
    kept: dict                      # reason -> sorted usernames
    settings: dict

    def counts(self):
        c = {}
        for a in self.actions:
            c[a.kind] = c.get(a.kind, 0) + 1
        return c


def settings_with_defaults(settings=None):
    s = dict(DEFAULTS)
    s.update(settings or {})
    preset = PRESETS.get(s["preset"])
    if preset is None:
        raise ValueError(f"unknown preset {s['preset']!r}; choose from {', '.join(PRESETS)}")
    s["_dirs"] = dict(unfollow=preset.get("unfollow"), remove=preset.get("remove"))
    if preset.get("cancel_requests"):
        s["cancel_requests"] = True
    return s


def build_plan(snap, settings=None, safelist=None, done=(), now=None, activity=None) -> Plan:
    """Decide every action. `done` = usernames already handled (never acted on twice)."""
    s = settings_with_defaults(settings)
    now = now or time.time()
    done = {norm(u) for u in done if norm(u)}
    kw = [k.lower() for k in s["keep_keywords"] if k]
    years = {str(y) for y in s["only_years"] or []}
    engaged_since = now - int(s["keep_engaged_months"]) * 30 * 86400 if s["keep_engaged_months"] and activity else 0
    waves = set()
    if s["only_waves"]:
        from .stats import follow_bursts
        waves = {b["day"] for b in follow_bursts(snap, top=100)}
    kept = {}
    actions = []

    def keep(reason, u):
        kept.setdefault(reason, set()).add(u)

    def live(kind):
        out = []
        if kind in s["keep_famous_applies_to"]:
            if s["keep_verified"]:
                out.append("not_verified")
            if s["keep_min_followers"]:
                out.append(f"followers<{int(s['keep_min_followers'])}")
        return out

    def consider(kind, u, entry, reason, even_mutual=False):
        feature = kind
        since = day(entry.timestamp) if entry else ""
        if u in done:
            return keep("already done", u)
        if safelist and safelist.protects(u, feature):
            return keep("safe list", u)
        if s["keep_close_friends"] and u in snap.close_friends:
            return keep("close friend", u)
        if s["keep_favorites"] and u in snap.favorites:
            return keep("favorite", u)
        if any(k in u for k in kw):
            return keep("keyword", u)
        if kind == "remove" and s["keep_requested"] and (u in snap.requests_sent or u in snap.requests_sent_recent):
            return keep("you sent them a follow request", u)
        ts = entry.timestamp if entry else None
        if s["keep_newer_than_days"] and ts and now - ts < s["keep_newer_than_days"] * 86400:
            return keep(f"newer than {s['keep_newer_than_days']} days", u)
        if s["only_before"] and since and since >= s["only_before"]:
            return keep("outside date range", u)
        if s["only_after"] and since and since < s["only_after"]:
            return keep("outside date range", u)
        if engaged_since and last_engaged(activity, u) >= engaged_since:
            return keep("you engage with them", u)
        if s["only_bot_like"] and not bot_like(u):
            return keep("doesn't look like a bot", u)
        if years and since[:4] not in years:
            return keep("outside the years you chose", u)
        if s["only_waves"] and (kind != "remove" or since not in waves):
            return keep("not from a follow wave", u)
        actions.append(Action(kind, u, since, reason, live(kind), even_mutual))

    mutual = snap.mutuals
    d = s["_dirs"]
    if d["unfollow"]:
        for u, e in snap.following.items():
            if u in mutual and d["unfollow"] != "everyone":
                keep("mutual", u)
                continue
            consider("unfollow", u, e, "doesn't follow you back" if u not in mutual else "unfollow everyone",
                     even_mutual=u in mutual)
    if d["remove"]:
        for u, e in snap.followers.items():
            if u in mutual and d["remove"] != "everyone":
                keep("mutual", u)
                continue
            consider("remove", u, e, "you don't follow them" if u not in mutual else "remove everyone",
                     even_mutual=u in mutual)
    if s["cancel_requests"]:
        for u, e in snap.requests_sent.items():
            if u in snap.following:            # accepted since: not pending any more
                continue
            consider("cancel_request", u, e, "request still pending")

    newest = s["order"] == "newest"
    actions.sort(key=lambda a: (a.since or ("0000" if newest else "9999"), a.username), reverse=newest)
    if s["limit"]:
        for a in actions[s["limit"]:]:
            keep("over the limit for this run", a.username)
        actions = actions[: s["limit"]]
    return Plan(actions, {r: sorted(v) for r, v in kept.items()}, s)
