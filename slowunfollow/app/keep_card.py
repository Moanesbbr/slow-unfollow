"""Who always stays, shown before the cleanup starts (the "Who stays" setup step).

Testers kept asking how to keep famous accounts: the switches were only in the People page's side
panel, which first-run users never open. Same settings, same words as that panel ("Always keep"),
famous accounts first. Verified and big accounts aren't in the download: they're checked on each
profile right before acting.
"""

from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from .filters import ToggleRow, inline, spin
from .widgets import card, label

BIG_DEFAULT = 30_000


class KeepCard(QtWidgets.QWidget):
    changed = QtCore.Signal()

    def __init__(self):
        super().__init__()
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        c, cl = card(spacing=4)
        lay.addWidget(c)
        cl.addWidget(label("Always keep", "cardTitle"))
        cl.addWidget(label("Famous accounts too, if you like: they rarely follow back. Change it any time on the "
                           "People page.", "muted", wrap=True))
        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(28)
        grid.setVerticalSpacing(2)
        self.t_ver = ToggleRow("Verified accounts", "The blue badge. Checked on their profile right before acting.")
        self.big = spin(BIG_DEFAULT, 100_000_000, 1000, suffix=" followers")
        self.t_big = ToggleRow("Big accounts", "Stars, brands, media. Checked on their profile right before acting.",
                               inline("at least", self.big))
        self.t_cf = ToggleRow("Close Friends")
        self.t_fav = ToggleRow("Favorites")
        self.t_req = ToggleRow("Followers you asked to follow", "Your request may still be accepted.")
        self.new_days = spin(30, 3650, suffix=" days")
        self.t_new = ToggleRow("Recent follows", "Give them time to follow back.", inline("younger than", self.new_days))
        for i, row in enumerate((self.t_ver, self.t_big, self.t_cf, self.t_fav, self.t_req, self.t_new)):
            grid.addWidget(row, i // 2, i % 2, QtCore.Qt.AlignTop)
            row.changed.connect(self.changed)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        cl.addLayout(grid)
        for w in (self.big, self.new_days):
            w.valueChanged.connect(self.changed)

    def load(self, s, snap=None):
        """Rules settings -> switches (no `changed` signal)."""
        self.blockSignals(True)
        self.t_ver.set_on(s.get("keep_verified"))
        self.t_big.set_on(s.get("keep_min_followers"))
        self.big.setValue(int(s.get("keep_min_followers") or BIG_DEFAULT))
        self.t_cf.set_on(s.get("keep_close_friends"))
        self.t_fav.set_on(s.get("keep_favorites"))
        self.t_req.set_on(s.get("keep_requested"))
        self.t_new.set_on(s.get("keep_newer_than_days"))
        self.new_days.setValue(int(s.get("keep_newer_than_days") or 30))
        if snap is not None:
            asked = (set(snap.requests_sent) | set(snap.requests_sent_recent)) & set(snap.followers)
            for row, n in ((self.t_cf, len(snap.close_friends)), (self.t_fav, len(snap.favorites)),
                           (self.t_req, len(asked))):
                row.count.setText(f"{n:,}" if n else "")
        self.blockSignals(False)

    def values(self):
        """Switches -> the rules settings they own."""
        return {"keep_verified": self.t_ver.on(),
                "keep_min_followers": self.big.value() if self.t_big.on() else 0,
                "keep_close_friends": self.t_cf.on(),
                "keep_favorites": self.t_fav.on(),
                "keep_requested": self.t_req.on(),
                "keep_newer_than_days": self.new_days.value() if self.t_new.on() else 0}


def kept_summary(s):
    """What the settings keep besides mutuals and stars, in words; and whether famous accounts are
    left unprotected (neither verified nor big accounts kept)."""
    bits = []
    if s.get("keep_close_friends"):
        bits.append("Close Friends")
    if s.get("keep_favorites"):
        bits.append("Favorites")
    if s.get("keep_verified"):
        bits.append("verified accounts")
    if s.get("keep_min_followers"):
        bits.append(f"accounts with {int(s['keep_min_followers']):,}+ followers")
    if s.get("keep_newer_than_days"):
        bits.append(f"follows younger than {int(s['keep_newer_than_days'])} days")
    famous_unkept = not s.get("keep_verified") and not s.get("keep_min_followers")
    return bits, famous_unkept
