"""Tests for the read-only part of SlowUnfollow. Run:  python -m unittest discover -s tests"""

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from isolate import set_home  # noqa: E402

from fake_export import DAY, T0, lv, make, named  # noqa: E402

from slowunfollow import compare, rules, stats, store  # noqa: E402
from slowunfollow.__main__ import main  # noqa: E402
from slowunfollow.safelist import SafeList, suggest  # noqa: E402
from slowunfollow.snapshot import LIST_FILES, load, looks_like_export  # noqa: E402

FOLLOWERS = {"anna": T0, "bob": T0 + DAY, "fan1": T0 + 2 * DAY, "fan2": T0 + 3 * DAY,
             "requested_fan": T0 + 4 * DAY, "user83920193": T0 + 5 * DAY, "cf_fan": T0 + 6 * DAY,
             "__deleted__xyz": T0}
FOLLOWING = {"anna": T0, "bob": T0, "star": T0 - 400 * DAY, "nofb": T0 + 10 * DAY, "newbie": T0 + 200 * DAY,
             "work.page": T0 + DAY}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        set_home(self, os.path.join(self.dir, "home"))

    def tearDown(self):
        self.tmp.cleanup()

    def export(self, date="2023-12-01", **kw):
        args = dict(owner="me.account", followers=FOLLOWERS, following=FOLLOWING,
                    close_friends=lv("cf_fan"), requests_sent=lv("requested_fan", "pending1"),
                    favorites=lv("bob"))
        args.update(kw)
        return make(named(self.dir, "me.account", date), **args)


class SnapshotTests(Base):
    def test_reads_both_shapes_and_owner(self):
        s = load(self.export())
        self.assertEqual(s.owner, "me.account")
        self.assertEqual(s.taken_at, "2023-12-01")
        self.assertEqual(set(s.following), set(FOLLOWING))
        self.assertNotIn("__deleted__xyz", s.followers)
        self.assertEqual(s.deleted, {"followers": 1})
        self.assertEqual(s.mutuals, {"anna", "bob"})
        self.assertEqual(s.requests_sent["pending1"].fbid, "id_pending1")
        self.assertEqual(set(s.favorites), {"bob"})            # single-dict file shape
        self.assertFalse(s.is_private)

    def test_translated_labels(self):
        """Meta translates label_values labels into the account's language: a French account's pending
        requests read 0 when only "Username" was looked for."""
        from slowunfollow.snapshot import entries
        fr = [{"timestamp": T0, "fbid": "id_x", "label_values": [
            {"label": "URL", "value": ""}, {"label": "Nom", "value": "Lea"},
            {"label": "Nom d'utilisateur", "value": "pending.fr"}]},
            {"timestamp": T0, "label_values": [{"label": "Lien", "value": "https://www.instagram.com/linked_one"},
                                               {"label": "Nom", "value": "Two Words"},
                                               {"label": "Nom d'utilisateur", "value": "linked_one"}]},
            {"timestamp": T0, "label_values": [{"label": "A", "value": ""}, {"label": "B", "value": "Not A User"}]}]
        got = {e.username: e for e in entries(fr)}
        self.assertEqual(set(got), {"pending.fr", "linked_one"})
        self.assertEqual(got["pending.fr"].name, "Lea")
        self.assertEqual(got["linked_one"].name, "Two Words")
        self.assertEqual(got["pending.fr"].fbid, "id_x")

    def test_french_download_reads_like_the_english_one(self):
        """A friend's French download showed 0 sent requests: Meta translates the labels ("Nom de
        profil" for Username). The same account in French must read exactly like in English."""
        lists = dict(close_friends=lv("cf_fan", "anna"), requests_sent=lv("requested_fan", "pending1"),
                     requests_received=lv("asks.me"), favorites=lv("bob", "star"))
        lists["requests_sent"]["pending1"] = (T0, "Élodie Café", "id_pending1")
        for private in (False, True):
            en = load(make(named(self.dir, "me.account", "2023-12-01"), private=private, **lists,
                           followers=FOLLOWERS, following=FOLLOWING))
            fr = load(make(named(self.dir, "me.account", "2023-12-02"), private=private, lang="fr", **lists,
                           followers=FOLLOWERS, following=FOLLOWING))
            for fld in LIST_FILES.values():
                self.assertEqual({u: (e.timestamp, e.name, e.fbid) for u, e in getattr(fr, fld).items()},
                                 {u: (e.timestamp, e.name, e.fbid) for u, e in getattr(en, fld).items()}, fld)
            self.assertEqual(len(fr.requests_sent), 2)
            self.assertEqual(fr.requests_sent["pending1"].name, "Élodie Café")
            self.assertEqual(fr.privacy, en.privacy)
            self.assertEqual(len(fr.privacy), 3)
            self.assertEqual(fr.is_private, private)
            self.assertEqual((fr.owner, fr.deleted), (en.owner, en.deleted))

    def test_translated_privacy_owner_and_comments(self):
        """Titles and keys are in the account's language too (a French download: "Passé en privé")."""
        from slowunfollow.activity import _owner, _sm
        from slowunfollow.snapshot import privacy_kind
        self.assertEqual([privacy_kind(t) for t in ("Switched to Private", "Passé en privé", "PassÃ© en public",
                                                    "Zu öffentlich gewechselt", "Cambió a privada", "Something")],
                         ["private", "private", "public", "public", "private", ""])
        triple = [{"label": "URL", "value": ""}, {"label": "Nom", "value": "Some Name"},
                  {"label": "Nom de profil", "value": "post.owner"}]
        liked = {"label_values": [{"label": "URL", "value": "x"}, {"dict": [], "title": "Hashtags"},
                                  {"dict": [{"dict": triple, "title": ""}], "title": "Propriétaire"},
                                  {"dict": [{"dict": [dict(i) for i in triple[:2]] + [
                                      {"label": "Nom de profil", "value": "brand.partner"}], "title": ""}],
                                   "title": "Partenaire de marque"}]}
        self.assertEqual(_owner(liked), "post.owner")
        self.assertIsNone(_owner({"label_values": [{"dict": [], "title": "Hashtags"}]}))
        sm = {"Commentaire": {"value": "nice"}, "Propriétaire du contenu": {"value": "post.owner"},
              "Heure": {"timestamp": T0}}
        self.assertEqual((_sm(sm, "Media Owner", 1), _sm(sm, "Time", -1, "timestamp")), ("post.owner", T0))

    def test_multi_part_and_split_followers(self):
        media = os.path.join(self.dir, "part1.zip")
        main_part = self.export(split_followers=True, media_only_part=media)
        self.assertFalse(looks_like_export(media))
        self.assertTrue(looks_like_export(main_part))
        s = load([media, main_part])
        self.assertEqual(len(s.followers), len(FOLLOWERS) - 1)

    def test_folder_export(self):
        import zipfile
        z = self.export()
        folder = os.path.join(self.dir, "unzipped")
        zipfile.ZipFile(z).extractall(folder)
        self.assertEqual(set(load(folder).followers), set(load(z).followers))


class RulesTests(Base):
    def plan(self, safe=None, **settings):
        return rules.build_plan(load(self.export()), settings, safe, now=T0 + 220 * DAY)

    def kinds(self, plan):
        return {(a.kind, a.username) for a in plan.actions}

    def test_keep_mutuals_default(self):
        p = self.plan()
        self.assertEqual(self.kinds(p), {
            ("unfollow", "star"), ("unfollow", "nofb"), ("unfollow", "newbie"), ("unfollow", "work.page"),
            ("remove", "fan1"), ("remove", "fan2"), ("remove", "user83920193")})
        self.assertIn("cf_fan", p.kept["close friend"])
        self.assertIn("requested_fan", p.kept["you sent them a follow request"])
        self.assertEqual(p.actions[0].username, "star")         # oldest first

    def test_safe_list_wins_everywhere(self):
        safe = SafeList()
        safe.add("@Work.Page", tags=["work"])
        safe.add("fan1", feature="remove")
        p = self.plan(safe)
        names = {a.username for a in p.actions}
        self.assertNotIn("work.page", names)
        self.assertNotIn("fan1", names)
        p2 = self.plan(safe, preset="fresh-start")
        self.assertNotIn("work.page", {a.username for a in p2.actions})

    def test_filters(self):
        p = self.plan(keep_newer_than_days=30)
        self.assertIn("newbie", p.kept["newer than 30 days"])
        p = self.plan(only_bot_like=True)
        self.assertEqual({a.username for a in p.actions}, {"user83920193"})
        p = self.plan(keep_keywords=["page"])
        self.assertIn("work.page", p.kept["keyword"])
        p = self.plan(only_before="2023-11-15")
        self.assertEqual({a.username for a in p.actions}, {"star"})
        p = self.plan(limit=2, order="newest")
        self.assertEqual([a.username for a in p.actions], ["newbie", "nofb"])
        p = self.plan(keep_verified=True, keep_min_followers=5000, keep_famous_applies_to=["remove"])
        for a in p.actions:
            self.assertEqual(a.live_checks, ["not_verified", "followers<5000"] if a.kind == "remove" else [])

    def test_presets(self):
        self.assertEqual({a.kind for a in self.plan(preset="remove-fans").actions}, {"remove"})
        fresh = self.plan(preset="fresh-start")
        self.assertIn(("unfollow", "anna"), self.kinds(fresh))
        self.assertIn(("remove", "anna"), self.kinds(fresh))
        cancel = self.plan(preset="cancel-requests")
        self.assertEqual(self.kinds(cancel), {("cancel_request", "requested_fan"), ("cancel_request", "pending1")})
        with self.assertRaises(ValueError):
            self.plan(preset="nope")

    def test_years_and_follow_waves(self):
        p = self.plan(only_years=["2023"])
        self.assertTrue(p.actions)
        self.assertTrue(all(a.since.startswith("2023") for a in p.actions))
        wave = {f"wave{i}": T0 + 3 * DAY + i for i in range(30)}
        calm = {f"calm{i}": T0 + i * 9 * DAY for i in range(1, 10)}
        snap = load(self.export(followers={**wave, **calm}, following={}))
        p = rules.build_plan(snap, {"preset": "remove-fans", "only_waves": True}, now=T0 + 400 * DAY)
        self.assertEqual({a.username for a in p.actions}, set(wave))
        self.assertTrue(set(calm) <= set(p.kept["not from a follow wave"]))

    def test_done_is_never_repeated(self):
        p = rules.build_plan(load(self.export()), {}, None, done={"FAN1", "star"})
        self.assertNotIn("fan1", {a.username for a in p.actions})
        self.assertEqual(set(p.kept["already done"]), {"fan1", "star"})


class StatsTests(Base):
    def test_report(self):
        s = load(self.export())
        r = stats.report(s, rules.build_plan(s))
        self.assertEqual((r["followers"], r["following"], r["mutuals"]), (7, 6, 2))
        self.assertEqual(r["fans"], 5)
        self.assertEqual(r["not_following_back"], 4)
        self.assertEqual(r["close_friends_not_following_back"], [])
        self.assertEqual(r["after_cleanup"], {"followers": 4, "following": 2, "requests_sent_pending": 2})

    def test_bursts(self):
        many = {f"wave{i}": T0 + i for i in range(30)}
        many.update({f"calm{i}": T0 + i * DAY * 3 for i in range(1, 10)})
        r = stats.report(load(self.export(followers=many)))
        self.assertEqual(r["follow_bursts"][0]["new_followers"], 30)


class CompareTests(Base):
    def test_changes_and_renames(self):
        old = load(self.export("2023-12-01"))
        new_followers = {k: v for k, v in FOLLOWERS.items() if k not in ("fan2", "anna")}
        new_followers["bob_renamed"] = new_followers.pop("bob")       # same follow time = rename
        new_followers["nofb"] = T0 + 100 * DAY                          # started following back
        new_followers["fan1"] = FOLLOWERS["fan1"]
        new_following = dict(FOLLOWING)
        new_following["bob_renamed"] = new_following.pop("bob")
        del new_following["newbie"]
        new_following["requested_fan"] = T0 + 50 * DAY                  # request accepted
        new = load(self.export("2023-12-15", followers=new_followers, following=new_following,
                               requests_sent=lv("pending1")))
        c = compare.compare(new, old, removed={"fan1"})                 # order doesn't matter
        self.assertEqual((c["from"], c["to"], c["days"]), ("2023-12-01", "2023-12-15", 14))
        self.assertEqual(c["renamed"], {"bob": "bob_renamed"})
        self.assertEqual(c["lost_followers"], ["anna", "fan2"])
        self.assertEqual(c["stopped_following_back"], ["anna"])
        self.assertEqual(c["started_following_back"], ["nofb"])
        self.assertEqual(c["you_unfollowed"], ["newbie"])
        self.assertEqual(c["requests_accepted"], ["requested_fan"])
        self.assertEqual(c["came_back"], ["fan1"])
        self.assertIn("fan2", c["quick_unfollowers"])                   # followed 2023-11-17, < 30 days before
        self.assertNotIn("bob", c["lost_followers"])


class StoreAndCliTests(Base):
    def test_snapshot_round_trip(self):
        s = load(self.export())
        back = store.load_snapshot_file(store.save_snapshot(s))
        self.assertEqual(set(back.followers), set(s.followers))
        self.assertEqual(back.requests_sent["pending1"].fbid, "id_pending1")
        self.assertEqual(back.followers["anna"].timestamp, T0)
        self.assertEqual(back.privacy, s.privacy)

    def run_cli(self, *argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            main(list(argv))
        return buf.getvalue()

    def test_cli_flow(self):
        self.run_cli("import", self.export("2023-12-01"))
        self.run_cli("import", self.export("2023-12-15", followers={"anna": T0, "bob": T0 + DAY}))
        self.assertIn("mutuals", self.run_cli("report"))
        out = self.run_cli("compare")
        self.assertIn("stopped following you (5)", out)
        self.run_cli("safe", "add", "star", "--tag", "idol")
        self.assertIn("@star  [idol]", self.run_cli("safe", "list"))
        out = self.run_cli("plan", "--show", "50")
        self.assertNotIn("@star ", out)
        self.assertIn("mutual", self.run_cli("safe", "suggest", "an"))
        csv_path = os.path.join(self.dir, "plan.csv")
        self.run_cli("plan", "--csv", csv_path)
        with open(csv_path, encoding="utf-8-sig") as fh:
            self.assertTrue(fh.readline().startswith("action,username"))


class SuggestTests(Base):
    def test_ranking(self):
        s = load(self.export())
        hits = suggest(s, "b")
        self.assertEqual(hits[0][0], "bob")              # prefix match, mutual
        self.assertEqual(hits[0][1], "mutual")
        self.assertIn("pending1", [h[0] for h in suggest(s, "Pending1")])   # display name / any case


class EncodingAndQueueTests(Base):
    def test_meta_mojibake_is_fixed(self):
        from slowunfollow.snapshot import fix_text
        broken = "Rawaaí Ben".encode("utf-8").decode("latin-1")      # how Meta writes "Rawaaí Ben"
        self.assertEqual(fix_text(broken), "Rawaaí Ben")
        self.assertEqual(fix_text("café"), "café")                 # real Latin-1 text is left alone
        arabic = "منار".encode("utf-8").decode("latin-1")
        self.assertEqual(fix_text(arabic), "منار")

    def test_name_ending_in_a0_byte_survives(self):
        """'à' is C3 A0 in UTF-8; in Meta's mojibake the A0 reads as a no-break space, which a
        strip() before decoding used to eat (found on a real export: 17 of 1985 names)."""
        for name in ("Voilà", "Voilà ", "أ ؠ"):
            broken = name.encode("utf-8").decode("latin-1")
            node = [{"timestamp": 1, "fbid": "1", "label_values": [
                {"label": "Name", "value": broken}, {"label": "Username", "value": "x"}]}]
            from slowunfollow.snapshot import entries
            self.assertEqual(next(entries(node)).name, name.strip())

    def test_queue_kinds_dont_overwrite_each_other(self):
        from slowunfollow import engine
        a = {"u": "a", "kind": "remove"}
        b = {"u": "b", "kind": "cancel_request"}
        engine.write_queue("me.account", [a], {"m"})
        engine.write_queue("me.account", [b], set(), replace_kinds={"cancel_request"})
        self.assertEqual([i["u"] for i in engine.read_queue("me.account")], ["a", "b"])
        engine.write_queue("me.account", [{"u": "c", "kind": "remove"}], {"m"}, replace_kinds={"remove"})
        self.assertEqual([i["u"] for i in engine.read_queue("me.account")], ["b", "c"])


if __name__ == "__main__":
    unittest.main()
