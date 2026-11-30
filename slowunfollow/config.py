"""Per-account settings (settings.json in the account's data folder), with defaults.

The pace numbers come from 5 days of real use on one account (150–200 actions per 24 h with no
block). Instagram publishes no limits; going faster is the user's own risk.
"""

from __future__ import annotations

import copy
import json
import os

from . import rules, store

PACES = {
    # actions per hour, actions per 24 h, seconds between actions
    "gentle": {"limits": {"per_hour": [10, 20], "per_day": [60, 100]}, "gap_seconds": [60, 150]},
    "normal": {"limits": {"per_hour": [30, 50], "per_day": [150, 200]}, "gap_seconds": [35, 95]},
    "fast":   {"limits": {"per_hour": [35, 50], "per_day": [200, 250]}, "gap_seconds": [30, 80]},
}

DEFAULTS = {
    "pace": "normal",
    "limits": copy.deepcopy(PACES["normal"]["limits"]),
    "gap_seconds": [35, 95],
    "break_every_actions": [8, 15],
    "break_minutes": [3, 12],
    "pattern_breaking": {
        "long_pause_chance": 0.07, "long_pause_minutes": [2, 7],
        "session_actions": [25, 60], "session_break_minutes": [20, 75],
        "daily_start_jitter_minutes": [0, 75], "daily_end_jitter_minutes": [0, 90],
        "light_day_chance": 0.18, "light_day_factor": [0.5, 0.8]},
    "active_hours": ["08:00", "02:00"],          # past midnight: many people are on Instagram late
    "adaptive_pace": {"enabled": True, "max_per_hour": 30, "half_life_days": 4, "learn_days": 28},
    "block_pause_hours": 48,
    "after_block_slowdown": {"factor": 0.5, "days": 3},
    "sanity_check_every_actions": 10,
    "hide_browser": True,
    "notify": {"windows": True, "discord_webhook": ""},
    "watch_downloads": True,
    "fresh_reminder_days": 7,        # remind to get fresh lists after this many days (0 = never)
    "rules": copy.deepcopy(rules.DEFAULTS),
    "accepted_risk": False,                 # first-run notice acknowledged
}


def merge(cfg, defaults):
    for k, v in defaults.items():
        if k not in cfg:
            cfg[k] = copy.deepcopy(v)
        elif isinstance(v, dict) and isinstance(cfg[k], dict):
            merge(cfg[k], v)
    return cfg


def path(account):
    return os.path.join(store.account_dir(account), "settings.json")


def load(account):
    p = path(account)
    cfg = {}
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as fh:
                cfg = json.load(fh)
        except (OSError, ValueError):
            cfg = {}
    cfg.pop("dry_run", None)                    # Test mode, removed after 0.1.0
    if cfg.get("active_hours") == ["08:00", "23:30"] and not cfg.get("active_hours_set"):
        cfg["active_hours"] = list(DEFAULTS["active_hours"])   # the old default, never chosen: the new one (0.1.8)
    return merge(cfg, DEFAULTS)


def save(account, cfg):
    store.write_json(path(account), cfg)


def set_pace(cfg, name):
    p = PACES[name]
    cfg["pace"] = name
    cfg["limits"] = copy.deepcopy(p["limits"])
    cfg["gap_seconds"] = list(p["gap_seconds"])
    return cfg
