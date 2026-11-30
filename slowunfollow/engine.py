"""The cleanup engine: works through queue.json at a human pace, one action at a time.

Runs as its own background process (`python -m slowunfollow run --account NAME`), so closing the app
window doesn't stop it. The app talks to it through files in the account's data folder:

    queue.json            what to do, in order (the app writes it when you press Start)
    PAUSE                 exists = paused (contains an end time, or nothing = until resumed)
    LOGIN_IN_PROGRESS     the app's sign-in window needs the browser profile: the engine lets go
    STOP                  the engine exits
    state.json            what the engine is doing (the app reads it)

Safety rules (from the original bot, kept as they are):
- every action is checked live right before it (see browser.py); the safe list and done list are
  re-read before every action, so adding someone to the safe list works even while it runs
- a `pending` record is written before each click; an action whose result was never recorded
  (PC switched off, crash) counts against the limits
- every N actions a self-test: a known mutual must be found in both lists, and the last removed /
  unfollowed account must still be gone (back = queued again; twice in a row = treated as a block)
- two clicks in a row with no visible effect = a silent block; a block = long pause + half speed
- login page / security check / wrong account signed in = stop and ask the user (never solved here)
- every new browser session is checked before its first action: signed in as this account, and
  Instagram shown in a language the checks read (English, French: browser.WORDS); otherwise stop
  and ask
- after the PC was off for 10+ minutes: close the stale browser, wait 2–7 minutes
"""

from __future__ import annotations

import logging
import logging.handlers
import os
import random
import socket
import sys
import time
from datetime import datetime

from . import __version__, config, store
from .notify import Notifier
from .pace import DAY, HOUR, Pacer, Uptime, in_active_hours, seconds_until_active
from .safelist import SafeList
from .snapshot import norm
from .state import State

LOCK_PORT = 47713                 # one engine per PC (one Instagram action stream at a time)
LIST_KINDS = ("unfollow", "remove")
FEATURE = {"unfollow": "unfollow", "remove": "remove", "cancel_request": "cancel_request",
           "accept_request": "requests_received", "decline_request": "requests_received"}
VERB = {"unfollow": "unfollowed", "remove": "removed follower", "cancel_request": "cancelled request",
        "accept_request": "accepted request", "decline_request": "declined request"}
COUNT = {"unfollow": "unfollowed", "remove": "removed", "cancel_request": "cancelled",
         "accept_request": "accepted", "decline_request": "declined"}
NOTHING_TO_DO = {"skip_not_following", "skip_not_follower", "skip_gone", "skip_not_requested",
                 "skip_accepted", "skip_no_request"}
TROUBLE = {"login", "challenge", "block", "other_account", "language"}


def fmt_ts(ts):
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M") if ts else "-"


def fmt_dur(sec):
    sec = int(max(0, sec))
    h, rem = divmod(sec, 3600)
    return f"{h}h{rem // 60:02d}" if h else f"{rem // 60}min"


def explain_error(e):
    """What the user reads (Home, tray, notification) after the same kind of error 3 times in a row:
    what happened and what to do, in plain words. The technical line stays in activity.log."""
    name = type(e).__name__
    text = str(e).lower()
    if isinstance(e, ImportError):
        return ("SlowUnfollow is missing one of its own parts, a fault in this version, not in your account. "
                "Update it (Help > Check for updates) or reinstall it from slowunfollow.vercel.app")
    if name in ("SessionNotCreatedException", "NoSuchDriverException") or "chrome binary" in text \
            or "chrome not reachable" in text or "chrome failed to start" in text:
        from .browser import chrome_path
        if not chrome_path():
            return ("Google Chrome isn't installed on this PC, and SlowUnfollow works in its own Chrome window. "
                    "Install it from google.com/chrome: the cleanup carries on by itself once it's there")
        return ("Google Chrome did not start. Check that Chrome is installed and opens normally; "
                "closing every Chrome window can help")
    if name in ("TimeoutException", "ConnectionError", "ConnectionRefusedError", "URLError") \
            or "err_internet_disconnected" in text or "err_name_not_resolved" in text:
        return "Instagram did not load 3 times in a row: no internet, or Instagram is slow right now"
    return (f"Something went wrong 3 times in a row ({name}). If it keeps happening, "
            "Help > Report a problem sends the details")


def file_logger(account):
    lg = logging.getLogger(f"slowunfollow.{account}")
    lg.setLevel(logging.INFO)
    if not lg.handlers:
        fh = logging.handlers.TimedRotatingFileHandler(store.file_in(account, "activity.log"), when="midnight",
                                                       backupCount=60, encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s  %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S"))
        lg.addHandler(fh)
        if sys.stdout:
            sh = logging.StreamHandler(sys.stdout)
            sh.setFormatter(fh.formatter)
            lg.addHandler(sh)
    return lg


def single_instance(port=LOCK_PORT):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", port))
        return s
    except OSError:
        s.close()                       # taken: another engine runs (don't leave this socket behind)
        return None


def engine_running(port=LOCK_PORT):
    s = single_instance(port)
    if s:
        s.close()
        return False
    return True


def owner_path():
    return os.path.join(store.home(), "engine.json")


def claim_owner(account):
    """Called by the engine right after taking the lock: say which account it works for."""
    store.write_json(owner_path(), {"account": account, "pid": os.getpid(), "at": time.time()})


def release_owner():
    try:
        os.remove(owner_path())
    except OSError:
        pass


def running_account():
    """The account the running engine works for; None when no engine runs ('?' if it didn't say)."""
    if not engine_running():
        return None
    return (store.read_json(owner_path(), {}) or {}).get("account") or "?"


def write_queue(account, actions, mutual_sample, snapshot_date="", replace_kinds=None):
    """Called by the app/CLI: what the engine works on. `actions` = rules.Action list (or item dicts).
    replace_kinds=None replaces the whole queue; a set of kinds (e.g. {"cancel_request"}) replaces
    only those and keeps the rest, so the Cleanup and Requests pages don't overwrite each other."""
    path = store.file_in(account, "queue.json")
    new = [a.to_item() if hasattr(a, "to_item") else a for a in actions]
    old = store.read_json(path, {}) or {}
    if replace_kinds is not None:
        keep = [i for i in old.get("items", []) if i.get("kind") not in replace_kinds]
        new = keep + new
    sample = sorted(mutual_sample)[:300] if mutual_sample else old.get("mutual_sample", [])
    store.write_json(path, {"built_at": time.time(), "snapshot": snapshot_date or old.get("snapshot", ""),
                            "items": new, "mutual_sample": sample})


def read_queue(account):
    """The list the app last handed over (cached: re-read only when queue.json changes)."""
    return (store.read_json_cached(store.file_in(account, "queue.json"), {}) or {}).get("items", [])


class Engine:
    def __init__(self, account, driver=None, clock=time.time, sleep=time.sleep, rng=None,
                 notifier=None, log=None):
        self.account = account
        self.clock, self._sleep = clock, sleep
        self.rng = rng or random.Random()
        self.cfg = config.load(account)
        self.cfg_at = clock()
        if log is None:
            lg = file_logger(account)
            self.log, self.warn = lg.info, lg.warning
        else:
            self.log = self.warn = log
        self.notify = notifier or Notifier(self.cfg, self.log)
        self.st = State(store.file_in(account, "state.json"), clock, queue_path=store.file_in(account, "work_queue.json"))
        self.uptime = Uptime(self.cfg, store.file_in(account, "uptime.json"), clock)
        self.pacer = Pacer(self.cfg, self.st, self.uptime, clock, self.rng, self.log)
        if driver is None:
            from .browser import Instagram
            driver = Instagram(account, self.cfg, self.log)
        self.ig = driver
        self.errors_in_row = 0
        self.unverified_in_row = 0
        st = self.st
        st.setdefault("queue", [])
        st.setdefault("actions_since_sanity", 0)
        st.pop("plan", None)
        if self.st.recovered == "backup":
            self.warn("state.json was unreadable (power loss?); restored the backup from the last 5 minutes")
        elif self.st.recovered == "lost":
            self.warn("state.json and its backup are unreadable; action counters are lost")
            self.pause_for(24, "The state file was damaged (power loss?). The action counters were lost, "
                               "so it waits 24 h to stay under the limits", "urgent")
        self.settle_pending("the engine stopped in the middle of it")

    # ---- files
    def f(self, name):
        return store.file_in(self.account, name)

    def save(self):
        self.st.save()

    def done_names(self):
        return store.read_names(self.f("done.txt")) - set(self.st.get("redo", []))

    def mark_done(self, u, note):
        store.append_line(self.f("done.txt"), f"{u}   # {note} {datetime.fromtimestamp(self.clock()):%Y-%m-%d %H:%M}")

    # ---- bookkeeping
    def settle_pending(self, why):
        p = self.st.pop("pending", None)
        if not p:
            return
        self.warn(f"unconfirmed {p['kind']} of @{p['u']} at {fmt_ts(p['at'])} ({why}): "
                  "counted as an action to stay under the limits")
        self.st.setdefault("actions", []).append(p["at"])
        self.pacer.bump("actions")
        self.pacer.bump("unconfirmed")
        self.save()

    def pause_for(self, hours, reason, level="warn"):
        self.st["paused_until"] = self.clock() + hours * HOUR
        self.st["pause_reason"] = reason
        self.save()
        self.notify.send("SlowUnfollow paused", f"{reason}. Resuming {fmt_ts(self.st['paused_until'])}.", level)

    def on_offline_gap(self, gap, last):
        wait = self.rng.uniform(120, 420)
        self.log(f"back after {fmt_dur(gap)} offline (PC off or asleep; last alive {fmt_ts(last)}). "
                 f"First action in {fmt_dur(wait)} at the earliest")
        self.ig.quit()
        self.st["next_action_at"] = max(self.st.get("next_action_at", 0), self.clock() + wait)
        self.st["since_break"] = 0

    def write_summaries(self):
        hour, window = self.pacer.summaries()
        if hour:
            a, b, stats = hour
            store.append_line(self.f("hourly.log"), f"{fmt_ts(a)} -> {fmt_ts(b)}  " +
                              "  ".join(f"{k}={v}" for k, v in sorted(stats.items())))
        if window:
            s = window["stats"]
            store.append_line(self.f("days.log"),
                              f"window {fmt_ts(window['start'])} -> {fmt_ts(window['start'] + DAY)}  "
                              f"cap={window['cap']}  " + "  ".join(f"{k}={v}" for k, v in sorted(s.items())))
            parts = [f"{v} {k}" for k, v in sorted(s.items()) if k in COUNT.values()]
            self.notify.send("SlowUnfollow: 24 h summary",
                             (", ".join(parts) or "No actions") + f". {len(self.st['queue'])} left.", "good")

    # ---- queue
    def load_queue_if_changed(self):
        p = self.f("queue.json")
        if not os.path.exists(p):
            return
        mt = os.path.getmtime(p)
        if mt == self.st.get("queue_mtime"):
            return
        q = store.read_json(p, {}) or {}
        done = self.done_names()
        items = [i for i in q.get("items", []) if i.get("u") and i["u"] not in done]
        # a new list keeps what the old one learned: accounts whose clicks failed before keep their try
        # count and go to the end (starting with them could look like a silent block)
        tried = {(i["u"], i["kind"]): i.get("tries", 0) for i in self.st.get("queue") or [] if i.get("tries")}
        for i in items:
            i["tries"] = max(i.get("tries", 0), tried.get((i["u"], i["kind"]), 0))
        items.sort(key=lambda i: 1 if i.get("tries") else 0)          # stable: the order is otherwise kept
        self.st.update(queue=items, queue_mtime=mt, mutual_sample=q.get("mutual_sample", []),
                       queue_snapshot=q.get("snapshot", ""), finished_notified=False)
        counts = {}
        for i in items:
            counts[i["kind"]] = counts.get(i["kind"], 0) + 1
        self.log("new queue: " + (", ".join(f"{v} {k}" for k, v in counts.items()) or "empty"))
        self.st.save(force_queue=True)

    def restart_list_after_test_mode(self):
        """Versions up to 0.1.0 had a Test mode: it only looked people up, so they left the working
        list without reaching done.txt. A list worked on in Test mode is read again from the app's
        list (queue.json), so nobody it went through is skipped (done.txt still rules out repeats)."""
        if self.st.pop("queue_dry_run", False) and self.st.get("queue_mtime"):
            self.log("Test mode was removed: the list starts again")
            self.st["queue_mtime"] = None

    def next_item(self):
        safe = SafeList(self.f("safe_list.json"))
        done = self.done_names()
        q = self.st["queue"]
        # the whole list, not only its head: a star counts at once, so "left" on Home never includes
        # someone who will be skipped (sets, so a few thousand items cost well under a millisecond)
        kept = {f: safe.all_for(f) for f in set(FEATURE.values())}
        gone = [i for i in q if i["u"] in done or i["u"] in kept.get(FEATURE.get(i["kind"]), safe.global_)]
        if gone:
            for i in gone:
                self.log(f"skip {i['u']} (safe list or already done)")
            ids = {id(i) for i in gone}
            q[:] = [i for i in q if id(i) not in ids]
        while q:                                # the next one, checked exactly (names written oddly too)
            i = q[0]
            if safe.protects(i["u"], FEATURE.get(i["kind"])) or (norm(i["u"]) or "") in done:
                self.log(f"skip {i['u']} (safe list or already done)")
                q.pop(0)
                continue
            return i
        return None

    # ---- one action
    def run_sanity(self, item):
        known = self.st.get("mutual_sample") or []
        if not known or self.st["actions_since_sanity"] < self.cfg["sanity_check_every_actions"]:
            return None
        probes = self.rng.sample(known, min(len(known), 6))
        recent = {k: v["u"] for k, v in (self.st.get("last_done") or {}).items()
                  if self.clock() - v["at"] < 6 * HOUR}
        r = self.ig.sanity(probes, recent)
        lost = getattr(self.ig, "lost", {}) or {}
        self.log(f"self-test with @{probes[0]} (still gone: {', '.join('@' + u for u in recent.values()) or '-'}): {r}")
        self.st["actions_since_sanity"] = 0
        for m, kind in lost.items():
            if r != "search_broken" and m in self.st["mutual_sample"]:
                self.st["mutual_sample"].remove(m)
                store.append_line(self.f("no_longer_mutual.txt"),
                                  f"{m}   # not in your {kind} list any more ({fmt_ts(self.clock())})")
                self.log(f"  @{m} is not in your {kind} list any more: dropped from the test accounts")
        if r == "search_broken":
            self.ig.shot("selftest")
            self.pause_for(2, "Search did not find any of 3 known mutuals, so it can't be trusted")
            return "stop"
        if r in TROUBLE:
            self.handle_trouble(r, item)
            return "stop"
        if r.startswith("undone:"):
            _, kind, who = r.split(":", 2)
            self.on_undone(kind, who, item)
            return "stop"
        self.st["undone_in_row"] = 0
        return None

    def famous(self, item):
        """Live checks attached by the rules (verified badge, follower count).
        Returns None (go on), 'keep:<why>', or a browser result (trouble / gone / unknown)."""
        checks = item.get("live") or []
        if not checks:
            return None
        info = self.ig.profile(item["u"])
        if isinstance(info, str):
            return "skip_gone" if info == "gone" else info
        if "not_verified" in checks and info.get("verified"):
            return "keep:verified"
        for c in checks:
            if c.startswith("followers<"):
                need = int(c.split("<", 1)[1])
                n = info.get("followers")
                if n is None:
                    return "unknown"           # can't tell: never guess, try again later
                if n >= need:
                    return f"keep:{n} followers"
        return None

    def execute(self, item):
        u, kind = item["u"], item["kind"]
        dry = False                    # browser.py's look-up-only path, unused since Test mode was removed
        if kind == "unfollow":
            return self.ig.unfollow_everyone(u, dry) if item.get("even_mutual") else self.ig.unfollow(u, dry)
        if kind == "remove":
            return self.ig.remove(u, dry, everyone=bool(item.get("even_mutual")))
        if kind == "cancel_request":
            return self.ig.cancel_request(u, dry)
        if kind in ("accept_request", "decline_request"):
            return self.ig.answer_request(u, kind == "accept_request", dry)
        return "error_unknown_kind"

    def perform(self, item):
        fresh = not getattr(self.ig, "d", None)
        self.ig.start()
        if fresh:
            r = self.ig.session_check()
            if r:
                self.log(f"session check: {r}; nothing clicked")
                return self.handle_trouble(r, item)
            self.log(f"session check ok: signed in as @{self.account}, Instagram in "
                     f"{getattr(self.ig, 'lang', '') or 'en'}")
            from .session import confirm
            confirm(self.account)               # the app's "Sign in" button goes away if it showed
        if item["kind"] in LIST_KINDS and self.run_sanity(item) == "stop":
            return
        u, kind = item["u"], item["kind"]
        self.pacer.open_window_if_needed()
        q = self.st["queue"]

        res = self.famous(item)
        if res and res.startswith("keep:"):
            why = res.split(":", 1)[1]
            q.pop(0)
            self.log(f"keep @{u} ({why}, checked live)")
            self.mark_done(u, f"kept ({why})")
            store.append_line(self.f("kept_live.txt"), f"{u}   # {why}")
            self.pacer.bump("kept_live")
            self.pacer.after_action()
            self.save()
            return
        if res is None:
            self.log(f"{kind} @{u} (since {item.get('since') or '?'})")
            self.st["pending"] = {"u": u, "kind": kind, "at": self.clock()}
            self.save()
            res = self.execute(item)
            self.st.pop("pending", None)
        self.log(f"  -> {res}")

        if u in self.st.get("redo", []) and (res == "done" or res.startswith("skip")):
            self.st["redo"].remove(u)
        if res == "done" and kind in LIST_KINDS:
            self.st.setdefault("last_done", {})["followers" if kind == "remove" else "following"] = {
                "u": u, "at": self.clock()}
        if res in TROUBLE:
            return self.handle_trouble(res, item)
        self.errors_in_row = 0 if not res.startswith("error") and res != "unknown" else self.errors_in_row + 1
        if res == "error_unverified":
            self.pacer.record_action("unconfirmed")
            self.unverified_in_row += 1
            if self.unverified_in_row >= 2:
                self.unverified_in_row = 0
                return self.handle_trouble("block", item, "Two clicks in a row had no effect (silent block)")
        else:
            self.unverified_in_row = 0

        if res == "done":
            q.pop(0)
            self.mark_done(u, VERB[kind])
            self.pacer.record_action(COUNT[kind])
            self.st["actions_since_sanity"] += 1
            self.pacer.after_action()
            self.log(f"  limits: {sum(a > self.clock() - HOUR for a in self.st['actions'])} in the last 60 min "
                     f"(cap {self.pacer.hour_cap()}), {self.st['window']['stats'].get('actions', 0)} of "
                     f"{self.pacer.window_cap()} in this 24 h window, {len(q)} left")
        elif res in ("skip_follows_you", "skip_you_follow_them"):
            q.pop(0)
            store.append_line(self.f("live_mutuals.txt"), f"{u}   # live check {fmt_ts(self.clock())}: {res}")
            self.mark_done(u, f"kept (mutual now: {res})")
            self.pacer.bump("skip_mutual")
            self.pacer.after_action()          # a lookup is traffic too: same gaps and breaks
        elif res in NOTHING_TO_DO:
            q.pop(0)
            self.mark_done(u, f"nothing to do ({res})")
            self.pacer.bump("skip_gone")
            self.pacer.after_action()
        else:                                   # unknown / error_*
            item["tries"] = item.get("tries", 0) + 1
            q.pop(0)
            self.pacer.bump("errors")
            if item["tries"] < 3:
                q.append(item)
            else:
                store.append_line(self.f("gave_up.txt"), f"{u}   # {kind} failed 3x, last: {res}")
            self.st["next_action_at"] = self.clock() + self.rng.uniform(60, 180)
            if self.errors_in_row >= 3:
                self.errors_in_row = 0
                self.ig.quit()
                self.pause_for(1, "3 errors in a row (screenshots in the data folder, shots/)")
        self.save()

    def on_undone(self, kind, who, item):
        self.ig.shot("undone")
        self.st["last_done"] = {}
        self.st.setdefault("redo", [])
        if who not in self.st["redo"]:
            self.st["redo"].append(who)
        self.st["queue"].append({"u": who, "kind": "remove" if kind == "followers" else "unfollow",
                                 "since": "", "reason": "came back", "live": [], "tries": 0})
        self.st["undone_in_row"] = self.st.get("undone_in_row", 0) + 1
        what = "removed" if kind == "followers" else "unfollowed"
        self.warn(f"@{who} was {what} earlier but is back in your {kind} list; queued again")
        self.save()
        if self.st["undone_in_row"] >= 2:
            self.st["undone_in_row"] = 0
            return self.handle_trouble("block", item, f"Accounts come back after being {what} "
                                                      f"(@{who}): Instagram is quietly undoing actions")
        self.notify.send("SlowUnfollow: check", f"@{who} was {what} earlier but is back in your {kind} list. "
                         "Queued again; if this happens again it pauses as a block.", "warn")

    def handle_trouble(self, kind, item, why=None):
        shot = self.ig.shot(kind)
        if kind == "block":
            hrs = self.cfg["block_pause_hours"]
            self.st["slow_until"] = self.clock() + hrs * HOUR + self.cfg["after_block_slowdown"]["days"] * DAY
            self.pacer.bump("blocks")
            store.append_line(self.f("days.log"), f"BLOCK {fmt_ts(self.clock())} on @{item['u']}")
            self.pause_for(hrs, why or "Instagram showed an action block / 'Try again later'", "urgent")
            self.ig.quit()
        else:
            self.st["needs_human"] = kind
            self.save()
            self.ig.quit()
            what = {"login": "Instagram signed you out. Open SlowUnfollow and press \"Sign in to Instagram\"",
                    "challenge": "Instagram wants a security check. Open SlowUnfollow and press \"Sign in to Instagram\" to do it",
                    "other_account": f"The browser is signed in to a different Instagram account, not @{self.account}. "
                                     "Open SlowUnfollow and press \"Sign in to Instagram\"",
                    "language": f"Instagram is shown in a language SlowUnfollow can't read yet "
                                f"({getattr(self.ig, 'lang', '') or '?'}): it reads Instagram's buttons in English "
                                "and French. On instagram.com open Settings → Language and choose English or "
                                "Français; SlowUnfollow checks again every few minutes"}[kind]
            self.notify.send("SlowUnfollow needs you", what + ". It waits until then.", "urgent")
        self.warn(f"trouble {kind} (screenshot {shot})")

    def check_human_fixed(self):
        try:
            self.ig.start()
            t = self.ig.session_check()
        except Exception as e:
            self.warn(f"check failed: {e}")
            return
        if t is None:
            from .session import confirm
            confirm(self.account)
            self.log(f"issue '{self.st['needs_human']}' resolved")
            self.st["needs_human"] = None
            self.save()
            self.notify.send("SlowUnfollow is running again", "Thanks, it carries on.", "good")
        elif t != self.st["needs_human"]:
            self.st["needs_human"] = t
            self.save()

    # ---- loop
    def set_status(self, why):
        if self.st.get("status") != why:
            self.st["status"] = why
            self.save()

    def idle_browser(self, why, wait=0):
        """Chrome is the only heavy part (~650 MB, a few % of a core while a page is open): keep it
        open through a sitting, close it as soon as it won't be needed for 10+ minutes (long breaks,
        the hourly or daily limit, pauses, nights). The next sitting starts a fresh browser, which
        repeats the account and language check."""
        idle = self.clock() - getattr(self.ig, "last_used", 0)
        quiet = why.startswith("paused") or why in ("outside active hours", "nothing to do", "24 h limit reached")
        if getattr(self.ig, "d", None) and (idle > 3 * HOUR or wait > 600 or (idle > 600 and quiet)):
            self.ig.quit()

    def step(self):
        """One turn of the loop. Returns seconds to sleep, or None to exit."""
        t = self.clock()
        if t - self.cfg_at > 60:
            self.cfg = config.load(self.account)
            self.cfg_at = t
            self.pacer.cfg = self.uptime.cfg = self.notify.cfg = self.cfg
            if hasattr(self.ig, "cfg"):
                self.ig.cfg = self.cfg
        self.write_summaries()
        last = self.st.get("alive_at", 0)
        if last and t - last > 600:
            self.on_offline_gap(t - last, last)
        self.st["alive_at"] = t
        self.uptime.mark(t)
        if os.path.exists(self.f("STOP")):
            why = (store.read_text(self.f("STOP")) or "").strip()
            os.remove(self.f("STOP"))
            self.stopping_for_update = why == "update"
            self.log("stopping for an update: it carries on after it" if self.stopping_for_update
                     else "stop requested")
            return None
        lf = self.f("LOGIN_IN_PROGRESS")
        if os.path.exists(lf):
            if t - os.path.getmtime(lf) > 1800:
                os.remove(lf)
            else:
                self.ig.quit()
                self.set_status("waiting: sign-in window open")
                return 15
        pf = self.f("PAUSE")
        if os.path.exists(pf):
            with open(pf, encoding="utf-8") as fh:
                until = fh.read().strip()
            if until and float(until) < t:
                os.remove(pf)
                self.log("pause ended")
            else:
                self.set_status("paused by you")
                self.idle_browser("paused")
                return 60
        if self.st.get("paused_until", 0) > t:
            why = f"paused: {self.st.get('pause_reason')}"
            self.set_status(why)
            self.idle_browser(why)
            return self.st["paused_until"] - t
        if self.st.get("needs_human"):
            if t - self.st.get("human_check_at", 0) > 300:
                self.st["human_check_at"] = t
                self.check_human_fixed()
            self.set_status(f"waiting for you: {self.st.get('needs_human') or 'ok'}")
            return 60
        self.restart_list_after_test_mode()
        self.load_queue_if_changed()
        item = self.next_item()
        if not item:
            if self.st.get("queue_mtime") and not self.st.get("finished_notified"):
                self.st["finished_notified"] = True
                self.st.save(force_queue=True)
                self.notify.send("SlowUnfollow: all done", "The cleanup queue is empty.", "good")
            self.set_status("nothing to do")
            self.idle_browser("nothing to do")
            return 600 if self.st.get("queue_mtime") else 60
        if not in_active_hours(self.cfg, t):
            self.set_status("outside active hours")
            self.idle_browser("outside active hours")
            return seconds_until_active(self.cfg, t)
        jw = self.pacer.jitter_wait()
        if jw > 0:
            self.set_status("outside active hours")
            self.idle_browser("outside active hours")
            return jw
        if t - (self.st.get("plan") or {}).get("at", 0) > 600:
            try:
                self.pacer.plan()
            except Exception as e:
                self.warn(f"pace plan failed: {e}")
        wait, why = self.pacer.wait_needed()
        if wait > 0:
            self.set_status(why)
            self.idle_browser(why, wait)
            return wait
        self.set_status("working")
        self.perform(item)
        if getattr(self.ig, "d", None) and hasattr(self.ig, "park"):
            self.ig.park()                      # wait on a blank page, not on Instagram (CPU, RAM, disk)
        return 1

    def loop(self):
        self.log(f"engine started for @{self.account} (SlowUnfollow {__version__})")
        while True:
            try:
                s = self.step()
                if s is None:
                    break
                self._sleep(max(1, min(s, 60)))
            except KeyboardInterrupt:
                self.log("stopped by keyboard")
                break
            except Exception as e:
                self.warn(f"loop error: {type(e).__name__}: {e}")
                self.settle_pending(f"it failed with {type(e).__name__}")
                self.pacer.bump("errors")
                self.errors_in_row += 1
                if getattr(self.ig, "d", None):
                    self.ig.shot("exception")
                self.ig.quit()
                if self.errors_in_row >= 3:
                    self.errors_in_row = 0
                    self.pause_for(1, explain_error(e))
                else:
                    self._sleep(60)
            finally:
                try:
                    self.save()
                except Exception:
                    pass
        self.ig.quit()
        # after an update the app starts it again (it only leaves a status of exactly "stopped" alone)
        self.set_status("paused for an update" if getattr(self, "stopping_for_update", False) else "stopped")
        self.st.save(force_queue=True)
