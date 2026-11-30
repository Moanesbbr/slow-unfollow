"""Choose which Instagram download to read: every one in Downloads, newest first and ticked.

One row per download (its zip parts together), with what's in it, so an older or unusable zip
lying next to the new one is obvious: its date, how many followers / following, how far back the
lists go, and why it can't be used (HTML format, a date range, older than your lists, another
account). One download at a time: two read together would mix their lists.
"""

from __future__ import annotations

from datetime import date

from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import Qt

from ..snapshot import pretty_day
from .widgets import button, card, label

SHOW = 5                                      # the newest few; older ones are only clutter


def _age(d, today=None):
    try:
        n = ((today or date.today()) - date.fromisoformat(d)).days
    except ValueError:
        return ""
    return "today" if n <= 0 else "yesterday" if n == 1 else f"{n} days ago" if n < 60 else f"{n // 30} months ago"


def describe(dl, info, newest_date, have_date, account, first_run, have_limited=False):
    """(usable, warning, tone) for one download. Pure: tested without Qt. `have_limited`: the lists in
    use come from a date-range download, so a complete one of the same day may replace them."""
    if dl.kind == "html":
        return False, "HTML format: SlowUnfollow reads the JSON one. Request it again with Format JSON.", "bad"
    if dl.kind != "json" or not info:
        return False, "No followers/following lists in it (or the zip can't be read).", "bad"
    if not first_run and account and dl.owner and dl.owner != account:
        return False, f"This is @{dl.owner}, not @{account}.", "bad"
    if have_date and dl.date < have_date:
        return False, f"Older than the lists you already have ({pretty_day(have_date)}).", "muted"
    if info.get("range") == "sure":
        return False, (f"Requested for “Last year”, not All time: its followers only go back to "
                       f"{pretty_day(info.get('first'))}, so older ones would look like they don't follow you back. "
                       "Request it again with Date range All time."), "bad"
    if have_date and dl.date == have_date and not have_limited:
        return False, "Already in use: these are your current lists.", "muted"
    if info.get("range") == "maybe":
        return True, (f"Only goes back to {pretty_day(info.get('first'))}: probably requested for “Last year”, "
                      "not All time. Older followers would be missing."), "warn"
    if dl.date < newest_date:
        return True, ("An older download: whoever followed you, or you unfollowed, since then isn't in it. Use the "
                      "newest one."), "warn"
    return True, "", ""


class _Row(QtWidgets.QFrame):
    picked = QtCore.Signal(object)

    def __init__(self, dl, title, hint, warning, tone, usable, newest):
        super().__init__()
        self.dl = dl
        self.setObjectName("option")
        self.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Minimum)
        self.setEnabled(usable)
        if usable:
            self.setCursor(Qt.PointingHandCursor)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(12)
        self.radio = QtWidgets.QRadioButton()
        self.radio.setEnabled(usable)
        self.radio.toggled.connect(lambda on: on and self.picked.emit(self))
        lay.addWidget(self.radio, 0, Qt.AlignTop)
        t = QtWidgets.QVBoxLayout()
        t.setSpacing(2)
        head = QtWidgets.QHBoxLayout()
        head.setSpacing(8)
        head.addWidget(label(title, "rowTitle"))
        if newest and usable:
            head.addWidget(label("Newest", "badgeGood"))
        head.addStretch(1)
        t.addLayout(head)
        t.addWidget(label(hint, "rowHint", wrap=True))
        if warning:
            t.addWidget(label(warning, {"bad": "bad", "warn": "warn"}.get(tone, "rowHint"), wrap=True))
        lay.addLayout(t, 1)
        for w in self.findChildren(QtWidgets.QLabel):
            w.setTextInteractionFlags(Qt.NoTextInteraction)
            w.setAttribute(Qt.WA_TransparentForMouseEvents)

    def set_selected(self, on):
        self.radio.setChecked(on)
        self.setProperty("selected", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.isEnabled():
            self.radio.setChecked(True)


class DownloadPicker(QtWidgets.QWidget):
    """The card on the data step. `chosen(parts)` when the user presses the button."""
    chosen = QtCore.Signal(list)
    filling = QtCore.Signal()                 # just before new rows are added

    def __init__(self, ctx, first_run):
        super().__init__()
        self.ctx, self.first_run = ctx, first_run
        self.rows, self.current, self.seen = [], None, None
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.card, self.cl = card(spacing=10)
        lay.addWidget(self.card)
        self.title = label("", "cardTitle")
        self.sub = label("", "muted", wrap=True)
        self.list = QtWidgets.QVBoxLayout()
        self.list.setSpacing(8)
        self.go = button("", "primary", self._go)
        self.cl.addWidget(self.title)
        self.cl.addWidget(self.sub)
        self.cl.addLayout(self.list)
        foot = QtWidgets.QHBoxLayout()
        foot.addStretch(1)
        foot.addWidget(self.go)
        self.cl.addLayout(foot)
        self.group = QtWidgets.QButtonGroup(self)
        self.hide()

    def refresh(self, force=False):
        """Scan Downloads again; redraw only when something changed. Returns True when shown."""
        found = self.ctx.downloads()[:SHOW]
        key = tuple((d.date, d.owner, tuple(d.parts), d.kind) for d in found)
        if key == self.seen and not force:
            return self.isVisible()
        self.seen = key
        self.filling.emit()
        for r in self.rows:                       # out of the layout now, not when Qt gets round to deleting
            self.group.removeButton(r.radio)
            self.list.removeWidget(r)
            r.hide()
            r.deleteLater()
        self.rows, self.current = [], None
        if not found:
            self.hide()
            return False
        have = (self.ctx.snap.taken_at if self.ctx.snap is not None and not self.first_run else "") or ""
        account = None if self.first_run else self.ctx.account
        QtWidgets.QApplication.setOverrideCursor(Qt.WaitCursor)        # a big full download takes a second
        try:
            infos = [self.ctx.download_summary(d) for d in found]
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()
        newest = max((d.date for d, i in zip(found, infos) if d.kind == "json" and i), default="")
        today = date.today()
        tones = []
        for dl, info in zip(found, infos):
            usable, warning, tone = describe(dl, info, newest, have, account, self.first_run,
                                             bool(have) and self.ctx.lists_limited())
            tones.append((usable, tone))
            bits = [_age(dl.date, today)]
            if info:
                bits.append(f"{info['followers']:,} followers · {info['following']:,} following")
                if info.get("first"):
                    bits.append(f"followers go back to {info['first'][:4]}")
            if len(dl.parts) > 1:
                bits.append(f"{len(dl.parts)} zip parts")
            row = _Row(dl, f"@{dl.owner} · {pretty_day(dl.date)}", " · ".join(b for b in bits if b),
                       warning, tone, usable, dl.date == newest)
            row.picked.connect(self._pick)
            self.group.addButton(row.radio)
            self.list.addWidget(row)
            self.rows.append(row)
        usable = [r for r in self.rows if r.isEnabled()]
        n = len(found)
        self.title.setText("Found in your Downloads folder" if n == 1 else
                           f"{n} Instagram downloads in your Downloads folder")
        self.sub.setText("Pick the one to read. The newest is ticked: older ones miss whoever followed or "
                         "unfollowed since." if n > 1 else "Check it's the right one, then read it.")
        self.go.setVisible(bool(usable))
        if usable:
            self._pick(usable[0])
        elif have and all(t == "muted" for _, t in tones):     # nothing newer than what's in use
            self.title.setText("Your lists are up to date")
            self.sub.setText(f"They come from your newest download, of {pretty_day(have)}. For fresher lists, get a "
                             "new download from Instagram: the steps are below. It shows up here by itself.")
        else:
            self.title.setText("Nothing here can be used")
            self.sub.setText("Each download says why. Get a new one from Instagram: the steps are below.")
        self.show()
        return True

    def _pick(self, row):
        self.current = row
        for r in self.rows:
            r.set_selected(r is row)
        self.go.setEnabled(True)
        self.go.setText(f"Use the download of {pretty_day(row.dl.date)}")

    def _go(self):
        if self.current is not None:
            self.chosen.emit(list(self.current.dl.parts))

    def selected(self):
        return self.current.dl if self.current is not None else None
