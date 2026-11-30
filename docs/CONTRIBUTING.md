# 🤝 Contributing to SlowUnfollow

Thanks for helping. Bug reports, fixes for Instagram page changes, translations, docs and ideas
are all welcome. Please read the [Code of Conduct](../CODE_OF_CONDUCT.md) first.

## Ground rules (they don't change)

- **Free and open source.** No pricing, accounts, servers or telemetry. Nothing about the user
  leaves their PC. The one request besides Instagram is the daily update check, which reads
  GitHub's public "latest release" and sends nothing about the user (`slowunfollow/updates.py`).
  Feedback and bug reports open a pre-filled GitHub form the user posts themselves.
- **Never handle a password.** Users sign in on Instagram's own page; the app never types, reads or
  stores a password.
- **No detection evasion.** A human pace and a real browser, nothing else: no fingerprint spoofing,
  no CAPTCHA solving, no proxy rotation.
- **Fail safe.** Every assumption about Instagram's pages lives in `slowunfollow/browser.py`; if it
  can't find exactly what it expects, it clicks nothing.
- **The safety rules in `engine.py`'s docstring come from weeks of real use.** Changing limits,
  pauses or checks needs a strong reason in the pull request.
- **No personal data in the repo.** Never commit an export, a log, a screenshot of a real account or
  a real username, also not in tests or issues. Use made-up names (`fan0001`, `demo.account`).

## Set up

```
git clone https://github.com/Moanesbbr/slow-unfollow.git
cd slow-unfollow
pip install -r requirements.txt
```

Set `SLOWUNFOLLOW_HOME` to a temporary folder for anything you run by hand, so nothing lands in
your real data folder:

```
set SLOWUNFOLLOW_HOME=%TEMP%\slowunfollow-dev
pythonw -m slowunfollow app
```

## Test

```
python -m unittest discover -s tests
```

| File | What it covers |
|---|---|
| `test_core.py` | Reading exports, rules and presets, stats, compare, the command line |
| `test_engine.py` | The engine over simulated days against a pretend Instagram: every limit and safety rule |
| `test_app_logic.py` | One account per install, truthful Start/Stop, typed confirmation, crash log, rename migration |
| `test_ui.py` | Every page builds and renders offscreen in both themes |
| `test_people.py` | People rows in plain words, stars that keep people, the setup, the goal switch, the sent requests, Start with Windows on by default |
| `test_resources.py` | Footprint budgets: disk writes per day, CPU per loop turn, no memory growth, Chrome hours a day, a cheap tray refresh, no repeated action after a crash. `SLOWUNFOLLOW_RESOURCE_LIVE=1` adds the real processes. See [PERFORMANCE.md](PERFORMANCE.md); `python tests/measure_footprint.py --chrome` measures your PC |
| `test_real_export.py` | Runs only on your PC, against your own export in `~/Downloads` (or `SLOWUNFOLLOW_REAL_EXPORT=<zip>`; `=off` skips). Output shows counts only, never usernames |

## Look at the UI

```
python -m slowunfollow.app.preview out
```

renders every page to `out/` as PNG, in the dark and light themes, with made-up demo data. Look at
the images after any UI change. The README screenshots are made this way (into `assets/screenshots/`).

**Design rules** (`slowunfollow/app/theme.py` is the one design system):

- Colours live in `theme.PALETTES`; widgets read `theme.P[...]` when they paint, so both themes work.
- Style with object names in `theme.qss()`, never with `setStyleSheet()` on single widgets.
- Layouts only (no fixed positions). Spacing 4 / 8 / 12 / 16 / 24 / 28 px; radius 8 / 12 / 16.
- Icons come from Windows' icon font (`theme.ICONS`), no image files or icon packages.
- One UI framework: PySide6 + QSS. Please don't add another widget library.

## Fixing an Instagram page change

1. Reproduce it on a test account at the **Gentle** pace, or with the pretend Instagram in
   `tests/fake_instagram.py` when the page answer is known.
2. The screenshot of what went wrong is in the account's `shots\` folder (don't attach it if it
   shows usernames).
3. Fix the `JS_*` snippet or button text in `browser.py`. Keep it failing safe: a page that doesn't
   match exactly must return nothing.
4. Describe the old and new page structure in the pull request (no real usernames).

## Pull requests

- One topic per pull request, with tests for behaviour changes.
- `python -m unittest discover -s tests` passes.
- UI changes: include before/after images from the preview tool.
- Plain, short user-facing text. Don't promise safety ("safe", "no ban"): say what the app does.

## Releasing (maintainers)

1. Set the new version in `pyproject.toml` and `slowunfollow/__init__.py`, and write its section in
   `CHANGELOG.md` (`## [0.2.0] - 2026-12-01`): that text becomes the release notes the app shows.
2. Commit, then tag and push: `git tag v0.2.0 && git push origin v0.2.0`.
3. The `release` workflow runs the tests, builds the app, runs the built app's own `selfcheck`
   (every module it loads later is in the build, and it can start a headless Chrome; a missing part
   stops the release), builds `SlowUnfollow-0.2.0-setup.exe` and creates a
   **draft** release with it. Check it, then press **Publish**. Installed apps offer the update
   within a day (they ignore drafts and pre-releases, and refuse an installer whose SHA-256 doesn't
   match the one GitHub lists).
4. Only the installer goes on a release: no loose `.exe` (it can't run without its `_internal`
   folder) and no portable zip.

Locally: `pip install pyinstaller`, [Inno Setup 6](https://jrsoftware.org/isinfo.php), then
`python packaging/build.py` → `dist/SlowUnfollow-<version>-setup.exe`.

Code that imports something only inside a function (Selenium, pywin32, ...) must name the full
module (`from selenium.webdriver.chrome.options import Options`, not `webdriver.ChromeOptions`), and
the module goes in `slowunfollow/selfcheck.py`'s list: PyInstaller only bundles what it can see.
