"""Tests against a REAL Instagram export on this PC (read-only, never touches Instagram).

Where the export comes from:
    SLOWUNFOLLOW_REAL_EXPORT=<zip>[;<zip part 2>...]   explicit paths (os.pathsep-separated)
    SLOWUNFOLLOW_REAL_EXPORT=off                       skip these tests
    (unset)                                       newest instagram-<name>-<date>-*.zip in ~/Downloads

Skipped when no export is found, so the suite still runs on any other machine.
Personal data rule: assertion messages and output show counts only, never usernames, and
everything written goes to a temporary SLOWUNFOLLOW_HOME.

    python -m unittest tests.test_real_export -v
"""

import io
import json
import os
import random
import re
import sys
import tempfile
import time
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from isolate import set_home  # noqa: E402

from slowunfollow import compare, config, engine, rules, stats, store  # noqa: E402
from slowunfollow.safelist import SafeList, suggest  # noqa: E402
from slowunfollow.snapshot import (DELETED_PREFIX, FILE_DATE_RE, LIST_FILES, list_field, load,  # noqa: E402
                              looks_like_export, norm)

USERNAME_RE = re.compile(r"^[a-z0-9._]{1,30}$")
MOJIBAKE_RE = re.compile("[Â-ÃØ-Ù][\u0080-¿]")   # UTF-8 bytes read as Latin-1
INSTAGRAM_LAUNCH = datetime(2010, 10, 6).timestamp()


def discover():
    """Paths of the newest real export (all its parts), or []."""
    env = os.environ.get("SLOWUNFOLLOW_REAL_EXPORT", "")
    if env.lower() == "off":
        return []
    if env:
        return [p for p in env.split(os.pathsep) if p]
    d = os.path.expanduser("~/Downloads")
    if not os.path.isdir(d):
        return []
    groups = {}
    for f in os.listdir(d):
        m = FILE_DATE_RE.search(f)
        if m and f.lower().endswith(".zip"):
            groups.setdefault((m.group(2), norm(m.group(1))), []).append(os.path.join(d, f))
    for key in sorted(groups, reverse=True):
        parts = sorted(groups[key])
        if any(looks_like_export(p) for p in parts):
            return parts
    return []


PATHS = discover()
SKIP = "no real Instagram export found (set SLOWUNFOLLOW_REAL_EXPORT or put one in ~/Downloads)"


def raw_lists(paths):
    """Independent second reader (oracle): usernames per list straight from the JSON, written
    differently from snapshot.entries() so a bug in one doesn't hide in both."""
    out = {fld: set() for fld in LIST_FILES.values()}
    deleted = {}
    href_re = re.compile(r"instagram\.com/(?:_u/)?([^/?#]+)")
    for p in paths:
        with zipfile.ZipFile(p) as z:
            for name in z.namelist():
                fld = list_field(name) if name.lower().endswith(".json") else None
                if not fld:
                    continue
                data = json.loads(z.read(name).decode("utf-8"))
                if isinstance(data, dict) and "label_values" not in data:
                    data = next((v for v in data.values() if isinstance(v, list)), [])
                if isinstance(data, dict):
                    data = [data]
                for item in data:
                    u = None
                    lvs = item.get("label_values") or []
                    for lv in lvs:
                        if lv.get("label") == "Username":
                            u = lv.get("value")
                    if lvs and not u:              # labels in the account's language: URL, Name, Username
                        u = lvs[-1].get("value")
                    for s in item.get("string_list_data") or []:
                        u = s.get("value") or item.get("title") or (
                            (href_re.search(s.get("href") or "") or [None, None])[1])
                    if not u:
                        continue
                    u = u.strip().lstrip("@").lower()
                    if u.startswith(DELETED_PREFIX):
                        deleted[fld] = deleted.get(fld, 0) + 1
                    else:
                        out[fld].add(u)
    return out, deleted


@unittest.skipUnless(PATHS, SKIP)
class RealExportTests(unittest.TestCase):
    longMessage = False      # a failure prints only our message: counts, never the usernames in the sets

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        set_home(cls, cls.tmp.name)
        os.environ["SLOWUNFOLLOW_NO_FSYNC"] = "1"
        t = time.perf_counter()
        cls.snap = load(PATHS)
        cls.load_seconds = time.perf_counter() - t

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    # ---------------------------------------------------------------- reading
    def test_loads_fast_and_knows_the_owner(self):
        s = self.snap
        self.assertLess(self.load_seconds, 30, "export took too long to read")
        self.assertTrue(s.owner, "owner not found")
        m = FILE_DATE_RE.search(os.path.basename(PATHS[0]))
        self.assertEqual(s.owner, norm(m.group(1)), "owner differs from the file name")
        self.assertEqual(s.taken_at, m.group(2))
        self.assertTrue(s.has_lists())

    def test_only_the_part_with_lists_is_needed(self):
        with_lists = [p for p in PATHS if looks_like_export(p)]
        self.assertEqual(len(with_lists), 1, "expected exactly one part with the lists")
        alone = load(with_lists)
        self.assertEqual(set(alone.followers), set(self.snap.followers), "followers differ")
        self.assertEqual(set(alone.following), set(self.snap.following), "following differs")

    def test_every_list_matches_an_independent_reader(self):
        raw, deleted = raw_lists(PATHS)
        for fld in LIST_FILES.values():
            got = set(getattr(self.snap, fld))
            missing, extra = raw[fld] - got, got - raw[fld]
            self.assertFalse(bool(missing or extra),        # bool: the message must not list usernames
                             f"{fld}: {len(missing)} missing, {len(extra)} extra vs. the raw JSON")
        self.assertEqual(deleted, self.snap.deleted)

    def test_usernames_are_valid(self):
        bad = {fld: sum(not USERNAME_RE.match(u) for u in getattr(self.snap, fld)) for fld in LIST_FILES.values()}
        self.assertEqual(sum(bad.values()), 0, f"invalid usernames per list: {bad}")

    def test_timestamps_are_plausible(self):
        end = datetime.strptime(self.snap.taken_at, "%Y-%m-%d").timestamp() + 2 * 86400
        for fld in ("followers", "following", "requests_sent", "close_friends"):
            es = list(getattr(self.snap, fld).values())
            missing = sum(not e.timestamp for e in es)
            wrong = sum(1 for e in es if e.timestamp and not INSTAGRAM_LAUNCH <= e.timestamp <= end)
            self.assertEqual(wrong, 0, f"{fld}: {wrong} timestamps outside 2010..export day")
            self.assertLessEqual(missing, len(es) * 0.01, f"{fld}: {missing} without a timestamp")

    def test_display_names_have_no_mojibake(self):
        names = [e.name for fld in LIST_FILES.values() for e in getattr(self.snap, fld).values() if e.name]
        broken = sum(bool(MOJIBAKE_RE.search(n)) for n in names)
        self.assertEqual(broken, 0, f"{broken} of {len(names)} display names still look double-encoded")

    def test_relations_partition_the_lists(self):
        s = self.snap
        self.assertEqual(len(s.mutuals) + len(s.fans), len(s.followers))
        self.assertEqual(len(s.mutuals) + len(s.not_following_back), len(s.following))
        self.assertFalse(s.fans & s.not_following_back, "fans and not-following-back overlap")

    def test_compact_snapshot_round_trip_is_exact(self):
        back = store.load_snapshot_file(store.save_snapshot(self.snap))
        for fld in LIST_FILES.values():
            a, b = getattr(self.snap, fld), getattr(back, fld)
            self.assertEqual(a.keys(), b.keys(), f"{fld}: usernames differ")
            diff = sum((a[u].timestamp, a[u].name, a[u].fbid) != (b[u].timestamp, b[u].name, b[u].fbid) for u in a)
            self.assertEqual(diff, 0, f"{fld}: {diff} entries changed on the way through the snapshot file")
        self.assertEqual((back.owner, back.taken_at, back.privacy), (self.snap.owner, self.snap.taken_at,
                                                                     self.snap.privacy))
        size = os.path.getsize(store.list_snapshots(self.snap.owner)[-1])
        self.assertLess(size, 5 * 1024 * 1024, "compact snapshot unexpectedly large")

    # ---------------------------------------------------------------- rules
    def check_plan(self, preset, safe=None, **extra):
        s = self.snap
        plan = rules.build_plan(s, dict(preset=preset, **extra), safe)
        acts = plan.actions
        pairs = [(a.kind, a.username) for a in acts]
        self.assertEqual(len(pairs), len(set(pairs)), f"{preset}: duplicate actions")
        by = {k: {a.username for a in acts if a.kind == k} for k in ("unfollow", "remove", "cancel_request")}
        self.assertLessEqual(by["unfollow"], set(s.following), f"{preset}: unfollows someone not followed")
        self.assertLessEqual(by["remove"], set(s.followers), f"{preset}: removes a non-follower")
        self.assertLessEqual(by["cancel_request"], set(s.requests_sent) - set(s.following),
                             f"{preset}: cancels a request that isn't pending")
        everyone = PRESET_EVERYONE[preset]
        if "unfollow" not in everyone:
            self.assertFalse(by["unfollow"] & s.mutuals, f"{preset}: unfollows a mutual")
        if "remove" not in everyone:
            self.assertFalse(by["remove"] & s.mutuals, f"{preset}: removes a mutual")
        touched = by["unfollow"] | by["remove"] | by["cancel_request"]
        self.assertFalse(touched & set(s.close_friends), f"{preset}: touches a close friend")
        self.assertFalse(touched & set(s.favorites), f"{preset}: touches a favorite")
        self.assertFalse(by["remove"] & (set(s.requests_sent) | set(s.requests_sent_recent)),
                         f"{preset}: removes a follower you sent a request to")
        if safe:
            self.assertFalse(touched & safe.all_for(), f"{preset}: touches the safe list")
        # every account in a cleaned direction is either acted on or kept with a reason
        kept = set().union(*plan.kept.values()) if plan.kept else set()
        d = plan.settings["_dirs"]
        if d["unfollow"]:
            self.assertEqual(set(s.following) - by["unfollow"] - kept, set(), f"{preset}: unaccounted follows")
        if d["remove"]:
            self.assertEqual(set(s.followers) - by["remove"] - kept, set(), f"{preset}: unaccounted followers")
        return plan

    def test_every_preset_keeps_its_promises(self):
        for preset in rules.PRESETS:
            with self.subTest(preset=preset):
                self.check_plan(preset)

    def test_safe_list_wins_on_real_data(self):
        targets = sorted({a.username for a in rules.build_plan(self.snap, {"preset": "fresh-start"}).actions})
        safe = SafeList()
        safe.add_many(random.Random(7).sample(targets, min(60, len(targets))))
        for preset in rules.PRESETS:
            with self.subTest(preset=preset):
                self.check_plan(preset, safe)

    def test_filters_on_real_data(self):
        now = time.time()
        p = self.check_plan("keep-mutuals", keep_newer_than_days=90)
        cut = now - 90 * 86400
        recent = sum(1 for a in p.actions
                     if (e := (self.snap.following if a.kind == "unfollow" else self.snap.followers)[a.username])
                     and e.timestamp and e.timestamp > cut)
        self.assertEqual(recent, 0, "acts on follows younger than 90 days")
        p = self.check_plan("keep-mutuals", only_before="2019-01-01")
        self.assertTrue(all(a.since < "2019-01-01" for a in p.actions if a.since))
        p = self.check_plan("keep-mutuals", only_after="2020-01-01")
        self.assertTrue(all(a.since >= "2020-01-01" for a in p.actions if a.since))
        p = self.check_plan("keep-mutuals", limit=50, order="newest")
        self.assertLessEqual(len(p.actions), 50)
        days = [a.since for a in p.actions]
        self.assertEqual(days, sorted(days, reverse=True))
        p = self.check_plan("keep-mutuals", only_bot_like=True)
        self.assertTrue(all(rules.bot_like(a.username) for a in p.actions))

    def test_plan_is_fast(self):
        t = time.perf_counter()
        for preset in rules.PRESETS:
            rules.build_plan(self.snap, {"preset": preset})
        self.assertLess(time.perf_counter() - t, 3)

    # ---------------------------------------------------------------- stats, compare, autocomplete
    def test_report_is_consistent_and_serialisable(self):
        plan = rules.build_plan(self.snap, {"preset": "keep-mutuals"})
        r = stats.report(self.snap, plan)
        json.dumps(r)
        self.assertEqual(sum(r["followers_by_year"].values()),
                         sum(1 for e in self.snap.followers.values() if e.timestamp))
        c = plan.counts()
        self.assertEqual(r["after_cleanup"]["followers"], r["followers"] - c.get("remove", 0))
        self.assertEqual(r["after_cleanup"]["following"], r["following"] - c.get("unfollow", 0))

    def test_compare_with_itself_finds_nothing(self):
        c = compare.compare(self.snap, self.snap)
        for k in ("lost_followers", "new_followers", "stopped_following_back", "started_following_back",
                  "you_unfollowed", "you_followed", "requests_accepted", "requests_gone", "renamed"):
            self.assertFalse(c[k], f"{k}: {len(c[k])} changes between an export and itself")

    def test_compare_finds_exactly_the_changes_made(self):
        old = self.snap
        new = store.from_dict(store.to_dict(old))
        new.taken_at = "2099-01-01"
        counts = {}
        for e in old.followers.values():
            counts[e.timestamp] = counts.get(e.timestamp, 0) + 1
        unique = sorted(u for u, e in old.followers.items() if e.timestamp and counts[e.timestamp] == 1
                        and u not in old.following)
        rng = random.Random(3)
        picked = rng.sample(unique, 30)
        lost, renamed = picked[:25], picked[25:]
        for u in lost:
            del new.followers[u]
        for u in renamed:
            e = new.followers.pop(u)
            e.username = u + "_x9"
            new.followers[e.username] = e
        base = 4_000_000_000
        added = [f"zz_new_follower_{i}" for i in range(10)]
        for i, u in enumerate(added):
            new.followers[u] = type(next(iter(old.followers.values())))(u, base + i)
        c = compare.compare(old, new)
        self.assertEqual(set(c["lost_followers"]), set(lost), "lost followers differ")
        self.assertEqual(set(c["new_followers"]), set(added), "new followers differ")
        self.assertEqual(c["renamed"], {u: u + "_x9" for u in renamed}, "renames differ")
        self.assertEqual(c["net_followers"], len(added) - len(lost))

    def test_autocomplete_is_fast_enough_to_type(self):
        t = time.perf_counter()
        for q in ("a", "an", "ma", "mo", "x", "_", "1", "the", "zz"):
            hits = suggest(self.snap, q)
            self.assertLessEqual(len(hits), 10)
        self.assertLess((time.perf_counter() - t) / 9, 0.25, "autocomplete too slow per keystroke")

    # ---------------------------------------------------------------- CLI and the app's import path
    def test_cli_import_report_plan_csv(self):
        buf = io.StringIO()
        from slowunfollow.__main__ import main
        with redirect_stdout(buf), redirect_stderr(buf):     # its notes name the zip, so the account: keep them out
            main(["import", *PATHS])
            main(["--account", self.snap.owner, "report", "--json"])
        csv_path = os.path.join(self.tmp.name, "plan.csv")
        with redirect_stdout(buf):
            main(["--account", self.snap.owner, "plan", "--preset", "keep-mutuals", "--csv", csv_path])
        with open(csv_path, encoding="utf-8-sig") as fh:
            rows = fh.read().splitlines()[1:]
        expected = rules.build_plan(self.snap, {"preset": "keep-mutuals"},
                                    SafeList(store.safe_list_path(self.snap.owner)),
                                    store.read_names(store.done_path(self.snap.owner)))
        self.assertEqual(len(rows), len(expected.actions))

    def test_app_context_finds_and_imports_the_export(self):
        from slowunfollow.app.context import Context
        if os.environ.get("SLOWUNFOLLOW_REAL_EXPORT"):
            self.skipTest("Downloads scan only applies when the export was auto-discovered")
        home = os.path.join(self.tmp.name, "fresh_home")
        os.environ["SLOWUNFOLLOW_HOME"] = home
        try:
            ctx = Context()
            found = ctx.exports_in_downloads()
            parts = [f for f in found if f[0] in PATHS]
            self.assertEqual(len(parts), 1, "Downloads scan should offer exactly the part with the lists")
            t = time.perf_counter()
            snap, msg = ctx.import_paths([parts[0][0]])
            self.assertIsNotNone(snap, msg)
            self.assertLess(time.perf_counter() - t, 5, "import blocks the window too long")
            self.assertEqual(ctx.account, self.snap.owner, "wrong account")
            self.assertEqual(ctx.exports_in_downloads(), [f for f in found if f[0] not in PATHS],
                             "an imported export is offered again")
        finally:
            os.environ["SLOWUNFOLLOW_HOME"] = self.tmp.name


PRESET_EVERYONE = {name: {k for k in ("unfollow", "remove") if p.get(k) == "everyone"}
                   for name, p in rules.PRESETS.items()}


@unittest.skipUnless(PATHS, SKIP)
class RealEngineSimulation(unittest.TestCase):
    longMessage = False      # a failure prints only our message: counts, never the usernames in the sets

    """The real plan run by the engine for 3 simulated days against a pretend Instagram that holds
    the real lists. Checks the limits, that protected accounts are never touched, and how long the
    whole cleanup would really take."""

    def setUp(self):
        from fake_instagram import Clock, FakeInstagram
        from slowunfollow.notify import SilentNotifier
        self.tmp = tempfile.TemporaryDirectory()
        set_home(self, self.tmp.name)
        os.environ["SLOWUNFOLLOW_NO_FSYNC"] = "1"
        self.snap = load(PATHS)
        self.me = self.snap.owner
        self.clock = Clock(datetime(2026, 1, 5, 7, 0).timestamp())
        s = self.snap
        self.ig = FakeInstagram(self.me, s.followers, s.following, requested=s.requests_sent, clock=self.clock)
        cfg = config.load(self.me)
        cfg["notify"] = {"windows": False, "discord_webhook": ""}
        config.save(self.me, cfg)
        self.SilentNotifier = SilentNotifier

    def tearDown(self):
        self.tmp.cleanup()

    def run_days(self, plan, days):
        engine.write_queue(self.me, plan.actions, self.snap.mutuals, self.snap.taken_at)
        os.utime(store.file_in(self.me, "queue.json"), (self.clock(), self.clock()))
        eng = engine.Engine(self.me, driver=self.ig, clock=self.clock, sleep=self.clock.sleep,
                            rng=random.Random(11), notifier=self.SilentNotifier({}), log=lambda *a: None)
        end = self.clock() + days * 86400
        while self.clock() < end:
            s = eng.step()
            if s is None:
                break
            self.clock.sleep(max(1, min(s, 60)))
        return eng

    def test_three_days_of_the_real_keep_mutuals_plan(self):
        plan = rules.build_plan(self.snap, {"preset": "keep-mutuals"})
        t = time.perf_counter()
        eng = self.run_days(plan, 3)
        wall = time.perf_counter() - t
        clicks = self.ig.clicks
        touched = {u for _, _, u in clicks}
        self.assertFalse(touched & self.snap.mutuals, "touched a mutual")
        self.assertFalse(touched & set(self.snap.close_friends), "touched a close friend")
        self.assertLessEqual(touched, {a.username for a in plan.actions}, "clicked someone not in the plan")
        ts = sorted(t for t, _, _ in clicks)
        worst_hour = max(sum(t <= x < t + 3600 for x in ts) for t in ts)
        self.assertLessEqual(worst_hour, 50)
        self.assertLessEqual(len(clicks), 3 * 200)
        self.assertGreater(len(clicks), 300, "far slower than the daily limits allow")
        per_day = len(clicks) / 3
        left = len(eng.st["queue"])
        print(f"\n  [real plan] {len(plan.actions)} actions; {len(clicks)} done in 3 simulated days "
              f"(~{per_day:.0f}/day, worst hour {worst_hour}); {left} left -> about "
              f"{left / per_day:.0f} more days with the PC on. Simulation took {wall:.1f} s.")


def _full_download():
    if not PATHS:
        return []
    from slowunfollow import activity
    m = FILE_DATE_RE.search(os.path.basename(PATHS[0]))
    if not m:
        return []
    owner = norm(m.group(1))
    return activity.find_full_download(os.path.dirname(PATHS[0]), owner)


FULL = _full_download()


@unittest.skipUnless(FULL, "no full download ('All information') of this account found")
class RealFullDownloadTests(unittest.TestCase):
    longMessage = False      # a failure prints only our message: counts, never the usernames in the sets

    """The rest of a real full download: counts only, never names or text."""

    @classmethod
    def setUpClass(cls):
        from slowunfollow import activity
        t = time.perf_counter()
        cls.act = activity.read(FULL)
        cls.seconds = time.perf_counter() - t
        cls.snap = load(FULL)

    def test_reads_fast_and_finds_every_part(self):
        self.assertLess(self.seconds, 20, f"took {self.seconds:.1f} s")
        for key in ("engagement", "yearly", "security", "media", "chats", "profile"):
            self.assertIn(key, self.act)
        self.assertGreater(len(self.act["engagement"]), 0)
        for kind, ts, uri, part in self.act["media"][:500]:
            self.assertIsNotNone(part)
            self.assertTrue(ts is None or ts > INSTAGRAM_LAUNCH)

    def test_summary_is_small_and_holds_no_message_text(self):
        raw = json.dumps(self.act)
        self.assertLess(len(raw), 8_000_000, f"{len(raw):,} bytes")
        self.assertNotIn('"content"', raw)
        self.assertEqual(self.act["chats"]["messages"], sum(r[5] for r in self.act["threads"]))
        self.assertLessEqual(sum(v[6] for v in self.act["engagement"].values()), self.act["chats"]["messages"])

    def test_chats_open_and_search_fast(self):
        """The biggest chat opens quickly and searching every chat takes seconds, not minutes."""
        from slowunfollow import chats
        ts = chats.threads(self.act)
        if not ts:
            self.skipTest("no chats in this download")
        r = chats.Reader(self.act)
        try:
            t0 = time.perf_counter()
            msgs = r.messages(ts[0])
            open_s = time.perf_counter() - t0
        finally:
            r.close()
        self.assertEqual(len(msgs), ts[0].n)
        self.assertLess(open_s, 3, f"biggest chat ({len(msgs):,} messages) took {open_s:.1f} s")
        self.assertTrue(any(m.me for m in msgs) and any(not m.me for m in msgs), "can't tell who sent what")
        t0 = time.perf_counter()
        found = chats.search_all(self.act, chats.make_filter("a"), limit=50)
        search_s = time.perf_counter() - t0
        self.assertLess(search_s, 30, f"search took {search_s:.1f} s")
        print(f"\n  chats: biggest has {len(msgs):,} messages, opened in {open_s:.2f} s; "
              f"search of {self.act['chats']['messages']:,} messages took {search_s:.1f} s ({len(found)} shown)")

    def test_engagement_usernames_are_valid_and_counts_plausible(self):
        bad = [u for u in self.act["engagement"] if not USERNAME_RE.match(u)]
        self.assertLess(len(bad), len(self.act["engagement"]) * 0.02, f"{len(bad)} odd names")
        for v in self.act["engagement"].values():
            self.assertTrue(all(x >= 0 for x in v))

    def test_media_can_be_read_from_the_zip(self):
        from slowunfollow import memories
        items = memories.items(self.act)
        if not items:
            self.skipTest("no media in this download")
        src = memories.Source(self.act)
        try:
            for m in random.Random(1).sample(items, min(10, len(items))):
                data = src.read(m)
                self.assertTrue(data and len(data) > 100)
        finally:
            src.close()

    def test_engaged_keep_and_checkup_run_on_real_data(self):
        from slowunfollow import insights
        base = rules.build_plan(self.snap, {"preset": "keep-mutuals"})
        kept = rules.build_plan(self.snap, {"preset": "keep-mutuals", "keep_engaged_months": 6}, activity=self.act)
        self.assertLessEqual(len(kept.actions), len(base.actions))
        self.assertEqual(len(base.actions) - len(kept.actions), len(kept.kept.get("you engage with them", [])))
        items = insights.checkup(self.act)
        self.assertGreaterEqual(len(items), 4)
        print(f"\n  full download: {len(self.act['engagement']):,} accounts you engaged with, "
              f"{len(self.act['media']):,} media, {self.seconds:.1f} s; engaging keeps "
              f"{len(base.actions) - len(kept.actions):,} of {len(base.actions):,}")


if __name__ == "__main__":
    unittest.main()
