"""Instagram shown in French (Tunisia, France, Belgium, Quebec...): the same checks, with Instagram's
French words. Every safety rule stays: a word that isn't listed is never clicked.

The page scripts that changed are also run in Node.js on a tiny fake page, when Node is installed."""

import json
import os
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from slowunfollow.browser import (BLOCK_RE, CHALLENGE_RE, JS_CONFIRM_BUTTON, JS_OPEN_LINK, JS_POPUP,  # noqa: E402
                                  JS_PROFILE, JS_ROW_BUTTON, JS_ROW_BUTTONS, JS_ROW_STATE, JS_SEARCH_STATE,
                                  WORDS, Instagram, parse_count, words_for)
from tests.qa.test_p0_browser_checks import Button, StubDriver, _safe  # noqa: E402

FR = WORDS["fr"]


def french_page(answers):
    ig = Instagram("me.account", {"hide_browser": True})
    ig.d = StubDriver({JS_POPUP: None, "body": "", "login_form": False, **answers})
    ig.pause = lambda a, b: None
    ig.wait_for = lambda fn, timeout=10, step=0.4: (lambda v: v or None)(_safe(fn))
    ig.lang, ig.w = "fr", FR
    ig.log = lambda *a: None
    return ig


class Words(unittest.TestCase):
    def test_languages(self):
        self.assertIs(words_for("fr-FR"), FR)
        self.assertIs(words_for("fr"), FR)
        self.assertIs(words_for(""), WORDS["en"])
        self.assertIsNone(words_for("ar"))
        self.assertEqual(set(WORDS["fr"]), set(WORDS["en"]))            # every word has its French side

    def test_no_word_means_two_things(self):
        """A button text that could mean "you follow them" and "you don't" would turn a check around."""
        for lang, w in WORDS.items():
            with self.subTest(lang=lang):
                yes = set(w["following"]) | set(w["requested"])
                no = set(w["follow"]) | set(w["follow_back"])
                self.assertFalse(yes & no)
                self.assertFalse(set(w["remove"]) & (yes | no))

    def test_french_counts(self):
        for text, want in {"1 234 abonnés": 1234, "1 234 followers": 1234, "12,3 k abonnés": 12300,
                           "1,2 M followers": 1_200_000, "987 abonné(e)s": 987}.items():
            with self.subTest(text=text):
                self.assertEqual(parse_count(text), want)
        self.assertEqual(parse_count("12,3 k", exact="12 345"), 12345)

    def test_french_block_and_check_messages(self):
        for t in ("Réessayez plus tard", "Nous restreignons certaines activités pour protéger notre communauté",
                  "Action bloquée", "Veuillez patienter quelques minutes avant de réessayer",
                  "Votre compte a été temporairement verrouillé"):
            self.assertRegex(t, BLOCK_RE)
        for t in ("Confirmez qu'il s'agit bien de vous", "Tentative de connexion suspecte",
                  "Aidez-nous à confirmer que ce compte vous appartient", "Saisissez le code que nous avons envoyé",
                  "Nous avons détecté une tentative de connexion inhabituelle"):
            self.assertRegex(t, CHALLENGE_RE)
        page = "Followers\nRechercher\nanna.k\nAnna K\nSupprimer\nfan.du.foot\nSuivre\nSupprimer\nVoir tout"
        self.assertIsNone(BLOCK_RE.search(page))
        self.assertIsNone(CHALLENGE_RE.search(page))


class FrenchActions(unittest.TestCase):
    def remover(self, row, after=None):
        log = []
        ig = french_page({JS_ROW_BUTTONS: lambda a: row if row and set(a[1]) & set(row) else None,
                          JS_ROW_BUTTON: lambda a: Button("Supprimer", log) if row and "Supprimer" in a[1] else None,
                          JS_CONFIRM_BUTTON: lambda a: Button("Supprimer (confirm)", log) if "Supprimer" in a[0] else None,
                          JS_ROW_STATE: after or {"dialog": True, "row": False}})
        ig.open_list = lambda kind: None
        ig.search = lambda name: "found"
        return ig, log

    def test_remove_a_follower_you_dont_follow(self):
        ig, log = self.remover(["Suivre", "Supprimer"])
        self.assertEqual(ig.remove("fan", dry=False), "done")
        self.assertEqual(log, ["Supprimer", "Supprimer (confirm)"])

    def test_a_follower_you_follow_is_never_removed(self):
        ig, log = self.remover(["Supprimer"])
        self.assertEqual(ig.remove("pal", dry=False), "skip_you_follow_them")
        self.assertEqual(log, [])

    def test_english_words_on_a_french_page_click_nothing(self):
        ig, log = self.remover(["Follow", "Remove"])
        self.assertEqual(ig.remove("fan", dry=False), "error_no_button")
        self.assertEqual(log, [])

    def test_unfollow_and_verify(self):
        log = []

        def row_button(a):
            labels = a[1]
            if "Suivi(e)" in labels and "Suivre" not in labels:
                return Button("Suivi(e)", log)
            return Button("Suivre", log)
        ig = french_page({JS_ROW_BUTTON: row_button,
                          JS_CONFIRM_BUTTON: lambda a: Button("Ne plus suivre", log) if "Ne plus suivre" in a[0] else None})
        lists = []
        ig.open_list = lambda kind: lists.append(kind)
        ig.search = lambda name: {"followers": "none", "following": "found"}[lists[-1]]
        self.assertEqual(ig.unfollow("nfb", dry=False), "done")
        self.assertEqual(log, ["Suivi(e)", "Ne plus suivre"])

    def test_cancel_request_reads_french_profile_buttons(self):
        for buttons, want in ((["Suivi(e)"], "skip_accepted"), (["Suivre"], "skip_not_requested"),
                              (["Abonné(e)"], "skip_accepted")):
            with self.subTest(buttons=buttons):
                ig = french_page({JS_PROFILE: {"buttons": buttons, "verified": False, "followers": None}})
                self.assertEqual(ig.cancel_request("x", dry=False), want)


NODE = shutil.which("node")


def run_js(script, args, dom):
    """Run a page script in Node on a fake page: dom = {selector: [elements]}; an element is
    {innerText, children, attrs, sub: {selector: [elements]}}."""
    harness = r"""
const [script, args, dom] = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const el = e => Object.assign({children: [], innerText: '', attrs: {}, sub: {}}, e, {
  getAttribute(n) { return this.attrs[n] ?? null; },
  querySelector(s) { return (this.sub[s] || []).map(el)[0] || null; },
  querySelectorAll(s) { return (this.sub[s] || []).map(el); },
});
global.document = {
  querySelector(s) { return (dom[s] || []).map(el)[0] || null; },
  querySelectorAll(s) { return (dom[s] || []).map(el); },
  body: {innerText: dom.__body || ''},
};
const r = new Function(script).apply(null, args);
process.stdout.write(JSON.stringify(r && r.innerText !== undefined ? {el: r.innerText} : r));
"""
    out = subprocess.run([NODE, "-e", harness], input=json.dumps([script, args, dom]), capture_output=True,
                         text=True, encoding="utf-8", timeout=30)
    if out.returncode:
        raise AssertionError(out.stderr)
    return json.loads(out.stdout or "null")


@unittest.skipUnless(NODE, "Node.js not installed")
class PageScripts(unittest.TestCase):
    LINKS = 'main a, main [role="link"], main [role="button"]'

    def test_the_followers_link_in_french(self):
        dom = {self.LINKS: [{"innerText": "152 publications"}, {"innerText": "1 234 followers"},
                            {"innerText": "987 suivi(e)s"}]}
        self.assertEqual(run_js(JS_OPEN_LINK, ["me.account", "followers", FR["followers_link"]], dom),
                         {"el": "1 234 followers"})
        self.assertEqual(run_js(JS_OPEN_LINK, ["me.account", "following", FR["following_link"]], dom),
                         {"el": "987 suivi(e)s"})
        old = {self.LINKS: [{"innerText": "12,3 k abonnés"}, {"innerText": "410 abonnements"}]}
        self.assertEqual(run_js(JS_OPEN_LINK, ["me.account", "followers", FR["followers_link"]], old),
                         {"el": "12,3 k abonnés"})
        self.assertEqual(run_js(JS_OPEN_LINK, ["me.account", "following", FR["following_link"]], old),
                         {"el": "410 abonnements"})
        english = {self.LINKS: [{"innerText": "1,234 followers"}, {"innerText": "12.3K following"}]}
        self.assertEqual(run_js(JS_OPEN_LINK, ["me.account", "following", WORDS["en"]["following_link"]], english),
                         {"el": "12.3K following"})

    def test_search_says_none_in_french(self):
        dlg = {"innerText": "Rechercher\nAucun résultat trouvé.", "sub": {"input": [{"value": "x.y"}]}}
        dom = {'div[role="dialog"]': [dlg]}
        self.assertEqual(run_js(JS_SEARCH_STATE, ["x.y", FR["no_results"]], dom), "none")
        self.assertEqual(run_js(JS_SEARCH_STATE, ["x.y", WORDS["en"]["no_results"]], dom), "loading")   # never guessed
        dlg["sub"]['a[href="/x.y/"]'] = [{}]
        self.assertEqual(run_js(JS_SEARCH_STATE, ["x.y", FR["no_results"]], dom), "found")

    def test_profile_in_french(self):
        header = {"sub": {'button, [role="button"]': [{"innerText": "Suivi(e)"}, {"innerText": "Message"}],
                          'svg[aria-label="Vérifié"], [title="Vérifié"]': [{}]}}
        dom = {"main header": [header], "__body": "x\nCe compte est privé",
               "main a, main li, main span, main [role=\"link\"], header a, header li":
                   [{"innerText": "152 publications"}, {"innerText": "12,3 k followers"}]}
        r = run_js(JS_PROFILE, [FR], dom)
        self.assertEqual(r["buttons"], ["Suivi(e)", "Message"])
        self.assertTrue(r["verified"])
        self.assertTrue(r["private"])
        self.assertEqual(parse_count(r["followers"], r["exact"]), 12300)
        gone = run_js(JS_PROFILE, [FR], {"__body": "Désolé, cette page n'est pas disponible."})
        self.assertEqual(gone, {"gone": True})


if __name__ == "__main__":
    unittest.main()
