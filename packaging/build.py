"""Build SlowUnfollow's installer: dist/SlowUnfollow-<version>-setup.exe.

    python packaging/build.py                  the installer (the app folder is built in build/)
    python packaging/build.py --no-installer   only the app folder: build/packaging/app/SlowUnfollow/

Only an installer is published, no portable version: Start with Windows needs the app in a fixed
place, and the uninstaller stops the cleanup before removing it. No one-file build either: it
unpacks itself to a temp folder at every start (also every engine start) and antivirus programs
flag that more often.

Needs: pip install pyinstaller, and Inno Setup 6 (winget install JRSoftware.InnoSetup).
The build is unsigned: Windows SmartScreen warns on first run until it's signed.
"""

from __future__ import annotations

import argparse
import os
import shutil
import struct
import subprocess
import sys
import tomllib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BUILD = os.path.join(ROOT, "build", "packaging")
APP_DIR = os.path.join(BUILD, "app")                 # PyInstaller's output: the folder the installer copies
DIST = os.path.join(ROOT, "dist")
NAME = "SlowUnfollow"

# Qt parts the app never imports. PyInstaller only bundles what's imported, but some hooks pull
# these in through plugins; leaving them out keeps the download smaller.
EXCLUDES = ["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml",
            "PySide6.QtQuick", "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtPdf",
            "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner", "PySide6.QtBluetooth"]

ISCC = [r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe")]


def version():
    with open(os.path.join(ROOT, "pyproject.toml"), "rb") as fh:
        return tomllib.load(fh)["project"]["version"]


def make_icon(path):
    """The app's logo (drawn by Qt in app/main.py) as a multi-size .ico (PNG entries)."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    sys.path.insert(0, ROOT)
    from PySide6 import QtCore, QtGui
    from slowunfollow.app.main import logo_pixmap
    _app = QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])
    pngs = []
    for size in (16, 24, 32, 48, 64, 128, 256):
        buf = QtCore.QBuffer()
        buf.open(QtCore.QIODevice.WriteOnly)
        logo_pixmap(size).save(buf, "PNG")
        pngs.append((size, bytes(buf.data())))
    head = struct.pack("<HHH", 0, 1, len(pngs))
    offset = 6 + 16 * len(pngs)
    entries, data = b"", b""
    for size, png in pngs:
        s = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", s, s, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    with open(path, "wb") as fh:
        fh.write(head + entries + data)


def version_file(path, ver):
    nums = tuple(int(x) for x in (ver.split(".") + ["0", "0", "0"])[:4])
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('ProductName', '{NAME}'),
    StringStruct('FileDescription', '{NAME}'),
    StringStruct('FileVersion', '{ver}'),
    StringStruct('ProductVersion', '{ver}'),
    StringStruct('OriginalFilename', '{NAME}.exe'),
    StringStruct('LegalCopyright', 'MIT License')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])])
""")


def pyinstaller(icon, verfile):
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onedir",
           "--name", NAME, "--icon", icon, "--version-file", verfile,
           "--distpath", APP_DIR, "--workpath", os.path.join(BUILD, "work"), "--specpath", BUILD,
           "--paths", ROOT, "--collect-submodules", "slowunfollow",
           # Selenium 4.5x loads its browser modules lazily (importlib), invisible to PyInstaller
           "--collect-submodules", "selenium.webdriver.chrome",
           "--collect-submodules", "selenium.webdriver.chromium",
           "--collect-submodules", "selenium.webdriver.common",
           "--collect-submodules", "selenium.webdriver.remote",
           # the how-to videos (app/media), played in the app
           "--add-data", f"{os.path.join(ROOT, 'slowunfollow', 'app', 'media')}{os.pathsep}slowunfollow/app/media"]
    for m in EXCLUDES:
        cmd += ["--exclude-module", m]
    cmd.append(os.path.join(HERE, "launcher.py"))
    subprocess.run(cmd, check=True, cwd=ROOT)


def selfcheck():
    """Run the built app's own check (slowunfollow/selfcheck.py): a part missing from the build
    stops it here, before an installer exists."""
    exe = os.path.join(APP_DIR, NAME, NAME + ".exe")
    out = os.path.join(BUILD, "selfcheck.txt")
    if os.path.exists(out):
        os.remove(out)
    env = dict(os.environ, SLOWUNFOLLOW_HOME=os.path.join(BUILD, "selfcheck-home"))
    # --chrome: a headless Chrome on a blank page, as the cleanup starts it (GitHub's runners have Chrome)
    code = subprocess.run([exe, "selfcheck", "--chrome", "--out", out], env=env, timeout=300).returncode
    text = open(out, encoding="utf-8").read() if os.path.exists(out) else "(no result written)\n"
    print("selfcheck:", text, end="")
    if code != 0:
        sys.exit(f"The built app is incomplete (exit code {code}); no installer made.")


def installer(ver, icon):
    iscc = next((p for p in ISCC if os.path.exists(p)), shutil.which("iscc"))
    if not iscc:
        sys.exit("Inno Setup 6 not found (winget install JRSoftware.InnoSetup), or use --no-installer.")
    os.makedirs(DIST, exist_ok=True)
    subprocess.run([iscc, f"/DAppVersion={ver}", f"/DSourceDir={os.path.join(APP_DIR, NAME)}",
                    f"/DOutputDir={DIST}", f"/DIconFile={icon}", os.path.join(HERE, "slowunfollow.iss")],
                   check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-installer", action="store_true")
    args = ap.parse_args()
    ver = version()
    os.makedirs(BUILD, exist_ok=True)
    icon = os.path.join(BUILD, "slowunfollow.ico")
    verfile = os.path.join(BUILD, "version.txt")
    make_icon(icon)
    version_file(verfile, ver)
    pyinstaller(icon, verfile)
    print("app folder:", os.path.join(APP_DIR, NAME))
    selfcheck()
    if not args.no_installer:
        installer(ver, icon)


if __name__ == "__main__":
    main()
