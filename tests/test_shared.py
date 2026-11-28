"""Pieces several pages share: reading single files from the download's parts, the queue item form,
the cached done list, the list models, plain labels for other people's text, which chat links may
be opened, plural words, logging errors the app keeps going after, odd files in a download.
Made-up data only."""

import json
import logging
import os
import sys
import tempfile
import time
import unittest
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QPA_FONTDIR", "C:/Windows/Fonts")

from fake_export import make, named  # noqa: E402

from slowunfollow import activity, chats, crashlog, memories, rules, store  # noqa: E402
from slowunfollow.words import plural  # noqa: E402


def _zip(path, files):
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)
    return path


class Temp(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.old_home = os.environ.get("SLOWUNFOLLOW_HOME")
        os.environ["SLOWUNFOLLOW_HOME"] = os.path.join(self.dir, "home")
        os.environ["SLOWUNFOLLOW_NO_FSYNC"] = "1"

    def tearDown(self):
        if self.old_home is None:
            os.environ.pop("SLOWUNFOLLOW_HOME", None)
        else:
            os.environ["SLOWUNFOLLOW_HOME"] = self.old_home
        self.tmp.cleanup()


class PartReaderTests(Temp):
    def test_reads_from_zips_and_folders_and_fails_loudly_otherwise(self):
        z = _zip(os.path.join(self.dir, "a.zip"), {"x/one.txt": b"from the zip"})
        folder = os.path.join(self.dir, "unzipped")
        os.makedirs(os.path.join(folder, "x"))
        with open(os.path.join(folder, "x", "two.txt"), "wb") as fh:
            fh.write(b"from the folder")
        r = activity.PartReader({"sources": [z, folder]})
        try:
            self.assertFalse(r.missing())
            self.assertEqual(r.read_bytes("x/one.txt", 0), b"from the zip")
            self.assertEqual(r.read_bytes("x/two.txt", 1), b"from the folder")
            self.assertIs(r.zip_part(0), r.zip_part(0))              # each zip is opened once
            with self.assertRaises(KeyError):
                r.read_bytes("x/two.txt", 0)                          # not in that zip
            with self.assertRaises(OSError):
                r.read_bytes("x/one.txt", 1)                          # not in that folder
            with self.assertRaises(IndexError):
                r.read_bytes("x/one.txt", 5)
            with self.assertRaises(TypeError):
                r.read_bytes("x/one.txt", None)
        finally:
            r.close()
        self.assertEqual(r.read_bytes("x/one.txt", 0), b"from the zip")   # opens again after close
        r.close()

    def test_missing_when_moved_or_never_read(self):
        self.assertTrue(activity.PartReader(None).missing())
        self.assertTrue(activity.PartReader({"sources": []}).missing())
        self.assertTrue(activity.PartReader({"sources": [os.path.join(self.dir, "gone.zip")]}).missing())

    def test_media_in_another_part_is_still_found_read_and_copied(self):
        a = _zip(os.path.join(self.dir, "a.zip"), {"other.txt": b"-"})
        b = _zip(os.path.join(self.dir, "b.zip"), {"media/p.jpg": b"\xff\xd8" + b"j" * 200})
        src = memories.Source({"sources": [a, b]})
        try:
            m = {"uri": "media/p.jpg", "part": 0, "ts": 0, "kind": "post"}   # the index says part 0: wrong
            self.assertEqual(src.read(m)[:2], b"\xff\xd8")
            self.assertEqual(src.size(m), -1)                                # size only looks where it's told
            dest = os.path.join(self.dir, "out.jpg")
            src.copy(m, dest)
            with open(dest, "rb") as fh:
                self.assertEqual(len(fh.read()), 202)
            self.assertIsNone(src.read({"uri": "media/none.jpg", "part": 1}))
            with self.assertRaises(OSError):
                src.copy({"uri": "media/none.jpg", "part": 1}, os.path.join(self.dir, "none.jpg"))
            self.assertFalse(os.path.exists(os.path.join(self.dir, "none.jpg")))
        finally:
            src.close()

    def test_chat_reader_skips_parts_it_cannot_read(self):
        r = chats.Reader({"sources": [os.path.join(self.dir, "gone.zip")], "chats": {"me": "Me"}})
        t = chats.Thread("k", "inbox", "pal", "", 2, 1, 0, 0, [["m/message_1.json", 0], ["m/x.json", None]])
        self.assertEqual(r.messages(t), [])
        self.assertEqual(r.me, "Me")
        r.close()


class WebLinkTests(unittest.TestCase):
    def test_only_web_pages_are_opened_from_chats(self):
        for ok in ("https://example.com/a", "http://example.com", "HTTPS://EXAMPLE.COM", " https://x.org"):
            self.assertTrue(chats.is_web_link(ok), ok)
        for bad in ("file:///C:/Windows/System32/calc.exe", "file://server/share/x.exe", r"\\server\share\x.exe",
                    "javascript:alert(1)", "ms-settings:privacy", "search-ms:query=x", "mailto:a@b.c",
                    "www.example.com", "httpsx://evil", "", None, 42):
            self.assertFalse(chats.is_web_link(bad), bad)


class QueueItemTests(unittest.TestCase):
    def test_from_item_undoes_to_item(self):
        a = rules.Action("remove", "some.one", since="2019-04-01", reason="you don't follow them",
                         live_checks=["not_verified", "followers<5000"], even_mutual=True)
        self.assertEqual(rules.Action.from_item(a.to_item()), a)

    def test_from_item_fills_what_older_items_lack(self):
        a = rules.Action.from_item({"u": "x", "kind": "unfollow", "live": None})
        self.assertEqual(a, rules.Action("unfollow", "x"))
        self.assertEqual(a.live_checks, [])

    def test_request_items_match_what_the_page_used_to_write(self):
        self.assertEqual(rules.Action("cancel_request", "x", reason="chosen on Requests").to_item(),
                         {"u": "x", "kind": "cancel_request", "since": "", "reason": "chosen on Requests",
                          "live": [], "even_mutual": False, "tries": 0})


class EngagementTests(unittest.TestCase):
    def test_bump_counts_and_keeps_the_latest_date(self):
        from collections import defaultdict
        eng = defaultdict(lambda: [0] * len(activity.ENG_FIELDS))
        activity._bump(eng, "u", "likes", 200)
        activity._bump(eng, "u", "likes", 100)                    # older: the last date stays
        activity._bump(eng, "u", "likes", None)                   # no date: counted, date unchanged
        activity._bump(eng, "u", "messages", 300, n=40)
        e = activity.engagement({"engagement": dict(eng)}, "u")
        self.assertEqual((e["likes"], e["last_like"], e["messages"], e["last_message"]), (3, 200, 40, 300))
        self.assertEqual(activity.last_engaged({"engagement": dict(eng)}, "u"), 300)
        self.assertEqual(activity.last_engaged({"engagement": dict(eng)}, "nobody"), 0)

    def test_engaged_keep_does_nothing_without_a_full_download(self):
        snap = _snap(self)
        base = rules.build_plan(snap, {"preset": "keep-mutuals"})
        kept = rules.build_plan(snap, {"preset": "keep-mutuals", "keep_engaged_months": 6}, activity=None)
        self.assertEqual(base.actions, kept.actions)
        self.assertNotIn("you engage with them", kept.kept)


def _snap(test):
    from slowunfollow.snapshot import load
    d = tempfile.mkdtemp()
    test.addCleanup(lambda: __import__("shutil").rmtree(d, ignore_errors=True))
    old = int(time.time() - 900 * 86400)
    return load([make(named(d, "me.account", "2026-11-20"), followers={"fan": old, "pal": old},
                      following={"pal": old, "nofb": old})])


class DoneLogTests(Temp):
    def test_read_once_and_again_only_when_it_changes(self):
        from slowunfollow.app.context import Context
        store.save_snapshot(_snap(self))
        ctx = Context("me.account")
        self.assertEqual(ctx.done_log(), [])                      # nothing done yet: no file
        p = store.done_path("me.account")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("first.one  # unfollowed 2026-11-20 10:00\n")
        first = ctx.done_log()
        self.assertEqual([d[:2] for d in first], [("first.one", "Unfollowed")])
        self.assertIs(ctx.done_log(), first)                      # unchanged: not read again
        with open(p, "a", encoding="utf-8") as fh:
            fh.write("second.one  # removed 2026-11-21 09:30\n")
        st = os.stat(p)
        os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))   # a later write, even on coarse clocks
        self.assertEqual([d[0] for d in ctx.done_log()], ["first.one", "second.one"])
        os.remove(p)
        self.assertEqual(ctx.done_log(), [])

    def test_skipped_downloads_start_empty(self):
        from slowunfollow.app.context import Context
        self.assertEqual(Context().skipped_downloads, set())


class FolderEscapeTests(Temp):
    def test_names_from_the_export_never_leave_the_download_folder(self):
        folder = os.path.join(self.dir, "unzipped")
        os.makedirs(os.path.join(folder, "media"))
        with open(os.path.join(folder, "media", "a.jpg"), "wb") as fh:
            fh.write(b"photo")
        with open(os.path.join(self.dir, "private.txt"), "wb") as fh:
            fh.write(b"not part of the download")
        self.assertEqual(activity.inside(folder, "media/a.jpg"), os.path.join(os.path.abspath(folder), "media", "a.jpg"))
        self.assertEqual(activity.inside(folder, "media/../media/a.jpg"),
                         os.path.join(os.path.abspath(folder), "media", "a.jpg"))   # stays inside: fine
        for bad in ("../private.txt", "media/../../private.txt", os.path.join(self.dir, "private.txt"),
                    "Z:/elsewhere.txt", r"\\server\share\x.txt"):
            with self.assertRaises(KeyError, msg=bad):
                activity.inside(folder, bad)
        src = memories.Source({"sources": [folder]})
        self.assertEqual(src.read({"uri": "media/a.jpg", "part": 0}), b"photo")
        self.assertIsNone(src.read({"uri": "../private.txt", "part": 0}))
        self.assertEqual(src.size({"uri": "../private.txt", "part": 0}), -1)
        with self.assertRaises(OSError):
            src.copy({"uri": "../private.txt", "part": 0}, os.path.join(self.dir, "out.txt"))
        self.assertFalse(os.path.exists(os.path.join(self.dir, "out.txt")))


class OddDownloadTests(Temp):
    A = "your_instagram_activity/"

    def test_odd_entries_are_skipped_and_progress_reaches_the_end(self):
        owner = [{"title": "Owner", "dict": [{"dict": [{"label": "Username", "value": "pal"}]}]}]
        z = _zip(os.path.join(self.dir, "full.zip"), {
            self.A + "likes/liked_posts.json": json.dumps(["junk", 7, {"timestamp": 1_600_000_000, "label_values": owner}]),
            self.A + "comments/post_comments_1.json": json.dumps({"comments_media_comments": [
                None, {"string_map_data": {"Media Owner": {"value": "pal"}, "Time": {"timestamp": 1_600_000_100}}}]}),
            self.A + "messages/inbox/pal_1/message_1.json": json.dumps({
                "participants": ["junk", {"name": "Pal"}, {"name": "Me"}],
                "messages": ["junk", {"timestamp_ms": 1_600_000_200_000, "sender_name": "Pal"}]}),
            self.A + "messages/inbox/odd_2/message_1.json": json.dumps(["not", "a", "chat"]),
        })
        seen = []
        act = activity.read([z], progress=lambda done, total: seen.append((done, total)))
        e = activity.engagement(act, "pal")
        self.assertEqual((e["likes"], e["comments"], e["messages"]), (1, 1, 1))
        self.assertEqual(seen[-1][0], seen[-1][1], "the progress never reached its total")
        self.assertEqual(len(seen), seen[-1][1])
        self.assertEqual(act["chats"]["threads"], 2)


class WordsAndLogTests(Temp):
    def test_plural(self):
        self.assertEqual([plural(n, "request") for n in (0, 1, 2)], ["requests", "request", "requests"])
        self.assertEqual(plural(1, "memory", "memories"), "memory")
        self.assertEqual(plural(5, "memory", "memories"), "memories")

    def test_handled_errors_go_to_the_log_only_when_there_is_one(self):
        try:
            raise ValueError("boom")
        except ValueError:
            crashlog.log_handled("test_nolog", "nothing installed")      # no log set up: quiet, no error
        import io
        lg = logging.getLogger("slowunfollow.crash.test_shared")          # what install("test_shared") sets up
        buf = io.StringIO()
        h = logging.StreamHandler(buf)
        lg.addHandler(h)
        try:
            try:
                raise ValueError("boom")
            except ValueError:
                crashlog.log_handled("test_shared", "refreshing the home page failed")
        finally:
            lg.removeHandler(h)
        self.assertIn("refreshing the home page failed:", buf.getvalue())
        self.assertIn("ValueError: boom", buf.getvalue())


class QtPieces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6 import QtWidgets
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_rows_models_give_each_view_what_it_used_to(self):
        from PySide6.QtCore import Qt
        from slowunfollow.app.memories_page import SavedModel
        from slowunfollow.app.messages_page import ConvoModel
        from slowunfollow.app.people_list import ROLE, PeopleModel
        from slowunfollow.app.rank_list import RankModel

        pm = PeopleModel()
        rows = ({"u": "pal", "sub": "Kept"} for _ in range(1))           # any iterable: kept as a list
        pm.set_rows(rows)
        ix = pm.index(0)
        self.assertEqual(pm.rowCount(), 1)
        self.assertEqual(ix.data(ROLE), {"u": "pal", "sub": "Kept"})
        self.assertIsNone(ix.data(Qt.UserRole))                           # People use their own role
        self.assertEqual(ix.data(Qt.DisplayRole), "@pal")
        self.assertTrue(ix.data(Qt.ToolTipRole).startswith("@pal: Kept\n"))
        pm.update_row("pal", sub="Gone")
        self.assertEqual(pm.rows[0]["sub"], "Gone")

        rm = RankModel()
        self.assertEqual(rm.top, 1)
        rm.set_rows([{"u": "a", "n": 7, "tip": "seven"}, {"u": "b", "n": 3}])
        self.assertEqual(rm.top, 7)
        self.assertEqual(rm.index(0).data(Qt.ToolTipRole), "seven")
        self.assertIsNone(rm.index(1).data(Qt.ToolTipRole))
        self.assertIsNone(rm.index(0).data(Qt.DisplayRole))
        rm.set_rows([])
        self.assertEqual((rm.top, rm.rowCount()), (1, 0))

        sm = SavedModel()
        sm.set_rows([[0, "owner", "https://x/p/1", "caption"]])
        self.assertEqual(sm.index(0).data(Qt.ToolTipRole), "https://x/p/1")

        cm = ConvoModel()
        cm.set_rows(["t"])
        self.assertEqual(cm.index(0).data(Qt.UserRole), "t")
        self.assertIsNone(cm.index(0).data(Qt.ToolTipRole))
        self.assertIsNone(cm.data(cm.index(5)))                           # outside the list
        self.assertEqual(cm.rowCount(cm.index(0)), 0)                     # a flat list: no children

    def test_other_peoples_text_is_never_html(self):
        from PySide6.QtCore import Qt
        from slowunfollow.app.widgets import label
        evil = '<a href="file:///C:/Windows/System32/calc.exe">Open</a>'
        self.assertEqual(label(evil, plain=True).textFormat(), Qt.PlainText)
        self.assertEqual(label("Plain words").textFormat(), Qt.AutoText)   # everything else as before

    def test_glyphs_are_made_once_per_icon_colour_and_size(self):
        from slowunfollow.app import theme
        a = theme.glyph_cached("star", "#ff0000", 18)
        self.assertIs(theme.glyph_cached("star", "#ff0000", 18), a)
        self.assertIsNot(theme.glyph_cached("star", "#00ff00", 18), a)
        self.assertIsNot(theme.glyph_cached("star", "#ff0000", 20), a)
        self.assertEqual(a.size(), theme.glyph_pixmap("star", "#ff0000", 18).size())


if __name__ == "__main__":
    unittest.main()
