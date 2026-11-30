"""The only part that touches Instagram: a real Chrome window (Selenium) with the app's own
profile, so the user's normal Chrome is never used and the password is never seen by the app.

Ported from the original bot, with all its safety checks:
- every list is opened from a freshly loaded profile, and the click on "N followers" only happens
  after checking the element under the click point really is that link (a page that moves can never
  turn the click into a click on a post)
- search results must be the same on 2 reads before they are trusted
- unfollow: only if they're NOT in my Followers search and ARE in my Following search
- remove: only if their row in my Followers list shows "Follow" next to "Remove" (= I don't follow
  them); verified afterwards in the open list, or in a freshly opened list if it closed
- never types a password, never solves a security check: login / challenge / block are returned
  to the engine, which stops and tells the user
- every browser session starts with session_check(): signed in as the right account, Instagram
  shown in a language it reads (English, French: WORDS); otherwise nothing is clicked and the user
  is told what to change

New here: cancel a sent follow request, read a profile (verified badge, follower count) and
accept/decline received requests (experimental: not yet tested on a real private account).
"""

from __future__ import annotations

import os
import random
import re
import time
from datetime import datetime

from . import store

# Instagram's own words, per page language (the account's language setting on instagram.com). Button
# texts are compared exactly: a text that isn't listed here is never clicked. Several French words
# per button: Instagram has used both "Suivre / Suivi(e)" and the older "S'abonner / Abonné(e)".
# Seen live on 2026-11-30 (signed in, read only): page lang "fr", Followers rows "Supprimer",
# Following rows and a followed profile "Suivi(e)", "Aucun résultat" in the list search, counts
# "684 M followers" / "181 suivi(e)s" / title "684 236 360". Not seen yet: the confirm dialogs
# ("Ne plus suivre", "Supprimer"). A missing word fails safe and the log names what the row showed.
WORDS = {
    "en": {
        "follow": ["Follow"], "follow_back": ["Follow Back"], "following": ["Following"],
        "requested": ["Requested"], "unfollow": ["Unfollow"], "remove": ["Remove"],
        "cancel_request": ["Unfollow", "Cancel request", "Withdraw request"],
        "confirm": ["Confirm"], "delete": ["Delete"],
        "followers_link": ["followers"], "following_link": ["following"],
        "no_results": r"No results found|No users found|No results",
        "gone": r"Sorry, this page isn.t available|Profile isn.t available|page may have been removed",
        "private": r"This account is private", "verified": ["Verified"],
        "count": r"followers?",
    },
    "fr": {
        "follow": ["Suivre", "S'abonner", "S’abonner"],
        "follow_back": ["Suivre en retour", "S'abonner en retour", "S’abonner en retour"],
        "following": ["Suivi(e)", "Suivi", "Suivie", "Abonné(e)", "Abonné", "Abonnée"],
        "requested": ["Demandé", "Demandée", "Demande envoyée"],
        "unfollow": ["Ne plus suivre", "Se désabonner"], "remove": ["Supprimer", "Retirer"],
        "cancel_request": ["Ne plus suivre", "Se désabonner", "Annuler la demande", "Retirer la demande"],
        "confirm": ["Confirmer"], "delete": ["Supprimer"],
        "followers_link": ["followers", "abonnés", "abonné(e)s"],
        "following_link": ["suivi(e)s", "suivis", "abonnements"],
        "no_results": r"Aucun résultat|Aucun utilisateur",
        # seen live, signed out (2026-11-30): "Profile n’est pas disponible" / "...le profil peut avoir été supprimé."
        "gone": r"Désolé, cette page n.est pas disponible|Profile? n.est pas disponible|"
                r"profil peut avoir été supprimé|page a peut-être été supprimée",
        "private": r"Ce compte est privé", "verified": ["Vérifié", "Verified"],
        "count": r"followers?|abonné(?:\(e\))?s?",
    },
}
LANGUAGES = {"en": "English", "fr": "French"}


def words_for(lang):
    """Instagram's words for a page language ('fr-FR' -> the French ones). '' (the page doesn't
    say) = English. None for a language SlowUnfollow can't read."""
    return WORDS.get((lang or "en").lower().split("-")[0])


JS_SEARCH_STATE = r"""
const [name, none] = arguments;
const ds = [...document.querySelectorAll('div[role="dialog"]')].filter(d => d.querySelector('input'));
const d = ds[ds.length - 1];
if (!d) return 'nodialog';
const inp = d.querySelector('input');
if (!inp || inp.value !== name) return 'typing';
if (d.querySelector('a[href="/' + name + '/"]')) return 'found';
if (new RegExp(none, 'i').test(d.innerText)) return 'none';
return 'loading';
"""

JS_LIST_INPUT = r"""
const ds = [...document.querySelectorAll('div[role="dialog"]')].filter(d => d.querySelector('input'));
const d = ds[ds.length - 1];
return d ? d.querySelector('input') : null;
"""

# Row button for exactly one user. Refuses if the row contains any other profile link.
# arguments[2] = root selector ('dialog' = the open list, otherwise a CSS selector of the page part).
JS_ROW_BUTTON = r"""
const [name, labels, where] = arguments;
let d;
if (!where || where === 'dialog') {
  const ds = [...document.querySelectorAll('div[role="dialog"]')].filter(x => x.querySelector('input'));
  d = ds[ds.length - 1];
} else { d = document.querySelector(where); }
if (!d) return null;
const a = d.querySelector('a[href="/' + name + '/"]');
if (!a) return null;
const txt = b => (b.innerText || '').trim();
let row = a;
while (row && row !== d) {
  const btns = [...row.querySelectorAll('button, [role="button"]')].filter(b => labels.includes(txt(b)));
  if (btns.length) {
    const links = new Set([...row.querySelectorAll('a[href^="/"]')].map(x => x.getAttribute('href'))
                          .filter(h => /^\/[A-Za-z0-9._]+\/$/.test(h)));
    if (links.size !== 1) return null;
    return btns[0];
  }
  row = row.parentElement;
}
return null;
"""

JS_ROW_BUTTONS = r"""
const name = arguments[0], anchors = [].concat(arguments[1]);
const ds = [...document.querySelectorAll('div[role="dialog"]')].filter(d => d.querySelector('input'));
const d = ds[ds.length - 1];
if (!d) return null;
const a = d.querySelector('a[href="/' + name + '/"]');
if (!a) return null;
const txt = b => (b.innerText || '').trim();
let row = a;
while (row && row !== d) {
  const btns = [...row.querySelectorAll('button, [role="button"]')];
  if (btns.some(b => anchors.includes(txt(b)))) {
    const links = new Set([...row.querySelectorAll('a[href^="/"]')].map(x => x.getAttribute('href'))
                          .filter(h => /^\/[A-Za-z0-9._]+\/$/.test(h)));
    return links.size === 1 ? btns.map(txt) : null;
  }
  row = row.parentElement;
}
return null;
"""

JS_ROW_STATE = r"""
const name = arguments[0];
const ds = [...document.querySelectorAll('div[role="dialog"]')].filter(d => d.querySelector('input'));
const d = ds[ds.length - 1];
if (!d) return {dialog: false};
const a = d.querySelector('a[href="/' + name + '/"]');
if (!a) return {dialog: true, row: false};
const txt = b => (b.innerText || '').trim();
let row = a;
while (row && row !== d) {
  const links = new Set([...row.querySelectorAll('a[href^="/"]')].map(x => x.getAttribute('href'))
                        .filter(h => /^\/[A-Za-z0-9._]+\/$/.test(h)));
  if (links.size > 1) break;
  const btns = [...row.querySelectorAll('button, [role="button"]')].map(txt).filter(Boolean);
  if (btns.length) return {dialog: true, row: true, buttons: btns};
  row = row.parentElement;
}
return {dialog: true, row: true, buttons: []};
"""

# Confirmation dialogs ("Unfollow?" / "Remove follower?") have no search box.
JS_CONFIRM_BUTTON = r"""
const labels = arguments[0];
const ds = [...document.querySelectorAll('div[role="dialog"]')].filter(d => !d.querySelector('input'));
for (const d of ds.reverse()) {
  const b = [...d.querySelectorAll('button, [role="button"]')].find(x => labels.includes((x.innerText || '').trim()));
  if (b) return b;
}
return null;
"""

# '1,234 followers', '12.3k followers', '1 234 followers' (French spaces), '12,3 k abonnés'
JS_OPEN_LINK = r"""
const [me, kind, words] = arguments;
const ends = t => words.find(w => t.endsWith(w));
const exact = [...document.querySelectorAll('main a, main [role="link"], main [role="button"]')].find(e => {
  const t = (e.innerText || '').trim().toLowerCase();
  const w = ends(t);
  return w && /^[0-9][0-9.,\s]*[km]?\s*$/.test(t.slice(0, t.length - w.length));
});
if (exact) return exact;
let a = document.querySelector('a[href="/' + me + '/' + kind + '/"]');
if (!a) a = [...document.querySelectorAll('header a, header li, header span, header div')]
              .find(e => { const t = (e.innerText || '').trim().toLowerCase();
                           return words.some(w => t.endsWith(' ' + w)) && e.children.length < 6; });
return a || null;
"""

JS_HIT_OK = r"""
const el = arguments[0];
const r = el.getBoundingClientRect();
if (!r.width || !r.height || r.top < 0 || r.bottom > innerHeight) return false;
const h = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
return !!h && (h === el || el.contains(h));
"""

JS_POPUP = r"""
const labels = ['Not Now', 'Not now', 'Decline optional cookies', 'Only allow essential cookies',
                'Plus tard', 'Pas maintenant', 'Refuser les cookies optionnels',
                'Autoriser uniquement les cookies essentiels'];
for (const d of document.querySelectorAll('div[role="dialog"]')) {
  const b = [...d.querySelectorAll('button, [role="button"]')].find(x => labels.includes((x.innerText || '').trim()));
  if (b) { return b; }
}
return null;
"""

# What a profile page shows: the action buttons in its header, the verified badge, the follower count.
JS_PROFILE = r"""
const w = arguments[0];
const root = document.querySelector('main header') || document.querySelector('header');
const body = document.body ? document.body.innerText : '';
if (new RegExp(w.gone, 'i').test(body)) return {gone: true};
if (!root) return {loading: true};
const txt = b => (b.innerText || '').trim();
const buttons = [...root.querySelectorAll('button, [role="button"]')].map(txt).filter(Boolean);
const verified = w.verified.some(v => root.querySelector('svg[aria-label="' + v + '"], [title="' + v + '"]'));
const count = new RegExp('^[0-9][0-9.,\\s]*[km]?\\s+(?:' + w.count + ')$');
let followers = null, exact = null;
for (const e of document.querySelectorAll('main a, main li, main span, main [role="link"], header a, header li')) {
  const t = txt(e).toLowerCase();
  if (count.test(t) && e.children.length < 6) {
    followers = t;
    const s = e.querySelector('span[title]');
    if (s) exact = s.getAttribute('title');
    break;
  }
}
return {buttons, verified, followers, exact, private: new RegExp(w.private, 'i').test(body)};
"""

# Who is signed in: {form: true} on a login form, {user: name} when a profile link shows who it is,
# {out: true} when the page offers "Log in" / "Sign up" (signed out), {} when it can't tell.
JS_SIGNED_IN_AS = r"""
const me = arguments[0];
if (document.querySelector('input[name="username"]')) return {form: true};
if (document.querySelector('a[href="/' + me + '/"]')) return {user: me};
const links = [...document.querySelectorAll('a[href^="/"]')];
const p = links.find(a => /^(profile|profil)$/i.test((a.innerText || '').trim()));
const m = /^\/([A-Za-z0-9._]+)\/$/.exec(p ? p.getAttribute('href') : '');
if (m) return {user: m[1].toLowerCase()};
if (links.some(a => /\/accounts\/(login|emailsignup)/.test(a.getAttribute('href') || '')) ||
    [...document.querySelectorAll('button, a')].some(b =>
      /^(log in|sign up|se connecter|s.inscrire|inscrivez-vous)$/i.test((b.innerText || '').trim())))
  return {out: true};
return {};
"""

# The page's text for the block / security-check messages, and the parts of it other people wrote:
# rows of an open Followers/Following list (a row = the nearest box around one profile link that
# also holds a button, as in JS_ROW_BUTTON) and a profile page's header (name, bio). Instagram's own
# messages are dialogs, banners or whole pages, never inside those.
JS_TROUBLE_TEXT = r"""
const body = document.body ? document.body.innerText.slice(0, 20000) : '';
const others = [];
const header = document.querySelector('main header');
if (header) others.push(header.innerText || '');
const isProfile = h => /^\/[A-Za-z0-9._]+\/$/.test(h || '');
for (const d of document.querySelectorAll('div[role="dialog"]')) {
  if (!d.querySelector('input')) continue;
  for (const a of d.querySelectorAll('a[href^="/"]')) {
    if (!isProfile(a.getAttribute('href'))) continue;
    let row = a;
    while (row && row !== d) {
      if (row.querySelector('button, [role="button"]')) {
        const links = new Set([...row.querySelectorAll('a[href^="/"]')].map(x => x.getAttribute('href')).filter(isProfile));
        if (links.size === 1) others.push(row.innerText || '');
        break;
      }
      row = row.parentElement;
    }
  }
}
return {body, others};
"""

BLOCK_RE = re.compile(r"try again later|we restrict certain activity|action blocked|"
                      r"please wait a few minutes|we limit how often|temporarily (?:locked|blocked)|"
                      # French
                      r"réessayez plus tard|nous restreignons certaines activités|action bloquée|"
                      r"patienter quelques minutes|nous limitons la fréquence|"
                      r"temporairement (?:verrouillé|bloqué|suspendu)", re.I)
CHALLENGE_RE = re.compile(r"confirm it'?s you|suspicious (?:login|activity)|help us confirm|"
                          r"enter the code we sent|we detected an unusual|"
                          # French
                          r"confirm(?:ez|er) qu.il s.agit (?:bien )?de vous|confirm(?:ez|er) que c.est (?:bien )?vous|"
                          r"(?:connexion|activité) suspecte|aidez-nous à confirmer|"
                          r"(?:saisissez|entrez) le code (?:que nous avons|envoyé)|"
                          r"nous avons détecté une (?:tentative de connexion|activité) inhabituelle", re.I)

FOLLOW_REQUESTS_URL = "https://www.instagram.com/accounts/activity/?followRequests=1"


def instagram_text(page):
    """The page's text without what other people wrote in it (JS_TROUBLE_TEXT's result): a display
    name or bio saying "Try again later" must not read as Instagram blocking the account."""
    if isinstance(page, str):
        return page
    page = page if isinstance(page, dict) else {}
    text = page.get("body") or ""
    for t in sorted({t for t in page.get("others") or [] if isinstance(t, str) and t.strip()}, key=len, reverse=True):
        text = text.replace(t, "\n")
    return text


def parse_count(text, exact=None):
    """'12,345 followers' / '12.3k followers' / '1.2M' -> int, or None. French too: '1 234 abonnés'
    (a space, often a no-break one, between thousands) and '12,3 k' (a decimal comma)."""
    for t in (exact, text):
        if not t:
            continue
        t = re.sub(r"(?<=\d)\s+(?=\d)", "", t.lower())
        m = re.search(r"([0-9][0-9.,]*)\s*([km]?)", t)
        if not m:
            continue
        num, unit = m.group(1), m.group(2)
        if unit:
            if re.fullmatch(r"\d+,\d{1,2}", num):          # '12,3 k': a decimal comma, not thousands
                num = num.replace(",", ".")
            try:
                return int(float(num.replace(",", "")) * (1000 if unit == "k" else 1_000_000))
            except ValueError:
                continue
        digits = num.replace(",", "").replace(".", "")
        if digits.isdigit():
            return int(digits)
    return None


CHROME_DOWNLOAD = "https://www.google.com/chrome/"


def chrome_path():
    """Where Google Chrome is installed, or '' when it isn't found. Looks where Chrome's installer
    puts it (for everyone, or only this Windows user) and in Windows' App Paths list. Only used to
    tell the user up front: a Chrome somewhere unusual still gets its chance when the browser starts."""
    if os.name != "nt":
        import shutil
        return next((p for n in ("google-chrome", "google-chrome-stable", "chrome", "chromium")
                     if (p := shutil.which(n))), "")
    rel = os.path.join("Google", "Chrome", "Application", "chrome.exe")
    for var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA", "PROGRAMW6432"):
        base = os.environ.get(var)
        if base and os.path.isfile(os.path.join(base, rel)):
            return os.path.join(base, rel)
    try:
        import winreg
    except ImportError:
        return ""
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe") as k:
                p = winreg.QueryValue(k, None)
        except OSError:
            continue
        if p and os.path.isfile(p.strip('"')):
            return p.strip('"')
    return ""


def kill_own_browsers(profile_dir):
    """Close Chrome processes that use this app's own profile (never the user's normal Chrome,
    never another program's profile)."""
    try:
        import psutil
    except ImportError:
        return 0
    prof = os.path.normcase(os.path.abspath(profile_dir))
    n = 0
    for p in psutil.process_iter(["name", "cmdline"]):
        try:
            name = (p.info["name"] or "").lower()
            args = [os.path.normcase(a) for a in (p.info["cmdline"] or [])]
            if name == "chrome.exe" and any(a == f"--user-data-dir={prof}" for a in args):
                p.kill()
                n += 1
        except (psutil.Error, OSError):
            pass
    return n


class Instagram:
    """Driver used by the engine. `me` = the account being cleaned (must be the one signed in)."""

    def __init__(self, account, cfg, log=None, hidden=None):
        self.me = account
        self.cfg = cfg
        self.d = None
        self.last_used = 0
        self.lost = {}
        self.lang = ""
        self.w = WORDS["en"]                # Instagram's words in the page's language (session_check)
        self.profile_dir = store.browser_profile(account)
        self.shots_dir = store.file_in(account, "shots")
        self.hidden = cfg.get("hide_browser", True) if hidden is None else hidden
        self.log = log or (lambda *a: None)

    # ---- lifecycle
    def start(self):
        if self.d:
            return
        # Selenium Manager (it finds Chrome and fetches a matching ChromeDriver) otherwise sends usage
        # statistics to plausible.io each time; the app has no telemetry, so it never does
        os.environ["SE_AVOID_STATS"] = "true"
        # Full module paths, not `webdriver.Chrome`: Selenium 4.5x loads those names lazily, which
        # PyInstaller can't see, and 0.1.0/0.1.1 shipped without them (ModuleNotFoundError)
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.webdriver import WebDriver as Chrome
        opts = Options()
        opts.add_argument(f"--user-data-dir={os.path.abspath(self.profile_dir)}")
        opts.add_argument("--window-size=1200,900")
        opts.add_argument("--lang=en-US")          # signed out pages in English; signed in = the account's setting
        opts.add_argument("--window-position=-32000,-32000")   # hidden: stays there; visible: centered below
        for flag in ("--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding",
                     "--disable-background-timer-throttling",
                     "--disk-cache-size=104857600"):      # 100 MB: the profile folder doesn't grow for weeks
            opts.add_argument(flag)
        opts.add_experimental_option("prefs", {"intl.accept_languages": "en-US,en"})
        self.log("starting browser")
        try:
            self.d = Chrome(options=opts)
        except Exception as e:
            n = kill_own_browsers(self.profile_dir)
            self.log(f"browser did not start ({type(e).__name__}); closed {n} leftover Chrome processes, retrying")
            time.sleep(3)
            self.d = Chrome(options=opts)
        self.d.set_page_load_timeout(60)
        if self.hidden:
            self.hide_window()
        else:
            self.center_window()
        self.last_used = time.time()

    def center_window(self, width=1100, height=860):
        """Put the visible window (the sign-in) in the middle of the screen. The size comes from the
        browser itself, so it's right with display scaling (125 %, 150 %, ...)."""
        try:
            aw, ah, al, at = self.js("return [screen.availWidth, screen.availHeight, "
                                     "screen.availLeft || 0, screen.availTop || 0]")
            w, h = min(width, aw - 40), min(height, ah - 40)
            self.d.set_window_rect(x=al + (aw - w) // 2, y=at + (ah - h) // 2, width=w, height=h)
        except Exception as e:
            self.log(f"could not center the window: {e}")

    def alive(self):
        if not self.d:
            return False
        try:
            self.d.window_handles
            return True
        except Exception:
            return False

    def _windows(self):
        import psutil
        import win32gui
        import win32process
        pids = set()
        try:
            for c in psutil.Process(self.d.service.process.pid).children(recursive=True):
                pids.add(c.pid)
        except Exception:
            return []
        found = []

        def cb(h, _):
            try:
                if win32process.GetWindowThreadProcessId(h)[1] in pids and win32gui.GetWindowText(h):
                    found.append(h)
            except Exception:
                pass
            return True
        win32gui.EnumWindows(cb, None)
        return found

    def hide_window(self):
        try:
            import win32con
            import win32gui
            for h in self._windows():
                win32gui.ShowWindow(h, win32con.SW_HIDE)
        except Exception as e:
            self.log(f"could not hide the browser window: {e}")

    def park(self):
        """Leave Instagram between actions: a blank page uses next to no CPU, memory or disk, and
        costs nothing, because every action starts by loading a fresh page anyway."""
        if self.d:
            try:
                self.d.get("about:blank")
            except Exception:
                pass

    def quit(self):
        if self.d:
            try:
                self.d.quit()
            except Exception:
                pass
            self.d = None
            self.log("browser closed")

    # ---- helpers
    def js(self, script, *args):
        return self.d.execute_script(script, *args)

    def pause(self, a, b):
        time.sleep(random.uniform(a, b))

    def wait_for(self, fn, timeout=10, step=0.4):
        end = time.time() + timeout
        while time.time() < end:
            try:
                v = fn()
                if v:
                    return v
            except Exception:
                pass
            time.sleep(step)
        return None

    def shot(self, tag):
        try:
            os.makedirs(self.shots_dir, exist_ok=True)
            p = os.path.join(self.shots_dir, f"{datetime.now():%Y%m%d-%H%M%S}-{tag}.png")
            self.d.save_screenshot(p)
            return p
        except Exception:
            return None

    def dismiss_popups(self):
        for _ in range(3):
            b = self.js(JS_POPUP)
            if not b:
                return
            self.log(f"dismissing popup: {b.text.strip()}")
            b.click()
            self.pause(0.8, 1.6)

    def trouble(self):
        """None, or 'login' / 'challenge' / 'block'."""
        url = self.d.current_url
        if "/challenge" in url or "/checkpoint" in url or "/accounts/suspended" in url:
            return "challenge"
        if "/accounts/login" in url or self.js("return !!document.querySelector('input[name=\"username\"]')"):
            return "login"
        text = instagram_text(self.js(JS_TROUBLE_TEXT))
        for kind, rx in (("block", BLOCK_RE), ("challenge", CHALLENGE_RE)):
            m = rx.search(text)
            if m:
                line = next((s for s in text.splitlines() if m.group(0) in s), m.group(0)).strip()
                self.log(f"  {kind} message on the page: \"{line[:160]}\"")
                return kind
        return None

    def load(self, url):
        self.last_used = time.time()
        self.d.get(url)
        self.pause(2.5, 4.5)
        self.dismiss_popups()
        return self.trouble()

    def signed_in_as(self):
        """{form|user|out} as JS_SIGNED_IN_AS describes."""
        return self.js(JS_SIGNED_IN_AS, self.me) or {}

    def logged_in(self):
        """(True, None) when signed in as `me`; (False, 'login'|'challenge'|'block'|'other_account').
        'other_account' only when another username is actually visible; anything unclear = 'login'."""
        t = self.load("https://www.instagram.com/")
        if t:
            return False, t
        r = self.wait_for(lambda: (lambda x: x if x.get("user") or x.get("form") or x.get("out") else None)(
            self.signed_in_as()), 10) or {}
        if r.get("user") == self.me:
            return True, None
        if r.get("user"):
            return False, "other_account"
        return False, self.trouble() or "login"

    def page_lang(self):
        """The page's language code ('en', 'fr', 'ar', ...), '' when it doesn't say."""
        try:
            return (self.js("return (document.documentElement.getAttribute('lang') || '')") or "").lower()
        except Exception:
            return ""

    def session_check(self):
        """Run once at the start of every browser session, before any action. None = go on, or
        'login' | 'challenge' | 'block' | 'other_account' | 'language'.

        - The signed-in account must be `me`: in a list opened while signed in as someone else, the
          buttons would belong to that other account.
        - Instagram must be shown in a language SlowUnfollow reads (WORDS: English, French): every
          check reads button texts. Instagram shows a signed-in account in its own language setting,
          whatever Chrome's language is, so without this an Arabic account would fail safe on every
          action and loop on error pauses. A page that gives no language is read as English; the
          button checks still fail safe."""
        ok, t = self.logged_in()
        if not ok:
            return t
        self.lang = self.page_lang()
        w = words_for(self.lang)
        if w is None:
            return "language"
        self.w = w
        return None

    def _no_button(self, name):
        """Nothing clicked: say which buttons the row showed, so a wording Instagram changed (or a
        language's word missing from WORDS) shows in the log."""
        self.shot(f"nobutton-{name}")
        try:
            seen = (self.js(JS_ROW_STATE, name) or {}).get("buttons")
        except Exception:
            seen = None
        self.log(f"  no matching button for @{name} (Instagram in {self.lang or '?'}; the row shows {seen})")
        return "error_no_button"

    # ---- lists
    def open_list(self, kind):
        from selenium.common.exceptions import ElementClickInterceptedException
        profile = f"https://www.instagram.com/{self.me}/"
        for _ in range(3):
            t = self.load(profile)
            if t:
                return t
            link = self.wait_for(lambda: self.js(JS_OPEN_LINK, self.me, kind, self.w[f"{kind}_link"]), 10)
            if not link:
                continue
            self.js("arguments[0].scrollIntoView({block: 'center'});", link)
            self.pause(1.0, 1.8)
            if not (self.js(JS_HIT_OK, link) and self.js(JS_HIT_OK, link)):
                self.log(f"  {kind} link is covered or moving; reloading instead of clicking")
                continue
            try:
                link.click()
            except ElementClickInterceptedException:
                continue
            self.pause(1.5, 3)
            if self.wait_for(lambda: self.js(JS_LIST_INPUT), 12):
                return None
            t = self.trouble()
            if t:
                return t
            self.shot(f"wrong-click-{kind}")
            self.log(f"  clicking {kind} did not open the list (now at {self.d.current_url}); reloading")
        raise RuntimeError(f"{kind} dialog did not open")

    def search(self, name):
        """'found' | 'none' | 'unknown' in the currently open list dialog."""
        from selenium.webdriver.common.keys import Keys
        box = self.js(JS_LIST_INPUT)
        box.click()
        for _ in range(3):
            box.send_keys(Keys.CONTROL, "a")
            box.send_keys(Keys.BACKSPACE)
            self.pause(0.3, 0.6)
            left = box.get_attribute("value") or ""
            if not left:
                break
            box.send_keys(Keys.BACKSPACE * (len(left) + 2))
            self.pause(0.3, 0.6)
        if box.get_attribute("value"):
            return "unknown"
        for ch in name:
            box.send_keys(ch)
            time.sleep(random.uniform(0.04, 0.16))
        if box.get_attribute("value") != name:
            return "unknown"
        self.pause(2.5, 3.5)
        none = self.w["no_results"]
        state = self.wait_for(lambda: (lambda s: s if s in ("found", "none") else None)(
            self.js(JS_SEARCH_STATE, name, none)), 12)
        if not state:
            return "unknown"
        time.sleep(1.2)
        return state if self.js(JS_SEARCH_STATE, name, none) == state else "unknown"

    # ---- actions on the lists
    def unfollow(self, name, dry):
        t = self.open_list("followers")
        if t:
            return t
        s = self.search(name)
        if s == "found":
            return "skip_follows_you"
        if s != "none":
            return "unknown"
        t = self.open_list("following")
        if t:
            return t
        s = self.search(name)
        if s == "none":
            return "skip_not_following"
        if s != "found":
            return "unknown"
        w = self.w
        btn = self.js(JS_ROW_BUTTON, name, w["following"] + w["requested"], "dialog")
        if not btn:
            return self._no_button(name)
        if dry:
            return "dry"
        btn.click()
        self.pause(1.0, 2.0)
        confirm = self.wait_for(lambda: self.js(JS_CONFIRM_BUTTON, w["unfollow"]), 6)
        if confirm:
            confirm.click()
        self.pause(2.0, 3.5)
        t = self.trouble()
        if t:
            return t
        after = self.js(JS_ROW_BUTTON, name, w["follow"] + w["following"] + w["requested"], "dialog")
        if after is not None and after.text.strip() in w["follow"]:
            return "done"
        self.shot(f"unverified-{name}")
        return "error_unverified"

    def remove(self, name, dry, everyone=False):
        """Remove a follower. Normally only when their row shows "Follow" next to "Remove" (I don't
        follow them = not a mutual). `everyone=True` (the user chose to remove all followers) skips
        that one check; the safe list still applies before this is called."""
        t = self.open_list("followers")
        if t:
            return t
        s = self.search(name)
        if s == "none":
            return "skip_not_follower"
        if s != "found":
            return "unknown"
        w = self.w
        row = self.js(JS_ROW_BUTTONS, name, w["remove"])
        if row is None:
            return self._no_button(name)
        if not any(b in row for b in w["follow"]) and not everyone:
            return "skip_you_follow_them"
        btn = self.js(JS_ROW_BUTTON, name, w["remove"], "dialog")
        if not btn:
            return self._no_button(name)
        if dry:
            return "dry"
        btn.click()
        self.pause(1.0, 2.0)
        confirm = self.wait_for(lambda: self.js(JS_CONFIRM_BUTTON, w["remove"]), 6)
        if not confirm:
            self.shot(f"noconfirm-{name}")
            return "error_no_confirm"
        confirm.click()
        self.pause(2.0, 3.5)
        t = self.trouble()
        if t:
            return t
        st = self.js(JS_ROW_STATE, name) or {}
        if st.get("dialog"):
            if not st.get("row") or not any(b in st.get("buttons", []) for b in w["remove"]):
                return "done"
            self.shot(f"unverified-{name}")
            return "error_unverified"
        self.log(f"  the list closed after removing @{name}; checking again in a fresh list")
        t = self.open_list("followers")
        if t:
            return t
        if self.search(name) == "none":
            return "done"
        self.shot(f"unverified-{name}")
        return "error_unverified"

    def unfollow_everyone(self, name, dry):
        """Unfollow even if they follow back (the user chose 'unfollow everyone')."""
        t = self.open_list("following")
        if t:
            return t
        s = self.search(name)
        if s == "none":
            return "skip_not_following"
        if s != "found":
            return "unknown"
        w = self.w
        btn = self.js(JS_ROW_BUTTON, name, w["following"] + w["requested"], "dialog")
        if not btn:
            return self._no_button(name)
        if dry:
            return "dry"
        btn.click()
        self.pause(1.0, 2.0)
        confirm = self.wait_for(lambda: self.js(JS_CONFIRM_BUTTON, w["unfollow"]), 6)
        if confirm:
            confirm.click()
        self.pause(2.0, 3.5)
        t = self.trouble()
        if t:
            return t
        after = self.js(JS_ROW_BUTTON, name, w["follow"] + w["following"] + w["requested"] + w["follow_back"],
                        "dialog")
        if after is not None and after.text.strip() in w["follow"] + w["follow_back"]:
            return "done"
        self.shot(f"unverified-{name}")
        return "error_unverified"

    # ---- profile pages
    def profile(self, name):
        """dict(buttons, verified, followers:int|None, private) | 'gone' | trouble string."""
        t = self.load(f"https://www.instagram.com/{name}/")
        if t:
            return t
        info = self.wait_for(lambda: (lambda r: r if r and not r.get("loading") else None)(self.js(JS_PROFILE, self.w)), 10)
        if not info:
            return "unknown"
        if info.get("gone"):
            return "gone"
        info["followers"] = parse_count(info.get("followers"), info.get("exact"))
        return info

    def cancel_request(self, name, dry):
        """Cancel a follow request I sent. Only when their profile shows "Requested"; if it shows
        "Following" they accepted since, and nothing is clicked."""
        info = self.profile(name)
        if isinstance(info, str):
            return "skip_gone" if info == "gone" else info
        w = self.w
        b = info["buttons"]
        if any(x in b for x in w["following"]):
            return "skip_accepted"
        if not any(x in b for x in w["requested"]):
            return "skip_not_requested"
        if dry:
            return "dry"
        btn = self.js(JS_ROW_BUTTON, name, w["requested"], "main header") or self.js(
            "return [...document.querySelectorAll('main header button, main header [role=\"button\"]')]"
            ".find(b => arguments[0].includes((b.innerText||'').trim())) || null", w["requested"])
        if not btn:
            self.shot(f"nobutton-{name}")
            self.log(f"  no Requested button on @{name}'s profile (Instagram in {self.lang or '?'}; it shows {b})")
            return "error_no_button"
        btn.click()
        self.pause(1.0, 2.0)
        confirm = self.wait_for(lambda: self.js(JS_CONFIRM_BUTTON, w["cancel_request"]), 6)
        if confirm:
            confirm.click()
        self.pause(2.0, 3.5)
        t = self.trouble()
        if t:
            return t
        again = self.profile(name)                 # verify on a fresh page
        if isinstance(again, dict) and not any(x in again["buttons"] for x in w["requested"]) and \
                any(x in again["buttons"] for x in w["follow"] + w["follow_back"]):
            return "done"
        self.shot(f"unverified-{name}")
        return "error_unverified"

    def answer_request(self, name, accept, dry):
        """EXPERIMENTAL. Accept ("Confirm") or decline ("Delete") a follow request someone sent me
        (private accounts only). Fails safe: no matching row/button = nothing clicked."""
        t = self.load(FOLLOW_REQUESTS_URL)
        if t:
            return t
        label = self.w["confirm"] if accept else self.w["delete"]
        btn = self.wait_for(lambda: self.js(JS_ROW_BUTTON, name, label, "body"), 10)
        if not btn:
            self.shot(f"norequest-{name}")
            return "skip_no_request"
        if dry:
            return "dry"
        btn.click()
        self.pause(2.0, 3.5)
        t = self.trouble()
        if t:
            return t
        if self.js(JS_ROW_BUTTON, name, label, "body") is None:
            return "done"
        self.shot(f"unverified-{name}")
        return "error_unverified"

    # ---- self-test
    def sanity(self, known_mutuals, recent=None):
        """A known mutual must be found in BOTH lists, or the search can't be trusted. Up to 3 tried
        per list (a mutual may have left since the export: those end up in self.lost).
        `recent` = {"followers": last removed, "following": last unfollowed}: each must still be gone."""
        if isinstance(known_mutuals, str):
            known_mutuals = [known_mutuals]
        self.lost = {}
        for kind in ("followers", "following"):
            t = self.open_list(kind)
            if t:
                return t
            for m in [m for m in known_mutuals if m not in self.lost][:3]:
                s = self.search(m)
                if s == "found":
                    break
                if s == "none":
                    self.lost[m] = kind
            else:
                return "search_broken"
            gone = (recent or {}).get(kind)
            if gone and self.search(gone) == "found":
                return f"undone:{kind}:{gone}"
        return "ok"
