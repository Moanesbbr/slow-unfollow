"""The full download (activity.py), keeping people you engage with, Year by year, the security
check-up and Memories. Made-up data only."""

import json
import os
import sys
import tempfile
import time
import unittest
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from isolate import set_home  # noqa: E402

import fake_activity  # noqa: E402
from fake_export import make, named  # noqa: E402

from slowunfollow import activity, insights, memories, rules, store  # noqa: E402
from slowunfollow.app.people_data import engagement_text  # noqa: E402
from slowunfollow.snapshot import load  # noqa: E402

DAY = 86400
NOW = time.time()
OLD = int(NOW - 3 * 365 * DAY)
RECENT = int(NOW - 20 * DAY)
PHONE = "Instagram 300.0 Android (33/13; 420dpi; 1080x2400; samsung; SM-S911B; dm1q; qcom; en_US)"
PC = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130"
LINUX = "Mozilla/5.0 (X11; Linux x86_64) Firefox/120"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        set_home(self, os.path.join(self.dir, "home"))
        followers = {"friend": OLD, "liked.fan": OLD, "quiet.fan": OLD, "chat.pal": OLD}
        following = {"friend": OLD, "old.like": OLD, "nofb": OLD, "chat.pal": OLD}
        self.zip = make(named(self.dir, "me.account", "2026-11-20"), followers=followers, following=following)
        fake_activity.add(
            self.zip,
            likes=[("liked.fan", RECENT), ("liked.fan", OLD), ("old.like", OLD)],
            story_likes=[("friend", RECENT)],
            comments=[("nofb", OLD)],
            chats={"chat.pal": [OLD, RECENT, RECENT + 60]},
            logins=[(OLD, PHONE, "203.0.113.1"), (OLD + DAY, PC, "203.0.113.2"), (RECENT, LINUX, "198.51.100.3")],
            password_changes=[OLD], contacts=12,
            media=[("stories", "media/stories/202301/a.png", int(datetime(2023, 1, 5, 12).timestamp())),
                   ("posts_1", "media/posts/202105/b.png", int(datetime(2021, 5, 2, 9).timestamp()))],
            precise_location=True, group=[RECENT, RECENT + 5],
            polls=[("friend", RECENT), ("friend", RECENT - DAY), ("old.like", OLD)],
            saved=[("old.like", RECENT, "A recipe"), ("nofb", OLD, "Trip")], tracked=True)
        self.snap = load([self.zip])
        self.act = activity.read([self.zip])

    def tearDown(self):
        self.tmp.cleanup()


class ReaderTests(Base):
    def test_engagement_counts_and_dates(self):
        e = activity.engagement(self.act, "liked.fan")
        self.assertEqual((e["likes"], e["last_like"]), (2, RECENT))
        self.assertEqual(activity.engagement(self.act, "friend")["story_likes"], 1)
        self.assertEqual(activity.engagement(self.act, "nofb")["comments"], 1)
        chat = activity.engagement(self.act, "chat.pal")
        self.assertEqual((chat["messages"], chat["last_message"]), (3, RECENT + 60))
        self.assertIsNone(activity.engagement(self.act, "friends"))   # group chats aren't a person
        self.assertIsNone(activity.engagement(self.act, "quiet.fan"))
        self.assertEqual(activity.last_engaged(self.act, "chat.pal"), RECENT + 60)

    def test_chat_and_comment_text_is_never_kept(self):
        activity.save("me.account", self.act)
        with open(store.file_in("me.account", "activity.json"), encoding="utf-8") as fh:
            raw = fh.read()
        self.assertNotIn(fake_activity.SECRET, raw)
        self.assertNotIn("a@example.com", raw)                 # contact details: the date only
        self.assertNotIn("b@example.com", raw)
        self.assertEqual(activity.load("me.account")["chats"], {"threads": 2, "messages": 5, "me": "Me Account"})

    def test_yearly_security_profile_media(self):
        y = self.act["yearly"]
        self.assertEqual(sum(y["likes"].values()), 3)
        self.assertEqual(sum(y["messages"].values()), 5)                 # 3 with chat.pal, 2 in the group
        self.assertNotIn("hashtags", self.act)
        sec = self.act["security"]
        self.assertEqual([l[1] for l in sec["logins"]],
                         ["Instagram app · Android (samsung)", "Browser · Windows PC", "Browser · Linux"])
        self.assertEqual((len(sec["two_factor"]), sec["contacts_synced"]), (1, 12))
        self.assertTrue(sec["precise_location"])
        self.assertEqual(sum(sec["advertisers"].values()), 3)
        prof = self.act["profile"]
        self.assertEqual(prof["created"], 1_400_000_000)
        self.assertEqual(prof["changes"][0][1:], ["Username", "old.name", "new.name"])
        self.assertEqual(prof["changes"][1][1:], ["Email", "", ""])
        self.assertEqual([(m[0], m[3]) for m in self.act["media"]], [("post", 0), ("story", 0)])

    def test_has_activity_and_finding_the_download(self):
        quick = make(named(self.dir, "me.account", "2026-11-25"), followers={"a": OLD})
        self.assertTrue(activity.has_activity([self.zip]))
        self.assertFalse(activity.has_activity([quick]))
        make(named(self.dir, "someone.else", "2026-11-26"), followers={"a": OLD})
        self.assertEqual(activity.find_full_download(self.dir, "me.account"), [self.zip])
        self.assertEqual(activity.find_full_download(self.dir, "someone.else"), [])


class ChatTests(Base):
    def test_index_reader_filters_and_search(self):
        from slowunfollow import chats
        ts = chats.threads(self.act)
        self.assertEqual([t.handle for t in ts], ["chat.pal", "friends"])
        self.assertEqual([t.handle for t in chats.threads(self.act, groups=False)], ["chat.pal"])
        t = chats.find(self.act, "Chat.Pal")
        self.assertEqual((t.n, t.people, t.first, t.last), (3, 2, OLD, RECENT + 60))
        self.assertEqual(t.title, "Chat.Pal Zoë")                    # Meta's broken encoding fixed
        r = chats.Reader(self.act)
        msgs = r.messages(t)
        self.assertEqual([m.ts for m in msgs], [OLD, RECENT, RECENT + 60])     # oldest first
        self.assertEqual([m.kind for m in msgs], ["photo", "link", "text"])
        self.assertEqual([m.me for m in msgs], [False, True, False])
        self.assertEqual(msgs[2].text, fake_activity.SECRET)           # read from the zip when asked
        self.assertEqual(msgs[1].link, "https://example.com/x")
        from slowunfollow import memories
        photo = {"uri": msgs[0].uris[0], "part": None}
        self.assertEqual(memories.Source(self.act).read(photo), fake_activity.PNG)
        r.close()
        f = chats.make_filter
        self.assertEqual(len([m for m in msgs if f("MUST never")(m)]), 1)        # any case, every word
        self.assertEqual(len([m for m in msgs if f("never", who="me")(m)]), 0)
        self.assertEqual(len([m for m in msgs if f(kind="photo")(m)]), 1)
        self.assertEqual(len([m for m in msgs if f("example.com")(m)]), 1)        # links are searched too
        y = datetime.fromtimestamp(OLD).year
        self.assertEqual(len([m for m in msgs if f(start=datetime(y, 1, 1).timestamp(),
                                                 end=datetime(y + 1, 1, 1).timestamp())(m)]), 1)
        self.assertFalse(f().active)
        found = chats.search_all(self.act, f("hello"))
        self.assertEqual([(t.handle, m.text) for t, m in found], [("friends", "group hello")] * 2)
        self.assertEqual(len(chats.search_all(self.act, f("hello"), limit=1)), 1)

    def test_top_people_per_year(self):
        y = str(datetime.fromtimestamp(RECENT).year)
        self.assertEqual(insights.top_for_year(self.act, "messages", int(y)), [("chat.pal", 2)])
        self.assertEqual(insights.top_for_year(self.act, "likes", int(y)), [("liked.fan", 1)])
        self.assertEqual(insights.top_for_year(self.act, "messages", None), [("chat.pal", 3)])
        self.assertEqual(insights.top_for_year(self.act, "likes", 1990), [])
        line = insights.engagement_line(self.act, "liked.fan", "likes", 1, int(y))
        self.assertTrue(line.startswith(f"liked 1 post in {y}"), line)

    def test_old_summaries_ask_to_read_again(self):
        old = dict(self.act, format=1)
        activity.save("me.account", old)
        self.assertIsNone(activity.load("me.account"))
        self.assertEqual(activity.stale_sources("me.account"), [self.zip])
        activity.save("me.account", self.act)
        self.assertEqual(activity.stale_sources("me.account"), [])


class MoreFromTheDownloadTests(Base):
    def test_story_stickers_count_as_engagement(self):
        e = activity.engagement(self.act, "friend")
        self.assertEqual((e["stickers"], e["last_sticker"]), (2, RECENT))
        self.assertEqual(sum(self.act["yearly"]["stickers"].values()), 3)
        y = datetime.fromtimestamp(RECENT).year
        self.assertEqual(insights.top_for_year(self.act, "stickers", y), [("friend", 2)])
        self.assertIn("2 polls answered", engagement_text(self.act, "friend"))
        # a poll 3 years ago doesn't keep old.like
        plan = rules.build_plan(self.snap, {"preset": "keep-mutuals", "keep_engaged_months": 6}, activity=self.act)
        self.assertIn("old.like", {a.username for a in plan.actions})
        # summaries from before (8 numbers per person) still read
        old = {"engagement": {"x": [1, 2, 0, 0, 0, 0, 0, 0]}}
        self.assertEqual(activity.engagement(old, "x")["stickers"], 0)
        self.assertEqual(activity.last_engaged(old, "x"), 2)

    def test_saved_posts(self):
        self.assertEqual([(s[1], s[3]) for s in self.act["saved"]], [("old.like", "A recipe"), ("nofb", "Trip")])
        self.assertTrue(all(s[2].startswith("https://") for s in self.act["saved"]))

    def test_what_instagram_tracks(self):
        t = self.act["tracked"]
        self.assertEqual(t["suggested"][0], 5)
        self.assertEqual(t["ads_viewed"][3], [["brand.one", 3]] if isinstance(t["ads_viewed"][3][0], list)
                         else [("brand.one", 3)])
        self.assertEqual([n for n, _ in t["links"][3]], ["example.com"])
        rows = {r["key"]: r for r in insights.tracked(self.act)}
        self.assertIn("5 suggested profiles", rows["suggested"]["title"])
        self.assertIn("brand.one", rows["ads_viewed"]["text"])
        self.assertIn("example.com", rows["links"]["text"])
        self.assertEqual(insights.tracked({}), [])

    def test_lost_touch(self):
        chat = self.act["threads"][0]
        self.assertEqual(insights.lost_touch(self.act, min_messages=3), [])          # talked 20 days ago
        later = RECENT + 400 * DAY
        self.assertEqual(insights.lost_touch(self.act, now=later, min_messages=3), [("chat.pal", 3, chat[7])])
        self.assertEqual(insights.lost_touch(self.act, now=later, min_messages=50), [])   # too few to count
        self.assertNotIn("friends", [u for u, *_ in insights.lost_touch(self.act, now=later, min_messages=1)])


class EngagedKeepTests(Base):
    def test_keeps_people_you_engaged_with_recently(self):
        plan = rules.build_plan(self.snap, {"preset": "keep-mutuals", "keep_engaged_months": 6},
                                activity=self.act)
        goes = {a.username for a in plan.actions}
        self.assertNotIn("liked.fan", goes)                    # liked 20 days ago
        self.assertIn("quiet.fan", goes)
        self.assertIn("old.like", goes)                        # only liked 3 years ago
        self.assertIn("liked.fan", plan.kept["you engage with them"])
        without = {a.username for a in rules.build_plan(self.snap, {"preset": "keep-mutuals"}, activity=self.act).actions}
        self.assertIn("liked.fan", without)                    # off by default
        no_download = {a.username for a in rules.build_plan(self.snap, {"preset": "keep-mutuals",
                                                                       "keep_engaged_months": 6}).actions}
        self.assertIn("liked.fan", no_download)                # nothing to go on: nobody kept for it

    def test_row_line(self):
        self.assertRegex(engagement_text(self.act, "liked.fan"), r"^You: liked 2 posts · last \w{3} \d{4}$")
        self.assertIn("3 messages", engagement_text(self.act, "chat.pal"))
        self.assertEqual(engagement_text(self.act, "quiet.fan"), "")
        self.assertEqual(engagement_text(None, "liked.fan"), "")


class InsightsTests(Base):
    def test_year_by_year(self):
        data = insights.yearly(self.snap, self.act)
        y_old = datetime.fromtimestamp(OLD).year
        self.assertEqual(data["followers"][y_old], 4)
        card = {k: (n, ch) for k, _, n, ch in insights.year_card(data, None)}
        self.assertEqual(card["likes"][0], 3)
        self.assertIn(y_old, insights.years(data))
        self.assertEqual(insights.top_people(self.act, 1), [("chat.pal", 3)])
        events = [t for _, t in insights.profile_events(self.act)]
        self.assertEqual(events[0], "You joined Instagram")
        self.assertIn("Changed your username: old.name → new.name", events)
        self.assertIn("Changed your email", events)            # never the address itself
        only_snapshot = insights.yearly(self.snap, None)
        self.assertEqual(set(only_snapshot), {"followers", "following"})

    def test_checkup(self):
        items = {i["key"]: i for i in insights.checkup(self.act, now=NOW)}
        self.assertEqual(items["two_factor"]["tone"], "good")
        self.assertEqual(items["password"]["tone"], "warn")          # 3 years old
        self.assertEqual(items["logins"]["tone"], "warn")            # Linux is new
        self.assertIn("Browser · Linux", items["logins"]["text"])
        self.assertEqual(items["contacts"]["tone"], "warn")
        self.assertEqual(items["location"]["tone"], "warn")
        tones = [i["tone"] for i in insights.checkup(self.act, now=NOW)]
        self.assertEqual(tones, sorted(tones, key=["warn", "info", "good"].index))
        for i in items.values():
            self.assertTrue(i["url"].startswith("https://"))
        devs = insights.devices(self.act)
        self.assertEqual(len(devs), 3)
        self.assertEqual(insights.download_date(self.act), "2026-11-20")
        no_2fa = dict(self.act, security=dict(self.act["security"], two_factor=[]))
        self.assertEqual({i["key"]: i for i in insights.checkup(no_2fa)}["two_factor"]["tone"], "warn")


class MemoriesTests(Base):
    def test_pick_on_this_day_and_save(self):
        items = memories.items(self.act)
        self.assertEqual(len(items), 2)
        self.assertEqual(len(memories.pick(items, 2023)), 1)
        self.assertEqual(len(memories.pick(items, kind="post")), 1)
        self.assertEqual(len(memories.on_this_day(items, datetime(2026, 1, 5))), 1)
        self.assertEqual(len(memories.on_this_day(items, datetime(2026, 1, 8))), 0)
        self.assertEqual(len(memories.on_this_day(items, datetime(2026, 1, 8), days=3)), 1)
        src = memories.Source(self.act)
        self.assertFalse(src.missing())
        self.assertEqual(src.read(items[0]), fake_activity.PNG)
        out = os.path.join(self.dir, "saved")
        self.assertEqual(src.save_all(items, out), (2, 0, 0))
        self.assertTrue(os.path.exists(os.path.join(out, "2023", "2023-01-05 1200 story.png")))
        self.assertEqual(src.save_all(items, out), (0, 2, 0))       # a second run copies nothing again
        src.close()
        gone = memories.Source(dict(self.act, sources=[os.path.join(self.dir, "moved.zip")]))
        self.assertTrue(gone.missing())
        self.assertIsNone(gone.read(items[0]))


if __name__ == "__main__":
    unittest.main()
