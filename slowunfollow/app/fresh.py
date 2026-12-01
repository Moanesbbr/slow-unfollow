"""Keeping the lists fresh, with as little effort as possible:

1. After N days (Settings, 7 by default) Home says the lists are getting old, and the tray says it
   once. "Get fresh lists" opens Instagram's own download page with four short steps: only
   "Followers and following", which arrives in minutes. (Requesting it is Instagram's own feature,
   done by you; SlowUnfollow never requests anything for you.)
2. SlowUnfollow notices the new zip in Downloads by itself, imports it, and brings the to-do lists
   up to date (refresh.py): who no longer fits is taken off; who newly fits is only offered.
3. Home shows what changed, with one button to add the newcomers (removals still need their
   typed confirmation).
"""

from __future__ import annotations

import time
from collections import defaultdict

from PySide6 import QtWidgets
from PySide6.QtCore import Qt

from .. import refresh, rules, store
from ..snapshot import READER, day, pretty_day
from .pages import DYI_URL, confirm_removals, open_url
from .widgets import IconChip, ask, button, label

STEPS = ("On the page that opens: <b>Create export</b> → your account → <b>Export to device</b>.<br>"
         "Customize information: only <b>Followers and following</b>.<br>"
         "Date range <b>All time</b> · Format <b>JSON</b> (Instagram picks Last year and HTML: those don't "
         "work) → <b>Start export</b>.<br>"
         "In a few minutes it's under Available downloads (and Instagram emails you): download the zip. "
         "SlowUnfollow finds it in Downloads and updates by itself.<br><br>"
         "Not <b>All available information</b>: that's gigabytes and takes days. Once a year is plenty for "
         "Year by year, Messages and Memories.")


def state(account):
    return store.read_json(store.file_in(account, "fresh.json"), {}) or {}


def save_state(account, **changes):
    st = state(account)
    st.update(changes)
    store.write_json(store.file_in(account, "fresh.json"), st)
    return st


def ask_for_fresh_lists(parent, account):
    """The four steps, then Instagram's download page."""
    def go():
        save_state(account, requested_at=time.time())
        open_url(DYI_URL)

    key = ask(parent, "Get fresh lists", STEPS, [("open", "Open Instagram's download page", "primary"),
                                                ("how", "Show me how", None), ("later", "Later", None)],
              icon="download", color=2)
    if key == "open":
        go()
        return True
    if key == "how":                                  # the animated walkthrough, with the same button
        from .download_guide import GuideDialog
        GuideDialog(parent, go).exec()
        return True
    return False


def import_new(ctx, paths):
    """Import a newer download and update the lists. Returns (report or None, message)."""
    prev = ctx.snap
    was_limited = ctx.lists_limited()        # then the old followers aren't new: they were missing
    snap, msg = ctx.import_paths(paths)
    if snap is None:
        return None, msg
    rep = refresh.after_import(ctx.account, ctx.snap, prev, ctx.safe, ctx.activity)
    save_state(ctx.account, report={"date": rep.date, "headline": rep.headline(), "at": time.time(),
                                    "dropped": len(rep.dropped), "running": rep.running,
                                    "offered": [a.to_item() for a in rep.offered],
                                    "new_followers": 0 if was_limited else len(rep.changes.get("new_followers", [])),
                                    "lost_followers": len(rep.changes.get("lost_followers", []))},
               requested_at=0, dismissed_at=0)
    return rep, f"Lists updated from your download of {rep.date}: {rep.headline()}."


def newer_downloads(ctx):
    """Downloads in the Downloads folder that are newer than the lists, grouped: [(date, [paths])]."""
    if not ctx.snap:
        return []
    groups = defaultdict(list)
    for path, owner, date in ctx.exports_in_downloads():
        if owner == ctx.account and date > (ctx.snap.taken_at or "") and date not in ctx.skipped_downloads:
            groups[date].append(path)
    limited = ctx.lists_limited()    # lists from a "Last year" download: a complete one of the same day will do
    old_reader = ctx.snap.reader < READER   # lists read by an older SlowUnfollow (0.1.8 missed non-English
    if limited or old_reader:               # labels): the same download, read again, will do
        for dl in ctx.downloads():
            if (dl.kind == "json" and dl.owner == ctx.account and dl.date == ctx.snap.taken_at
                    and dl.date not in ctx.skipped_downloads
                    and (old_reader or ctx.download_summary(dl).get("range") == "")):
                groups[dl.date] = list(dl.parts)
    return sorted(groups.items())


class FreshBanner(QtWidgets.QFrame):
    """The card at the top of Home: lists getting old, waiting for the download, or what changed."""

    def __init__(self, ctx, on_change):
        super().__init__()
        self.ctx, self.on_change = ctx, on_change
        self.setObjectName("card")
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(20, 16, 20, 16)
        lay.setSpacing(14)
        self.chip = IconChip("sync", 3, 40)
        lay.addWidget(self.chip, 0, Qt.AlignTop)
        text = QtWidgets.QVBoxLayout()
        text.setSpacing(3)
        self.title = label("", "bannerTitle", wrap=True)
        self.text = label("", "muted", wrap=True)
        text.addWidget(self.title)
        text.addWidget(self.text)
        lay.addLayout(text, 1)
        self.main_b = button("", "primary", self._main)
        self.side_b = button("", None, self._side)
        lay.addWidget(self.side_b, 0, Qt.AlignVCenter)
        lay.addWidget(self.main_b, 0, Qt.AlignVCenter)
        self.mode = None

    def refresh(self):
        ctx = self.ctx
        if not ctx.account or not ctx.snap:
            self.hide()
            return
        st = state(ctx.account)
        rep = st.get("report") or {}
        now = time.time()
        age = ctx.days_since_export() or 0
        days = int(ctx.cfg.get("fresh_reminder_days") or 0)
        self.mode = None
        found = newer_downloads(ctx)
        if found:
            self.mode = "found"
            if found[-1][0] == ctx.snap.taken_at and ctx.snap.reader < READER:
                self.title.setText("Your download can be read again, completely")
                self.text.setText("This version reads downloads in every language: lists like Close Friends or the "
                                  "requests you sent may have been missing. Read it again: who no longer fits comes "
                                  "off the cleanup; nothing new is added without you.")
            else:
                self.title.setText("A newer download is in your Downloads folder")
                self.text.setText("Update your lists from it: who no longer fits comes off the cleanup; nothing new "
                                  "is added without you.")
            self.main_b.setText("Update my lists")
        elif ctx.lists_limited():
            self.mode = "limited"
            first = min((e.timestamp for e in ctx.snap.followers.values() if e.timestamp), default=0)
            self.title.setText("Your followers list is missing older followers")
            self.text.setText(f"Your download of {pretty_day(ctx.snap.taken_at)} was requested for “Last year”, not "
                              f"All time: it only has the people who followed you since {pretty_day(day(first))}. "
                              "Everyone before looks like they don't follow you back. SlowUnfollow checks each "
                              "person on Instagram before unfollowing and keeps whoever follows you, but the lists "
                              "are wrong until you get a new download with Date range <b>All time</b>.")
            self.main_b.setText("Get a complete download")
        elif rep and not st.get("dismissed_at") and now - rep.get("at", 0) < 3 * 86400:
            offered = rep.get("offered") or []
            self.mode = "offer" if offered else "updated"
            self.title.setText(f"Lists updated from your download of {rep.get('date')}")
            bits = []
            if rep.get("new_followers"):
                bits.append(f"{rep['new_followers']:,} new followers")
            if rep.get("lost_followers"):
                bits.append(f"{rep['lost_followers']:,} stopped following you")
            if rep.get("dropped"):
                bits.append(f"{rep['dropped']:,} taken off the cleanup (they don't fit any more)")
            if offered:
                bits.append(f"<b>{len(offered):,} new people match your cleanup</b>")
            self.text.setText(" · ".join(bits) or "Nothing changed.")
            self.main_b.setText(f"Add the {len(offered):,} to the cleanup" if offered else "OK")
        elif st.get("requested_at") and now - st["requested_at"] < 2 * 86400:
            self.mode = "waiting"
            self.title.setText("Waiting for your download")
            self.text.setText("When Instagram's email comes, download the zip: SlowUnfollow picks it up from your "
                              "Downloads folder by itself (checked every 2 minutes).")
            self.main_b.setText("Open the download page again")
        elif days and age >= days and now - (st.get("snoozed_at") or 0) > days * 86400:
            self.mode = "old"
            self.title.setText(f"Your lists are {age} days old")
            self.text.setText("A fresh copy keeps the cleanup accurate (new followers, people who followed back). "
                              "About 2 minutes, only the small “Followers and following” part.")
            self.main_b.setText("Get fresh lists")
        self.side_b.setText({"found": "Later", "offer": "Not now", "waiting": "Hide",
                             "old": "Later", "updated": ""}.get(self.mode, ""))
        self.side_b.setVisible(bool(self.side_b.text()))
        self.setVisible(self.mode is not None)

    def _main(self):
        acc = self.ctx.account
        if self.mode in ("old", "waiting", "limited"):
            ask_for_fresh_lists(self, acc)
        elif self.mode == "found":
            date, paths = newer_downloads(self.ctx)[-1]
            QtWidgets.QApplication.setOverrideCursor(Qt.WaitCursor)
            try:
                rep, msg = import_new(self.ctx, paths)
            finally:
                QtWidgets.QApplication.restoreOverrideCursor()
            if rep is None:
                ask(self, "Couldn't update", msg, [("ok", "OK", "primary")], icon="flag", color=4)
            self.on_change()
        elif self.mode == "offer":
            self.add_offered()
        else:
            save_state(acc, dismissed_at=time.time())
        self.refresh()

    def _side(self):
        acc = self.ctx.account
        if self.mode in ("old", "found"):
            save_state(acc, snoozed_at=time.time())
            if self.mode == "found":                 # don't ask again for these files this session
                self.ctx.skipped_downloads = {d for d, _ in newer_downloads(self.ctx)}
        elif self.mode == "waiting":
            save_state(acc, requested_at=0)
        else:
            save_state(acc, dismissed_at=time.time())
        self.refresh()

    def add_offered(self):
        ctx = self.ctx
        items = (state(ctx.account).get("report") or {}).get("offered") or []
        actions = [rules.Action.from_item(i) for i in items]
        n_rm = sum(a.kind == "remove" for a in actions)
        if n_rm:
            if not confirm_removals(self, ctx, actions):
                return
        elif ask(self, f"Add {len(actions):,} people?", "They go at the end of your cleanup list, checked live "
                 "before each step like everyone else.", [("add", "Add them", "primary"), ("no", "Cancel", None)],
                 icon="people", color=0) != "add":
            return
        refresh.add_offered(ctx.account, ctx.snap, actions)
        save_state(ctx.account, dismissed_at=time.time())
        self.on_change()
