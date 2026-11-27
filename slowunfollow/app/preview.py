"""Render every page of the app to PNG files, without a screen, a browser or a real account.

    python -m slowunfollow.app.preview OUT_DIR                 demo data (made-up names), dark + light
    python -m slowunfollow.app.preview OUT_DIR --mode dark
    python -m slowunfollow.app.preview OUT_DIR --export instagram-me-2026-11-17-x.zip   your own export

Used to check the UI after a change (look at the PNGs) and to make the README screenshots.
Everything is written to a temporary data folder; the real one is never touched. Screenshots made
with --export show real usernames: keep those out of the repository.
"""

from __future__ import annotations

import argparse
import os
import random
import sys
import tempfile
import time
from datetime import datetime, timedelta

SYL = ["ka", "lo", "mi", "ra", "ne", "so", "tu", "vi", "za", "be", "do", "fi", "ga", "hu", "ja", "ko", "lu", "ma",
       "no", "pe", "qi", "ri", "sa", "te", "ul", "ve", "wo", "xi", "yo", "zu"]
WORDS = ["studio", "daily", "travel", "art", "photo", "shop", "official", "life", "music", "fit", "food", "design"]


def demo_name(rng):
    base = "".join(rng.choice(SYL) for _ in range(rng.randint(2, 3)))
    style = rng.random()
    if style < 0.35:
        return f"{base}.{rng.choice(WORDS)}"
    if style < 0.6:
        return f"{base}_{rng.randint(1, 99)}"
    if style < 0.7:
        return f"user{rng.randint(10**7, 10**8)}"          # some look generated (bot-like)
    return base + rng.choice(["", ".x", "_", "o"])


def demo_snapshot(rng, owner="demo.account", taken=None, n_followers=1850, n_following=720, n_mutual=310):
    from ..snapshot import Entry, Snapshot
    taken = taken or datetime.now() - timedelta(days=3)
    names = set()
    while len(names) < n_followers + n_following + 400:
        names.add(demo_name(rng))
    names = sorted(names)
    rng.shuffle(names)
    mutual, rest = names[:n_mutual], names[n_mutual:]
    fans = rest[:n_followers - n_mutual]
    nfb = rest[n_followers - n_mutual:n_followers - n_mutual + n_following - n_mutual]
    extra = rest[n_followers - n_mutual + n_following - n_mutual:]
    start = datetime(2016, 3, 1).timestamp()
    end = taken.timestamp()

    def when(bias=1.0):
        return int(start + (end - start) * (rng.random() ** bias))

    snap = Snapshot(owner=owner, taken_at=taken.strftime("%Y-%m-%d"))
    wave = datetime(2018, 7, 30, 14).timestamp()
    for i, u in enumerate(mutual + fans):
        ts = int(wave + rng.randint(0, 3600)) if i % 13 == 0 and u in fans else when(1.6)
        snap.followers[u] = Entry(u, ts)
    for u in mutual + nfb:
        snap.following[u] = Entry(u, when(0.6))
    for u in rng.sample(mutual, 40) + rng.sample(fans, 4):
        snap.close_friends[u] = Entry(u, when(), u.split(".")[0].title(), str(rng.randint(10**9, 10**10)))
    for u in extra[:240]:
        snap.requests_sent[u] = Entry(u, when(0.8), u.split(".")[0].title(), str(rng.randint(10**9, 10**10)))
    for u in extra[240:252]:
        snap.requests_received[u] = Entry(u, when(0.3), u.split(".")[0].title(), str(rng.randint(10**9, 10**10)))
    snap.privacy = [(int(end - 400 * 86400), "public")]
    return snap


def demo_account(home, rng):
    """A demo account with two exports, a running cleanup's state and an activity log."""
    os.environ["SLOWUNFOLLOW_HOME"] = home
    os.environ["SLOWUNFOLLOW_NO_FSYNC"] = "1"
    from .. import config, engine, rules, store
    new = demo_snapshot(rng)
    old = store.from_dict(store.to_dict(new))
    old.taken_at = (datetime.strptime(new.taken_at, "%Y-%m-%d") - timedelta(days=28)).strftime("%Y-%m-%d")
    for u in rng.sample(sorted(new.followers), 60):          # the older export had other followers
        del old.followers[u]
    for u in [demo_name(rng) for _ in range(35)]:
        from ..snapshot import Entry
        old.followers[u] = Entry(u, int(time.time()) - 200 * 86400)
    store.save_snapshot(old)
    store.save_snapshot(new)
    acc = new.owner
    cfg = config.load(acc)
    cfg["accepted_risk"] = True
    cfg["notify"]["windows"] = False
    config.save(acc, cfg)
    plan = rules.build_plan(new, {"preset": "keep-mutuals"})
    done = plan.actions[:640]
    left = plan.actions[640:]
    engine.write_queue(acc, left, new.mutuals, new.taken_at)
    now = time.time()
    for a in done:
        store.append_line(store.done_path(acc), f"{a.username}   # done")
    store.write_json(store.file_in(acc, "login.json"), {"state": "ok", "user": acc, "at": now})
    by_hour = [0.05] * 7 + [0.6, 0.85, 0.9, 0.92, 0.9, 0.75, 0.8, 0.88, 0.9, 0.9, 0.85, 0.8, 0.82, 0.86, 0.7, 0.4, 0.1]
    st = {
        "queue": [a.to_item() for a in left], "queue_mtime": os.path.getmtime(store.file_in(acc, "queue.json")),
        "status": "gap", "next_action_at": now + 140,
        "actions": [now - i * 95 for i in range(31)],
        "window": {"start": now - 15 * 3600, "cap": 182, "stats": {"actions": 121, "unfollowed": 47, "removed": 74}},
        "total": {"unfollowed": 236, "removed": 404, "skip_mutual": 18, "kept_live": 6, "skip_gone": 23},
        "plan": {"at": now, "left": 61, "hours": 7.5, "rate": 17.0, "factor": 1.0, "days": 9.0,
                 "usual": "07:00-23:00", "by_hour": by_hour},
    }
    store.write_json(store.file_in(acc, "state.json"), st)
    lines = []
    t = now - 3600
    for a in done[-14:]:
        t += rng.randint(60, 300)
        verb = "unfollow" if a.kind == "unfollow" else "remove"
        lines.append(f"{datetime.fromtimestamp(t):%Y-%m-%d %H:%M:%S}  INFO    {verb} @{a.username} (since {a.since})")
        lines.append(f"{datetime.fromtimestamp(t + 20):%Y-%m-%d %H:%M:%S}  INFO      -> done")
    with open(store.file_in(acc, "activity.log"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return acc


def render(out, modes=("dark", "light"), export=None, size=(1280, 820)):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")
    home = tempfile.mkdtemp(prefix="slowunfollow-preview-")
    os.environ["SLOWUNFOLLOW_HOME"] = home
    rng = random.Random(7)
    if export:
        from .. import store
        from ..snapshot import load
        snap = load(export)
        store.save_snapshot(snap)
        acc = snap.owner
    else:
        acc = demo_account(home, rng)
    from PySide6 import QtWidgets
    from . import procs, theme
    from .context import Context
    from .main import NAV, Window
    procs.running_for = lambda a: True                    # show the "running" look without an engine
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    app.setStyle("Fusion")
    os.makedirs(out, exist_ok=True)
    written = []
    for mode in modes:
        theme.set_mode(mode)
        app.setStyleSheet(theme.qss())
        win = Window(Context(acc))
        win.resize(*size)
        win.show()
        win.tick()
        for i, (key, _) in enumerate(NAV):
            win.nav.setCurrentRow(i)
            if key == "cleanup":
                win.pages[key].preview()
            app.processEvents()
            path = os.path.join(out, f"{mode}-{i + 1:02d}-{key}.png")
            win.grab().save(path)
            written.append(path)
        win.toggle_side()
        win.nav.setCurrentRow(0)
        app.processEvents()
        path = os.path.join(out, f"{mode}-00-home-narrow-sidebar.png")
        win.grab().save(path)
        written.append(path)
        win.hide()
        win.deleteLater()
    app.processEvents()
    import shutil
    shutil.rmtree(home, ignore_errors=True)               # the demo data folder isn't needed any more
    return written


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m slowunfollow.app.preview", description=__doc__.split("\n")[0])
    ap.add_argument("out")
    ap.add_argument("--mode", choices=["dark", "light", "both"], default="both")
    ap.add_argument("--export", nargs="+", help="your own export instead of demo data (keep the PNGs private)")
    a = ap.parse_args(argv)
    modes = ("dark", "light") if a.mode == "both" else (a.mode,)
    for p in render(a.out, modes, a.export):
        print(p)


if __name__ == "__main__":
    sys.exit(main())
