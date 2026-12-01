<div align="center">

<img src="assets/banner.svg" alt="SlowUnfollow: who doesn't follow you back? Unfollow them slowly" width="100%">

# SlowUnfollow

#### Who doesn't follow you back? Unfollow them slowly.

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

**SlowUnfollow** is a free, open-source (MIT) Windows app for Instagram. It shows who doesn't
follow you back and **every follow request you sent that is still waiting** (Instagram's app
doesn't show you that list), then cleans up your account at a slow, human pace while you work.
It reads Instagram's official data download, so it never needs your password, and nothing leaves
your PC.

<p align="center"><img src="assets/screenshots/dark-01-home.png" alt="SlowUnfollow home: a cleanup running at human pace" width="90%"></p>

> [!NOTE]
> **Early preview (0.1.0, not released yet).** Seeing your lists and sent requests works today.
> The automatic cleanup passes its tests (including weeks of simulated runs), but hasn't finished
> live runs on real accounts yet. If you try it: start at the **Gentle** pace (Settings).

> [!IMPORTANT]
> Instagram's terms don't allow automated actions, and Instagram may limit or block accounts that
> use them. SlowUnfollow is built to lower that risk (slow pace, a real browser, live checks before
> every click, automatic pauses), but no tool can promise your account's safety. You use it on
> your own account, at your own risk. SlowUnfollow isn't affiliated with Instagram or Meta.

---

## ✨ Features

| | |
|---|---|
| 📨 **Requests, both ways** | Every follow request you **sent** that's still waiting, some for years (Instagram's app doesn't show this list), and the ones you **received**. Filter by how long they've waited, the year, who follows you, bot-like names, words; then cancel, accept or decline exactly what you see, slowly. Received: Beta |
| 🧹 **Clean up, clearly** | Keep only mutuals · unfollow people who don't follow you back · remove followers you don't follow back, each with how many people it means. Every filter sits beside the list: keep Close Friends, recent follows, names with words, verified or big accounts; only bot-like names, followers from a *follow wave*, chosen years or a date range |
| ⭐ **Keep anyone** | One star keeps a person for good, even in the middle of a cleanup. Mutuals and Close Friends are kept automatically |
| 👀 **Everyone in one list** | Who goes and why, who stays and why, what's done, and who stopped following you since your last download. The list updates as you switch filters |
| 🏠 **Calm at a glance** | Progress and days left, today against the daily limit, your numbers, recent actions in plain words ("Removed · 3 min ago") |
| 🕰️ **Learns your PC's rhythm** | It notices when this PC is usually on (in 10-minute slots, recent days counting more, weekdays and weekends apart) and spreads each day's actions over the hours it will really be on: not crammed into an evening, not cut short when it sleeps. Home shows the learned 24-hour pattern and today's pace. It stays on your PC |
| 🧭 **Set up in 4 steps** | Your data → your goal → who stays → sign in. It explains what will happen first and starts with Windows by default |
| 💬 **Keep who you talk to** | With your full download: keep people you liked, commented on, messaged or answered a poll of in the last N months. Each row says how ("You: 3 messages, liked 14 posts · last Oct 2026") |
| 📅 **Year by year** | New followers, likes, comments, messages, stories and posts per year; who you message most, whose posts you like and whose stories you answer most, year by year; **Lost touch**: people you used to message a lot and haven't in a year (keep them all in one click); saved as an image to share (names only if you choose) |
| 💌 **Messages** | Every chat from your download, user by user: search a chat or every chat at once, filter by who sent it, photos, videos, links, voice notes or year; photos and videos open in the app. Read from the zip while you look, never copied |
| 🖼️ **Memories** | Your own stories and posts, straight from the zip: year chips, stories / posts / reels, photos or videos, *On this day*, a full-window viewer with a video player, and save them all to a folder. Plus your **saved posts**, searchable |
| 🔐 **Security check-up** | Two-factor, password age, new devices that signed in, synced phone contacts, advertisers with your info, connected apps, your profile history, and **what Instagram tracks**: suggested profiles you opened, posts and videos logged as seen, ads, links you opened. Each fix opens Instagram's own settings page |
| 🌗 **Dark & light** | A modern dashboard in both themes, with a sidebar that folds to icons |

Nothing happens until you press **Start**, and you see everyone first.

The quick download (only "Followers and following", minutes to arrive) is all the cleanup needs.
The last four features read Instagram's **full** download ("All available information", can take
days and several GB); those pages show how to get it and unlock in a few seconds when it's in your
Downloads folder.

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
    <td><img src="assets/screenshots/dark-03-requests.png" alt="The follow requests you sent"></td>
    <td><img src="assets/screenshots/dark-02-people.png" alt="Everyone in one list"></td>
  </tr>
  <tr>
    <td align="center"><b>The requests you sent</b>: the list Instagram doesn't show you</td>
    <td align="center"><b>People</b>: every choice beside the list, a star keeps anyone</td>
  </tr>
  <tr>
    <td><img src="assets/screenshots/dark-setup-3-goal.png" alt="Pick a goal in the setup"></td>
    <td><img src="assets/screenshots/light-01-home.png" alt="Home in the light theme"></td>
  </tr>
  <tr>
    <td align="center"><b>Setup</b>: pick a goal, see how many people</td>
    <td align="center"><b>Home</b>: progress, today, your numbers, recent actions</td>
  </tr>
  <tr>
    <td><img src="assets/screenshots/dark-04-years.png" alt="Year by year"></td>
    <td><img src="assets/screenshots/dark-05-messages.png" alt="Your chats, user by user"></td>
  </tr>
  <tr>
    <td align="center"><b>Year by year</b>: your Instagram from your own data</td>
    <td align="center"><b>Messages</b>: every chat, with search and filters</td>
  </tr>
  <tr>
    <td><img src="assets/screenshots/dark-06-memories.png" alt="Memories"></td>
    <td><img src="assets/screenshots/dark-07-security.png" alt="Security check-up"></td>
  </tr>
  <tr>
    <td align="center"><b>Memories</b>: your stories and posts, straight from the zip</td>
    <td align="center"><b>Security</b>: a check-up with a link to fix each item</td>
  </tr>
</table>

<details>
<summary>The 4-step setup, and every page in dark and light</summary>

| | |
|---|---|
| ![](assets/screenshots/dark-setup-1-welcome.png) | ![](assets/screenshots/dark-setup-2-data.png) |
| ![](assets/screenshots/dark-setup-4-keep.png) | ![](assets/screenshots/dark-setup-6-ready.png) |
| ![](assets/screenshots/light-02-people.png) | ![](assets/screenshots/dark-03b-requests-received.png) |
| ![](assets/screenshots/light-05-messages.png) | ![](assets/screenshots/light-04-years.png) |
| ![](assets/screenshots/dark-08-settings.png) | ![](assets/screenshots/light-03-requests.png) |
| ![](assets/screenshots/dark-00-home-narrow-sidebar.png) | ![](assets/screenshots/light-setup-3-goal.png) |

The screenshots use made-up demo data (`python -m slowunfollow.app.preview`), never a real account.
</details>

---

## ⚡ Get started

**You need:** Windows 10 or 11 and [Google Chrome](https://www.google.com/chrome/).

Download **[SlowUnfollow-setup.exe](https://github.com/Moanesbbr/slow-unfollow/releases/latest/download/SlowUnfollow-setup.exe)**
(always the newest; all versions are on the [releases page](https://github.com/Moanesbbr/slow-unfollow/releases))
and run it. No
administrator rights and no Python needed; it installs for your Windows user only and, unless you
untick it, starts with Windows so the cleanup carries on after a reboot. The installer isn't signed
yet, so Windows may say "Windows protected your PC": click **More info → Run anyway**.

New versions: the app checks once a day and offers to install them (Help → Check for updates). The
cleanup pauses for the update and carries on after it. **Quit** in the tray menu (or File → Quit)
stops everything, the cleanup included.

<details>
<summary>From source (Python 3.11+)</summary>

```
git clone https://github.com/Moanesbbr/slow-unfollow.git
cd slow-unfollow
pip install -r requirements.txt
pythonw -m slowunfollow app
```

To build the installer yourself: `pip install pyinstaller`, install
[Inno Setup 6](https://jrsoftware.org/isinfo.php), then `python packaging/build.py`.
</details>

A 4-step setup walks you through it, in plain words:

1. **Your data.** Download your follower list from Instagram (only "Followers and following",
   JSON, all time; it usually arrives within minutes). The app finds it in your Downloads folder.
   Step by step: **[docs/instructions.md](docs/instructions.md)**.
2. **Your goal.** Keep only mutuals, unfollow non-followers, or remove fans, with the number of
   people for each. Optionally cancel your old follow requests too.
3. **Who stays.** Star anyone you want to keep. Mutuals and Close Friends stay automatically.
4. **Sign in** on Instagram's own page, in a window that opens in the middle of your screen.

Then it works in the tray, starts with Windows, and you can forget it until it's done.

---

## 🛡️ How it stays safe

- **Two checks must agree.** The download says the account qualifies, and a live check right
  before the action agrees. A follower is only removed if their row in your Followers list shows
  "Follow" next to "Remove", which means you don't follow them.
- **It checks who is signed in.** Every time its browser starts, before any action, it checks that
  the signed-in account is the one from your download and that Instagram is shown in English or
  French. Otherwise it clicks nothing and tells you what to change.
- **Limits per hour and per 24 h.** 150–200 actions a day at most on the normal pace (60–100 on
  gentle). Gaps are irregular, with breaks every 8–15 actions and longer ones every 25–60. Each day
  starts and stops at a different time, and some days are lighter. The pace follows the hours your
  PC is usually on (learned, not set), so a day's actions are spread out instead of bunched up.
- **It stops on any sign of trouble.** An "action blocked" message, or two clicks with no visible
  effect, means a 48 h pause and then half speed for 3 days. On a login page or a security check it
  stops and asks you; it never solves those itself.
- **Self-tests.** Every 10 actions a known mutual must be found in both of your lists, and the last
  removed account must still be gone. If Instagram quietly undoes actions, it pauses.
- **Removals ask for a typed confirmation.** Instagram has no undo for removing a follower, so you
  type how many before they're queued.
- **It survives the PC switching off.** Each action is recorded before the click, so an action that
  was cut off still counts against the limits.
- **Your keep list wins, always.** Every star is re-read before every single action, even mid-cleanup.

---

## 📐 How it works

```mermaid
flowchart LR
    A["📦 Instagram's data download<br/>(zip, JSON)"] --> B["Snapshot<br/>followers · following · requests"]
    B --> C["Home & People<br/>numbers · sent requests · who left"]
    B --> D["Rules<br/>goal · keep list · options"]
    D --> E["People<br/>you star who stays"]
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
- **Instagram must be shown in English or French.** The checks read Instagram's buttons in those two
  languages. If your Instagram is in another language, the app stops and tells you to switch (Settings
  → Language on instagram.com). French is new in 0.1.7: if a French button isn't recognised, nothing
  is clicked and the log names the buttons it saw.
- **Removals and cancelled requests can't be undone.** `done.txt` in your data folder lists every
  account handled, so you can find people again by hand.
- **Your download gets older while the cleanup runs.** Every action is re-checked live, so someone
  who followed you back since is kept, but new followers aren't in the list until you get a newer
  download. SlowUnfollow reminds you every 7 days (Settings) and updates by itself when the new zip
  lands in Downloads.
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
| `<account>\safe_list.json` | Your keep list (everyone you starred) |
| `<account>\done.txt` | Every account already handled, with what was done and when |
| `<account>\queue.json` | What's left to do |
| `<account>\activity.log` | Every lookup and action |
| `<account>\activity.json` | Only with the full download: a summary of it (who you engaged with and when, counts per year, sign-ins, where each chat and story is in the zip). No message text: Messages reads a chat from the zip while you look at it; your photos stay in the zip |
| `<account>\browser\` | The app's own Chrome profile: your Instagram sign-in lives here |
| `logs\` | Errors of the app, the cleanup and the sign-in window |

Settings → **Start over** removes all of it, including the sign-in, and the app opens as if just installed.
Uninstalling asks whether to delete it too.

**What goes online:** the cleanup's own Chrome talks to Instagram, and once a day the app asks
GitHub for the newest version of SlowUnfollow (one request with nothing about you in it; turn it
off in Settings → Check for updates). Nothing else, unless you set a Discord webhook.
Settings → **Copy log** copies the end of the logs for a bug report, with every username replaced
by `@user`.

---

## ❓ FAQ

<details>
<summary><b>How do I keep my lists up to date? Is downloading every week OK with Instagram?</b></summary>

Yes. "Export your information" is Instagram's own feature, and you request it yourself on
Instagram's page, as often as you like (one request at a time). SlowUnfollow never requests it for
you. Weekly is plenty: after 7 days (change it in Settings) Home shows **Get fresh lists**, which
opens the page with four short steps. Ask only for **Followers and following**: it arrives in
minutes. Not *All available information* each time: that's gigabytes and takes days (once a year is
enough for Year by year, Messages and Memories).

When the zip lands in your Downloads folder, SlowUnfollow picks it up by itself (within 2 minutes)
and updates the cleanup: people who no longer fit (they followed you back, left, accepted your
request) come off the list; people who newly fit are only **offered** on Home ("Add the 14 to the
cleanup"), and removals still need their typed confirmation.
</details>

<details>
<summary><b>How do I see the follow requests I sent?</b></summary>

Instagram's app doesn't show a list of the follow requests you've sent; the only place they appear
is your data download (`pending_follow_requests`). SlowUnfollow reads that file and shows every
request that's still waiting and since when (the Requests page, and a card on Home).
It can cancel them for you, slowly, one by one; anyone you star is left alone.
</details>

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

The cleanup reads Instagram's buttons in English and French. In any other language it pauses and asks
you to switch Instagram to English or French (instagram.com → Settings → Language). Your lists, sent
requests and the keep list work in any language.
</details>

<details>
<summary><b>Mac or Linux?</b></summary>

The insights and the command line work anywhere Python runs. The cleanup and the app's tray and
start-up features are built and tested for Windows only.
</details>

---

## 🗺️ Roadmap

- [x] Your lists, the follow requests you sent, who left between downloads, a keep list, goals and filters
- [x] A 4-step setup, a simple app (Home, People, Requests, Settings)
- [x] Background cleanup at human pace, crash-safe, with self-tests and automatic pauses
- [x] Account and language check per browser session, typed confirmation for removals
- [x] Dark and light themes, crash log with a privacy-safe "Copy log"
- [x] From the full download: keep people you engage with, Year by year, a security check-up, Memories
- [ ] First weeks of live runs on test accounts
- [x] Windows installer (no Python needed), updates from the app
- [ ] Signed releases
- [ ] Undo list for unfollows (follow again, slowly)
- [ ] Daily follower count and growth chart
- [x] Reminder to get fresh lists, and automatic update when the new download arrives
- [ ] French and Arabic interface

---

## 🤝 Contributing

Bug reports, Instagram page changes, translations and ideas are welcome. Start with
**[docs/CONTRIBUTING.md](docs/CONTRIBUTING.md)**; please follow the
**[Code of Conduct](CODE_OF_CONDUCT.md)**. Security issues: **[SECURITY.md](SECURITY.md)**.

```
python -m unittest discover -s tests          # ~2 min: fake downloads, a pretend Instagram, days simulated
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
