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


def _png(w, h, rgb_a, rgb_b):
    """A small gradient PNG (no Qt needed)."""
    import struct
    import zlib
    rows = b"".join(bytes([0]) + bytes(int(a + (b - a) * (x + y) / (w + h)) for x in range(w)
                                             for a, b in zip(rgb_a, rgb_b)) for y in range(h))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xffffffff)
    return (bytes([137]) + b"PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))


def demo_activity(home, acc, snap, rng):
    """A made-up full download (gradient pictures, chats with made-up lines, likes), read by the real
    reader; then made-up security and profile history on top."""
    import json
    import zipfile
    from .. import activity
    now = time.time()
    zpath = os.path.join(home, f"instagram-{acc}-2026-11-24-demo.zip")
    hues = [((139, 124, 246), (249, 168, 212)), ((96, 165, 250), (134, 239, 172)), ((251, 191, 36), (248, 113, 113)),
            ((52, 211, 153), (96, 165, 250)), ((244, 114, 182), (253, 186, 116))]
    today = datetime.now()
    names = sorted(set(snap.followers) & set(snap.following))
    friends = rng.sample(names, min(14, len(names)))
    lines = ["are you coming tonight?", "haha yes", "send me the photo pls", "on my way", "that was so good",
             "did you see this", "happy birthday!!", "miss you", "ok see you at 8", "lol", "thank you so much",
             "where are you", "the concert was amazing", "let's go next week", "good morning"]
    A = "your_instagram_activity/"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as z:
        stories, posts = [], []
        for i in range(48):
            if i < 4:                                 # some "on this day" memories
                when = today.replace(year=today.year - 1 - i, hour=19)
            else:
                when = datetime(2016 + i % 10, rng.randint(1, 12), rng.randint(1, 28), rng.randint(8, 23))
            kind = "story" if i % 3 else "post"
            uri = f"media/{kind}s/{when:%Y%m}/demo_{i}.png"
            a, b = hues[i % len(hues)]
            z.writestr(uri, _png(96, 96 if kind == "post" else 160, a, b))
            (stories if kind == "story" else posts).append({"uri": uri, "creation_timestamp": int(when.timestamp())})
        z.writestr(A + "media/stories.json", json.dumps({"ig_stories": stories}))
        z.writestr(A + "media/posts_1.json", json.dumps([{"media": posts}]))
        likes = []
        for u in rng.sample(names, min(120, len(names))):
            for _ in range(int(rng.random() ** 3 * 60) + 1):
                ts = int(now - rng.randint(1, 3300) * 86400)
                likes.append({"timestamp": ts, "label_values": [{"title": "Owner", "dict": [{"dict": [
                    {"label": "Username", "value": u}]}]}]})
        z.writestr(A + "likes/liked_posts.json", json.dumps(likes))

        def owned(u, ts, extra=()):
            return {"timestamp": ts, "label_values": list(extra) + [{"title": "Owner", "dict": [{"dict": [
                {"label": "Username", "value": u}]}]}]}
        polls = [owned(u, int(now - rng.randint(1, 2500) * 86400))
                 for u in rng.sample(names, min(40, len(names))) for _ in range(int(rng.random() ** 2 * 25) + 1)]
        z.writestr(A + "story_interactions/polls.json", json.dumps(polls))
        captions = ["Sunset at the lake", "Best pasta recipe ever", "Trip ideas for spring", "New studio tour",
                    "How to train for a 10k", "Rainy day playlist", "Weekend market finds", "Coffee art"]
        saved = [owned(u, int(now - rng.randint(1, 1500) * 86400),
                       [{"label": "URL", "value": "https://www.instagram.com/p/demo/"},
                        {"label": "Caption", "value": rng.choice(captions)}])
                 for u in rng.sample(names, min(24, len(names)))]
        z.writestr(A + "saved/saved_posts.json", json.dumps(saved))
        ads = "ads_information/ads_and_topics/"

        def log(n, days, extra=lambda i: []):
            return [{"timestamp": int(now - rng.randint(0, days) * 86400), "label_values": extra(i)} for i in range(n)]
        z.writestr(ads + "suggested_profiles_viewed.json", json.dumps(log(640, 300)))
        z.writestr(ads + "posts_viewed.json", json.dumps(log(410, 7)))
        z.writestr(ads + "videos_watched.json", json.dumps(log(380, 7)))
        z.writestr(ads + "ads_viewed.json", json.dumps(log(96, 7, lambda i: [
            {"label": "Username", "value": ["demo.shoes", "demo.travel.deals", "demo.coffee"][i % 3]}])))
        z.writestr(ads + "posts_you're_not_interested_in.json", json.dumps(log(31, 600)))
        z.writestr("logged_information/link_history/link_history.json", json.dumps(log(42, 120, lambda i: [
            {"label": "Website link you visited", "value": ["https://www.example.com/a", "https://news.example.org/b",
                                                           "https://shop.example.net/c"][i % 3]}])))
        me = "Demo Account"
        for k, u in enumerate(friends + ["group"]):
            group = u == "group"
            people = [me, "Kara", "Lumi", "Teo"] if group else [me, u.replace(".", " ").title()]
            n = 40 if group else int(30 + rng.random() ** 2 * 600)
            start = now - rng.randint(200, 2500) * 86400
            msgs = []
            t = start
            for j in range(n):
                t += rng.random() ** 4 * (now - start) / n * 4
                sender = rng.choice(people)
                m = {"sender_name": sender, "timestamp_ms": int(min(t, now - 3600) * 1000)}
                if j % 37 == 5:
                    m["photos"] = [{"uri": stories[j % len(stories)]["uri"]}]
                elif j % 53 == 7:
                    m["share"] = {"link": "https://example.com/a-demo-link"}
                    m["content"] = "look at this"
                else:
                    m["content"] = rng.choice(lines)
                if j % 11 == 0:
                    m["reactions"] = [{"reaction": "\u2764", "actor": people[1]}]
                msgs.append(m)
            msgs.reverse()                                     # downloads list the newest first
            folder = "friends" if group else u
            z.writestr(f"{A}messages/inbox/{folder}_{1000 + k}/message_1.json",
                       json.dumps({"participants": [{"name": p} for p in people], "title": "Friends" if group else
                                   people[1], "messages": msgs}))
    act = activity.read([zpath])
    logins = []
    devices = ["Instagram app · iPhone", "Browser · Windows PC", "Instagram app · Android (Pixel)", "Browser · Mac"]
    for i in range(140):
        ts = int(now - rng.randint(0, 3000) * 86400)
        logins.append([ts, devices[min(3, int(rng.random() ** 2 * 4))], f"203.0.113.{rng.randint(1, 60)}", ""])
    logins.append([int(now - 12 * 86400), "Browser · Linux", "198.51.100.7", ""])
    logins.sort()
    for k, base in (("story_likes", 800), ("comments", 60)):
        act["yearly"][k] = {str(y): int(base * (0.6 + rng.random())) for y in range(2016, 2027)}
    act["security"] = {"logins": logins, "logouts": 40, "password_changes": [int(now - 900 * 86400)],
                       "two_factor": [], "contacts_synced": 412, "precise_location": 0,
                       "advertisers": {"Advertisers that uploaded a customer list with your information": 1840,
                                       "Advertisers whose store you visited": 12},
                       "apps": [["Demo Photo Printer", int(now - 800 * 86400), int(now - 400 * 86400)]]}
    act["profile"] = {"created": int(datetime(2015, 6, 2).timestamp()),
                      "changes": [[int(datetime(2019, 3, 4).timestamp()), "Bio", "", ""],
                                  [int(datetime(2021, 8, 9).timestamp()), "Username", "old.demo", acc],
                                  [int(datetime(2024, 1, 15).timestamp()), "Name", "Demo", "Demo Account"]],
                      "privacy": [[int(datetime(2020, 5, 1).timestamp()), "Private"]]}
    activity.save(acc, act)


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
    t = now - 640 * 95
    for a in done:                                   # notes as the engine writes them: what and when
        t += 95
        verb = "removed follower" if a.kind == "remove" else "unfollowed"
        store.append_line(store.done_path(acc), f"{a.username}   # {verb} {datetime.fromtimestamp(t):%Y-%m-%d %H:%M}")
    store.write_json(store.file_in(acc, "login.json"), {"state": "ok", "user": acc, "at": now})
    demo_activity(home, acc, new, rng)
    store.write_json(store.file_in(acc, "fresh.json"), {"report": {     # Home: "Lists updated" with newcomers
        "date": new.taken_at, "at": now, "dropped": 9, "running": True, "new_followers": 23, "lost_followers": 6,
        "headline": "", "offered": [a.to_item() for a in left[-14:]]}})
    store.write_json(store.file_in(acc, "star.json"), {"answered": "demo"})   # no popup over screenshots or tests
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
    from . import chrome
    from .main import NAV, Window
    from .setup import Setup
    from ..snapshot import Download
    saved = (procs.running_for, procs.start_engine, Context.exports_in_downloads, Context.full_download_in_downloads,
             Context.downloads, Context.download_summary, chrome.chrome_path)
    procs.running_for = lambda a: True                    # show the "running" look without an engine
    procs.start_engine = lambda a: ("running", "")        # never start anything from a preview
    # never show the real Downloads folder (it would put a real account in the screenshots)
    Context.exports_in_downloads = lambda self: [(os.path.join(home, "demo.zip"), acc, "2026-11-24")]
    Context.full_download_in_downloads = lambda self: []
    new_day = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    demo_downloads = [Download(acc, new_day, [os.path.join(home, f"instagram-{acc}-{new_day}-a.zip")], "json"),
                      Download(acc, "2026-06-14", [os.path.join(home, f"instagram-{acc}-2026-06-14-b.zip")], "json"),
                      Download(acc, "2026-06-02", [os.path.join(home, f"instagram-{acc}-2026-06-02-c.zip")], "html")]
    Context.downloads = lambda self: demo_downloads
    Context.download_summary = staticmethod(lambda dl: {} if dl.kind != "json" else (
        {"followers": 1852, "following": 718, "first": "2016-03-04", "range": ""} if dl.date == new_day else
        {"followers": 1790, "following": 741, "first": "2016-03-04", "range": ""}))
    chrome.chrome_path = lambda: "C:/demo/chrome.exe"     # the same pictures on a PC without Chrome
    try:
        return _render(out, modes, acc, size, app_setup=(NAV, Window, Setup, Context, theme))
    finally:                                              # put everything back (tests run in one process)
        (procs.running_for, procs.start_engine, Context.exports_in_downloads, Context.full_download_in_downloads,
         Context.downloads, Context.download_summary, chrome.chrome_path) = saved
        import shutil
        shutil.rmtree(home, ignore_errors=True)           # the demo data folder isn't needed any more


def _settle(app, page):
    """Let pages that load in steps (Memories' thumbnails) finish before the picture."""
    deadline = time.time() + 5
    busy = getattr(page, "busy", None)
    while busy and busy() and time.time() < deadline:
        app.processEvents()
        time.sleep(0.02)
    app.processEvents()


def _render(out, modes, acc, size, app_setup):
    from PySide6 import QtWidgets
    NAV, Window, Setup, Context, theme = app_setup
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
            app.processEvents()
            _settle(app, win.pages.get(key))
            path = os.path.join(out, f"{mode}-{i + 1:02d}-{key}.png")
            win.grab().save(path)
            written.append(path)
        win.go("requests")                                # requests you received
        win.page("requests").set_view("received")
        app.processEvents()
        path = os.path.join(out, f"{mode}-03b-requests-received.png")
        win.grab().save(path)
        written.append(path)
        win.page("requests").set_view("sent")
        win.nav.setCurrentRow(0)                          # a new version is out: the bar at the bottom
        win.updater.offer({"version": "9.9.0", "notes": "### Fixed\n- **The cleanup starts faster after "
                           "the PC wakes up.** More text."})
        app.processEvents()
        path = os.path.join(out, f"{mode}-00-home-update-bar.png")
        win.grab().save(path)
        written.append(path)
        win.update_bar.hide()
        win.toggle_side()
        win.nav.setCurrentRow(0)
        app.processEvents()
        path = os.path.join(out, f"{mode}-00-home-narrow-sidebar.png")
        win.grab().save(path)
        written.append(path)
        win.toggle_side()
        from . import star                                # the one-time star popup (drawn, never exec'd)
        from .widgets import Alert
        popup = Alert(win, star.TITLE, star.TEXT, star.BUTTONS, "star_fill", 2)
        popup.show()
        app.processEvents()
        path = os.path.join(out, f"{mode}-00-star-popup.png")
        popup.grab().save(path)
        written.append(path)
        popup.close()
        popup.deleteLater()
        win.hide()
        win.deleteLater()
        setup = Setup(Context(acc))                       # the first-run screens
        setup.resize(*size)
        setup.show()
        for n, name in enumerate(("welcome", "data", "goal", "keep", "signin", "ready"), 1):
            setup.show_page(name)
            app.processEvents()
            path = os.path.join(out, f"{mode}-setup-{n}-{name}.png")
            setup.grab().save(path)
            written.append(path)
        from . import chrome                              # sign in: Chrome missing, then Chrome opening
        setup.show_page("signin")
        real, chrome.chrome_path = chrome.chrome_path, lambda: ""
        try:
            setup.chrome.check()
            app.processEvents()
            path = os.path.join(out, f"{mode}-setup-5b-signin-no-chrome.png")
            setup.grab().save(path)
            written.append(path)
        finally:
            chrome.chrome_path = real
            setup.chrome.check()
        overlay = chrome.BusyOverlay(setup)
        overlay.start(*chrome.STEPS["starting"])
        app.processEvents()
        path = os.path.join(out, f"{mode}-setup-5c-signin-opening-chrome.png")
        setup.grab().save(path)
        written.append(path)
        overlay.stop()
        setup.hide()
        setup.deleteLater()
    app.processEvents()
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
