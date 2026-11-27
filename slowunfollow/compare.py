"""Compare two exports of the same account (older -> newer).

What changed between the two days:
    lost_followers          followed you before, not any more (renames excluded)
    new_followers
    stopped_following_back  were mutual, now only you follow them
    started_following_back  you followed them, now they follow you too
    you_unfollowed / you_followed
    requests_accepted       your pending request became a follow
    requests_gone           your pending request is no longer pending and they're not followed
    renamed                 same account, new username (matched by follow time or account id)
    quick_unfollowers       lost followers who had followed you less than 30 days before the older export
    came_back               accounts you removed (from `removed`) that follow you again
"""

from __future__ import annotations

from datetime import date

from .snapshot import day

QUICK_DAYS = 30


def _renames(old, new, lost, gained):
    """Pair a vanished and a new username that share the exact same follow timestamp.
    Followers/following have no account id in the export, but a rename doesn't change when the
    follow happened, so an exact-second match on both sides is a rename. Only unique matches count."""
    by_ts_old, by_ts_new = {}, {}
    for u in lost:
        ts = old[u].timestamp
        if ts:
            by_ts_old.setdefault(ts, []).append(u)
    for u in gained:
        ts = new[u].timestamp
        if ts:
            by_ts_new.setdefault(ts, []).append(u)
    pairs = {}
    for ts, olds in by_ts_old.items():
        news = by_ts_new.get(ts, [])
        if len(olds) == 1 and len(news) == 1:
            pairs[olds[0]] = news[0]
    return pairs


def _id_renames(old_snap, new_snap):
    """Renames seen in lists that carry an account id (requests, close friends, blocked, ...)."""
    ids_old, ids_new = {}, {}
    for fld in ("close_friends", "requests_sent", "requests_received", "blocked", "restricted",
                "favorites", "hide_story_from"):
        for u, e in getattr(old_snap, fld).items():
            if e.fbid:
                ids_old[e.fbid] = u
        for u, e in getattr(new_snap, fld).items():
            if e.fbid:
                ids_new[e.fbid] = u
    return {u: ids_new[i] for i, u in ids_old.items() if i in ids_new and ids_new[i] != u}


def compare(old, new, removed=()):
    if old.taken_at and new.taken_at and old.taken_at > new.taken_at:
        old, new = new, old
    renamed = _id_renames(old, new)
    for a, b in ((old.followers, new.followers), (old.following, new.following)):
        lost = set(a) - set(b) - set(renamed)
        gained = set(b) - set(a) - set(renamed.values())
        renamed.update(_renames(a, b, lost, gained))

    def ren(u):
        return renamed.get(u, u)

    old_f = {ren(u) for u in old.followers}
    old_g = {ren(u) for u in old.following}
    new_f, new_g = set(new.followers), set(new.following)
    old_m = old_f & old_g

    lost = old_f - new_f
    quick = []
    if old.taken_at:
        cutoff = date.fromordinal(date.fromisoformat(old.taken_at).toordinal() - QUICK_DAYS).isoformat()
        quick = sorted(u for u in lost
                       if (e := old.followers.get(u)) and e.timestamp and day(e.timestamp) >= cutoff)
    req_old = {ren(u) for u in old.requests_sent}

    days = None
    if old.taken_at and new.taken_at:
        days = (date.fromisoformat(new.taken_at) - date.fromisoformat(old.taken_at)).days

    out = {
        "from": old.taken_at, "to": new.taken_at, "days": days,
        "followers": [len(old.followers), len(new.followers)],
        "following": [len(old.following), len(new.following)],
        "mutuals": [len(old.mutuals), len(new.mutuals)],
        "lost_followers": sorted(lost),
        "new_followers": sorted(new_f - old_f),
        "stopped_following_back": sorted(u for u in old_m if u in new_g and u not in new_f),
        "started_following_back": sorted(u for u in (old_g - old_f) if u in new_g and u in new_f),
        "you_unfollowed": sorted(old_g - new_g),
        "you_followed": sorted(new_g - old_g),
        "requests_accepted": sorted(req_old & new_g),
        "requests_gone": sorted(req_old - set(new.requests_sent) - new_g),
        "renamed": dict(sorted(renamed.items())),
        "quick_unfollowers": quick,
        "came_back": sorted({ren(u.lower()) for u in removed} & new_f),
    }
    net = len(new.followers) - len(old.followers)
    out["net_followers"] = net
    if days:
        out["net_followers_per_week"] = round(net * 7 / days, 1)
    return out
