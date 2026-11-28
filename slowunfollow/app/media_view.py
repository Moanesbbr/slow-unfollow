"""Pictures and videos from the download: a thumbnail loader that works off the UI thread, and a
full-window viewer (lightbox) with a built-in video player. Used by Memories and Messages.

Why a thread: reading a photo from the zip and shrinking it takes 10-40 ms. Done while scrolling,
that is a visible stutter; done in the background, scrolling only paints what's ready."""

from __future__ import annotations

import atexit
import os
import shutil
import tempfile
import threading
from datetime import datetime

from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import Qt

from .. import memories
from . import theme
from .widgets import ask

TEMP = os.path.join(tempfile.gettempdir(), "slowunfollow-media")
VIDEO_EXT = (".mp4", ".mov", ".m4a", ".aac")


def _clean_temp():
    shutil.rmtree(TEMP, ignore_errors=True)


atexit.register(_clean_temp)                        # videos copied out to play don't stay in Temp


def thumbnail(data, px):
    """A square, centre-cropped QImage `px` pixels wide from image bytes, or None."""
    buf = QtCore.QBuffer()
    buf.setData(QtCore.QByteArray(data))
    buf.open(QtCore.QIODevice.ReadOnly)
    r = QtGui.QImageReader(buf)
    s = r.size()
    if s.isValid() and s.width() > 0 and s.height() > 0:
        k = px / min(s.width(), s.height())
        r.setScaledSize(QtCore.QSize(max(1, round(s.width() * k)), max(1, round(s.height() * k))))
    img = r.read()
    if img.isNull():
        return None
    x, y = (img.width() - px) // 2, (img.height() - px) // 2
    return img.copy(max(0, x), max(0, y), px, px)


class ThumbLoader(QtCore.QObject):
    """Makes thumbnails in a background thread, newest request first. The thread opens its own
    handles on the zip, and stops by itself after 20 s with nothing to do."""
    ready = QtCore.Signal(int, int, QtGui.QImage)          # generation, row, image (null: none)

    def __init__(self, act, px):
        super().__init__()
        self.act, self.px = act, px
        self.gen = 0
        self._stop = False
        self._todo = []
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._thread = None

    def reset(self, act=None):
        """Forget pending requests (new filter or a re-read download)."""
        with self._lock:
            self.gen += 1
            self._todo.clear()
            if act is not None:
                self.act = act

    def want(self, row, item):
        with self._lock:
            self._stop = False
            self._todo.append((self.gen, row, item))
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._run, name="thumbs", daemon=True)
                self._thread.start()
        self._wake.set()

    def stop(self, wait=2.0):
        """End the thread now (it closes its zip handles)."""
        with self._lock:
            self._stop = True
            self._todo.clear()
            t = self._thread
        self._wake.set()
        if t is not None and t is not threading.current_thread():
            t.join(wait)

    def pending(self):
        with self._lock:
            return len(self._todo)

    def _run(self):
        src = memories.Source(self.act)
        try:
            while True:
                with self._lock:
                    if self._stop:
                        self._thread = None
                        return
                    job = self._todo.pop() if self._todo else None
                if job is None:
                    self._wake.clear()
                    if not self._wake.wait(20):
                        with self._lock:
                            if not self._todo:
                                self._thread = None
                                return
                    continue
                gen, row, item = job
                if gen != self.gen:
                    continue
                raw = src.read(item)
                img = thumbnail(raw, self.px) if raw else None
                self.ready.emit(gen, row, img if img is not None else QtGui.QImage())
        finally:
            src.close()


# ---------------------------------------------------------------- the viewer

def _fmt(ms):
    s = max(0, int(ms // 1000))
    return f"{s // 60}:{s % 60:02d}"


class Lightbox(QtWidgets.QWidget):
    """Covers the window: the picture as large as it fits, or a video with play/pause, a seek bar
    and sound. ← → to move, Space to play/pause, Esc to close.
    items: [{uri, part, ts, kind, video}] (Memories' items, or a chat's photos)."""

    def __init__(self, window, source, items, index=0, title=None):
        super().__init__(window)
        self.setObjectName("lightbox")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.source, self.items, self.i = source, items, index
        self.title_fn = title or (lambda m: memories.KIND_WORDS.get(m.get("kind"), "Memory"))
        self.player = self.audio = self.video = None
        self.image = None
        self.setFocusPolicy(Qt.StrongFocus)

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(24, 16, 24, 20)
        lay.setSpacing(12)
        top = QtWidgets.QHBoxLayout()
        text = QtWidgets.QVBoxLayout()
        text.setSpacing(0)
        self.title = QtWidgets.QLabel()
        self.title.setTextFormat(Qt.PlainText)       # a chat photo's title has the sender's name
        self.title.setObjectName("bannerTitle")
        self.when = QtWidgets.QLabel()
        self.when.setObjectName("lbMuted")
        text.addWidget(self.title)
        text.addWidget(self.when)
        top.addLayout(text)
        top.addStretch(1)
        self.save_b = self._btn("Save a copy", self.save)
        self.close_b = self._btn("Close", self.close_box)
        top.addWidget(self.save_b)
        top.addWidget(self.close_b)
        lay.addLayout(top)

        mid = QtWidgets.QHBoxLayout()
        mid.setSpacing(16)
        self.prev_b = self._round("‹", lambda: self.step(-1))
        self.next_b = self._round("›", lambda: self.step(1))
        mid.addWidget(self.prev_b, 0, Qt.AlignVCenter)
        self.stage = QtWidgets.QStackedWidget()
        self.pic = QtWidgets.QLabel()
        self.pic.setAlignment(Qt.AlignCenter)
        self.pic.setMinimumSize(200, 200)
        self.pic.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Ignored)
        self.stage.addWidget(self.pic)
        self.video_box = QtWidgets.QWidget()
        QtWidgets.QVBoxLayout(self.video_box).setContentsMargins(0, 0, 0, 0)
        self.stage.addWidget(self.video_box)
        mid.addWidget(self.stage, 1)
        mid.addWidget(self.next_b, 0, Qt.AlignVCenter)
        lay.addLayout(mid, 1)

        self.controls = QtWidgets.QWidget()
        cl = QtWidgets.QHBoxLayout(self.controls)
        cl.setContentsMargins(60, 0, 60, 0)
        cl.setSpacing(12)
        self.play_b = self._round("", self.toggle_play)
        self.play_b.setIcon(QtGui.QIcon(theme.glyph_pixmap("pause", "#ffffff", 18)))
        self.seek = QtWidgets.QSlider(Qt.Horizontal)
        self.seek.setRange(0, 0)
        self.seek.sliderMoved.connect(lambda v: self.player and self.player.setPosition(v))
        self.time = QtWidgets.QLabel("0:00 / 0:00")
        self.time.setObjectName("lbMuted")
        self.mute_b = self._round("", self.toggle_mute)
        self.mute_b.setIcon(QtGui.QIcon(theme.glyph_pixmap("volume", "#ffffff", 18)))
        cl.addWidget(self.play_b)
        cl.addWidget(self.seek, 1)
        cl.addWidget(self.time)
        cl.addWidget(self.mute_b)
        lay.addWidget(self.controls)

        window.installEventFilter(self)
        self.setGeometry(window.rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.load()

    def _btn(self, text, slot):
        b = QtWidgets.QPushButton(text)
        b.setObjectName("lbButton")
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(slot)
        return b

    def _round(self, text, slot):
        b = self._btn(text, slot)
        b.setObjectName("lbRound")
        return b

    def paintEvent(self, _):
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor(8, 9, 12))

    def eventFilter(self, obj, e):
        if obj is self.parent() and e.type() == QtCore.QEvent.Resize:
            self.setGeometry(obj.rect())
        return False

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._fit()

    # ---- showing one item
    def current(self):
        return self.items[self.i]

    def load(self):
        self._stop_player()
        m = self.current()
        self.title.setText(self.title_fn(m))
        self.when.setText((f"{datetime.fromtimestamp(m['ts']):%A %d %B %Y, %H:%M}" if m.get("ts") else "No date")
                          + (f"   ·   {self.i + 1:,} of {len(self.items):,}" if len(self.items) > 1 else ""))
        self.prev_b.setEnabled(self.i > 0)
        self.next_b.setEnabled(self.i < len(self.items) - 1)
        self.prev_b.setVisible(len(self.items) > 1)
        self.next_b.setVisible(len(self.items) > 1)
        if m.get("video") or m.get("uri", "").lower().endswith(VIDEO_EXT):
            self.image = None
            self.controls.show()
            self.stage.setCurrentWidget(self.video_box)
            self._play(m)
        else:
            self.controls.hide()
            self.stage.setCurrentWidget(self.pic)
            raw = self.source.read(m)
            self.image = QtGui.QImage.fromData(raw) if raw else QtGui.QImage()
            if self.image.isNull():
                self.image = None
                self.pic.setPixmap(QtGui.QPixmap())
                self.pic.setText("This picture can't be shown here (try Save a copy).")
            else:
                self.pic.setText("")
            self._fit()

    def _fit(self):
        if self.image is None:
            return
        size = self.pic.size() * self.devicePixelRatioF()
        pm = QtGui.QPixmap.fromImage(self.image.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        pm.setDevicePixelRatio(self.devicePixelRatioF())
        self.pic.setPixmap(pm)

    def _play(self, m):
        from PySide6 import QtMultimedia, QtMultimediaWidgets
        os.makedirs(TEMP, exist_ok=True)
        path = os.path.join(TEMP, f"{abs(hash(m['uri']))}{os.path.splitext(m['uri'])[1] or '.mp4'}")
        try:
            if not os.path.exists(path):
                self.source.copy(m, path)
        except OSError:
            self.stage.setCurrentWidget(self.pic)
            self.controls.hide()
            self.pic.setText("This video isn't in your download any more.")
            return
        if self.player is None:
            self.player = QtMultimedia.QMediaPlayer(self)
            self.audio = QtMultimedia.QAudioOutput(self)
            self.player.setAudioOutput(self.audio)
            self.video = QtMultimediaWidgets.QVideoWidget()
            self.video_box.layout().addWidget(self.video)
            self.player.setVideoOutput(self.video)
            self.player.positionChanged.connect(self._pos)
            self.player.durationChanged.connect(lambda d: self.seek.setRange(0, d))
            self.player.playbackStateChanged.connect(self._state)
        self.player.setSource(QtCore.QUrl.fromLocalFile(path))
        self.player.play()

    def _pos(self, ms):
        if not self.seek.isSliderDown():
            self.seek.setValue(ms)
        self.time.setText(f"{_fmt(ms)} / {_fmt(self.player.duration())}")

    def _state(self, st):
        from PySide6 import QtMultimedia
        playing = st == QtMultimedia.QMediaPlayer.PlayingState
        self.play_b.setIcon(QtGui.QIcon(theme.glyph_pixmap("pause" if playing else "play", "#ffffff", 18)))

    def toggle_play(self):
        if not self.player:
            return
        from PySide6 import QtMultimedia
        if self.player.playbackState() == QtMultimedia.QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def toggle_mute(self):
        if self.audio:
            self.audio.setMuted(not self.audio.isMuted())
            self.mute_b.setIcon(QtGui.QIcon(theme.glyph_pixmap("mute" if self.audio.isMuted() else "volume",
                                                               "#ffffff", 18)))

    def _stop_player(self):
        if self.player:
            self.player.stop()
            self.player.setSource(QtCore.QUrl())

    # ---- moving and closing
    def step(self, d):
        j = self.i + d
        if 0 <= j < len(self.items):
            self.i = j
            self.load()

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Escape:
            self.close_box()
        elif k in (Qt.Key_Left, Qt.Key_Up):
            self.step(-1)
        elif k in (Qt.Key_Right, Qt.Key_Down):
            self.step(1)
        elif k == Qt.Key_Space:
            self.toggle_play()
        else:
            super().keyPressEvent(e)

    def mousePressEvent(self, e):                   # a click outside the picture closes, like on the web
        if not self.stage.geometry().contains(e.position().toPoint()) and e.position().y() > 80:
            self.close_box()

    def close_box(self):
        self._stop_player()
        if self.player:
            self.player.deleteLater()
        self.parent().removeEventFilter(self)
        self.hide()
        self.deleteLater()

    def save(self):
        m = self.current()
        default = os.path.join(os.path.expanduser("~/Pictures"), memories.file_name(
            dict(m, kind=m.get("kind") or "chat", ts=m.get("ts") or 0)))
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Save a copy", default)
        if path:
            try:
                self.source.copy(m, path)
            except OSError as e:
                ask(self, "Couldn't save it", str(e), [("ok", "OK", "primary")], icon="flag", color=4)
