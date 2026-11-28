"""A newer download came in: bring the to-do lists up to date, safely.

- People who no longer fit are taken off right away (they followed you back, already left, the
  request was accepted...). That only ever means doing less.
- People who newly fit your cleanup are only *offered* ("14 new people match: add them?"): nothing
  is added without you, and removals still need their typed confirmation.
- The engine checks every person live before acting anyway; this keeps the lists honest between
  downloads. No Qt here, so it is easy to test.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from . import compare, config, rules, store, workflow
from .words import plural


@dataclass
class Report:
    date: str = ""
    changes: dict = field(default_factory=dict)       # compare.compare(prev, new), or {}
    dropped: list = field(default_factory=list)       # [(username, kind, why)] taken off the lists
    offered: list = field(default_factory=list)       # rules.Action: newly match the cleanup
    running: bool = False                             # a cleanup list existed before

    def headline(self):
        c = self.changes
        bits = []
        if c:
            nf, lf = len(c.get("new_followers", [])), len(c.get("lost_followers", []))
            if nf:
                bits.append(f"{nf:,} new {plural(nf, 'follower')}")
            if lf:
                bits.append(f"{lf:,} stopped following you")
        if self.dropped:
            bits.append(f"{len(self.dropped):,} taken off the list")
        if self.offered:
            bits.append(f"{len(self.offered):,} new to clean up")
        return " · ".join(bits) or "Nothing changed"


def _why(u, kind, snap):
    if kind == "unfollow":
        if u not in snap.following:
            return "you don't follow them any more"
        if u in snap.followers:
            return "they follow you back now"
    if kind == "remove":
        if u not in snap.followers:
            return "they don't follow you any more"
        if u in snap.following:
            return "you follow them now"
    if kind == "cancel_request":
        if u in snap.following:
            return "they accepted your request"
        if u not in snap.requests_sent:
            return "the request is gone"
    if kind in ("accept_request", "decline_request") and u not in snap.requests_received:
        return "the request is gone"
    return "doesn't match your cleanup any more"


def after_import(account, snap, prev=None, safe=None, activity=None):
    """Update both workflows' lists for the new snapshot. Returns a Report (nothing is added)."""
    cfg = config.load(account)
    done = store.read_names(store.done_path(account))
    # without the "limit per run": who is past the limit still fits, they just come later
    plan = rules.build_plan(snap, dict(cfg.get("rules") or {}, limit=0), safe, done, activity=activity)
    fits = {(a.username, a.kind) for a in plan.actions}
    rep = Report(date=snap.taken_at, changes=compare.compare(prev, snap) if prev is not None else {})

    # the cleanup: keep the order, take off who no longer fits
    cur = workflow.items(account, workflow.CLEANUP)
    rep.running = bool(cur)
    keep = []
    for it in cur:
        if (it["u"], it["kind"]) in fits:
            keep.append(it)
        else:
            rep.dropped.append((it["u"], it["kind"], _why(it["u"], it["kind"], snap)))
    if len(keep) != len(cur):
        workflow.set_items(account, workflow.CLEANUP, keep, snap)
    queued = {it["u"] for it in keep}
    rep.offered = [a for a in plan.actions if a.username not in queued] if (cur or done) else []

    # the requests: only take off what's no longer pending (the list was chosen by hand)
    req = workflow.items(account, workflow.REQUESTS)
    still = []
    for it in req:
        u, kind = it["u"], it["kind"]
        pending = (u in snap.requests_sent and u not in snap.following) if kind == "cancel_request" else \
            (u in snap.requests_received)
        if pending:
            still.append(it)
        else:
            rep.dropped.append((u, kind, _why(u, kind, snap)))
    if len(still) != len(req):
        workflow.set_items(account, workflow.REQUESTS, still, snap)
    return rep


def add_offered(account, snap, offered):
    """You said yes: add the newly matching people at the end of the cleanup list."""
    cur = workflow.items(account, workflow.CLEANUP)
    have = {it["u"] for it in cur}
    workflow.set_items(account, workflow.CLEANUP, cur + [a.to_item() for a in offered if a.username not in have], snap)


def reminder_due(account, snap, now, last_reminded=0):
    """True when the lists are older than the reminder setting (and we haven't reminded in that time)."""
    days = int(config.load(account).get("fresh_reminder_days") or 0)
    if not days or snap is None or not snap.taken_at:
        return False
    age = (now - time.mktime(time.strptime(snap.taken_at, "%Y-%m-%d"))) / 86400
    return age >= days and now - (last_reminded or 0) >= days * 86400
