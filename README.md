<div align="center">

<img src="assets/banner.svg" alt="SlowUnfollow: unfollow at human pace, never sees your password" width="100%">

# SlowUnfollow

#### Unfollow at human pace. Never sees your password.

[![tests](https://github.com/Moanesbbr/slow-unfollow/actions/workflows/tests.yml/badge.svg)](https://github.com/Moanesbbr/slow-unfollow/actions/workflows/tests.yml)
[![Last commit](https://img.shields.io/github/last-commit/Moanesbbr/slow-unfollow?color=a5c8ff)](https://github.com/Moanesbbr/slow-unfollow/commits/main)
[![Stars](https://img.shields.io/github/stars/Moanesbbr/slow-unfollow?style=flat&color=f9a8d4)](https://github.com/Moanesbbr/slow-unfollow/stargazers)
![License: MIT](https://img.shields.io/badge/license-MIT-8b7cf6)
![Platform: Windows 10 / 11](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-60a5fa)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-f9a8d4)
![UI: PySide6](https://img.shields.io/badge/UI-PySide6%20(Qt)-86efac)
![Telemetry: none](https://img.shields.io/badge/telemetry-none-d9f99d)
![Password: never seen](https://img.shields.io/badge/your%20password-never%20seen-fdba74)

[Features](#-features) · [Screenshots](#-screenshots) · [Get started](#-get-started) ·
[How it works](#-how-it-works) · [Limitations](#%EF%B8%8F-limitations) · [FAQ](#-faq)

</div>

---

## 💡 Introduction

**SlowUnfollow** is a free, open-source (MIT) Windows app that shows who doesn't follow you back
on Instagram and cleans up your account at a slow, human pace while you work. It reads Instagram's
official data download to show what the Instagram app doesn't: ghost followers, who unfollowed you
between downloads, follower history since your first follower, and old pending follow requests.
You sign in on Instagram's own page inside the app, so it never sees your password, and nothing
leaves your PC.

<p align="center"><img src="assets/screenshots/dark-01-home.png" alt="SlowUnfollow home: a cleanup running at human pace" width="90%"></p>

> [!NOTE]
> **Early preview (0.1.0, not released yet).** Insights, Changes and the safe list work today.
> The automatic cleanup passes its tests (including weeks of simulated runs), but hasn't finished
> live runs on real accounts yet. If you try it: start with **Test mode** (Settings), which looks
> everything up and clicks nothing.

> [!IMPORTANT]
> Instagram's terms don't allow automated actions, and Instagram may limit or block accounts that
> use them. SlowUnfollow is built to lower that risk (slow pace, a real browser, live checks before
> every click, automatic pauses), but no tool can promise your account's safety. You use it on
> your own account, at your own risk. SlowUnfollow isn't affiliated with Instagram or Meta.

---

## ✨ Features

| | |
|---|---|
| 📊 **Insights** | Followers, following, mutuals, who doesn't follow you back, fans, your pending requests, followers gained per year, busy days (follow waves), Close Friends who don't follow you, username history |
| 🧹 **Cleanup** | Presets: keep only mutuals · unfollow non-followers · remove fans · cancel my pending requests (plus "everyone" presets for a fresh start) |
| 🛡️ **Keep filters** | Close Friends · favorites · followers you sent a request to · follows newer than N days · names containing … · verified accounts · accounts with N+ followers (checked live on their profile) |
| 🎯 **Only filters** | Usernames that look like bots · date range · oldest or newest first · at most N |
| 📨 **Requests** | Cancel follow requests you sent that were never accepted. Accept or decline requests you received (experimental) |
| 🔁 **Changes** | Compare two downloads: who stopped following you, new followers, who stopped following you back, accepted requests, renamed accounts, people you removed who came back |
| ⭐ **Safe list** | Never-touch list with autocomplete, tags, per-feature scope, one-click import of Close Friends / favorites / mutuals |
| 🌗 **Dark & light** | A calm dashboard in both themes, a collapsible sidebar, everything readable at a glance |

You always see the full list first and tick who goes. Nothing happens until you press **Start**.

### 🪶 Light on your PC

Start it and forget it's there until it's done. Measured with a 4,000-action cleanup:

| | RAM | CPU | |
|---|---|---|---|
| App in the tray | **10 MB** | **0.00 %** | always |
| Cleanup engine | **33 MB** | **0.00 %** between actions | ~26 MB written to disk a day |
| Its Chrome window (hidden) | ~600 MB | ~1 % of one core | only ~4.5 h a day, in short sittings; closed the rest of the time |

Details, method and the tests that keep it this way: **[docs/PERFORMANCE.md](docs/PERFORMANCE.md)**.

---

## 📸 Screenshots

<table>
  <tr>
    <td><img src="assets/screenshots/dark-02-insights.png" alt="Insights"></td>
    <td><img src="assets/screenshots/dark-03-cleanup.png" alt="Cleanup preview"></td>
  </tr>
  <tr>
    <td align="center"><b>Insights</b>: what Instagram doesn't show you</td>
    <td align="center"><b>Cleanup</b>: see and tick every account first</td>
  </tr>
  <tr>
    <td><img src="assets/screenshots/light-01-home.png" alt="Home in the light theme"></td>
    <td><img src="assets/screenshots/light-08-settings.png" alt="Settings in the light theme"></td>
  </tr>
  <tr>
    <td align="center"><b>Home</b>: progress, pace and the next accounts</td>
    <td align="center"><b>Settings</b>: pace, active hours, test mode, theme</td>
  </tr>
</table>

<details>
<summary>All pages, dark and light</summary>

| Dark | Light |
|---|---|
| ![](assets/screenshots/dark-04-requests.png) | ![](assets/screenshots/light-04-requests.png) |
| ![](assets/screenshots/dark-05-changes.png) | ![](assets/screenshots/light-05-changes.png) |
| ![](assets/screenshots/dark-06-safe.png) | ![](assets/screenshots/light-06-safe.png) |
| ![](assets/screenshots/dark-07-activity.png) | ![](assets/screenshots/light-07-activity.png) |
| ![](assets/screenshots/dark-00-home-narrow-sidebar.png) | ![](assets/screenshots/light-02-insights.png) |

The screenshots use made-up demo data (`python -m slowunfollow.app.preview`), never a real account.
</details>

---

## ⚡ Get started

**You need:** Windows 10 or 11, [Google Chrome](https://www.google.com/chrome/), and
[Python 3.11+](https://www.python.org/downloads/) (a one-click installer is on the
[roadmap](#%EF%B8%8F-roadmap)).

```
git clone https://github.com/Moanesbbr/slow-unfollow.git
cd slow-unfollow
pip install -r requirements.txt
pythonw -m slowunfollow app
```

The app walks you through the rest:

1. **Get your data from Instagram.** Only "Followers and following", JSON, all time: it usually
   arrives within minutes. Step by step, with every menu name: **[docs/instructions.md](docs/instructions.md)**.
2. **Drop the zip into the app.** It finds it in your Downloads folder by itself.
3. **Look around.** Insights, who doesn't follow you back, your oldest followers.
4. **Pick a cleanup, untick anyone you want to keep, press Start.**
5. **Sign in on Instagram's own page** in the window the app opens. Then close the window: the
   cleanup keeps going from the tray.

---

## 🛡️ How it stays safe

- **Two checks must agree.** The download says the account qualifies, and a live check right
  before the action agrees. A follower is only removed if their row in your Followers list shows
  "Follow" next to "Remove", which means you don't follow them.
- **It checks who is signed in.** Every time its browser starts, before any action, it checks that
  the signed-in account is the one from your download and that Instagram is shown in English.
  Otherwise it clicks nothing and tells you what to change.
- **Limits per hour and per 24 h.** 150–200 actions a day at most on the normal pace (60–100 on
  gentle). Gaps are irregular, with breaks every 8–15 actions and longer ones every 25–60. Each day
  starts and stops at a different time, and some days are lighter.
- **It stops on any sign of trouble.** An "action blocked" message, or two clicks with no visible
  effect, means a 48 h pause and then half speed for 3 days. On a login page or a security check it
  stops and asks you; it never solves those itself.
- **Self-tests.** Every 10 actions a known mutual must be found in both of your lists, and the last
  removed account must still be gone. If Instagram quietly undoes actions, it pauses.
- **Removals ask for a typed confirmation.** Instagram has no undo for removing a follower, so you
  type how many before they're queued.
- **It survives the PC switching off.** Each action is recorded before the click, so an action that
  was cut off still counts against the limits.
- **Your safe list wins, always.** It is re-read before every single action, even mid-cleanup.

---

## 📐 How it works

```mermaid
flowchart LR
    A["📦 Instagram's data download<br/>(zip, JSON)"] --> B["Snapshot<br/>followers · following · requests"]
    B --> C["Insights &<br/>Changes"]
    B --> D["Rules<br/>presets · filters · safe list"]
    D --> E["Preview<br/>you tick who goes"]
    E --> F["Queue"]
    F --> G["Engine<br/>pace · limits · pauses"]
    G --> H["Chrome, its own profile<br/>live check → click → verify"]
    H --> I(("Instagram"))
    H -. "block · sign-in · wrong account" .-> G
```

The **app** (PySide6) never touches Instagram. It hands a queue to the **engine**, a separate
background process, so closing the window doesn't stop a cleanup. The engine drives a real Chrome
window with its own profile, at a human pace. All knowledge of Instagram's pages lives in one file,
[`browser.py`](slowunfollow/browser.py), and every check there fails safe: if it can't find what it
expects, it clicks nothing. More in **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**.

---

## ⚠️ Limitations

Plainly, before you start:

- **It takes weeks, not minutes.** 4,000 actions take about 3–4 weeks at the normal pace, and it
  only works while your PC is on. That slowness is the point.
- **Instagram must be shown in English.** The checks read Instagram's English buttons. If your
  Instagram is in another language, the app stops and tells you to switch (Settings → Language on
  instagram.com).
- **Removals and cancelled requests can't be undone.** `done.txt` in your data folder lists every
  account handled, so you can find people again by hand.
- **Your download gets older while the cleanup runs.** Every action is re-checked live, so someone
  who followed you back since is kept, but new followers aren't in the list until you import a
  newer download.
- **Using Instagram on your phone counts against the same daily limits.** On a busy day, pause the
  cleanup or pick the gentle pace.
- **When Instagram changes its pages, the cleanup pauses** until an update fixes `browser.py`.
- **One Instagram account per install.** Windows and Chrome only.

---

## 🧭 Command line

Everything also works without the window:

```
python -m slowunfollow import  instagram-yourname-2026-11-17-xxxx.zip
python -m slowunfollow report
python -m slowunfollow plan --preset keep-mutuals --keep-newer 14 --csv plan.csv
python -m slowunfollow safe add bestfriend --tag family
python -m slowunfollow compare                      # the two newest downloads
python -m slowunfollow login                        # sign in (visible window)
python -m slowunfollow plan --preset keep-mutuals --start
python -m slowunfollow run                          # the engine (the app starts it for you)
python -m slowunfollow status | pause 2 | resume | stop
```

---

## 🗂️ Your data

Everything stays in `%APPDATA%\SlowUnfollow\` on your PC:

| Where | What it holds |
|---|---|
| `<account>\snapshots\` | Your downloads, reduced to the lists (a few hundred KB each) |
| `<account>\settings.json` | Your settings |
| `<account>\safe_list.json` | Your safe list |
| `<account>\done.txt` | Every account already handled, with what was done and when |
| `<account>\queue.json` | What's left to do |
| `<account>\activity.log` | Every lookup and action |
| `<account>\browser\` | The app's own Chrome profile: your Instagram sign-in lives here |
| `logs\` | Errors of the app, the cleanup and the sign-in window |

Settings → **Delete everything for this account** removes all of it, including the sign-in.
Settings → **Copy log** copies the end of the logs for a bug report, with every username replaced
by `@user`.

---

## ❓ FAQ

<details>
<summary><b>Will my account get banned?</b></summary>

Nobody can promise it won't: Instagram's terms don't allow automation and Instagram publishes no
limits. SlowUnfollow is designed to stay well below what a busy person does by hand (150–200
actions a day at most, with breaks and quiet hours), and it pauses for 48 hours at the first sign
of a block. The original version ran on a real account for days without a block, which is a hint,
not a guarantee.
</details>

<details>
<summary><b>Does it see my password?</b></summary>

No. You type it into Instagram's own login page, in a Chrome window the app uses only for this.
Instagram's sign-in cookie then stays in that window's profile folder on your PC (in
`%APPDATA%\SlowUnfollow`). The app can act with that sign-in, which is how it works; it never
sends it anywhere. The code is open, so you can check.
</details>

<details>
<summary><b>Why do I need to download my data from Instagram?</b></summary>

It is the only complete, official list of who follows you and who you follow, with dates. Reading
it is fast (a 3 GB download takes well under a second) and costs no Instagram traffic, so the
insights are free and the cleanup only spends actions on real work.
</details>

<details>
<summary><b>Will it slow down my PC?</b></summary>

No. In the tray the app uses about 10 MB and no measurable CPU; the cleanup engine about 33 MB.
Its hidden Chrome window is the only heavier part (~600 MB, about 1 % of one CPU core) and it is
open only during short sittings, about 4.5 hours a day in all. Measurements:
[docs/PERFORMANCE.md](docs/PERFORMANCE.md).
</details>

<details>
<summary><b>Can I undo an unfollow?</b></summary>

Not yet in the app (it's on the roadmap). Every account handled is listed in `done.txt`, so you can
follow people again by hand. Removed followers and cancelled requests can't be undone by anyone.
</details>

<details>
<summary><b>My Instagram is in French / Arabic / Spanish.</b></summary>

The cleanup reads Instagram's English buttons, so it pauses and asks you to switch Instagram to
English (instagram.com → Settings → Language). Insights, Changes and the safe list work in any
language.
</details>

<details>
<summary><b>Mac or Linux?</b></summary>

The insights and the command line work anywhere Python runs. The cleanup and the app's tray and
start-up features are built and tested for Windows only.
</details>

---

## 🗺️ Roadmap

- [x] Insights, compare two downloads, safe list, presets and filters
- [x] Background cleanup at human pace, crash-safe, with self-tests and automatic pauses
- [x] Account and language check per browser session, typed confirmation for removals
- [x] Dark and light themes, crash log with a privacy-safe "Copy log"
- [ ] First weeks of live runs on test accounts
- [ ] Windows installer (no Python needed), signed releases
- [ ] Undo list for unfollows (follow again, slowly)
- [ ] Daily follower count and growth chart
- [ ] Reminder to download a new export
- [ ] French and Arabic interface

---

## 🤝 Contributing

Bug reports, Instagram page changes, translations and ideas are welcome. Start with
**[docs/CONTRIBUTING.md](docs/CONTRIBUTING.md)**; please follow the
**[Code of Conduct](CODE_OF_CONDUCT.md)**. Security issues: **[SECURITY.md](SECURITY.md)**.

```
python -m unittest discover -s tests          # ~45 s: fake downloads, a pretend Instagram, days simulated
python -m slowunfollow.app.preview shots      # every page as PNG, dark and light, demo data
```

---

## 📄 License

SlowUnfollow is released under the **[MIT License](LICENSE)**.

| Permissions | Conditions | Limitations |
|---|---|---|
| ✔️ Commercial use | ℹ️ License and copyright notice | ❌ Liability |
| ✔️ Modification | | ❌ Warranty |
| ✔️ Distribution | | |
| ✔️ Private use | | |

<div align="center">
<sub>SlowUnfollow is an independent open-source project. It isn't affiliated with, endorsed by or
connected to Instagram or Meta. "Instagram" is a trademark of Meta Platforms, Inc.</sub>
</div>
