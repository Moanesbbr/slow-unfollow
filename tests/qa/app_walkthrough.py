"""App walkthrough: the real SlowUnfollow app (the real Window, pages, dialogs, tray, timers) driven
like a user would, in a sandbox, with a check at every step and a screenshot of every screen.

    python tests/qa/app_walkthrough.py <out folder>      # ~1 min; a window opens while it runs

It is not part of the unit tests (it opens a real window). Exit code 0 = every check passed.

End-to-end run of the real SlowUnfollow app (the real Window, pages, dialogs, tray, timers) in a sandbox.

Sandbox: SLOWUNFOLLOW_HOME, APPDATA (Start with Windows), USERPROFILE (~/Downloads) all point into a new temp
folder; the app's window port is moved off the real app's. What would leave the sandbox is recorded instead:
- procs._spawn: "run" starts a pretend engine in this process (the real Engine class on FakeInstagram),
  "login" pretends the user signed in (writes login.json "ok"); nothing is launched, no Chrome
- QDesktopServices.openUrl: recorded, no browser
- engine.engine_running: the pretend engine's state, not the real engine lock (a real engine runs on this PC)

Usage: python tests/qa/app_walkthrough.py <out folder>
"""

import os
import random
import re as _re
import sys
import tempfile
import time
import traceback
import types

OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "e2e-out")
os.makedirs(OUT, exist_ok=True)
SANDBOX = tempfile.mkdtemp(prefix="slowunfollow-app-e2e-")
for k, sub in (("SLOWUNFOLLOW_HOME", "home"), ("APPDATA", "appdata"), ("USERPROFILE", "profile"), ("HOME", "profile")):
    os.environ[k] = os.path.join(SANDBOX, sub)
    os.makedirs(os.environ[k], exist_ok=True)
os.environ["SLOWUNFOLLOW_GUI_PORT"] = "47799"
os.environ["SLOWUNFOLLOW_NO_FSYNC"] = "1"
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [REPO, os.path.join(REPO, "tests")]

from fake_export import DAY, lv, make, named  # noqa: E402
from fake_instagram import FakeInstagram  # noqa: E402

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from slowunfollow import config, crashlog, engine, store  # noqa: E402
from slowunfollow.notify import SilentNotifier  # noqa: E402

ME = "demo.account"
results, notes, opened, spawned = [], [], [], []


def check(ok, what):
    results.append(("PASS" if ok else "FAIL", what))
    print(("PASS " if ok else "FAIL ") + what, flush=True)


# ------------------------------------------------------------------ made-up account and its download
rng = random.Random(7)
now = time.time()
SYL = ["ka", "lo", "mi", "ra", "ne", "su", "ti", "vo", "ze", "ba", "do", "fu"]


def name(i, tag):
    return f"{rng.choice(SYL)}{rng.choice(SYL)}{rng.choice(SYL)}.{tag}{i}"


mutuals = {name(i, "m"): int(now - rng.uniform(30, 2500) * DAY) for i in range(150)}
fans = {name(i, "f"): int(now - rng.uniform(5, 2500) * DAY) for i in range(250)}
nfb = {name(i, "n"): int(now - rng.uniform(5, 2500) * DAY) for i in range(150)}
close = list(fans)[:3]
requests = {name(i, "r"): int(now - rng.uniform(100, 3000) * DAY) for i in range(25)}
DL = os.path.join(os.environ["USERPROFILE"], "Downloads")
os.makedirs(DL)
ZIP = make(named(DL, ME, time.strftime("%Y-%m-%d")), owner=ME, followers={**mutuals, **fans},
           following={**mutuals, **nfb}, close_friends=lv(*close),
           requests_sent={u: (ts, u.title(), f"id_{u}") for u, ts in requests.items()},
           requests_received=lv("asker.one", "asker.two"))
os.utime(ZIP, (now - 600, now - 600))          # finished downloading 10 minutes ago (younger = still downloading)

ig = FakeInstagram(ME, list(mutuals) + list(fans), list(mutuals) + list(nfb), requested=requests,
                   received={"asker.one", "asker.two"}, clock=time.time)

# ------------------------------------------------------------------ the pretend engine (real Engine class)
FAST = {"gap_seconds": [1, 2], "break_minutes": [0.03, 0.06], "active_hours": ["00:00", "23:59"],
        "limits": {"per_hour": [400, 500], "per_day": [2000, 2000]},
        "adaptive_pace": {"enabled": False, "max_per_hour": 400, "half_life_days": 4, "learn_days": 28}}
_real_load = config.load


def fast_load(account):
    cfg = _real_load(account)
    cfg.update(FAST)
    cfg["pattern_breaking"].update(long_pause_chance=0, session_break_minutes=[0.03, 0.06],
                                   daily_start_jitter_minutes=[0, 0], daily_end_jitter_minutes=[0, 0],
                                   light_day_chance=0)
    return cfg


engine.config = types.SimpleNamespace(load=fast_load)        # only the engine module sees the fast pace
ENG = {"eng": None, "next": 0, "logs": []}


def engine_running(port=engine.LOCK_PORT):
    return ENG["eng"] is not None


engine.engine_running = engine_running


def start_fake_engine(account):
    if ENG["eng"] is None:
        engine.claim_owner(account)
        ENG["eng"] = engine.Engine(account, driver=ig, clock=time.time, sleep=lambda s: None,
                                   rng=random.Random(3), notifier=SilentNotifier({}, ENG["logs"].append),
                                   log=ENG["logs"].append)
        ENG["next"] = 0


def engine_tick():
    e = ENG["eng"]
    if e is None or time.time() < ENG["next"]:
        return
    try:
        s = e.step()
    except Exception as ex:                       # the real loop would log and carry on: record it
        notes.append(f"engine step error: {type(ex).__name__}: {ex}")
        s = 5
    if s is None:
        ENG["eng"] = None
        engine.release_owner()
        return
    ENG["next"] = time.time() + min(s, 2)


from slowunfollow.app import procs  # noqa: E402


def fake_spawn(args):
    spawned.append(list(args))
    acc = args[args.index("--account") + 1] if "--account" in args else ME
    if args[-1] == "run":
        start_fake_engine(acc)
    elif args[-1] == "login":                     # the user signs in in the Chrome window (pretend)
        QtCore.QTimer.singleShot(1500, lambda: store.write_json(store.file_in(acc, "login.json"),
                                                                {"state": "ok", "user": acc, "at": time.time()}))
    return types.SimpleNamespace(pid=0)


procs._spawn = fake_spawn
QtGui.QDesktopServices.openUrl = staticmethod(lambda url: opened.append(url.toString()) or True)

# ------------------------------------------------------------------ the app, started the way run() does
from slowunfollow.app import main as appmain, theme  # noqa: E402
from slowunfollow.app.context import Context  # noqa: E402

crashlog.install("app", on_error=lambda s, p: notes.append(f"UNCAUGHT ERROR: {s}"))
QtWidgets.QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
app = QtWidgets.QApplication(sys.argv)
app.setApplicationName("SlowUnfollow")
app.setStyle("Fusion")
theme.set_mode("dark")
app.setStyleSheet(theme.qss())
app.setQuitOnLastWindowClosed(False)
check(not appmain._already_open(), "no other app answers on the sandbox's window port")
ctx = Context(None)
win = appmain.Window(ctx)
app.tray = None
if QtWidgets.QSystemTrayIcon.isSystemTrayAvailable():
    app.tray = QtWidgets.QSystemTrayIcon(appmain.make_icon("blue"))
    app.tray.show()
procs.migrate_startup()
appmain._keep_engine_alive(win)
win.bring_up()
win.tick()
etimer = QtCore.QTimer()
etimer.timeout.connect(engine_tick)
etimer.start(100)

# ------------------------------------------------------------------ helpers
shots = []


def shot(name, widget=None):
    w = widget or win
    p = os.path.join(OUT, f"{len(shots):02d}-{name}.png")
    w.grab().save(p)
    shots.append(p)


def visible_buttons(root=None):
    root = root or win
    return [b for b in root.findChildren(QtWidgets.QAbstractButton) if b.isVisible() and b.text().strip()]


def click(text, root=None, starts=False):
    for b in visible_buttons(root):
        t = b.text().strip()
        if (t.startswith(text) if starts else t == text) and b.isEnabled():
            if isinstance(b, QtWidgets.QCheckBox):           # on the box, as a user does (not empty space)
                QTest.mouseClick(b, Qt.LeftButton, pos=QtCore.QPoint(10, b.height() // 2))
            else:
                QTest.mouseClick(b, Qt.LeftButton)
            return b
    raise AssertionError(f"no button {text!r}; visible: {[b.text().strip() for b in visible_buttons(root)]}")


ANSWERS = []          # [(title part, button text part, type the number?)]
dialogs = []


def answer_dialogs():
    w = app.activeModalWidget()
    if w is None or getattr(w, "_e2e_seen", False):
        return
    w._e2e_seen = True
    texts = " | ".join(l.text() for l in w.findChildren(QtWidgets.QLabel) if l.text().strip())[:300]
    dialogs.append(texts)
    shot("dialog", w)
    for i, (title, btn, typed) in enumerate(ANSWERS):
        if title in texts:
            ANSWERS.pop(i)
            if typed:
                labels = [l.text() for l in w.findChildren(QtWidgets.QLabel) if l.isVisible()]
                check(f"Type {w.number} to confirm" in labels, "the removal dialog says what to type, on a line of its own")
                edit = next(e for e in w.findChildren(QtWidgets.QLineEdit) if e.isVisible())
                QTest.keyClicks(edit, str(w.number))
            QtCore.QTimer.singleShot(200, lambda w=w, btn=btn: click(btn, w, starts=True))
            return
    notes.append(f"unexpected dialog: {texts}")
    QtCore.QTimer.singleShot(200, w.reject)


dtimer = QtCore.QTimer()
dtimer.timeout.connect(answer_dialogs)
dtimer.start(150)


def page(key):
    return win.page(key)


def clicked_users():
    return [u for _, _, u in ig.clicks]


# ------------------------------------------------------------------ the scenario (a generator: yield = wait seconds)
def scenario():
    # 1. first run: the setup
    yield 1
    check(win.onboarding is not None and not win.side.isVisible(), "first run opens the setup, no sidebar")
    shot("setup-welcome")
    s = win.onboarding
    start_b = next(b for b in visible_buttons(s) if b.text() == "Let's start")
    check(not start_b.isEnabled(), "'Let's start' waits for the own-account acknowledgement")
    click("Got it", s, starts=True)
    yield 0.3
    check(start_b.isEnabled(), "ticking it unlocks 'Let's start'")
    click("Let's start", s)
    yield 1
    shot("setup-data")
    check(any(b.text() == "Use this" for b in visible_buttons(s)), "the download in Downloads is found")
    click("Use this", s)
    yield 1.5
    check(s.stack.currentWidget() is s.pages["goal"], "importing it moves on to the goal")
    shot("setup-goal")
    counts = {k: c.number.text() for k, c in s.cards.items()}
    notes.append(f"goal counts: {counts}")
    check(counts["keep-mutuals"] == "397 people", f"keep mutuals counts 397 people (247 fans + 150) - got {counts['keep-mutuals']}")
    check(s.cancel_row.isVisible(), "the 'also cancel your old requests' option shows (25 pending)")
    QTest.mouseClick(s.cancel, Qt.LeftButton)
    click("Next", s)
    yield 1
    shot("setup-keep")
    view = s.keep_list.view
    ix = view.proxy.index(0, 0)
    from slowunfollow.app.people_list import ROLE
    star_user = ix.data(ROLE)["u"]
    from slowunfollow.app.people_list import PeopleDelegate
    QTest.mouseClick(view.viewport(), Qt.LeftButton, pos=PeopleDelegate.star_rect(view.visualRect(ix)).center())
    yield 0.5
    check(ctx.safe.protects(star_user) if ctx.safe else False, f"clicking the star keeps @{star_user}")
    shot("setup-keep-starred")
    click("Next", s)
    yield 1
    shot("setup-signin")
    click("Open Instagram", s)
    yield 4
    check(["--account", ME, "login"] in spawned, "'Open Instagram' asks for the sign-in window (recorded, not opened)")
    check(s.stack.currentWidget() is s.pages["ready"], "after signing in the setup moves on to Ready")
    shot("setup-ready")
    ANSWERS.append(("Removals can't be undone", "Remove", True))
    click("Start the cleanup", s)
    yield 2
    check(win.onboarding is None and win.side.isVisible(), "the setup closes and the app opens on Home")
    check(ENG["eng"] is not None, "Start launched the cleanup (the pretend engine)")
    check(os.path.exists(procs.startup_path()), "Start with Windows was installed (in the sandbox's APPDATA)")
    q = engine.read_queue(ME)
    kinds = {}
    for i in q:
        kinds[i["kind"]] = kinds.get(i["kind"], 0) + 1
    notes.append(f"queued: {kinds}")
    check(star_user not in {i["u"] for i in q}, "the starred person isn't in the queue")
    check(not set(close) & {i["u"] for i in q}, "Close Friends aren't in the queue")
    check(not set(mutuals) & {i["u"] for i in q}, "no mutual is in the queue")
    from slowunfollow import workflow
    parked = workflow.items(ME, workflow.REQUESTS)
    check(len(parked) == 24 and {i["kind"] for i in parked} == {"cancel_request"},
          f"the 24 old requests (25 minus the starred one) wait as the next workflow ({len(parked)})")

    # 2. the cleanup runs; Home shows it
    yield 15
    win.tick()
    page("home").refresh()
    yield 1
    shot("home-running")
    n1 = len(ig.clicks)
    check(n1 > 0, f"the cleanup acts ({n1} actions in 15 s at the sandbox's fast pace)")
    done = store.read_names(store.done_path(ME))
    check(set(clicked_users()) <= done, "every action is in done.txt")
    check(not (set(clicked_users()) & (set(mutuals) | set(close) | {star_user})), "no mutual, Close Friend or star touched")
    side = win.side_status.text()
    notes.append(f"sidebar status: {side!r}")

    # 3. People: search, filter, star someone mid-run
    win.go("people")
    yield 1.5
    pp = page("people")
    shot("people")
    pending = [i["u"] for i in ENG["eng"].st["queue"][3:6]] if ENG["eng"] else []
    target = pending[0] if pending else None
    if target:
        pp.list.search.setText(target)
        yield 0.8
        shot("people-search")
        v = pp.list.view
        ix = v.proxy.index(0, 0)
        check(v.proxy.rowCount() >= 1 and ix.data(Qt.UserRole + 1)["u"] == target, f"search finds @{target}")
        from slowunfollow.app.people_list import PeopleDelegate
        QTest.mouseClick(v.viewport(), Qt.LeftButton, pos=PeopleDelegate.star_rect(v.visualRect(ix)).center())
        yield 0.5
        check(ctx.safe.protects(target), f"starring @{target} mid-run keeps them")
        pp.list.search.setText("")
        yield 1
        win.tick()
        page("home").refresh()
        h = page("home")
        texts = [l.text() for l in h.findChildren(QtWidgets.QLabel) if l.isVisibleTo(h)]
        nums = {int(m.replace(",", "")) for t in texts for m in _re.findall(r"([\d,]+) left", t)}
        check(len(nums) == 1, f"Home's 'left' numbers agree after a mid-run star ({sorted(nums)})")
    # 4. Requests
    win.go("requests")
    yield 1.5
    shot("requests")
    # 5. Test mode on: nothing is clicked; off again: it carries on (QA_REPORT P1-1)
    win.go("settings")
    yield 1
    st_page = page("settings")
    shot("settings")
    QTest.mouseClick(st_page.dry, Qt.LeftButton)
    yield 0.5
    check(config.load(ME)["dry_run"] is True, "Settings → Test mode on is saved")
    if ENG["eng"]:
        ENG["eng"].cfg_at = 0                       # the engine re-reads settings at most once a minute
    n2 = len(ig.clicks)
    yield 8
    check(len(ig.clicks) == n2, "with Test mode on nothing is clicked")
    dry = sum(v for k, v in (ENG["eng"].st["total"] if ENG["eng"] else {}).items() if k.startswith("dry_"))
    check(dry > 0, f"Test mode still looks people up ({dry})")
    QTest.mouseClick(st_page.dry, Qt.LeftButton)
    if ENG["eng"]:
        ENG["eng"].cfg_at = 0
    yield 8
    check(len(ig.clicks) > n2, "Test mode off: the real cleanup carries on")
    # 6. Pause and resume from Home
    win.go("home")
    yield 1
    click("Pause", page("home"))
    yield 1.5
    win.tick()
    page("home").refresh()
    yield 0.5
    shot("home-paused")
    n3 = len(ig.clicks)
    yield 5
    check(len(ig.clicks) == n3, "paused: nothing is clicked")
    click("Resume", page("home"))
    yield 6
    check(len(ig.clicks) > n3, "resumed: it carries on")
    # 7. light theme, narrow sidebar
    win.apply_theme("light")
    yield 1
    shot("home-light")
    win.toggle_side()
    yield 0.5
    shot("home-light-narrow")
    win.toggle_side()
    win.apply_theme("dark")
    # 8. the full-download pages show how to unlock them
    for key in ("years", "messages", "memories", "security"):
        win.go(key)
        yield 1
        shot(key)
        texts = " ".join(l.text() for l in page(key).findChildren(QtWidgets.QLabel) if l.isVisible())
        check("download" in texts.lower(), f"{key}: explains the full download it needs")
    # 9. stop from Settings
    win.go("settings")
    yield 1
    ANSWERS.append(("", "OK", False))
    click("Stop", page("settings"))
    yield 5
    check(ENG["eng"] is None, "Settings → Stop stops the cleanup")
    win.tick()
    win.go("home")
    page("home").refresh()
    yield 1
    shot("home-stopped")
    # 10. the end: safety over the whole run
    touched = set(clicked_users())
    check(target is None or target not in touched, "the person starred mid-run was never touched")
    check(len(clicked_users()) == len(touched), "nobody was acted on twice")
    check(not any(u.startswith("https://www.instagram.com/accounts") for u in opened), "no sign-in page opened in a browser")


def finish():
    log = os.path.join(store.home(), "logs", "app.log")
    text = open(log, encoding="utf-8").read() if os.path.exists(log) else ""
    check("uncaught error" not in text, "no uncaught error in the app's crash log")
    print("\n--- notes")
    for n in notes:
        print(n)
    print("dialogs seen:", *dialogs, sep="\n  ")
    print("opened (recorded, not opened):", opened)
    print("spawned (recorded, not launched):", spawned)
    print(f"clicks on the pretend Instagram: {len(ig.clicks)}; screenshots in {OUT}")
    fails = [w for r, w in results if r == "FAIL"]
    print(f"\n{len(results) - len(fails)} passed, {len(fails)} failed")
    app.quit()


gen = scenario()


def advance():
    try:
        delay = next(gen)
    except StopIteration:
        finish()
        return
    except Exception:
        notes.append("SCENARIO ERROR:\n" + traceback.format_exc())
        results.append(("FAIL", "scenario ran to the end"))
        finish()
        return
    QtCore.QTimer.singleShot(int(delay * 1000), advance)


QtCore.QTimer.singleShot(500, advance)
QtCore.QTimer.singleShot(6 * 60 * 1000, lambda: (notes.append("TIMEOUT"), finish()))
app.exec()
if app.tray:
    app.tray.hide()
import shutil  # noqa: E402
if os.path.isdir(os.path.join(SANDBOX, 'home', 'logs')):
    shutil.copytree(os.path.join(SANDBOX, 'home', 'logs'), os.path.join(OUT, 'logs'), dirs_exist_ok=True)
shutil.rmtree(SANDBOX, ignore_errors=True)
sys.exit(1 if any(r == "FAIL" for r, _ in results) else 0)
