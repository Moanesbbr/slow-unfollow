"""Is this install complete? Imports everything the app loads only later (when Chrome starts, at
sign-in, when the startup shortcut is made), so a build that lacks a part fails here, at build time,
and not on the user's PC hours later.

    SlowUnfollow.exe selfcheck --out result.txt     (the installed app has no console)
    python -m slowunfollow selfcheck --chrome       also start a headless Chrome on a blank page

0.1.0 and 0.1.1 shipped without Selenium's Chrome modules (Selenium 4.5x loads them lazily and
PyInstaller didn't see them); every cleanup turn failed with ModuleNotFoundError. This is the check
that would have stopped those builds.
"""

from __future__ import annotations

import importlib
import os
import sys

# Imported only inside functions, so a packager may leave them out. Keep in step with the code.
MODULES = [
    "selenium.webdriver.chrome.options",
    "selenium.webdriver.chrome.webdriver",
    "selenium.webdriver.chrome.service",
    "selenium.webdriver.common.keys",
    "selenium.webdriver.common.selenium_manager",
    "selenium.common.exceptions",
    "psutil",
    "PySide6.QtWidgets",
    "PySide6.QtGui",
    "PySide6.QtNetwork",
    "PySide6.QtMultimedia",                 # the how-to videos and Memories' player
    "PySide6.QtMultimediaWidgets",
    "slowunfollow.engine",
    "slowunfollow.updates",
    "slowunfollow.app.main",
    "slowunfollow.app.menus",
    "slowunfollow.app.pages",
]
WINDOWS_MODULES = ["win32gui", "win32process", "win32con", "pythoncom", "win32com.shell.shell"]


def problems():
    """What's missing, as plain lines; empty when the install is complete."""
    out = []
    names = MODULES + (WINDOWS_MODULES if sys.platform == "win32" else [])
    for name in names:
        try:
            importlib.import_module(name)
        except Exception as e:
            out.append(f"{name}: {type(e).__name__}: {e}")
    try:
        from selenium.webdriver.chrome.options import Options
        Options().add_argument("--headless")
    except Exception as e:
        out.append(f"Chrome options: {type(e).__name__}: {e}")
    try:
        import selenium.webdriver.common as common
        exe = "selenium-manager.exe" if sys.platform == "win32" else "selenium-manager"
        sub = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux-x86_64")
        path = os.path.join(os.path.dirname(common.__file__), sub, exe)
        if not os.path.isfile(path):
            out.append(f"Selenium Manager missing: {path}")
    except Exception as e:
        out.append(f"Selenium Manager: {type(e).__name__}: {e}")
    try:
        from .app import download_guide
        for which in download_guide.VIDEOS:
            if not os.path.isfile(download_guide.video_path(which)):
                out.append(f"how-to video missing: {download_guide.video_path(which)}")
    except Exception as e:
        out.append(f"how-to videos: {type(e).__name__}: {e}")
    return out


def chrome_problem():
    """Start Chrome the way the cleanup does (Selenium Manager finds Chrome and ChromeDriver), but
    headless, on a blank page, with a throw-away profile; None when it works."""
    import shutil
    import tempfile
    os.environ["SE_AVOID_STATS"] = "true"
    profile = tempfile.mkdtemp(prefix="slowunfollow-selfcheck-")
    try:
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.webdriver import WebDriver
        opts = Options()
        opts.add_argument("--headless=new")
        opts.add_argument(f"--user-data-dir={profile}")
        d = WebDriver(options=opts)
        try:
            d.get("about:blank")
        finally:
            d.quit()
        return None
    except Exception as e:
        first = (str(e).strip().splitlines() or [""])[0][:200]
        return f"Chrome did not start: {type(e).__name__}: {first}"
    finally:
        shutil.rmtree(profile, ignore_errors=True)


def main(out_file=None, chrome=False):
    found = problems()
    if chrome and not found:
        p = chrome_problem()
        if p:
            found.append(p)
    text = "ok\n" if not found else "".join(f"MISSING {p}\n" for p in found)
    if out_file:
        with open(out_file, "w", encoding="utf-8") as fh:
            fh.write(text)
    elif sys.stdout:
        sys.stdout.write(text)
    return 1 if found else 0
