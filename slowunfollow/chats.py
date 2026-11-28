"""Your chats, read straight from the full download's zip while you look at them. Nothing is
copied: activity.json only has the index (where each chat is, how many messages, dates).
No Qt here, so it is easy to test."""

from __future__ import annotations

import json
import re
import unicodedata
import zipfile
from collections import namedtuple
from datetime import datetime

from .activity import PartReader
from .snapshot import fix_text

# kind: text | photo | video | voice | link | call | gif | file | unsent
Msg = namedtuple("Msg", "ts me sender text kind uris link reactions")
Thread = namedtuple("Thread", "key folder handle title people n first last files")
KINDS = [("", "All"), ("text", "Text"), ("photo", "Photos"), ("video", "Videos"), ("link", "Links"),
         ("voice", "Voice notes"), ("call", "Calls")]
KIND_WORDS = {"photo": "Photo", "video": "Video", "voice": "Voice note", "link": "Link", "call": "Call",
              "gif": "GIF", "file": "File", "unsent": "Unsent message"}


def threads(act, groups=True, requests=True):
    """The chat index, most messages first."""
    out = [Thread(*row) for row in (act or {}).get("threads") or []]
    return [t for t in out if (groups or t.people <= 2) and (requests or t.folder == "inbox")]


def find(act, handle):
    """The 1:1 chat with an account (by username), or None."""
    handle = (handle or "").lower()
    best = [t for t in threads(act) if t.handle == handle]
    return max(best, key=lambda t: t.n) if best else None


def is_web_link(link):
    """True for an http(s) address. Links in chats come from other people: anything else (file:,
    an app's own scheme, a network share) is never opened."""
    return isinstance(link, str) and link.strip().lower().startswith(("https://", "http://"))


def _fold(s):
    """Lower case without accents, for searching ("é" finds "e")."""
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def _msg(m, me):
    sender = fix_text(m.get("sender_name") or "")
    text = fix_text(m.get("content") or "")
    uris, link, kind = (), "", "text"
    if m.get("photos"):
        kind, uris = "photo", tuple(p.get("uri", "") for p in m["photos"])
    elif m.get("videos"):
        kind, uris = "video", tuple(v.get("uri", "") for v in m["videos"])
    elif m.get("audio_files"):
        kind, uris = "voice", tuple(a.get("uri", "") for a in m["audio_files"])
    elif m.get("gifs"):
        kind = "gif"
    elif m.get("files"):
        kind = "file"
    elif "call_duration" in m:
        kind = "call"
        secs = int(m.get("call_duration") or 0)
        text = text or (f"Call · {secs // 60}:{secs % 60:02d}" if secs else "Missed call")
    elif m.get("is_unsent"):
        kind = "unsent"
    if m.get("share"):
        link = (m["share"] or {}).get("link") or ""
        if kind == "text" and link:
            kind = "link"
        share_text = fix_text((m["share"] or {}).get("share_text") or "")
        if share_text and not text:
            text = share_text
    reactions = tuple(fix_text(r.get("reaction") or "") for r in m.get("reactions") or [])
    ts = m.get("timestamp_ms") or 0
    return Msg(int(ts / 1000), sender == me, sender, text, kind, uris, link, reactions)


class Reader(PartReader):
    """Opens the zip parts once; reads one chat (all its message_N.json files) at a time."""

    def __init__(self, act):
        super().__init__(act)
        self.me = ((act or {}).get("chats") or {}).get("me", "")

    def _load(self, name, part):
        return json.loads(self.read_bytes(name, part).decode("utf-8", "replace"))

    def messages(self, thread):
        """Every message of a chat, oldest first."""
        out = []
        for name, part in thread.files:
            try:
                data = self._load(name, part)
            except (IndexError, KeyError, OSError, ValueError, zipfile.BadZipFile, TypeError):
                continue
            out.extend(_msg(m, self.me) for m in data.get("messages") or [])
        out.sort(key=lambda m: m.ts)
        return out


def make_filter(words="", who="", kind="", start=None, end=None):
    """A test for one message. words: every word must be in the text (any case, any accents);
    who: '' | 'me' | 'them'; kind: '' or one of KINDS; start/end: seconds (end excluded)."""
    terms = [_fold(w) for w in re.split(r"\s+", words.strip()) if w]

    def ok(m):
        if who == "me" and not m.me or who == "them" and m.me:
            return False
        if kind and m.kind != kind:
            return False
        if start and m.ts < start or end and m.ts >= end:
            return False
        if terms:
            t = _fold(m.text) + (" " + m.link.lower() if m.link else "")
            return all(x in t for x in terms)
        return True
    ok.terms = terms
    ok.active = bool(terms or who or kind or start or end)
    return ok


def search_all(act, test, progress=None, limit=2000, groups=True):
    """Messages matching `test` in every chat: [(thread, msg)], newest first (at most `limit`).
    progress(done, total) may return False to stop."""
    reader = Reader(act)
    found = []
    ts = threads(act, groups=groups)
    try:
        for i, t in enumerate(ts):
            for m in reader.messages(t):
                if test(m):
                    found.append((t, m))
            if progress and progress(i + 1, len(ts)) is False:
                break
    finally:
        reader.close()
    found.sort(key=lambda x: -x[1].ts)
    return found[:limit]


def stats(thread, msgs):
    """A line about a chat: 'You sent 52% · since Mar 2017 · last Oct 2026'."""
    mine = sum(m.me for m in msgs)
    bits = []
    if msgs:
        bits.append(f"you sent {round(100 * mine / len(msgs))}%")
    if thread.first:
        bits.append(f"since {datetime.fromtimestamp(thread.first):%b %Y}")
    if thread.last:
        bits.append(f"last {datetime.fromtimestamp(thread.last):%d %b %Y}")
    return " · ".join(bits)
