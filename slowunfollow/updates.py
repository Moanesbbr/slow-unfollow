"""New versions: the app asks GitHub for the latest release, at most once a day (Settings can turn
it off), and offers to install it.

What leaves the PC: one HTTPS request to GitHub's public API, with nothing about you or your
account in it (no ID, no username, no counts). GitHub sees your IP address, like any web page.

Installing: the release's installer is downloaded over HTTPS from the project's GitHub release,
its size and SHA-256 are checked against what GitHub lists for that file (refused if they differ
or GitHub lists no checksum), then it runs silently. The installer stops the cleanup for the
update (`quit --for-update`: not marked as stopped), replaces the app and opens it again; the app
then starts the cleanup again.

Only the installed app updates itself. Run from source, it points to the release page instead.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

from . import __version__

REPO = "Moanesbbr/slow-unfollow"
REPO_URL = f"https://github.com/{REPO}"
RELEASES_URL = f"{REPO_URL}/releases"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
ASSET = re.compile(r"^SlowUnfollow-(\d+(?:\.\d+)*)-setup\.exe$")
CHECK_EVERY = 24 * 3600
USER_AGENT = "SlowUnfollow-update-check"        # generic: says nothing about the user


def parse_version(text):
    """'v0.1.2' → (0, 1, 2); anything after the numbers (-beta…) is ignored. None if no number."""
    m = re.match(r"^\s*v?(\d+(?:\.\d+)*)", text or "")
    return tuple(int(x) for x in m.group(1).split(".")) if m else None


def is_newer(version, current=__version__):
    a, b = parse_version(version), parse_version(current)
    if not a or not b:
        return False
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def installed():
    """True for the installed app (SlowUnfollow.exe), which can update itself."""
    return bool(getattr(sys, "frozen", False))


def parse_release(data):
    """GitHub's 'latest release' answer → what the app needs, or None (draft, prerelease, no installer)."""
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        return None
    version = parse_version(data.get("tag_name", ""))
    if not version:
        return None
    for a in data.get("assets") or []:
        if ASSET.match(a.get("name", "")):
            digest = a.get("digest") or ""
            return {
                "version": ".".join(map(str, version)),
                "notes": (data.get("body") or "").strip(),
                "page": data.get("html_url") or RELEASES_URL,
                "asset_name": a["name"],
                "asset_url": a.get("browser_download_url", ""),
                "size": int(a.get("size") or 0),
                "sha256": digest.split(":", 1)[1].lower() if digest.startswith("sha256:") else "",
            }
    return None


def latest(timeout=10):
    """The latest release (see parse_release). Raises OSError/ValueError when GitHub can't be read."""
    req = urllib.request.Request(API_LATEST, headers={"User-Agent": USER_AGENT,
                                                      "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return parse_release(json.loads(r.read().decode("utf-8")))


def due(app_settings, now=None):
    """A daily check is due: on (the default) and the last one is a day old."""
    s = app_settings or {}
    if not s.get("check_updates", True):
        return False
    return (now or time.time()) - float(s.get("update_checked_at") or 0) >= CHECK_EVERY


def download(info, progress=None, timeout=30):
    """Download the installer into a temp folder and check it. Returns its path. Raises ValueError
    when it doesn't match what GitHub lists, OSError when the download fails."""
    if not info.get("asset_url", "").startswith(f"https://github.com/{REPO}/releases/download/"):
        raise ValueError("The download doesn't come from SlowUnfollow's own GitHub releases.")
    if not info.get("sha256"):
        raise ValueError("GitHub lists no checksum for this installer, so it can't be checked.")
    folder = os.path.join(tempfile.gettempdir(), "SlowUnfollow-update")
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, info["asset_name"])
    h, got = hashlib.sha256(), 0
    req = urllib.request.Request(info["asset_url"], headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r, open(path + ".part", "wb") as fh:
        while True:
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            fh.write(chunk)
            h.update(chunk)
            got += len(chunk)
            if progress:
                progress(got, info.get("size") or 0)
    if (info.get("size") and got != info["size"]) or h.hexdigest() != info["sha256"]:
        os.remove(path + ".part")
        raise ValueError("The downloaded installer doesn't match the release: it was not run.")
    os.replace(path + ".part", path)
    return path


def run_installer(path):
    """Start the installer, silent, on its own (it closes this app; it opens it again when done)."""
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([path, "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], creationflags=flags,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     close_fds=True)
