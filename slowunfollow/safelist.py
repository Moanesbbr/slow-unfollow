"""Safe list: accounts that are never touched.

One global list ("never touch") applies to every feature. Each feature can also have its own
list, e.g. safe from unfollowing but fine to cancel a request to. Accounts can carry tags
(family, work, brand, ...) to protect or find them as a group.

Stored as JSON:
    {"global": {"anna": ["family"], "work.page": ["work"]},
     "features": {"unfollow": ["someone"], "cancel_request": []}}
"""

from __future__ import annotations

import json
import os

from .snapshot import norm
from .store import replace

FEATURES = ("unfollow", "remove", "cancel_request", "requests_received")


class SafeList:
    def __init__(self, path=None):
        self.path = path
        self.global_ = {}                       # username -> [tags]
        self.features = {f: set() for f in FEATURES}
        if path and os.path.exists(path):
            with open(path, encoding="utf-8") as fh:
                d = json.load(fh)
            self.global_ = {norm(u): list(t or []) for u, t in (d.get("global") or {}).items() if norm(u)}
            for f, users in (d.get("features") or {}).items():
                self.features.setdefault(f, set()).update(norm(u) for u in users if norm(u))

    # ---- edit
    def add(self, username, tags=(), feature=None):
        u = norm(username)
        if not u:
            return None
        if feature:
            self.features.setdefault(feature, set()).add(u)
        else:
            cur = self.global_.setdefault(u, [])
            cur.extend(t for t in tags if t not in cur)
        return u

    def remove(self, username, feature=None):
        u = norm(username)
        if feature:
            self.features.get(feature, set()).discard(u)
        else:
            self.global_.pop(u, None)

    def add_many(self, usernames, tags=(), feature=None):
        return [u for u in (self.add(x, tags, feature) for x in usernames) if u]

    def import_text(self, text, tags=(), feature=None):
        """One name per line (or separated by commas/spaces); '#' starts a comment; '@' optional."""
        names = []
        for line in text.splitlines():
            line = line.split("#", 1)[0]
            names.extend(p for p in line.replace(",", " ").split() if p)
        return self.add_many(names, tags, feature)

    # ---- read
    def protects(self, username, feature=None):
        u = norm(username)
        return u in self.global_ or (feature is not None and u in self.features.get(feature, ()))

    def all_for(self, feature=None):
        out = set(self.global_)
        if feature:
            out |= self.features.get(feature, set())
        return out

    def with_tag(self, tag):
        return {u for u, tags in self.global_.items() if tag in tags}

    def tags(self):
        return sorted({t for tags in self.global_.values() for t in tags})

    def save(self, path=None):
        path = path or self.path
        d = {"global": {u: self.global_[u] for u in sorted(self.global_)},
             "features": {f: sorted(v) for f, v in sorted(self.features.items())}}
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(d, fh, indent=1, ensure_ascii=False)
        replace(tmp, path)               # tried again if a scanner holds the file


def suggest(snapshot, text, limit=10, extra=()):
    """Autocomplete: usernames (and display names) that match what was typed, best first.

    Returns [(username, relation, display_name)]. Names that start with the text come before
    names that only contain it; mutuals come before one-way relations at equal match."""
    q = norm(text)
    if not q:
        return []
    names = {}
    for fld in ("requests_sent", "requests_received", "close_friends", "favorites", "blocked",
                "restricted", "hide_story_from"):
        for u, e in getattr(snapshot, fld).items():
            if e.name:
                names.setdefault(u, e.name)
    pool = snapshot.known_usernames() | {norm(u) for u in extra if norm(u)}
    rank_rel = {"mutual": 0, "you follow": 1, "follows you": 2}
    hits = []
    for u in pool:
        disp = names.get(u, "")
        if u.startswith(q):
            score = 0
        elif q in u:
            score = 1
        elif disp and q in disp.lower():
            score = 2
        else:
            continue
        rel = snapshot.relation(u)
        hits.append((score, rank_rel.get(rel, 3), len(u), u, rel, disp))
    hits.sort()
    return [(u, rel, disp) for *_, u, rel, disp in hits[:limit]]
