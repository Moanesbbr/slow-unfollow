"""Statistics from one Snapshot, for the dashboard and the free report."""

from __future__ import annotations

from collections import Counter
from statistics import median

from .snapshot import day


def _by_year(entries):
    c = Counter(day(e.timestamp)[:4] for e in entries if e.timestamp)
    return dict(sorted(c.items()))


def _by_day(entries):
    return Counter(day(e.timestamp) for e in entries if e.timestamp)


def follow_bursts(snap, top=5):
    """Days on which unusually many accounts started following you (often bot waves or a viral post).
    A day counts when it has at least 20 new followers and 5x the usual busy day."""
    per_day = _by_day(snap.followers.values())
    if not per_day:
        return []
    usual = median(per_day.values())
    floor = max(20, 5 * usual)
    hits = [(n, d) for d, n in per_day.items() if n >= floor]
    hits.sort(reverse=True)
    return [{"day": d, "new_followers": n} for n, d in hits[:top]]


def report(snap, plan=None):
    followers, following = snap.followers, snap.following
    mutual = snap.mutuals
    oldest = sorted((e for e in followers.values() if e.timestamp), key=lambda e: e.timestamp)
    r = {
        "account": snap.owner,
        "export_date": snap.taken_at,
        "private": snap.is_private,
        "followers": len(followers),
        "following": len(following),
        "mutuals": len(mutual),
        "fans": len(snap.fans),                                 # follow you, you don't follow them
        "not_following_back": len(snap.not_following_back),     # you follow them, they don't follow you
        "ratio": round(len(followers) / len(following), 2) if following else None,
        "close_friends": len(snap.close_friends),
        "close_friends_not_following_back": sorted(u for u in snap.close_friends if u not in followers),
        "favorites": len(snap.favorites),
        "blocked": len(snap.blocked),
        "restricted": len(snap.restricted),
        "hide_story_from": len(snap.hide_story_from),
        "requests_sent_pending": len(snap.requests_sent),
        "requests_sent_by_year": _by_year(snap.requests_sent.values()),
        "requests_received": len(snap.requests_received),
        "recently_unfollowed": len(snap.recently_unfollowed),
        "deleted_accounts_skipped": dict(snap.deleted),
        "followers_by_year": _by_year(followers.values()),
        "following_by_year": _by_year(following.values()),
        "oldest_followers": [(e.username, day(e.timestamp)) for e in oldest[:5]],
        "newest_followers": [(e.username, day(e.timestamp)) for e in oldest[-5:][::-1]],
        "follow_bursts": follow_bursts(snap),
        "username_changes": [c for c in snap.profile_changes if c["what"].lower() == "username"],
    }
    if plan is not None:
        c = plan.counts()
        r["after_cleanup"] = {
            "followers": len(followers) - c.get("remove", 0),
            "following": len(following) - c.get("unfollow", 0),
            "requests_sent_pending": len(snap.requests_sent) - c.get("cancel_request", 0),
        }
    return r
