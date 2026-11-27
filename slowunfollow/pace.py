"""Pacing: how fast and when the cleanup acts. Ported from the original bot, unchanged in behaviour:

- hard limits per hour and per 24 h (the 24 h window starts at its first action, not at midnight)
- irregular gaps (skewed: mostly ~1 min, sometimes long), a short break every 8–15 actions, a longer
  "sitting" break every 25–60, a different start/stop time each day, some lighter days
- learned PC hours: it marks every 10-minute slot the PC is on; normal pace until the 24 h budget is
  used, then rest; it only speeds up (never above adaptive_pace.max_per_hour) when the PC is likely
  on for too few hours to finish the budget
- after a block: a long pause, then half speed for a few days

Everything takes a clock and a random generator so tests can simulate days in milliseconds.
"""

from __future__ import annotations

import math
import random
import time
from datetime import datetime, timedelta
from functools import lru_cache

from .store import read_json, write_json

DAY = 24 * 3600
HOUR = 3600
SLOT = 600                      # the day is learned in 10-minute slots
SLOTS = DAY // SLOT
ACTION_SECONDS = 20             # time one action itself takes (search, click, check)


def _mean(r):
    return (r[0] + r[1]) / 2


def slot_of(dt):
    return (dt.hour * 3600 + dt.minute * 60) // SLOT


@lru_cache(maxsize=64)
def _hm(x):
    return datetime.strptime(x, "%H:%M").time()


def in_active_hours(cfg, t):
    cur = datetime.fromtimestamp(t).time()
    a, b = (_hm(x) for x in cfg["active_hours"])
    return a <= cur <= b if a <= b else (cur >= a or cur <= b)


def seconds_until_active(cfg, t):
    for step in range(0, 26 * 60):
        if in_active_hours(cfg, t + step * 60):
            return step * 60
    return HOUR


def full_day(cfg):
    a, b = (_hm(x) for x in cfg["active_hours"])
    span = (b.hour * 3600 + b.minute * 60) - (a.hour * 3600 + a.minute * 60)
    return span % DAY >= 23 * HOUR


def _waits_per_action(cfg):
    lo, hi = cfg["gap_seconds"]
    pb = cfg["pattern_breaking"]
    return (math.sqrt(lo * hi) * math.exp(0.45 ** 2 / 2)
            + pb["long_pause_chance"] * _mean(pb["long_pause_minutes"]) * 60
            + _mean(cfg["break_minutes"]) * 60 / _mean(cfg["break_every_actions"])
            + _mean(pb["session_break_minutes"]) * 60 / _mean(pb["session_actions"]))


def natural_rate(cfg):
    """Actions per hour at pace x1 (about 17–18 with the normal settings)."""
    return 3600 / (ACTION_SECONDS + _waits_per_action(cfg))


def pace_factor(cfg, rate):
    """Stretch (>1) or shrink (<1) the waits so actions come at about `rate` per hour."""
    return min(3.0, max(0.4, (3600 / rate - ACTION_SECONDS) / _waits_per_action(cfg)))


class Uptime:
    """Learns when this PC is usually on. Each minute the engine runs it marks the current
    10-minute slot as "on"; slots never marked count as "off". Recent days weigh more (a day
    `half_life_days` ago counts half), and weekdays and weekends are learned apart once there are
    2 full days of each kind."""

    def __init__(self, cfg, path, clock=time.time):
        self.cfg, self.path, self.clock = cfg, path, clock
        self.data = {"since": clock(), "days": {}}
        d = read_json(path)
        if isinstance(d, dict) and isinstance(d.get("days"), dict):
            self.data = d
        self._cache = {}

    def mark(self, t=None):
        dt = datetime.fromtimestamp(t or self.clock())
        on = self.data["days"].setdefault(dt.strftime("%Y-%m-%d"), [])
        s = slot_of(dt)
        if s in on:
            return
        on.append(s)
        cut = dt - timedelta(days=self.cfg["adaptive_pace"]["learn_days"])
        for k in [k for k in self.data["days"] if k < cut.strftime("%Y-%m-%d")]:
            del self.data["days"][k]
        self.data["since"] = max(self.data["since"], cut.replace(hour=0, minute=0, second=0).timestamp())
        self._cache = {}
        try:
            write_json(self.path, self.data, indent=None)
        except OSError:
            pass

    def days_learned(self):
        return max(0.0, (self.clock() - self.data["since"]) / DAY)

    def profile(self, weekend):
        now = datetime.fromtimestamp(self.clock())
        key = (weekend, int(now.timestamp() // SLOT))
        if key in self._cache:
            return self._cache[key]
        today, cur = now.date(), slot_of(now)
        since = datetime.fromtimestamp(self.data["since"])
        seen = []
        d = since.date()
        while d <= today:
            first = slot_of(since) if d == since.date() else 0
            last = cur if d == today else SLOTS - 1
            if first <= last:
                seen.append((d, first, last, set(self.data["days"].get(d.isoformat(), []))))
            d += timedelta(days=1)
        same = [x for x in seen if (x[0].weekday() >= 5) == weekend]
        full = [x for x in same if x[1] == 0 and x[2] == SLOTS - 1]
        use = same if len(full) >= 2 else seen
        hl = self.cfg["adaptive_pace"]["half_life_days"]
        num, den = [0.15] * SLOTS, [0.3] * SLOTS          # weak prior: 50/50 where nothing is known
        for d, first, last, on in use:
            w = 0.5 ** ((today - d).days / hl)
            for s in range(first, last + 1):
                den[s] += w
                num[s] += w * (s in on)
        raw = [n / m for n, m in zip(num, den)]
        prof = [raw[s - 1] * 0.25 + raw[s] * 0.5 + raw[(s + 1) % SLOTS] * 0.25 for s in range(SLOTS)]
        self._cache = {k: v for k, v in self._cache.items() if k[1] == key[1]}
        self._cache[key] = prof
        return prof

    def chance(self, t):
        dt = datetime.fromtimestamp(t)
        return self.profile(dt.weekday() >= 5)[slot_of(dt)]

    def expected_hours(self, start, end):
        tot, t = 0.0, start
        while t < end:
            if in_active_hours(self.cfg, t):
                p = self.chance(t)
                p += (1 - p) * math.exp(-(t - start) / (0.75 * HOUR))   # on now -> likely on a while
                tot += p * min(300, end - t) / HOUR
            t += 300
        return tot

    def usual_hours(self, weekend):
        prof = self.profile(weekend)
        out, start = [], None
        for s in range(SLOTS + 1):
            on = s < SLOTS and prof[s] >= 0.5
            if on and start is None:
                start = s
            elif not on and start is not None:
                out.append(f"{start * SLOT // 3600:02d}:{start * SLOT % 3600 // 60:02d}-"
                           f"{s * SLOT // 3600 % 24:02d}:{s * SLOT % 3600 // 60:02d}")
                start = None
        return ", ".join(out) or "none yet"

    def by_hour(self, weekend):
        """24 numbers 0..1: chance the PC is on in each hour (for the dashboard strip)."""
        prof = self.profile(weekend)
        return [sum(prof[h * 6:h * 6 + 6]) / 6 for h in range(24)]


class Pacer:
    """Decides waits and limits. Works on the engine's state dict (st) so it all survives restarts."""

    def __init__(self, cfg, st, uptime, clock=time.time, rng=None, log=None):
        self.cfg, self.st, self.uptime, self.clock = cfg, st, uptime, clock
        self.rng = rng or random.Random()
        self.log = log or (lambda *a: None)
        self.plan_logged = (0, 0.0)
        st.setdefault("actions", [])            # timestamps of actions (last 48 h)
        st.setdefault("hour", {"start": clock(), "stats": {}})
        st.setdefault("window", None)           # {"start", "cap", "stats"}
        st.setdefault("total", {})
        st.setdefault("since_break", 0)
        st.setdefault("break_after", self.rng.randint(*cfg["break_every_actions"]))
        st.setdefault("next_action_at", 0)

    # ---- counters
    def bump(self, key, n=1):
        for bucket in (self.st["hour"]["stats"], self.st["total"], (self.st["window"] or {}).get("stats", {})):
            bucket[key] = bucket.get(key, 0) + n

    def record_action(self, kind_key=None):
        self.st["actions"].append(self.clock())
        self.bump("actions")
        if kind_key:
            self.bump(kind_key)

    def slowdown(self):
        return self.cfg["after_block_slowdown"]["factor"] if self.st.get("slow_until", 0) > self.clock() else 1.0

    def hour_cap(self):
        h = self.st.setdefault("hour_cap", {"cap": 0, "at": 0})
        if self.clock() - h["at"] > HOUR or not h["cap"]:
            h["cap"] = self.rng.randint(*self.cfg["limits"]["per_hour"])
            h["at"] = self.clock()
        return max(1, int(h["cap"] * self.slowdown()))

    def open_window_if_needed(self):
        w = self.st.get("window")
        if not w or self.clock() >= w["start"] + DAY:
            cap = self.rng.randint(*self.cfg["limits"]["per_day"])
            pb = self.cfg["pattern_breaking"]
            if self.rng.random() < pb["light_day_chance"]:
                cap = int(cap * self.rng.uniform(*pb["light_day_factor"]))
            self.st["window"] = {"start": self.clock(), "cap": cap, "stats": {}}
            self.log(f"new 24 h window: cap {cap} (x{self.slowdown():.1f} slowdown)")

    def window_cap(self):
        w = self.st.get("window")
        return int(w["cap"] * self.slowdown()) if w else 0

    def summaries(self):
        """Close the hour / 24 h window when due. Returns (hour_line, window_line_or_None)."""
        t = self.clock()
        out = [None, None]
        hr = self.st["hour"]
        if t - hr["start"] >= HOUR:
            if any(hr["stats"].values()):
                out[0] = (hr["start"], t, dict(hr["stats"]))
            self.st["hour"] = {"start": t, "stats": {}}
        w = self.st.get("window")
        if w and t >= w["start"] + DAY:
            out[1] = dict(w)
            self.st["window"] = None
        self.st["actions"] = [a for a in self.st["actions"] if a > t - 2 * DAY]
        return out

    # ---- waiting
    def wait_needed(self):
        t = self.clock()
        w = self.st.get("window")
        if w and t < w["start"] + DAY and w["stats"].get("actions", 0) >= self.window_cap():
            return w["start"] + DAY - t + self.rng.uniform(60, 600), "24 h limit reached"
        recent = [a for a in self.st["actions"] if a > t - HOUR]
        if len(recent) >= self.hour_cap():
            return recent[0] + HOUR - t + self.rng.uniform(30, 180), "hourly limit reached"
        if self.st["next_action_at"] > t:
            return self.st["next_action_at"] - t, "gap"
        return 0, ""

    def plan(self):
        ap = self.cfg["adaptive_pace"]
        t = self.clock()
        w = self.st.get("window")
        if w and t < w["start"] + DAY:
            cap, done, end = self.window_cap(), w["stats"].get("actions", 0), w["start"] + DAY
        else:
            cap, done, end = int(_mean(self.cfg["limits"]["per_day"]) * self.slowdown()), 0, t + DAY
        left = max(0, cap - done)
        hours = self.uptime.expected_hours(t, end)
        rate = min(max(left / max(hours, 0.25), natural_rate(self.cfg) * self.slowdown()),
                   ap["max_per_hour"] * self.slowdown())
        factor = pace_factor(self.cfg, rate) if ap["enabled"] else 1.0
        weekend = datetime.fromtimestamp(t).weekday() >= 5
        self.st["plan"] = {"at": t, "left": left, "hours": round(hours, 2), "rate": round(rate, 1),
                           "factor": round(factor, 2), "days": round(self.uptime.days_learned(), 1),
                           "usual": self.uptime.usual_hours(weekend),
                           "by_hour": [round(x, 2) for x in self.uptime.by_hour(weekend)]}
        last_at, last_f = self.plan_logged
        if t - last_at > 1800 or abs(factor - last_f) > 0.15 * max(last_f, 0.1):
            self.plan_logged = (t, factor)
            self.log(f"pace: {left} left in this 24 h window, PC likely on ~{hours:.1f} h more -> "
                     f"aiming ~{rate:.0f}/h (waits x{factor:.2f})")
        return factor

    def human_gap(self, factor=1.0):
        lo, hi = self.cfg["gap_seconds"]
        pb = self.cfg["pattern_breaking"]
        gap = self.rng.lognormvariate(math.log((lo * hi) ** 0.5), 0.45) * factor
        gap = min(max(gap, lo * 0.7), hi * 2.5 * max(factor, 1))
        if self.rng.random() < pb["long_pause_chance"]:
            gap += self.rng.uniform(*pb["long_pause_minutes"]) * 60 * factor
        return gap

    def jitter_wait(self):
        """Seconds to wait because of today's random start/stop (0 = go)."""
        if full_day(self.cfg):
            return 0
        pb = self.cfg["pattern_breaking"]
        now = datetime.fromtimestamp(self.clock())
        a, b = (_hm(x) for x in self.cfg["active_hours"])
        day0 = datetime.combine(now.date(), a)
        if a > b and now.time() <= b:
            day0 -= timedelta(days=1)
        day1 = datetime.combine(day0.date(), b)
        if day1 <= day0:
            day1 += timedelta(days=1)
        key = day0.strftime("%Y-%m-%d")
        j = self.st.get("day_jitter")
        if not j or j["date"] != key:
            j = {"date": key, "start": self.rng.uniform(*pb["daily_start_jitter_minutes"]) * 60,
                 "end": self.rng.uniform(*pb["daily_end_jitter_minutes"]) * 60}
            self.st["day_jitter"] = j
            self.log(f"today's rhythm: starts {(day0 + timedelta(seconds=j['start'])):%H:%M}, "
                     f"stops {(day1 - timedelta(seconds=j['end'])):%H:%M} at the latest")
        start = day0 + timedelta(seconds=j["start"])
        end = day1 - timedelta(seconds=j["end"])
        if now < start:
            return (start - now).total_seconds()
        return 60 if now > end else 0

    def after_action(self):
        """Set the time of the next action: a gap, a short break, or the end of a sitting."""
        t = self.clock()
        pb = self.cfg["pattern_breaking"]
        try:
            f = self.plan()
        except Exception as e:                 # never let the planner stop the cleanup
            self.log(f"pace plan failed ({e}), using normal pace")
            f = 1.0
        st = self.st
        st["since_break"] += 1
        st["session_left"] = st.get("session_left") or self.rng.randint(*pb["session_actions"])
        st["session_left"] -= 1
        if st["session_left"] <= 0:
            mins = self.rng.uniform(*pb["session_break_minutes"]) * f
            st["next_action_at"] = t + mins * 60
            st["session_left"] = self.rng.randint(*pb["session_actions"])
            st["since_break"] = 0
            st["break_after"] = self.rng.randint(*self.cfg["break_every_actions"])
            self.log(f"end of this sitting: away for {mins:.0f} min")
        elif st["since_break"] >= st["break_after"]:
            mins = self.rng.uniform(*self.cfg["break_minutes"]) * f
            st["next_action_at"] = t + mins * 60
            st["since_break"] = 0
            st["break_after"] = self.rng.randint(*self.cfg["break_every_actions"])
            self.log(f"taking a {mins:.1f} min break")
        else:
            st["next_action_at"] = t + self.human_gap(f)

    def eta_days(self, left):
        """Rough days to finish `left` actions at the daily limits."""
        per_day = _mean(self.cfg["limits"]["per_day"]) * self.slowdown()
        return round(left / per_day, 1) if per_day else None
