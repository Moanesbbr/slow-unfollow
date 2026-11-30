"""The recap shown before the cleanup starts or changes: what it will do, who stays, which filters
narrow it, how long it takes. Built from the same plan the People page shows, so it can't disagree.
"""

from __future__ import annotations

from PySide6 import QtWidgets
from PySide6.QtCore import Qt

from ..words import plural
from .keep_card import kept_summary
from .people_data import days_left
from .widgets import IconChip, label


def _n(kept, *reasons):
    return sum(len(kept.get(r, ())) for r in reasons)


def recap_lines(plan, settings, cfg, before=None):
    """[(section, icon, colour, text, count text)] for the recap. Pure: tested without showing it."""
    s, kept = settings, plan.kept
    c = plan.counts()
    rem, unf = c.get("remove", 0), c.get("unfollow", 0)
    out = []
    do = "What it does"
    if rem:
        everyone = any(a.even_mutual for a in plan.actions if a.kind == "remove")
        out.append((do, "remove_person", 1, "Removes followers " + ("(mutuals too)" if everyone else
                                                                    "you don't follow back"), f"{rem:,}"))
    if unf:
        everyone = any(a.even_mutual for a in plan.actions if a.kind == "unfollow")
        out.append((do, "person", 5, "Unfollows accounts " + ("(mutuals too)" if everyone else
                                                             "that don't follow you back"), f"{unf:,}"))
    if before is not None:
        out.append((do, "sync", 0, f"Before this change: {before.get('remove', 0):,} to remove · "
                                   f"{before.get('unfollow', 0):,} to unfollow. What's done stays done.", ""))
    lim = cfg["limits"]["per_day"]
    out.append((do, "clock", 4, f"About {days_left(rem + unf, cfg)} days, {lim[0]}–{lim[1]} a day, only while your "
                                "PC is on", ""))
    out.append((do, "sort", 3, "Newest follows first" if s.get("order") == "newest" else "Oldest follows first", ""))
    if s.get("limit"):
        out.append((do, "flag", 3, f"Stops after {int(s['limit']):,} people", ""))

    st = "Who stays"
    for reasons, icon, col, text in (
            (("mutual",), "people", 4, "Your mutuals (you follow each other)"),
            (("safe list",), "star_fill", 0, "Everyone you starred"),
            (("close friend",), "heart", 1, "Close Friends"),
            (("favorite",), "star", 3, "Favorites"),
            (("you sent them a follow request",), "send", 2, "Followers you asked to follow"),
            (("keyword",), "search", 2, "Names with: " + ", ".join(s.get("keep_keywords") or [])),
            (("you engage with them",), "heart", 5,
             f"People you engaged with in the last {int(s.get('keep_engaged_months') or 0)} months")):
        n = _n(kept, *reasons)
        if n:
            out.append((st, icon, col, text, f"{n:,}"))
    newer = [r for r in kept if r.startswith("newer than ")]
    if newer:
        out.append((st, "hourglass", 4, f"Follows younger than {int(s['keep_newer_than_days'])} days",
                    f"{_n(kept, *newer):,}"))
    if s.get("keep_verified"):
        out.append((st, "check", 0, "Verified accounts: checked on their profile right before acting", ""))
    if s.get("keep_min_followers"):
        out.append((st, "people", 2, f"Accounts with {int(s['keep_min_followers']):,}+ followers: checked on their "
                                     "profile right before acting", ""))
    if kept_summary(s)[1]:
        out.append((st, "warn", 3, "Famous accounts aren't kept (verified, or with many followers)", ""))
    if _n(kept, "already done"):
        out.append((st, "check", 4, "Already handled earlier: never twice", f"{_n(kept, 'already done'):,}"))

    only = "Only these"
    if s.get("only_bot_like"):
        out.append((only, "search", 2, "Only usernames that look like bots", ""))
    if s.get("only_waves"):
        out.append((only, "years", 2, "Only followers from a follow wave", ""))
    if s.get("only_years"):
        out.append((only, "calendar", 2, "Only follows from " + ", ".join(sorted(s["only_years"])), ""))
    if s.get("only_after") or s.get("only_before"):
        out.append((only, "calendar", 2, f"Only follows between {s.get('only_after') or 'the start'} and "
                                         f"{s.get('only_before') or 'now'}", ""))
    left_alone = _n(kept, "outside date range", "doesn't look like a bot", "outside the years you chose",
                    "not from a follow wave", "over the limit for this run")
    if left_alone:
        out.append((only, "info", 3, f"{plural(left_alone, 'Person', 'People')} left alone by these filters",
                    f"{left_alone:,}"))
    return out


class Recap(QtWidgets.QWidget):
    """The recap as rows under small section titles (inside the confirm dialog)."""

    def __init__(self, lines):
        super().__init__()
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(6)
        section = None
        for sec, icon, col, text, count in lines:
            if sec != section:
                section = sec
                head = label(sec.upper(), "recapHead")
                lay.addSpacing(4 if lay.count() else 0)
                lay.addWidget(head)
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(10)
            row.addWidget(IconChip(icon, col, 26), 0, Qt.AlignVCenter)
            t = label(text, "rowTitle" if sec != "Who stays" or count else "rowHint", wrap=True)
            if icon == "warn":
                t.setObjectName("recapWarn")
            row.addWidget(t, 1)
            if count:
                row.addWidget(label(count, "optionCount"), 0, Qt.AlignVCenter)
            lay.addLayout(row)
        self.setMinimumWidth(460)
