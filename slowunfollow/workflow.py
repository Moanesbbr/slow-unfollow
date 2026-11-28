"""Two workflows, one at a time: the cleanup (unfollow and remove) and the requests (cancel the ones
you sent, accept or decline the ones you received).

Only the current workflow's list is handed to the engine (queue.json); the other one waits in
parked_<workflow>.json with its place kept. Switching parks the current list and hands over the
other. When the current one finishes, the waiting one starts by itself (switch_if_finished).
The engine doesn't know about any of this: it only ever sees one list.
"""

from __future__ import annotations

import os

from . import config, engine, store
from .snapshot import norm

CLEANUP, REQUESTS = "cleanup", "requests"
KINDS = {CLEANUP: {"unfollow", "remove"}, REQUESTS: {"cancel_request", "accept_request", "decline_request"}}
NAMES = {CLEANUP: "the cleanup", REQUESTS: "the requests"}


def of(kind):
    return REQUESTS if kind in KINDS[REQUESTS] else CLEANUP


def other(wf):
    return REQUESTS if wf == CLEANUP else CLEANUP


def _parked_path(account, wf):
    return store.file_in(account, f"parked_{wf}.json")


def _done(account):
    return store.read_names(store.done_path(account))


def _kept(account):
    """Everyone the keep list protects, per engine feature (read through the file cache)."""
    d = store.read_json_cached(store.safe_list_path(account), {}) or {}
    glob = {norm(u) for u in (d.get("global") or {}) if norm(u)}
    feats = {f: glob | {norm(u) for u in users if norm(u)} for f, users in (d.get("features") or {}).items()}
    return glob, feats


def _left(items, done, kept=None):
    """Items still to do: not done, and not kept (the engine skips those too)."""
    glob, feats = kept or (set(), {})
    return [i for i in items if i.get("u") and i["u"] not in done
            and i["u"] not in feats.get(engine.FEATURE.get(i.get("kind")), glob)]


def active(account):
    """The workflow the engine works on now."""
    q = _left(engine.read_queue(account), _done(account), _kept(account))
    if q:
        return of(q[0].get("kind"))
    return config.load(account).get("workflow") or CLEANUP


def items(account, wf):
    """What's left to do in a workflow (running or waiting)."""
    done, kept = _done(account), _kept(account)
    if active(account) == wf:
        return [i for i in _left(engine.read_queue(account), done, kept) if i.get("kind") in KINDS[wf]]
    return _left(store.read_json(_parked_path(account, wf), []) or [], done, kept)


def _hand_over(account, wf, new, snap):
    engine.write_queue(account, new, snap.mutuals if snap else (), snap.taken_at if snap else "")
    cfg = config.load(account)
    cfg["workflow"] = wf
    config.save(account, cfg)


def _park(account, wf, new):
    if new:
        store.write_json(_parked_path(account, wf), new)
    elif os.path.exists(_parked_path(account, wf)):
        os.remove(_parked_path(account, wf))


def set_items(account, wf, new, snap):
    """Replace a workflow's list. The running one goes to the engine; a waiting one stays parked."""
    new = [x.to_item() if hasattr(x, "to_item") else x for x in new]
    if active(account) == wf or not items(account, active(account)):
        _hand_over(account, wf, new, snap)
        _park(account, wf, [])
    else:
        _park(account, wf, new)


def switch(account, wf, snap):
    """Run `wf` now; the current workflow waits with its place kept."""
    cur = active(account)
    if cur == wf:
        return
    waiting = items(account, wf)
    _park(account, cur, items(account, cur))
    _hand_over(account, wf, waiting, snap)
    _park(account, wf, [])


def switch_if_finished(account, snap):
    """When the running workflow has nothing left and the other one waits, start it. Returns it or None."""
    cur = active(account)
    if items(account, cur):
        return None
    nxt = other(cur)
    if items(account, nxt):
        switch(account, nxt, snap)
        return nxt
    return None


def normalize(account, snap):
    """Older versions mixed both workflows in one list: keep the first one running, park the other."""
    done = _done(account)
    q = _left(engine.read_queue(account), done)
    kinds = {of(i.get("kind")) for i in q}
    if len(kinds) < 2:
        return
    cur = of(q[0].get("kind"))
    mine = [i for i in q if of(i.get("kind")) == cur]
    theirs = [i for i in q if of(i.get("kind")) != cur]
    parked = _left(store.read_json(_parked_path(account, other(cur)), []) or [], done)
    seen = {(i["u"], i["kind"]) for i in theirs}
    _park(account, other(cur), theirs + [i for i in parked if (i["u"], i["kind"]) not in seen])
    _hand_over(account, cur, mine, snap)
