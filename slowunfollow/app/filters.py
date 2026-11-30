"""Building blocks of the filter panels (People, Requests): folding sections, option cards, toggle
rows that show their input only when switched on, year chips and quick-choice chips."""

from __future__ import annotations

from PySide6 import QtCore, QtWidgets
from PySide6.QtCore import Qt

from . import theme
from .widgets import ToggleSwitch, label


class Section(QtWidgets.QWidget):
    """A titled group that folds open and closed."""

    def __init__(self, title, open_=True):
        super().__init__()
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.head = QtWidgets.QPushButton(title.upper())
        self.head.setObjectName("sectionHead")
        self.head.setCursor(Qt.PointingHandCursor)
        self.head.setCheckable(True)
        self.head.setChecked(open_)
        self.head.toggled.connect(self._fold)
        lay.addWidget(self.head)
        self.body = QtWidgets.QWidget()
        self.body_lay = QtWidgets.QVBoxLayout(self.body)
        self.body_lay.setContentsMargins(0, 0, 0, 4)
        self.body_lay.setSpacing(4)
        lay.addWidget(self.body)
        self._fold(open_)

    def _fold(self, on):
        self.body.setVisible(on)
        self.head.setIcon(theme.glyph_icon("chevron_down" if on else "chevron_right", 12))

    def add(self, w):
        self.body_lay.addWidget(w)
        return w


class OptionCard(QtWidgets.QFrame):
    """One choice of a group (like a radio button, but with a sentence and a count)."""
    clicked = QtCore.Signal(str)

    def __init__(self, key, title, text):
        super().__init__()
        self.key = key
        self.setObjectName("option")
        self.setCursor(Qt.PointingHandCursor)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(2)
        top = QtWidgets.QHBoxLayout()
        self.title = label(title, "rowTitle", wrap=True)
        self.count = label("", "optionCount")
        top.addWidget(self.title, 1)
        top.addWidget(self.count, 0, Qt.AlignTop)
        lay.addLayout(top)
        self.text = label(text, "rowHint", wrap=True)
        lay.addWidget(self.text)
        for w in self.findChildren(QtWidgets.QLabel):
            w.setTextInteractionFlags(Qt.NoTextInteraction)
            w.setAttribute(Qt.WA_TransparentForMouseEvents)

    def set_selected(self, on):
        self.setProperty("selected", "true" if on else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit(self.key)


class OptionGroup(QtWidgets.QWidget):
    changed = QtCore.Signal(str)

    def __init__(self, options):
        super().__init__()
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self.cards = {}
        for key, title, text in options:
            c = OptionCard(key, title, text)
            c.clicked.connect(self._pick)
            self.cards[key] = c
            lay.addWidget(c)
        self.value = None

    def _pick(self, key):
        self.set_value(key)
        self.changed.emit(key)

    def set_value(self, key):
        self.value = key
        for k, c in self.cards.items():
            c.set_selected(k == key)

    def set_count(self, key, text):
        if key in self.cards:
            self.cards[key].count.setText(text)


class ToggleRow(QtWidgets.QWidget):
    """A filter that's off or on; its input (if any) only shows when it's on."""
    changed = QtCore.Signal()

    def __init__(self, title, hint="", control=None, count=""):
        super().__init__()
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 4, 0, 4)
        lay.setSpacing(6)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(10)
        text = QtWidgets.QVBoxLayout()
        text.setSpacing(1)
        self.title = label(title, "rowTitle", wrap=True)
        text.addWidget(self.title)
        if hint:
            text.addWidget(label(hint, "rowHint", wrap=True))
        row.addLayout(text, 1)
        self.count = label(count, "optionCount")
        row.addWidget(self.count, 0, Qt.AlignTop)
        self.switch = ToggleSwitch()
        row.addWidget(self.switch, 0, Qt.AlignTop)
        lay.addLayout(row)
        self.control = control
        if control is not None:
            lay.addWidget(control)
            control.setVisible(False)
        self.switch.toggled.connect(self._toggled)

    def _toggled(self, on):
        if self.control is not None:
            self.control.setVisible(on)
        self.changed.emit()

    def on(self):
        return self.switch.isChecked()

    def set_on(self, on):
        self.switch.blockSignals(True)
        self.switch.setChecked(bool(on))
        self.switch.blockSignals(False)
        if self.control is not None:
            self.control.setVisible(bool(on))


class Chips(QtWidgets.QWidget):
    """Chips in rows of `per_row`. multi=True: any number checked; otherwise exactly one."""
    changed = QtCore.Signal()

    def __init__(self, items=(), multi=True, per_row=3):
        super().__init__()
        self.multi, self.per_row = multi, per_row
        self.grid = QtWidgets.QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(6)
        self.buttons = {}
        self.group = None
        self.set_items(items)

    def set_items(self, items, checked=()):
        """items: [(key, text)]."""
        for b in self.buttons.values():
            self.grid.removeWidget(b)
            b.deleteLater()
        self.buttons = {}
        self.group = QtWidgets.QButtonGroup(self)
        self.group.setExclusive(not self.multi)
        for i, (key, text) in enumerate(items):
            b = QtWidgets.QPushButton(text)
            b.setObjectName("chip")
            b.setCheckable(True)
            b.setChecked(key in checked)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False: self.changed.emit())
            self.group.addButton(b)
            self.buttons[key] = b
            self.grid.addWidget(b, i // self.per_row, i % self.per_row)

    def checked(self):
        return [k for k, b in self.buttons.items() if b.isChecked()]

    def set_checked(self, keys):
        for k, b in self.buttons.items():
            b.setChecked(k in keys)


def date_edit(value=""):
    """A date field with a calendar; value 'YYYY-MM-DD' or ''."""
    d = QtWidgets.QDateEdit()
    d.setCalendarPopup(True)
    d.setDisplayFormat("d MMM yyyy")
    d.setDate(QtCore.QDate.fromString(value, "yyyy-MM-dd") if value else QtCore.QDate.currentDate())
    return d


def spin(value, top, step=1, suffix="", prefix=""):
    w = QtWidgets.QSpinBox()
    w.setRange(1, top)
    w.setSingleStep(step)
    w.setValue(max(1, int(value or 1)))
    w.setSuffix(suffix)
    w.setPrefix(prefix)
    w.setGroupSeparatorShown(True)
    return w


def inline(*widgets):
    w = QtWidgets.QWidget()
    lay = QtWidgets.QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(8)
    for x in widgets:
        if isinstance(x, str):
            lay.addWidget(label(x, "rowHint"))
        else:
            lay.addWidget(x)
    lay.addStretch(1)
    return w


def panel(width=330):
    """A scrolling side panel: returns (scroll_area, layout)."""
    area = QtWidgets.QScrollArea()
    area.setWidgetResizable(True)
    area.setFixedWidth(width)
    area.setFrameShape(QtWidgets.QFrame.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    inner = QtWidgets.QWidget()
    inner.setObjectName("panel")
    inner.setAttribute(Qt.WA_StyledBackground, True)
    lay = QtWidgets.QVBoxLayout(inner)
    lay.setContentsMargins(16, 16, 16, 16)
    lay.setSpacing(14)
    area.setWidget(inner)
    return area, lay



BIG_STEPS = [(10_000, "10k+"), (30_000, "30k+"), (100_000, "100k+"), (1_000_000, "1M+")]


class FollowerPicker(Chips):
    """'Big accounts' threshold as a few clear choices (a number box with a suffix was hard to edit).
    value() / setValue() / valueChanged like a spin box, so it drops in where one was."""
    valueChanged = QtCore.Signal(int)

    def __init__(self, value=30_000):
        super().__init__([(str(n), text) for n, text in BIG_STEPS], multi=False, per_row=4)
        self.changed.connect(lambda: self.valueChanged.emit(self.value()))
        self.setValue(value)

    def value(self):
        picked = self.checked()
        return int(picked[0]) if picked else 30_000

    def setValue(self, n):
        """The nearest choice (an older saved value like 25,000 shows as 30k+)."""
        n = int(n or 30_000)
        best = min(BIG_STEPS, key=lambda s: abs(s[0] - n))[0]
        self.set_checked([str(best)])
