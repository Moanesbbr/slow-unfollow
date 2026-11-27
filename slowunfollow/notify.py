"""Notifications: a Windows toast, and optionally a Discord webhook (the user pastes their own
webhook URL in Settings; nothing is sent anywhere otherwise)."""

from __future__ import annotations

import json
import os
import subprocess
import urllib.request
from datetime import datetime, timezone

TOAST_PS = r"""
[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime] > $null
[Windows.UI.Notifications.ToastNotification,Windows.UI.Notifications,ContentType=WindowsRuntime] > $null
$x=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$n=$x.GetElementsByTagName('text')
$null=$n.Item(0).AppendChild($x.CreateTextNode($env:MUT_T))
$null=$n.Item(1).AppendChild($x.CreateTextNode($env:MUT_M))
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe').Show([Windows.UI.Notifications.ToastNotification]::new($x))
"""

COLORS = {"info": 0x5B9DFF, "good": 0x3ECF8E, "warn": 0xF0B429, "urgent": 0xFF5D5D}


class Notifier:
    def __init__(self, cfg, log=None):
        self.cfg = cfg
        self.log = log or (lambda *a: None)
        self.sent = []                       # (title, message, level), kept for tests and the app

    def send(self, title, message, level="info"):
        self.log(f"NOTIFY [{level}] {title} | {message}")
        self.sent.append((title, message, level))
        n = self.cfg.get("notify", {})
        if n.get("windows") and os.name == "nt":
            self._toast(title, message)
        if n.get("discord_webhook"):
            self._discord(n["discord_webhook"], title, message, level)

    def _toast(self, title, message):
        try:
            env = dict(os.environ, MUT_T=title[:120], MUT_M=message[:400])
            subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", TOAST_PS],
                           env=env, timeout=30, capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except Exception as e:
            self.log(f"toast failed: {e}")

    def _discord(self, url, title, message, level):
        body = json.dumps({"username": "SlowUnfollow",
                           "embeds": [{"title": title[:250], "description": message[:3900],
                                       "color": COLORS.get(level, COLORS["info"]),
                                       "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}]
                           }).encode("utf-8")
        try:
            # Discord rejects Python's default user agent; send a plain generic one.
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json",
                                                                  "User-Agent": "slowunfollow/0.1"})
            urllib.request.urlopen(req, timeout=15).read()
        except Exception as e:
            self.log(f"discord failed: {e}")


class SilentNotifier(Notifier):
    """For tests and dry runs from the command line: records, sends nothing."""

    def send(self, title, message, level="info"):
        self.log(f"NOTIFY [{level}] {title} | {message}")
        self.sent.append((title, message, level))
