"""'Unlock with your full download': shown on pages that need more than the quick 'Followers and
following' download. Finds the full download in Downloads (or lets you pick it), reads it with a
progress bar, and tells the page when it's done."""

from __future__ import annotations

import os

from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import Qt

from .. import activity
from ..snapshot import FILE_DATE_RE, norm
from ..words import plural
from .pages import DYI_URL, open_url
from .widgets import IconChip, ask, button, label

HOW = ("In Instagram: Accounts Center → Your information and permissions → Export your information → "
       "<b>Create export</b> → your account → <b>Export to device</b>. Keep <b>All available information</b>, "
       "change Date range to <b>All time</b> and Format to <b>JSON</b> (Instagram picks Last year and HTML), "
       "then Start export. It can take a few days and be several GB. When the zip parts are in your Downloads "
       "folder, come back here.")


def read_download(parent, ctx, paths):
    """Read a full download with a progress bar. Returns True when it worked."""
    owners = {norm(m.group(1)) for p in paths if (m := FILE_DATE_RE.search(os.path.basename(p)))}
    if owners and ctx.account not in owners:
        ask(parent, "That's another account", f"These files are a download of @{', @'.join(sorted(owners))}, "
            f"but SlowUnfollow is set up for @{ctx.account}.", [("ok", "OK", "primary")], icon="flag", color=4)
        return False
    if not activity.has_activity(paths):
        ask(parent, "Not the full download", "These files only have your followers and following. Request "
            "<b>All available information</b> instead (see how below).", [("ok", "OK", "primary")], icon="flag", color=4)
        return False
    dlg = QtWidgets.QProgressDialog("Reading your download… (chats are counted, never read out)", None, 0, 100,
                                    parent)
    dlg.setWindowTitle("SlowUnfollow")
    dlg.setWindowModality(Qt.WindowModal)
    dlg.setMinimumDuration(300)

    def progress(done, total):
        dlg.setValue(int(done * 100 / max(1, total)))
        QtWidgets.QApplication.processEvents()

    try:
        ctx.read_activity(paths, progress)
    except Exception as e:                           # a broken zip must not take the app down
        dlg.close()
        ask(parent, "Couldn't read it", f"{e}", [("ok", "OK", "primary")], icon="flag", color=4)
        return False
    dlg.setValue(100)
    return True


class UnlockCard(QtWidgets.QFrame):
    """A card that explains what a page needs and unlocks it. Emits unlocked() when read."""
    unlocked = QtCore.Signal()

    def __init__(self, ctx, what, compact=False):
        super().__init__()
        self.ctx = ctx
        self.setObjectName("card")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(10)
        top = QtWidgets.QHBoxLayout()
        top.setSpacing(12)
        top.addWidget(IconChip("download", 2, 40), 0, Qt.AlignTop)
        text = QtWidgets.QVBoxLayout()
        text.setSpacing(4)
        text.addWidget(label("Unlock with your full download", "h2"))
        text.addWidget(label(what, "muted", wrap=True))
        top.addLayout(text, 1)
        lay.addLayout(top)
        self.how = label(HOW, "rowHint", wrap=True)
        self.how.setTextFormat(Qt.RichText)
        self.how.setVisible(not compact)
        lay.addWidget(self.how)
        self.found = label("", "small", wrap=True)
        lay.addWidget(self.found)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        self.read_b = button("Read it from Downloads", "primary", self.read_found)
        row.addWidget(self.read_b)
        row.addWidget(button("Choose files…", slot=self.choose))
        row.addWidget(button("Request it on Instagram", "link", lambda: open_url(DYI_URL)))
        row.addWidget(button("Watch how (video)", "link", self.watch))
        row.addStretch(1)
        lay.addLayout(row)
        self.parts = []

    def watch(self):
        from .download_guide import VideoDialog
        VideoDialog(self.window(), "all", lambda: open_url(DYI_URL)).exec()

    def refresh(self):
        stale = activity.stale_sources(self.ctx.account) if self.ctx.account else []
        self.parts = stale or self.ctx.full_download_in_downloads()
        self.read_b.setVisible(bool(self.parts))
        self.read_b.setText("Read it again" if stale else "Read it from Downloads")
        if stale:
            self.found.setText("This version reads more from your download (your chats, top people per year). "
                               "Read it again: a few seconds.")
        elif self.parts:
            m = FILE_DATE_RE.search(os.path.basename(self.parts[0]))
            size = sum(os.path.getsize(p) for p in self.parts) / 1e9
            self.found.setText(f"Found in Downloads: {len(self.parts)} {plural(len(self.parts), 'part')} "
                               f"from {m.group(2) if m else 'unknown date'}, {size:.1f} GB. Reading takes a few seconds.")
        else:
            self.found.setText("Nothing in Downloads yet.")

    def read_found(self):
        if self.parts and read_download(self, self.ctx, self.parts):
            self.unlocked.emit()

    def choose(self):
        paths, _ = QtWidgets.QFileDialog.getOpenFileNames(self, "Choose every part of your download",
                                                          os.path.expanduser("~/Downloads"), "Zip files (*.zip)")
        if paths and read_download(self, self.ctx, paths):
            self.unlocked.emit()
