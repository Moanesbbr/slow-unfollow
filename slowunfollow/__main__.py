"""Command line for SlowUnfollow.

Read-only (never touch your account):
    python -m slowunfollow import  <export.zip> [part2.zip ...]     save a snapshot, print the report
    python -m slowunfollow report  [<export.zip> ...] [--json]      stats (default: newest snapshot)
    python -m slowunfollow plan    [<export.zip> ...] --preset keep-mutuals [filters] [--csv out.csv]
    python -m slowunfollow compare [--old A.zip|date] [--new B.zip|date] [--json]
    python -m slowunfollow safe    add|remove|list|suggest|import ...
    python -m slowunfollow presets
    python -m slowunfollow status

Acting on your account (at a human pace, see engine.py):
    python -m slowunfollow login                      sign in on Instagram's own page (visible window)
    python -m slowunfollow plan ... --start           hand the plan to the cleanup engine
    python -m slowunfollow run                        the engine (the app starts it in the background)
    python -m slowunfollow pause [hours] | resume | stop

The app:
    python -m slowunfollow app  (or: pythonw -m slowunfollow app)

Without an export path, the newest saved snapshot of the account is used (--account, or the
only account saved).
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys

from . import compare as cmp
from . import config, crashlog, engine, rules, stats, store
from .safelist import SafeList, suggest
from .snapshot import load, looks_like_export


RISK_NOTICE = ("Instagram's terms don't allow automated actions, and Instagram may limit or block "
               "accounts that use them. SlowUnfollow acts slowly, like a person, but it can't promise "
               "anything. You use it on your own account, at your own risk.")


def fail(msg, code=2):
    print(msg, file=sys.stderr)
    sys.exit(code)


def pick_account(args):
    if getattr(args, "account", None):
        return args.account
    acc = store.accounts()
    if len(acc) == 1:
        return acc[0]
    if not acc:
        fail("No snapshot saved yet. Run:  python -m slowunfollow import <export.zip>")
    fail(f"Several accounts saved ({', '.join(acc)}); pick one with --account.")


def get_snapshot(paths, args, which=-1):
    """From export paths, or from the saved snapshots (newest, or a date / index)."""
    if paths and not (len(paths) == 1 and not os.path.exists(paths[0])):
        for p in paths:
            if not os.path.exists(p):
                fail(f"Not found: {p}")
        snap = load(paths)
        if not snap.has_lists():
            fail("This export has no followers/following lists. Request it again in JSON format "
                 "with 'Followers and following' selected, for All time.")
        return snap
    acc = pick_account(args)
    files = store.list_snapshots(acc)
    if not files:
        fail(f"No snapshot saved for {acc}. Run:  python -m slowunfollow import <export.zip>")
    if paths:                                   # a date like 2026-11-17
        hit = [f for f in files if os.path.basename(f).startswith(paths[0])]
        if not hit:
            fail(f"No snapshot from {paths[0]} for {acc}. Saved: "
                 + ", ".join(os.path.basename(f)[:-5] for f in files))
        return store.load_snapshot_file(hit[-1])
    if len(files) < abs(which):
        fail(f"Need {abs(which)} saved snapshots for {acc}, have {len(files)}.")
    return store.load_snapshot_file(files[which])


# ---------------------------------------------------------------- printing

def print_report(r):
    print(f"@{r['account']}   export of {r['export_date'] or '?'}   "
          f"{'private' if r['private'] else 'public'} account")
    print(f"  followers {r['followers']:>6}   following {r['following']:>6}   ratio {r['ratio']}")
    print(f"  mutuals   {r['mutuals']:>6}   (you follow each other)")
    print(f"  not following you back {r['not_following_back']:>6}")
    print(f"  fans (you don't follow them back) {r['fans']:>6}")
    print(f"  close friends {r['close_friends']}  (not following you back: "
          f"{len(r['close_friends_not_following_back'])})   favorites {r['favorites']}")
    print(f"  blocked {r['blocked']}   restricted {r['restricted']}   hide story from {r['hide_story_from']}")
    years = ", ".join(f"{y}: {n}" for y, n in r["requests_sent_by_year"].items())
    print(f"  your follow requests still pending {r['requests_sent_pending']}" + (f"  ({years})" if years else ""))
    print(f"  requests waiting for you {r['requests_received']}   recently unfollowed {r['recently_unfollowed']}")
    if r["deleted_accounts_skipped"]:
        print(f"  deleted accounts skipped: {sum(r['deleted_accounts_skipped'].values())}")
    print("  new followers per year: " + ", ".join(f"{y} {n}" for y, n in r["followers_by_year"].items()))
    print("  you followed per year:  " + ", ".join(f"{y} {n}" for y, n in r["following_by_year"].items()))
    if r["follow_bursts"]:
        print("  busiest days (possible bot waves): "
              + ", ".join(f"{b['day']} +{b['new_followers']}" for b in r["follow_bursts"]))
    print("  oldest followers: " + ", ".join(f"{u} ({d})" for u, d in r["oldest_followers"]))
    if "after_cleanup" in r:
        a = r["after_cleanup"]
        print(f"  after cleanup: followers {a['followers']}, following {a['following']}, "
              f"pending requests {a['requests_sent_pending']}")


def print_compare(c, show=15):
    print(f"{c['from']} -> {c['to']}  ({c['days']} days)")
    for k in ("followers", "following", "mutuals"):
        a, b = c[k]
        print(f"  {k:<10} {a:>6} -> {b:<6} ({b - a:+d})")
    if "net_followers_per_week" in c:
        print(f"  net followers per week: {c['net_followers_per_week']:+}")
    labels = [("lost_followers", "stopped following you"), ("new_followers", "new followers"),
              ("stopped_following_back", "were mutual, stopped following you back"),
              ("started_following_back", "now follow you back"),
              ("quick_unfollowers", "followed you <30 days, then left"),
              ("you_unfollowed", "you unfollowed"), ("you_followed", "you followed"),
              ("requests_accepted", "accepted your request"), ("requests_gone", "requests no longer pending"),
              ("came_back", "you removed them, they follow you again")]
    for key, label in labels:
        v = c[key]
        if v:
            more = f" ... +{len(v) - show}" if len(v) > show else ""
            print(f"  {label} ({len(v)}): {', '.join(v[:show])}{more}")
    if c["renamed"]:
        print(f"  renamed ({len(c['renamed'])}): " + ", ".join(f"{a} -> {b}" for a, b in list(c["renamed"].items())[:show]))


# ---------------------------------------------------------------- commands

def cmd_import(args):
    from .snapshot import date_limited, is_html_export
    for p in args.export:
        if is_html_export(p):
            fail(f"{p} is Instagram's HTML download: request it again with Format JSON and Date range All time.")
        if not looks_like_export(p):
            print(f"note: {p} has no followers/following lists (media-only part?)", file=sys.stderr)
    snap = get_snapshot(args.export, args)
    verdict, first = date_limited(snap)
    if verdict:
        print(f"WARNING: the lists only go back to {first}. If the download was for a date range (Instagram's "
              "default is Last year), older followers are missing and would look like they don't follow "
              "back: request it again with Date range All time.", file=sys.stderr)
    path = store.save_snapshot(snap)
    print(f"saved snapshot -> {path}\n")
    print_report(stats.report(snap))


def cmd_report(args):
    snap = get_snapshot(args.export, args)
    r = stats.report(snap)
    print(json.dumps(r, indent=1, ensure_ascii=False) if args.json else "", end="")
    if not args.json:
        print_report(r)


def plan_settings(args):
    s = {"preset": args.preset, "order": args.order, "limit": args.limit,
         "keep_newer_than_days": args.keep_newer, "only_before": args.before or "",
         "only_after": args.after or "", "keep_keywords": args.keep_keyword or [],
         "keep_verified": args.keep_verified, "keep_min_followers": args.keep_min_followers,
         "only_bot_like": args.bot_like, "keep_close_friends": not args.no_close_friends}
    if args.cancel_requests:
        s["cancel_requests"] = True
    return s


def cmd_plan(args):
    snap = get_snapshot(args.export, args)
    acc = snap.owner or pick_account(args)
    safe = SafeList(args.safe or store.safe_list_path(acc))
    done = store.read_names(args.done or store.done_path(acc))
    try:
        plan = rules.build_plan(snap, plan_settings(args), safe, done)
    except ValueError as e:
        fail(str(e))
    c = plan.counts()
    print(f"@{acc}  preset {args.preset}: " + (", ".join(f"{k} {v}" for k, v in c.items()) or "nothing to do"))
    for reason, users in sorted(plan.kept.items(), key=lambda kv: -len(kv[1])):
        print(f"  kept {len(users):>5}  {reason}")
    for a in plan.actions[: args.show]:
        checks = f"  [live: {', '.join(a.live_checks)}]" if a.live_checks else ""
        print(f"  {a.kind:<15} @{a.username:<32} {a.since}  {a.reason}{checks}")
    if len(plan.actions) > args.show:
        print(f"  ... {len(plan.actions) - args.show} more")
    if args.start:
        cfg = config.load(acc)
        if not cfg.get("accepted_risk") and not args.yes:
            fail(RISK_NOTICE + "\nRe-run with --yes to accept.")
        cfg["accepted_risk"] = True
        config.save(acc, cfg)
        engine.write_queue(acc, plan.actions, snap.mutuals, snap.taken_at)
        print(f"queued {len(plan.actions)} actions for the engine"
              + ("" if engine.engine_running() else ". Start it with:  python -m slowunfollow run"))
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(["action", "username", "since", "reason", "live_checks", "url"])
            for a in plan.actions:
                w.writerow([a.kind, a.username, a.since, a.reason, " ".join(a.live_checks),
                            f"https://www.instagram.com/{a.username}/"])
        print(f"-> {args.csv}")


def cmd_compare(args):
    old = get_snapshot(args.old, args, which=-2)
    new = get_snapshot(args.new, args, which=-1)
    acc = new.owner or old.owner
    removed = store.read_names(args.removed) if args.removed else set()
    c = cmp.compare(old, new, removed)
    if args.json:
        print(json.dumps(c, indent=1, ensure_ascii=False))
    else:
        print(f"@{acc}  ", end="")
        print_compare(c)


def cmd_safe(args):
    acc = pick_account(args)
    path = args.file or store.safe_list_path(acc)
    safe = SafeList(path)
    if args.op == "list":
        for u in sorted(safe.global_):
            tags = safe.global_[u]
            print(f"@{u}" + (f"  [{', '.join(tags)}]" if tags else ""))
        for f, users in sorted(safe.features.items()):
            if users:
                print(f"only for {f}: " + ", ".join(sorted(users)))
        return
    if args.op == "suggest":
        snap = get_snapshot([], args)
        for u, rel, disp in suggest(snap, " ".join(args.names), limit=args.limit):
            mark = "  (safe)" if safe.protects(u) else ""
            print(f"@{u:<32} {rel:<14} {disp}{mark}")
        return
    if args.op == "import":
        snap = get_snapshot([], args)
        src = {"close-friends": snap.close_friends, "favorites": snap.favorites}.get(args.names[0]) if args.names else None
        if src is not None:
            added = safe.add_many(src, tags=args.tag or [args.names[0]], feature=args.feature)
        elif args.names and os.path.exists(args.names[0]):
            with open(args.names[0], encoding="utf-8") as fh:
                added = safe.import_text(fh.read(), args.tag or [], args.feature)
        else:
            fail("safe import close-friends | favorites | <file with one name per line>")
        safe.save(path)
        print(f"added {len(added)} -> {path}")
        return
    for n in args.names:
        if args.op == "add":
            safe.add(n, args.tag or [], args.feature)
        else:
            safe.remove(n, args.feature)
    safe.save(path)
    print(f"{args.op}: {', '.join(args.names)} -> {path}")


def cmd_status(args):
    acc = pick_account(args)
    st = store.read_state(acc)
    cfg = config.load(acc)
    from .session import status as login_status
    t = __import__("time").time()
    q = st.get("queue", [])
    kinds = {}
    for i in q:
        kinds[i["kind"]] = kinds.get(i["kind"], 0) + 1
    print(f"account   @{acc}   engine {'running' if engine.engine_running() else 'not running'}"
          f"   pace {cfg['pace']}")
    print(f"signed in {login_status(acc).get('state', 'never')}")
    print(f"status    {st.get('status', 'not started')}")
    if os.path.exists(store.file_in(acc, "PAUSE")):
        print("PAUSED    by you (python -m slowunfollow resume)")
    if st.get("paused_until", 0) > t:
        print(f"PAUSED    until {engine.fmt_ts(st['paused_until'])}: {st.get('pause_reason')}")
    if st.get("needs_human"):
        print(f"NEEDS YOU {st['needs_human']}")
    print(f"queue     {st.get('queue_left', len(q))}  " + ", ".join(f"{v} {k}" for k, v in kinds.items()))
    w = st.get("window")
    if w:
        print(f"24 h      {w['stats'].get('actions', 0)}/{w['cap']} since {engine.fmt_ts(w['start'])}")
    print(f"totals    {st.get('total', {})}")
    p = st.get("plan")
    if p:
        print(f"pace      {p['left']} left in this 24 h window, PC likely on ~{p['hours']} h more -> "
              f"~{p['rate']:.0f}/h; usual PC hours: {p['usual']}")


def cmd_run(args):
    acc = pick_account(args)
    crashlog.install("engine")
    lock = engine.single_instance()
    if not lock:
        fail(f"The cleanup engine is already running (for @{engine.running_account()}).", 0)
    engine.claim_owner(acc)
    try:
        engine.Engine(acc).loop()
    finally:
        engine.release_owner()


def cmd_login(args):
    from .session import sign_in
    crashlog.install("login")
    sign_in(pick_account(args))


def cmd_pause(args):
    acc = pick_account(args)
    with open(store.file_in(acc, "PAUSE"), "w", encoding="utf-8") as fh:
        fh.write(str(__import__("time").time() + args.hours * 3600) if args.hours else "")
    print("Paused" + (f" for {args.hours} h." if args.hours else " until you resume."))


def cmd_resume(args):
    acc = pick_account(args)
    p = store.file_in(acc, "PAUSE")
    if os.path.exists(p):
        os.remove(p)
    print("Resumed (an automatic pause after a block still runs out on its own).")


def cmd_stop(args):
    acc = engine.running_account()
    if acc is None:
        print("The engine isn't running.")
        return
    if acc == "?":                              # it runs from another data folder: it never reads this one's files
        print("A cleanup engine is running from another SlowUnfollow data folder. Stop it from there "
              "(its app, or this command with the same SLOWUNFOLLOW_HOME).")
        return
    open(store.file_in(acc, "STOP"), "w").close()
    print(f"The engine (working for @{acc}) stops within a minute.")


def cmd_quit(args):
    """Stop everything: the app (asked over its local port) and the cleanup engine. The installer
    runs `SlowUnfollow.exe quit --wait` on uninstall, and `quit --wait --for-update` before an
    update: then the cleanup isn't marked stopped, and the updated app starts it again."""
    import socket
    import time
    from .app.main import GUI_PORT
    app_open = False
    try:
        with socket.create_connection(("127.0.0.1", GUI_PORT), timeout=1) as s:
            s.sendall(b"quit-update" if args.for_update else b"quit")
            app_open = True
    except OSError:
        pass
    acc = engine.running_account()
    if acc and acc != "?":
        with open(store.file_in(acc, "STOP"), "w", encoding="utf-8") as fh:
            fh.write("update" if args.for_update else "")
    elif acc == "?":
        print("A cleanup engine runs from another SlowUnfollow data folder: not stopped.")
    print(("The app closes. " if app_open else "") +
          ("The cleanup stops within a minute." if acc and acc != "?" else "The cleanup isn't running."))
    if not args.wait or not acc or acc == "?":
        return
    end = time.time() + args.wait
    while time.time() < end:
        if not engine.engine_running():
            print("Stopped.")
            return
        time.sleep(1)
    fail("The cleanup engine is still running.", code=1)


def cmd_app(args):
    from .app.main import run
    run(args.account, hidden=args.hidden)


def cmd_selfcheck(args):
    from . import selfcheck
    sys.exit(selfcheck.main(args.out, chrome=args.chrome))


def cmd_presets(_):
    for name, p in rules.PRESETS.items():
        parts = []
        if p.get("unfollow"):
            parts.append(f"unfollow {p['unfollow']}")
        if p.get("remove"):
            parts.append(f"remove {p['remove']}")
        if p.get("cancel_requests"):
            parts.append("cancel your pending follow requests")
        print(f"  {name:<24} {', '.join(parts)}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="slowunfollow", description="Read-only Instagram export tools.")
    ap.add_argument("--account", help="account name, when several are saved")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("import", help="read an export and save a snapshot")
    p.add_argument("export", nargs="+")
    p.set_defaults(fn=cmd_import)

    p = sub.add_parser("report", help="statistics")
    p.add_argument("export", nargs="*")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_report)

    p = sub.add_parser("plan", help="what a cleanup would do (no clicks)")
    p.add_argument("export", nargs="*")
    p.add_argument("--preset", default="keep-mutuals", choices=list(rules.PRESETS))
    p.add_argument("--cancel-requests", action="store_true", help="also cancel pending requests you sent")
    p.add_argument("--keep-newer", type=int, default=0, metavar="DAYS", help="keep follows younger than DAYS")
    p.add_argument("--before", metavar="YYYY-MM-DD", help="only follows that started before this day")
    p.add_argument("--after", metavar="YYYY-MM-DD", help="only follows that started on/after this day")
    p.add_argument("--keep-keyword", action="append", metavar="TEXT", help="keep usernames containing TEXT")
    p.add_argument("--keep-verified", action="store_true", help="keep verified accounts (checked live)")
    p.add_argument("--keep-min-followers", type=int, default=0, metavar="N",
                   help="keep accounts with N+ followers (checked live)")
    p.add_argument("--bot-like", action="store_true", help="only usernames that look generated")
    p.add_argument("--no-close-friends", action="store_true", help="don't protect Close Friends")
    p.add_argument("--order", choices=["oldest", "newest"], default="oldest")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--safe", help="safe list file (default: the account's)")
    p.add_argument("--done", help="file of accounts already handled (default: the account's)")
    p.add_argument("--show", type=int, default=20)
    p.add_argument("--csv")
    p.add_argument("--start", action="store_true", help="hand this plan to the cleanup engine")
    p.add_argument("--yes", action="store_true", help="accept the risk notice")
    p.set_defaults(fn=cmd_plan)

    p = sub.add_parser("compare", help="what changed between two exports")
    p.add_argument("--old", nargs="*", default=[], help="older export (zip/folder/date); default: 2nd newest snapshot")
    p.add_argument("--new", nargs="*", default=[], help="newer export; default: newest snapshot")
    p.add_argument("--removed", help="file of followers you removed (to spot who came back)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_compare)

    p = sub.add_parser("safe", help="safe list (never touched)")
    p.add_argument("op", choices=["add", "remove", "list", "suggest", "import"])
    p.add_argument("names", nargs="*")
    p.add_argument("--tag", action="append")
    p.add_argument("--feature", choices=["unfollow", "remove", "cancel_request", "requests_received"],
                   help="only for this feature (default: everything)")
    p.add_argument("--file")
    p.add_argument("--limit", type=int, default=10)
    p.set_defaults(fn=cmd_safe)

    p = sub.add_parser("presets", help="list cleanup presets")
    p.set_defaults(fn=cmd_presets)

    for name, fn, hlp in (("status", cmd_status, "what the cleanup is doing"),
                          ("run", cmd_run, "the cleanup engine (foreground)"),
                          ("login", cmd_login, "sign in to Instagram in the app's browser"),
                          ("resume", cmd_resume, "resume after `pause`"),
                          ("stop", cmd_stop, "stop the engine")):
        p = sub.add_parser(name, help=hlp)
        p.set_defaults(fn=fn)
    p = sub.add_parser("quit", help="close the app and stop the cleanup")
    p.add_argument("--wait", nargs="?", type=int, const=120, default=0,
                   help="wait until the engine has exited (seconds, default 120)")
    p.add_argument("--for-update", action="store_true",
                   help="the updated app starts the cleanup again (used by the installer)")
    p.set_defaults(fn=cmd_quit)
    p = sub.add_parser("pause", help="pause the cleanup")
    p.add_argument("hours", nargs="?", type=float, default=0)
    p.set_defaults(fn=cmd_pause)
    p = sub.add_parser("app", help="open the app")
    p.add_argument("--hidden", action="store_true", help="start in the tray only")
    p.set_defaults(fn=cmd_app)
    p = sub.add_parser("selfcheck", help="check that every part of the app is installed")
    p.add_argument("--out", help="write the result to this file (the installed app has no console)")
    p.add_argument("--chrome", action="store_true",
                   help="also start a headless Chrome on a blank page (throw-away profile)")
    p.set_defaults(fn=cmd_selfcheck)

    args = ap.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
