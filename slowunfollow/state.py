"""The running cleanup's state (counters, limits, queue position), stored so it survives the PC
being switched off at any moment.

The counters are what keeps the account under the limits, so a damaged file must never read as
"no actions yet": it falls back to the backup (copied every 5 minutes) and, if both are
unreadable, reports "lost" so the engine waits 24 h instead of starting from zero.

Two files, so a running cleanup barely touches the disk:
- state.json: the small counters, written when they change (about once a minute while running)
- work_queue.json: what is left to do (the big part), written only when it changed, at most every
  10 minutes, and right away when a new list arrives or the engine stops. A queue a few minutes
  old after a crash is harmless: done.txt decides what never happens twice, and the engine skips
  anything listed there.
"""

from __future__ import annotations

import json
import os
import shutil
import time

from .store import read_json, write_json

QUEUE_EVERY = 600                          # seconds between work-queue writes while it changes


class State(dict):
    def __init__(self, path, clock=time.time, queue_path=None):
        super().__init__()
        self.path = path
        self.bak = path + ".bak"
        self.queue_path = queue_path
        self.clock = clock
        self._last_backup = 0
        self._last_text = None
        self._queue_fp = None
        self._queue_at = 0
        self.recovered = None              # None | 'backup' | 'lost'
        found = False
        for p in (self.path, self.bak):
            if not os.path.exists(p):
                continue
            found = True
            d = read_json(p)
            if isinstance(d, dict):
                self.update(d)
                if p == self.bak:
                    self.recovered = "backup"
                break
        else:
            if found:
                self.recovered = "lost"
        from_old_format = "queue" in self                 # older versions kept the queue in state.json
        if queue_path and not from_old_format:
            q = read_json(queue_path)
            if isinstance(q, list):
                self["queue"] = q
        # a queue read from its own file is saved already; one from an old state.json is not
        self._queue_fp = None if from_old_format else self._fingerprint()

    def _fingerprint(self):
        """Changes whenever the queue does: items only leave at the front, and are only added (or
        moved, with a new try count) at the back, or the whole list is replaced."""
        q = self.get("queue")
        if not isinstance(q, list):
            return None
        return (id(q), len(q), q[0].get("u") if q else None, q[-1].get("u") if q else None,
                q[-1].get("tries") if q else None)

    def save(self, force_queue=False):
        if not self.queue_path:
            write_json(self.path, dict(self), indent=None)
        else:
            small = {k: v for k, v in self.items() if k != "queue"}
            small["queue_left"] = len(self.get("queue") or [])
            text = json.dumps(small, ensure_ascii=False, separators=(",", ":"))
            if text != self._last_text:
                write_json(self.path, small, indent=None)
                self._last_text = text
            fp = self._fingerprint()
            if fp != self._queue_fp and (force_queue or self.clock() - self._queue_at >= QUEUE_EVERY):
                write_json(self.queue_path, self.get("queue") or [], indent=None)
                self._queue_fp, self._queue_at = fp, self.clock()
        if self.clock() - self._last_backup > 300 and os.path.exists(self.path):
            self._last_backup = self.clock()
            try:
                shutil.copy2(self.path, self.bak + ".tmp")
                os.replace(self.bak + ".tmp", self.bak)
            except OSError:
                pass
