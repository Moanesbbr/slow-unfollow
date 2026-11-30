"""Turn the plan, the done list, the keep list and the exports into people rows (see people_list.py)
with short, plain words. No Qt here, so it is easy to test."""

from __future__ import annotations

import os
import re
from datetime import datetime

from .. import compare as cmp
from .. import rules
from ..words import plural

# done.txt note -> (pill, colour)
VERBS = [("removed", "Removed", 1), ("unfollowed", "Unfollowed", 5), ("cancelled", "Cancelled", 3),
         ("accepted", "Accepted", 4), ("declined", "Declined", "muted"),
         ("kept (mutual now", "Follows you now", 4),       # the live check caught a stale download
         ("kept", "Kept", 4),
         # nothing clicked: say why, not just "Skipped" (an account whose page "isn't available" is gone,
         # renamed or blocked you; one you no longer follow / who no longer follows you needs nothing)
         ("nothing to do (skip_gone", "Account gone", "muted"),
         ("nothing to do (skip_not_following", "Not followed any more", "muted"),
         ("nothing to do (skip_not_follower", "Not a follower any more", "muted"),
         ("nothing to do (skip_accepted", "Request accepted", "muted"),
         ("nothing to do (skip_not_requested", "No request any more", "muted"),
         ("nothing to do (skip_no_request", "No request any more", "muted"),
         ("nothing to do", "Skipped", "muted")]
SKIPPED = {p for k, p, _ in VERBS if k.startswith("nothing to do")}   # nothing was clicked: not "recent"
KEEP_WORDS = {
    "mutual": "You follow each other", "close friend": "Close friend", "favorite": "Favorite",
    "safe list": "Starred: never unfollowed or removed", "keyword": "Name matches a keep word",
    "you sent them a follow request": "You sent them a follow request",
    "outside date range": "Outside the date range you chose", "doesn't look like a bot": "Doesn't look like a bot",
    "over the limit for this run": "Later: over this run's limit",
    "outside the years you chose": "Outside the years you chose", "not from a follow wave": "Not from a follow wave",
    "you engage with them": "You engage with them",
}
DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})(?:\s+(\d{2}:\d{2}))?")


def read_done(path):
    """[(username, pill, colour, when: datetime|None)] in the order they were done."""
    out = []
    if not path or not os.path.exists(path):
        return out
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            u, _, note = line.partition("#")
            u = u.strip().lower()
            if not u:
                continue
            note = note.strip().lower()
            pill, tone = next(((p, t) for k, p, t in VERBS if note.startswith(k)), ("Done", "muted"))
            when = None
            m = DATE_RE.search(note)
            if m:
                try:
                    when = datetime.strptime(f"{m.group(1)} {m.group(2) or '00:00'}", "%Y-%m-%d %H:%M")
                except ValueError:
                    pass
            out.append((u, pill, tone, when))
    return out


def ago(when, now=None):
    if not when:
        return ""
    now = now or datetime.now()
    s = (now - when).total_seconds()
    if s < 90:
        return "just now"
    if s < 3600:
        return f"{int(s // 60)} min ago"
    if s < 86400 and now.date() == when.date():
        return f"{int(s // 3600)} h ago"
    days = (now.date() - when.date()).days
    if days == 1:
        return "yesterday"
    if days < 7:
        return f"{days} days ago"
    return when.strftime("%d %b" if when.year == now.year else "%d %b %Y")


def _since(day):
    return f" · since {day[:4]}" if day else ""


def waiting(ts, now=None):
    """'Waiting since 2017 · 9 years' for a follow request sent at `ts` (seconds)."""
    if not ts:
        return "Still waiting"
    sent = datetime.fromtimestamp(ts)
    now = now or datetime.now()
    months = (now.year - sent.year) * 12 + now.month - sent.month
    age = (f"{months // 12} {plural(months // 12, 'year')}" if months >= 12 else
           f"{months} {plural(months, 'month')}" if months >= 1 else "this month")
    return f"Waiting since {sent:%b %Y} · {age}"


def pending_requests(snap, done_names=()):
    """Follow requests you sent that are still waiting: [(username, timestamp)], oldest first.
    Instagram's app doesn't show this list; only the data download has it."""
    out = [(u, e.timestamp) for u, e in snap.requests_sent.items()
           if u not in snap.following and u not in done_names]
    return sorted(out, key=lambda x: x[1] or 0)


def action_row(a, starred=False, sent_ts=None):
    if a.kind == "remove":
        # "Will …", not "Remove": a badge that reads like a button made people think a click acts at once
        sub, pill, tone = ("You follow each other" if a.even_mutual else "Follows you, you don't follow them"), "Will remove", 1
    elif a.kind == "unfollow":
        sub, pill, tone = ("You follow each other" if a.even_mutual else "Doesn't follow you back"), "Will unfollow", 5
    else:
        return {"u": a.username, "sub": f"Request you sent · {waiting(sent_ts)}", "pill": "Cancel request",
                "tone": 3, "cat": "request", "star": starred, "can_star": True}
    return {"u": a.username, "sub": sub + _since(a.since) + live_note(getattr(a, "live_checks", ())),
            "pill": pill, "tone": tone,
            "cat": {"remove": "remove", "unfollow": "unfollow"}.get(a.kind, "request"),
            "star": starred, "can_star": True, "live": bool(getattr(a, "live_checks", ()))}


def live_note(checks):
    """The download has no follower counts or badges: "Big accounts" and "Verified accounts" are checked
    on the profile right before acting. Say so on the row, or it looks like the switch did nothing."""
    bits = []
    for c in checks or ():
        if c == "not_verified":
            bits.append("verified")
        elif c.startswith("followers<"):
            bits.append(f"{int(c.split('<', 1)[1]):,}+ followers")
    return f" · stays if {' or '.join(bits)} (checked first)" if bits else ""


def engagement_text(act, u):
    """'You liked 14 posts, 3 story likes · last Oct 2026', or '' (needs the full download)."""
    from ..activity import engagement, last_engaged
    e = engagement(act, u)
    if not e:
        return ""
    bits = []
    if e["messages"]:
        bits.append(f"{e['messages']:,} messages")
    if e["comments"]:
        bits.append(f"{e['comments']} {plural(e['comments'], 'comment')}")
    if e["likes"]:
        bits.append(f"liked {e['likes']} {plural(e['likes'], 'post')}")
    if e["story_likes"]:
        bits.append(f"{e['story_likes']} story {plural(e['story_likes'], 'like')}")
    if e["stickers"]:
        bits.append(f"{e['stickers']} {plural(e['stickers'], 'poll')} answered")
    last = last_engaged(act, u)
    when = f" · last {datetime.fromtimestamp(last):%b %Y}" if last else ""
    return ("You: " + ", ".join(bits[:2]) + when) if bits else ""


def _with_engagement(row, act):
    t = engagement_text(act, row["u"]) if act else ""
    if t:
        row["sub"] = f"{row['sub']} · {t}"
    return row


def people_rows(snap, plan, done, safe, prev=None, cancel_requests=False, activity=None):
    """Everyone worth seeing: who goes (and why), pending requests, who is kept (and why), what was
    done, and who stopped following you since the previous export."""
    safe_names = safe.all_for() if safe else set()
    done_names = {d[0] for d in done}
    rows, seen = [], set()
    for a in plan.actions:
        e = snap.requests_sent.get(a.username) if a.kind == "cancel_request" else None
        rows.append(_with_engagement(action_row(a, a.username in safe_names, e.timestamp if e else None), activity))
        seen.add(a.username)
    for u, e in sorted(snap.requests_sent.items(), key=lambda kv: kv[1].timestamp or 0):
        if u in seen or u in snap.following or u in done_names:
            continue
        rows.append({"u": u, "sub": f"Request you sent · {waiting(e.timestamp)}",
                     "pill": "Waiting", "tone": "muted", "cat": "request", "star": u in safe_names, "can_star": True})
        seen.add(u)
    kept = []
    for reason, users in plan.kept.items():
        if reason == "already done":
            continue
        text = KEEP_WORDS.get(reason, "Followed recently" if reason.startswith("newer than") else reason.capitalize())
        for u in users:
            if u not in seen:
                kept.append(_with_engagement({"u": u, "sub": text, "pill": "Stays", "tone": 4, "cat": "kept",
                                              "star": u in safe_names, "can_star": True}, activity))
                seen.add(u)
    rows.extend(sorted(kept, key=lambda r: (not r["star"], r["u"])))
    for u, pill, tone, when in reversed(done):
        if u in seen:
            continue
        rows.append({"u": u, "sub": f"{pill} {('· ' + ago(when)) if when else ''}".strip(), "pill": pill,
                     "tone": tone, "cat": "done", "star": False, "can_star": False})
        seen.add(u)
    if prev is not None:
        for u in cmp.compare(prev, snap)["lost_followers"]:
            if u not in seen:
                rows.append({"u": u, "sub": f"Followed you on {prev.taken_at}, not on {snap.taken_at}",
                             "pill": "Unfollowed you", "tone": "red", "cat": "left", "star": False, "can_star": False})
    return rows


def recent_rows(done, n=8, now=None):
    """The latest actions in plain words, newest first."""
    out = []
    for u, pill, tone, when in reversed(done):
        if pill in SKIPPED:
            continue
        out.append({"u": u, "sub": f"{pill} · {ago(when, now)}" if when else pill, "pill": pill, "tone": tone,
                    "cat": "done", "star": False, "can_star": False})
        if len(out) >= n:
            break
    return out


def goal_counts(snap, settings, safe, done, activity=None):
    """How many actions each of the three simple goals would mean (for the setup's goal cards)."""
    out = {}
    for preset in ("keep-mutuals", "unfollow-non-followers", "remove-fans"):
        s = dict(settings or {})
        s["preset"] = preset
        s["cancel_requests"] = False
        out[preset] = rules.build_plan(snap, s, safe, done, activity=activity).counts()
    return out



def days_left(n_actions, cfg):
    per_day = sum(cfg["limits"]["per_day"]) / 2
    return max(1, round(n_actions / per_day)) if n_actions else 0
