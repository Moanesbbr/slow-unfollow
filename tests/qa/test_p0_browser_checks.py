"""P0/P1: browser.py's own decisions, on a stub web driver (no Chrome, no network, no Instagram).

browser.py is the only part that touches Instagram and had no tests: the engine tests use a
pretend Instagram that re-implements its checks. Here the real Instagram class runs, and only the
page is faked: each js() call answers what the page would say for that script. Claims checked:
- session check: signed in as the right account and Instagram in English, else nothing clicked;
  'other_account' only when another name is visible, anything unclear = 'login'
- remove: only when the row shows "Follow" next to "Remove" (you don't follow them), unless the
  user chose 'remove everyone'; verified afterwards
- unfollow: only if NOT in your Followers search and IS in your Following search
- every check fails safe: nothing found = no click
- only the app's own Chrome is ever closed, never the user's
"""

import os
import sys
import types
import unittest
from unittest import mock

from ._base import QAEngineBase
from slowunfollow import browser
from slowunfollow.browser import (BLOCK_RE, CHALLENGE_RE, JS_CONFIRM_BUTTON, JS_POPUP, JS_PROFILE, JS_ROW_BUTTON,
                                  JS_ROW_BUTTONS, JS_ROW_STATE, JS_SIGNED_IN_AS, JS_TROUBLE_TEXT, Instagram,
                                  instagram_text, parse_count)

ME = "me.account"


class Button:
    def __init__(self, text, log):
        self.text, self.log = text, log

    def click(self):
        self.log.append(self.text)


class StubDriver:
    """The page, as browser.py's scripts would read it. `answers` maps a script (or a short key for
    the inline ones) to a value or a function(args)."""

    def __init__(self, answers, url="https://www.instagram.com/"):
        self.answers, self.current_url, self.visited = answers, url, []

    def get(self, url):
        self.visited.append(url)

    def save_screenshot(self, path):
        return False

    def quit(self):
        pass

    def execute_script(self, script, *args):
        for key in (script, _short(script)):
            if key in self.answers:
                v = self.answers[key]
                return v(args) if callable(v) else v
        return None


def _short(script):
    if "input[name=\"username\"]" in script and script.startswith("return !!"):
        return "login_form"
    if "innerText.slice(0, 20000)" in script:
        return "body"
    if "getAttribute('lang')" in script:
        return "lang"
    return script


class BrowserBase(QAEngineBase):
    def page(self, answers, url="https://www.instagram.com/"):
        ig = Instagram(ME, {"hide_browser": True})
        ig.d = StubDriver(answers, url)
        ig.pause = lambda a, b: None                                  # no real waiting
        ig.wait_for = lambda fn, timeout=10, step=0.4: (lambda v: v or None)(_safe(fn))
        self.clicks = []
        return ig


def _safe(fn):
    try:
        return fn()
    except Exception:
        return None


# ------------------------------------------------------------------------------------------ session check

class SessionCheckTests(BrowserBase):
    def check(self, signed_in_as, lang="en-us", body="", url="https://www.instagram.com/", form=False):
        ig = self.page({JS_POPUP: None, JS_SIGNED_IN_AS: signed_in_as, "lang": lang, "body": body,
                      "login_form": form}, url)
        return ig.session_check(), ig

    def test_right_account_in_english_goes_on(self):
        for lang in ("en", "en-us", "en-gb", ""):
            with self.subTest(lang=lang):
                r, ig = self.check({"user": ME}, lang)
                self.assertIsNone(r)
                self.assertIs(ig.w, browser.WORDS["en"])

    def test_french_goes_on_with_the_french_words(self):
        for lang in ("fr", "fr-fr", "fr-ca"):
            with self.subTest(lang=lang):
                r, ig = self.check({"user": ME}, lang)
                self.assertIsNone(r)
                self.assertIs(ig.w, browser.WORDS["fr"])

    def test_any_other_language_stops(self):
        for lang in ("ar", "es", "de-de", "pt-br"):
            with self.subTest(lang=lang):
                r, ig = self.check({"user": ME}, lang)
                self.assertEqual(r, "language")
                self.assertEqual(ig.lang, lang)

    def test_who_is_signed_in(self):
        cases = [({"user": "someone.else"}, "other_account"),
                 ({"form": True}, "login"),
                 ({"out": True}, "login"),
                 ({}, "login"),                                 # can't tell: never assumed signed in
                 (None, "login")]
        for seen, want in cases:
            with self.subTest(seen=seen):
                self.assertEqual(self.check(seen)[0], want)

    def test_trouble_pages_win_over_everything(self):
        self.assertEqual(self.check({"user": ME}, url="https://www.instagram.com/challenge/abc/")[0], "challenge")
        self.assertEqual(self.check({"user": ME}, url="https://www.instagram.com/accounts/suspended/")[0], "challenge")
        self.assertEqual(self.check({"user": ME}, url="https://www.instagram.com/accounts/login/")[0], "login")
        self.assertEqual(self.check({"user": ME}, form=True)[0], "login")
        self.assertEqual(self.check({"user": ME}, body="Try Again Later\nWe restrict certain activity")[0], "block")
        self.assertEqual(self.check({"user": ME}, body="Help us confirm it's you")[0], "challenge")


# ------------------------------------------------------------------------------------------ remove

class RemoveTests(BrowserBase):
    def remover(self, row, search="found", after=None):
        """A Followers list where `name`'s row shows the buttons `row` (None = no such row)."""
        log = []
        ig = self.page({JS_POPUP: None, "body": "", "login_form": False,
                      JS_ROW_BUTTONS: row,
                      JS_ROW_BUTTON: lambda a: Button("Remove", log) if row and "Remove" in a[1] else None,
                      JS_CONFIRM_BUTTON: lambda a: Button("Remove (confirm)", log),
                      JS_ROW_STATE: after if after is not None else {"dialog": True, "row": False}})
        ig.open_list = lambda kind: None
        ig.search = lambda name: search
        return ig, log

    def test_a_follower_you_follow_is_never_removed(self):
        ig, log = self.remover(["Remove"])                     # no "Follow" button: you follow them
        self.assertEqual(ig.remove("pal", dry=False), "skip_you_follow_them")
        self.assertEqual(log, [])

    def test_a_follower_you_dont_follow_is_removed_and_verified(self):
        ig, log = self.remover(["Follow", "Remove"])
        self.assertEqual(ig.remove("fan", dry=False), "done")
        self.assertEqual(log, ["Remove", "Remove (confirm)"])

    def test_remove_everyone_skips_only_that_one_check(self):
        ig, log = self.remover(["Remove"])
        self.assertEqual(ig.remove("pal", dry=False, everyone=True), "done")
        self.assertEqual(log, ["Remove", "Remove (confirm)"])

    def test_test_mode_stops_right_before_the_click(self):
        ig, log = self.remover(["Follow", "Remove"])
        self.assertEqual(ig.remove("fan", dry=True), "dry")
        self.assertEqual(log, [])

    def test_anything_unclear_clicks_nothing(self):
        for row, search, want in ((["Follow", "Remove"], "unknown", "unknown"),
                                  (["Follow", "Remove"], "none", "skip_not_follower"),
                                  (None, "found", "error_no_button")):
            with self.subTest(row=row, search=search):
                ig, log = self.remover(row, search)
                self.assertEqual(ig.remove("fan", dry=False), want)
                self.assertEqual(log, [])

    def test_a_row_that_still_shows_remove_is_not_counted_as_done(self):
        ig, log = self.remover(["Follow", "Remove"], after={"dialog": True, "row": True, "buttons": ["Remove"]})
        self.assertEqual(ig.remove("fan", dry=False), "error_unverified")


# ------------------------------------------------------------------------------------------ unfollow

class UnfollowTests(BrowserBase):
    def unfollower(self, in_followers, in_following, after="Follow"):
        log = []

        def row_button(a):
            name, labels = a[0], a[1]
            if labels == ["Following", "Requested"]:
                return Button("Following", log)
            return Button(after, log)
        ig = self.page({JS_POPUP: None, "body": "", "login_form": False, JS_ROW_BUTTON: row_button,
                      JS_CONFIRM_BUTTON: lambda a: Button("Unfollow (confirm)", log)})
        lists = []
        ig.open_list = lambda kind: lists.append(kind)
        ig.search = lambda name: {"followers": in_followers, "following": in_following}[lists[-1]]
        return ig, log

    def test_someone_who_follows_you_is_never_unfollowed(self):
        ig, log = self.unfollower("found", "found")
        self.assertEqual(ig.unfollow("pal", dry=False), "skip_follows_you")
        self.assertEqual(log, [])

    def test_a_followers_search_that_cannot_tell_clicks_nothing(self):
        ig, log = self.unfollower("unknown", "found")
        self.assertEqual(ig.unfollow("x", dry=False), "unknown")
        self.assertEqual(log, [])

    def test_a_non_follower_is_unfollowed_and_verified(self):
        ig, log = self.unfollower("none", "found")
        self.assertEqual(ig.unfollow("nfb", dry=False), "done")
        self.assertEqual(log, ["Following", "Unfollow (confirm)"])

    def test_no_visible_change_is_reported_as_unverified(self):
        ig, log = self.unfollower("none", "found", after="Following")
        self.assertEqual(ig.unfollow("nfb", dry=False), "error_unverified")

    def test_not_in_your_following_list(self):
        ig, log = self.unfollower("none", "none")
        self.assertEqual(ig.unfollow("x", dry=False), "skip_not_following")
        self.assertEqual(log, [])


# ------------------------------------------------------------------------------------------ profile, counts

class ProfileTests(BrowserBase):
    def test_follower_counts_are_read_the_way_instagram_writes_them(self):
        cases = {"12,345 followers": 12345, "12.3k followers": 12300, "1.2M followers": 1_200_000,
                 "999 followers": 999, "1 follower": 1, "0 followers": 0, "10K followers": 10_000}
        for text, want in cases.items():
            with self.subTest(text=text):
                self.assertEqual(parse_count(text), want)
        self.assertEqual(parse_count("12.3k followers", exact="12,345"), 12345)   # the exact title wins
        self.assertIsNone(parse_count("followers"))
        self.assertIsNone(parse_count(None))

    def test_profile_reads_badge_and_count_and_gone_pages(self):
        ig = self.page({JS_POPUP: None, "body": "", "login_form": False,
                      JS_PROFILE: {"buttons": ["Follow"], "verified": True, "followers": "250k followers",
                                   "exact": None, "private": False}})
        info = ig.profile("star")
        self.assertEqual((info["verified"], info["followers"]), (True, 250_000))
        ig = self.page({JS_POPUP: None, "body": "", "login_form": False, JS_PROFILE: {"gone": True}})
        self.assertEqual(ig.profile("deleted"), "gone")
        ig = self.page({JS_POPUP: None, "body": "", "login_form": False, JS_PROFILE: {"loading": True}})
        self.assertEqual(ig.profile("slow"), "unknown")

    def test_cancel_request_only_when_the_profile_shows_requested(self):
        for buttons, want in ((["Following"], "skip_accepted"), (["Follow"], "skip_not_requested")):
            with self.subTest(buttons=buttons):
                ig = self.page({JS_POPUP: None, "body": "", "login_form": False,
                              JS_PROFILE: {"buttons": buttons, "verified": False, "followers": None}})
                self.assertEqual(ig.cancel_request("x", dry=False), want)


class PageTextTests(unittest.TestCase):
    def test_block_and_check_messages_are_recognised(self):
        for t in ("Try Again Later", "We restrict certain activity to protect our community",
                  "Action Blocked", "Please wait a few minutes before you try again",
                  "We limit how often you can do certain things", "Your account has been temporarily locked"):
            self.assertRegex(t, BLOCK_RE)
        for t in ("Confirm it's you", "Suspicious Login Attempt", "Help us confirm you own this account",
                  "Enter the code we sent to", "We detected an unusual login attempt"):
            self.assertRegex(t, CHALLENGE_RE)

    def test_ordinary_list_text_is_not_trouble(self):
        page = "Followers\nSearch\nanna.k\nAnna K\nRemove\nfollow.back.pls\nFollow\nRemove\nSee all"
        self.assertIsNone(BLOCK_RE.search(page))
        self.assertIsNone(CHALLENGE_RE.search(page))

    def test_someone_elses_words_on_the_page_are_not_a_block(self):
        """QA_REPORT.md, P2-3: a display name or bio saying 'try again later' used to read as
        Instagram's block message (a 48 h pause, again each time that person showed up)."""
        row = "night.owl\nTry again later 🌙\nFollow\nRemove"
        page = {"body": "Followers\nSearch\n" + row + "\nanna.k\nAnna\nRemove",
                "others": [row, "anna.k\nAnna\nRemove"]}
        self.assertIsNone(BLOCK_RE.search(instagram_text(page)))
        bio = "night.owl\nOwl\nconfirm it's you before you dm me"
        self.assertIsNone(CHALLENGE_RE.search(instagram_text({"body": bio + "\n12 posts", "others": [bio]})))

    def test_instagrams_own_messages_still_count_with_such_a_row_on_screen(self):
        row = "night.owl\nTry again later 🌙\nFollow\nRemove"
        dialog = "Try Again Later\nWe restrict certain activity to protect our community.\nOK"
        page = {"body": "Followers\n" + row + "\n" + dialog, "others": [row]}
        self.assertIsNotNone(BLOCK_RE.search(instagram_text(page)))
        self.assertIsNotNone(BLOCK_RE.search(instagram_text({"body": "Please wait a few minutes before you try again."})))
        self.assertEqual(instagram_text("plain text"), "plain text")      # an older page script's answer
        self.assertEqual(instagram_text(None), "")


class TroubleOnTheListTests(BrowserBase):
    def test_trouble_ignores_rows_but_not_instagrams_dialog(self):
        row = "night.owl\nTry again later\nFollow\nRemove"
        logs = []
        ig = self.page({JS_POPUP: None, "login_form": False,
                        JS_TROUBLE_TEXT: {"body": "Followers\n" + row, "others": [row]}})
        self.assertIsNone(ig.trouble())
        ig = self.page({JS_POPUP: None, "login_form": False,
                        JS_TROUBLE_TEXT: {"body": "Followers\n" + row + "\nAction Blocked\nOK", "others": [row]}})
        ig.log = logs.append
        self.assertEqual(ig.trouble(), "block")
        self.assertTrue(any('"Action Blocked"' in m for m in logs), logs)


# ------------------------------------------------------------------------------------------ own Chrome only

class OwnChromeOnlyTests(BrowserBase):
    def test_only_chrome_with_the_apps_own_profile_is_closed(self):
        prof = os.path.abspath(os.path.join(os.environ["SLOWUNFOLLOW_HOME"], ME, "browser"))
        killed = []

        class Proc:
            def __init__(self, name, cmdline):
                self.info = {"name": name, "cmdline": cmdline}

            def kill(self):
                killed.append(self.info["cmdline"])
        procs = [Proc("chrome.exe", ["chrome.exe", f"--user-data-dir={prof}"]),                 # ours
                 Proc("chrome.exe", ["chrome.exe"]),                                              # the user's
                 Proc("chrome.exe", ["chrome.exe", f"--user-data-dir={prof}-old"]),               # look-alike
                 Proc("chrome.exe", ["chrome.exe", f"--user-data-dir={os.path.dirname(prof)}"]),  # parent
                 Proc("msedge.exe", ["msedge.exe", f"--user-data-dir={prof}"]),                   # not Chrome
                 Proc("chrome.exe", None)]
        fake_psutil = types.SimpleNamespace(process_iter=lambda attrs: procs, Error=Exception)
        with mock.patch.dict(sys.modules, {"psutil": fake_psutil}):    # works without psutil installed too
            self.assertEqual(browser.kill_own_browsers(prof), 1)
        self.assertEqual(killed, [["chrome.exe", f"--user-data-dir={prof}"]])


if __name__ == "__main__":
    unittest.main()
