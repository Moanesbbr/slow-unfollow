"""A pretend Instagram for engine tests: same methods as browser.Instagram, no browser."""


class Clock:
    def __init__(self, t):
        self.t = float(t)

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class FakeInstagram:
    def __init__(self, me, followers, following, requested=(), received=(), verified=(), counts=None, clock=None):
        self.me = me
        self.followers = set(followers)
        self.following = set(following)
        self.requested = set(requested)
        self.received = set(received)
        self.verified = set(verified)
        self.counts = dict(counts or {})
        self.clock = clock
        self.clicks = []            # (time, kind, user)
        self.d = None
        self.last_used = 0
        self.lost = {}
        self.cfg = {}
        self.block_on_click = None  # n: the n-th click returns 'block'
        self.no_effect = set()      # users whose click silently does nothing
        self.signed_in = True
        self.user = me              # who the browser is signed in as
        self.lang = "en"            # Instagram's page language
        self.started = 0
        self.session_checks = 0

    # lifecycle
    def start(self):
        if not self.d:
            self.d = object()
            self.started += 1
            self.opened_at = self.clock() if self.clock else 0
        self.last_used = self.clock() if self.clock else 0

    def quit(self):
        if self.d and self.clock:
            self.open_seconds = getattr(self, "open_seconds", 0) + self.clock() - self.opened_at
        self.d = None

    def hours_open(self):
        """How long the (pretend) browser has been open in all, in hours."""
        now = self.clock() - self.opened_at if (self.d and self.clock) else 0
        return (getattr(self, "open_seconds", 0) + now) / 3600

    def park(self):
        self.parked = getattr(self, "parked", 0) + 1

    def shot(self, tag):
        return f"shot-{tag}"

    def logged_in(self):
        return (True, None) if self.signed_in else (False, "login")

    def session_check(self):
        self.session_checks += 1
        if not self.signed_in:
            return "login"
        if self.user != self.me:
            return "other_account"
        from slowunfollow.browser import words_for
        if words_for(self.lang) is None:
            return "language"
        return None

    def _click(self, kind, u):
        if not self.signed_in:
            return "login"
        self.clicks.append((self.clock() if self.clock else 0, kind, u))
        if self.block_on_click and len(self.clicks) >= self.block_on_click:
            return "block"
        if u in self.no_effect:
            return "error_unverified"
        return None

    # actions (same results as the real driver)
    def unfollow(self, u, dry):
        if not self.signed_in:
            return "login"
        if u in self.followers:
            return "skip_follows_you"
        if u not in self.following:
            return "skip_not_following"
        if dry:
            return "dry"
        r = self._click("unfollow", u)
        if r:
            return r
        self.following.discard(u)
        return "done"

    def unfollow_everyone(self, u, dry):
        if u not in self.following:
            return "skip_not_following"
        if dry:
            return "dry"
        r = self._click("unfollow", u)
        if r:
            return r
        self.following.discard(u)
        return "done"

    def remove(self, u, dry, everyone=False):
        if not self.signed_in:
            return "login"
        if u not in self.followers:
            return "skip_not_follower"
        if u in self.following and not everyone:
            return "skip_you_follow_them"
        if dry:
            return "dry"
        r = self._click("remove", u)
        if r:
            return r
        self.followers.discard(u)
        return "done"

    def cancel_request(self, u, dry):
        if u in self.following:
            return "skip_accepted"
        if u not in self.requested:
            return "skip_not_requested"
        if dry:
            return "dry"
        r = self._click("cancel_request", u)
        if r:
            return r
        self.requested.discard(u)
        return "done"

    def answer_request(self, u, accept, dry):
        if u not in self.received:
            return "skip_no_request"
        if dry:
            return "dry"
        r = self._click("accept" if accept else "decline", u)
        if r:
            return r
        self.received.discard(u)
        if accept:
            self.followers.add(u)
        return "done"

    def profile(self, u):
        return {"buttons": [], "verified": u in self.verified, "followers": self.counts.get(u, 10), "private": False}

    def sanity(self, known, recent=None):
        self.lost = {}
        for kind, lst in (("followers", self.followers), ("following", self.following)):
            for m in [m for m in known if m not in self.lost][:3]:
                if m in lst:
                    break
                self.lost[m] = kind
            else:
                return "search_broken"
            gone = (recent or {}).get(kind)
            if gone and gone in lst:
                return f"undone:{kind}:{gone}"
        return "ok"
