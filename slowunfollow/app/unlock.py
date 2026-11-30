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

# Testers kept asking "what's that, and why can't I open it?": say why first, then three steps, with
# the video next to them.
WHY = ("<b>Why it's locked:</b> SlowUnfollow only reads what Instagram gives you in a download, on your PC. "
       "The quick download you gave it has only your followers and following. This needs your "
       "<b>full download</b>, with everything Instagram keeps about your account. You ask Instagram for it "
       "once; it's free.")
STEPS = [
    "<b>Ask Instagram for it.</b> Press “Request it on Instagram”, then Create export → your account → Export "
    "to device. Keep <b>All available information</b>, set Date range to <b>All time</b> and Format to "
    "<b>JSON</b> (Instagram picks Last year and HTML), then Start export.",
    "<b>Wait for Instagram's email.</b> A few hours to a few days: it's big, often several GB. Download every "
    "part into your Downloads folder.",
    "<b>Come back here.</b> SlowUnfollow finds it in Downloads by itself and reads it in a few seconds. Nothing "
    "leaves your PC.",
]
HOW = WHY + "<br><br>" + "<br>".join(f"{i}. {s}" for i, s in enumerate(STEPS, 1))     # for plain dialogs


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
        why = label(WHY, "rowHint", wrap=True)
        why.setTextFormat(Qt.RichText)
        lay.addWidget(why)
        # the three steps on the left, the video on the right (it plays here, in the app)
        self.how = QtWidgets.QWidget()
        how = QtWidgets.QHBoxLayout(self.how)
        how.setContentsMargins(0, 4, 0, 4)
        how.setSpacing(18)
        steps = QtWidgets.QVBoxLayout()
        steps.setSpacing(10)
        for i, s in enumerate(STEPS, 1):
            r = QtWidgets.QHBoxLayout()
            r.setSpacing(10)
            r.addWidget(label(str(i), "stepNumber"), 0, Qt.AlignTop)
            t = label(s, "rowHint", wrap=True)
            t.setTextFormat(Qt.RichText)
            r.addWidget(t, 1, Qt.AlignTop)
            steps.addLayout(r)
        how.addLayout(steps, 3)
        how.setAlignment(steps, Qt.AlignTop)
        from .download_guide import VideoCard
        how.addWidget(VideoCard("all", "Watch how", "Instagram's export page, step by step · plays here",
                                open_page=lambda: open_url(DYI_URL)), 2, Qt.AlignTop)
        self.how.setVisible(not compact)
        lay.addWidget(self.how)
        self.found = label("", "small", wrap=True)
        lay.addWidget(self.found)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        self.read_b = button("Read it from Downloads", "primary", self.read_found)
        row.addWidget(self.read_b)
        self.request_b = button("Request it on Instagram", "primary", lambda: open_url(DYI_URL))
        row.addWidget(self.request_b)
        row.addWidget(button("Choose files…", slot=self.choose))
        self.watch_b = button("Watch how (video)", "link", self.watch)
        self.watch_b.setVisible(compact)                  # the big video tile shows otherwise
        row.addWidget(self.watch_b)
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
        self.request_b.setVisible(not self.parts)         # one main button: read what's there, or ask for it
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
            self.found.setText("Not in your Downloads folder yet.")

    def read_found(self):
        if self.parts and read_download(self, self.ctx, self.parts):
            self.unlocked.emit()

    def choose(self):
        paths, _ = QtWidgets.QFileDialog.getOpenFileNames(self, "Choose every part of your download",
                                                          os.path.expanduser("~/Downloads"), "Zip files (*.zip)")
        if paths and read_download(self, self.ctx, paths):
            self.unlocked.emit()


class UnlockDialog(QtWidgets.QDialog):
    """The same card in its own window (People → "People you engage with"). Accepted when read."""

    def __init__(self, parent, ctx, what):
        super().__init__(parent)
        self.setWindowTitle("Unlock with your full download")
        self.resize(860, 560)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(10)
        self.card = UnlockCard(ctx, what)
        self.card.unlocked.connect(self.accept)
        self.card.refresh()
        lay.addWidget(self.card)
        lay.addStretch(1)
        row = QtWidgets.QHBoxLayout()
        row.addStretch(1)
        row.addWidget(button("Close", None, self.reject))
        lay.addLayout(row)
