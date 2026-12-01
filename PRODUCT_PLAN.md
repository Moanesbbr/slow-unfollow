# SlowUnfollow: product plan

A free, open-source Windows app that cleans up your own Instagram account from Instagram's
official data file. You log in on Instagram's real page; the app never sees your password.
**SlowUnfollow** (named "Mutuals" until 2026-11-27; chosen by a naming review for search and honesty).
No "Instagram" in the name or logo, for trademark reasons.

Started from the personal bot in this folder (`autopilot.py` + `tray.py`). On one account it ran
5 days live (797 actions, the daily limit reached 4 days of 5, no blocks).

## Decisions

- **Free and open source** (MIT). No accounts, no servers, no telemetry, no paid tier.
- **Windows desktop app**: runs on the user's PC with its own Chrome window. Nothing about the
  user's account leaves their PC.
- **Login is trustworthy for the user**: the real `instagram.com` login page in a normal window, a
  clear note that the app never sees the password, cookies kept in the app's own browser profile.
- **No detection evasion.** Human pace and a real browser only (as today).
- **One Instagram account per install** (2026-11-27). The engine is one action stream per PC; a
  second account is refused at import with a clear message.
- **v0.1 scope** (council review, 2026-11-27): narrowed engine; removals kept behind a typed
  confirmation and only shipped once a live run on a throwaway account covered them. Every browser
  session checks the signed-in account and that Instagram is in English before acting.
- **Personal data never goes in the repository** (`.gitignore`): exports, logs, browser profile,
  config with webhooks, `CLAUDE.md`/`PROGRESS.md` (notes about one account). App data lives in
  `%APPDATA%\SlowUnfollow\<account>\`, not next to the code.

---

## 1. Onboarding (first run)

1. **Welcome:** what the app does, and that it works from Instagram's own data file.
2. **Get your data (guided):** screens with images: Accounts Center → Download your information →
   **only "Followers and following"** → JSON → All time. That makes the file small and quick to
   arrive (the full export is GBs and can take days). "Tell me when it arrives" watches `~/Downloads`.
3. **Drop the zip:** drag-and-drop or auto-detect; multi-part exports; shows "Export of @name from 17 Nov 2026".
4. **Instant report:** stats (section 2).
5. **Pick a goal:** presets (section 3) → **preview** with checkboxes.
6. **Connect Instagram:** Chrome opens on `instagram.com/accounts/login` with a side note:
   "Log in on Instagram's own page. We never see or store your password; your session stays on this PC."
   The app checks the logged-in username matches the export, and refuses to act if not.
7. **Pace:** Gentle / Normal / Fast (Normal = 150–200 per 24 h), active hours, learned PC hours.
8. **Run**, then the window can close; the tray icon keeps going.

## 2. Dashboard stats

**From one export:**
- Followers, following, mutuals, fans (follow you, you don't follow them), not following you back, ratio.
- Account timeline: new followers and people you followed per year/month.
- Oldest/newest followers; **busy days** (e.g. +179 on one day = bot wave).
- Close Friends who don't follow you back; favorites; blocked / restricted / hidden-story counts.
- Your **pending follow requests** per year; requests waiting for you; recently unfollowed.
- Username and privacy history.
- **"After cleanup" projection.**

**Live:**
- Progress (done / left / ETA), actions per day, errors, pauses.
- When the PC is on (learned hours heat map).
- Follower count once a day → growth chart.
- Health card (green/amber/red).

## 3. Cleanup modes

**Presets:** keep only mutuals · unfollow non-followers · remove fans · fresh start (everyone) ·
unfollow everyone · remove everyone · cancel my pending requests.

**Keep filters:** safe list · Close Friends · favorites · fans you sent a request to · follows newer
than N days · date range · username keywords · **verified** (live) · **N+ followers** (live, can
apply only to followers or only to following) · people you talk to (opt-in, DMs/likes).

**Select filters:** bot-like usernames · restricted / hidden-story accounts · busy-day followers ·
limit per run · oldest or newest first.

## 4. Requests

- Cancel your pending sent requests (live check that "Requested" still shows).
- Received requests (private accounts): accept all / accept people you follow / decline all / decline bot-like.
- Came back: someone you removed follows you again → leave / remove again / block.
- Undo list for unfollows (re-follow slowly). Removals and cancellations can't be undone; the preview says so.

## 5. Safe list

- Global "never touch" + optional per-feature lists.
- **Autocomplete** from every account in the export, with the relation shown ("mutual", "you follow", ...).
- One-click import: Close Friends, favorites, a pasted list. Tags (family, work, brand).
- A ⭐ on any row anywhere adds it.

## 6. Two exports compared

Lost followers · new followers · stopped following back · started following back · you
unfollowed / followed · requests accepted / gone · **renamed accounts** (same follow time or account
id, so not reported as lost) · followed then left within 30 days · removed accounts that came back ·
net followers per week. The newest export also refreshes the queue. Reminder every N days to request a new one.

## 7. Design

- Dark card layout (PySide6, as `tray.py`). Pages: Home, Insights, Cleanup, Requests, Changes,
  Safe list, Activity, Settings.
- Before/after card; shareable summary image.
- English, French, Arabic (the bot reads Instagram in English internally, separately from the UI language).
- One account per install (decided 2026-11-27; was "several accounts").

## 8. Open source and risk

- **Instagram's terms forbid automation.** Meta has sued automation sellers (2020) and its
  cease-and-desist took "Unfollow Everything" down. Free and non-commercial lowers the risk but
  doesn't remove it. Mitigations: everything local, no credentials, human pace, a first-run notice
  that the user acts on their own account at their own risk, no Instagram name/logo.
- Store reviews of other tools: fast bulk actions and password-asking apps get users blocked or
  locked out. Slow pace + real browser + no password is the point; the README says so.
- Instagram changes its pages: read-only self-test at start, fail-safe stops (existing rule),
  quick releases. Contributors can fix selectors without touching the rules.
- Distribution: GitHub Releases, the installer only (PyInstaller one-folder build + Inno Setup; no
  portable build: start with Windows needs a fixed place). Unsigned builds trigger SmartScreen and
  antivirus behaviour checks (Kaspersky killed a build that wrote a .vbs into Startup, 2026-11-29:
  now a .lnk); free signing for open-source projects (SignPath) once the repo is public.

## 9. Build order

**Phase 0: core without the browser** (done 2026-11-26, `slowunfollow/` (then `mutuals/`), tests in `tests/`)
- [x] `snapshot.py`: reads every relationship file in both formats, multi-part zips, folders,
      deleted accounts skipped, owner and export date
- [x] `stats.py`: the one-export report
- [x] `rules.py`: presets, keep/select filters, reasons for every kept account, live checks attached
- [x] `safelist.py`: global + per-feature, tags, import, autocomplete
- [x] `compare.py`: two exports, renames
- [x] `store.py`: data in `%APPDATA%\SlowUnfollow\<account>\`, compact snapshots (~300 KB instead of the zip)
- [x] CLI: `python -m slowunfollow import|report|plan|compare|safe|presets`
- [x] 14 unit tests on fake exports

**Phase 1: actions + app** (done 2026-11-27, separate project folder `c:\dev\personal\mutuals`)
- [x] `browser.py`: the original bot's Instagram code with its safety checks, plus cancel sent
      request, read a profile (verified badge, exact follower count, gone), accept/decline received
      requests (experimental), signed-out vs other-account detection
- [x] `pace.py`, `state.py`, `engine.py`: the original pacing/limits/self-tests/crash safety, now
      running a queue built by `rules.py`; famous-account checks done live; "everyone" presets
- [x] `session.py`: sign-in on Instagram's real page, account match check
- [x] App (`app/`): onboarding (risk notice, download guide, drop/auto-detect zip, glance, sign-in),
      Home, Insights (charts), Cleanup (preview table with ticks), Requests, Changes, Safe list
      (autocomplete), Activity, Settings; tray icon; restarts the engine after a reboot; start with Windows
- [x] 33 tests (engine simulated over days with a pretend Instagram)
- [ ] First live run on a real account (not while the old bot runs on the same account)
- [ ] Received-requests buttons checked on a real private account

**Phase 2**
- [ ] Daily follower count from the profile, growth chart
- [ ] Undo list for unfollows (follow again slowly)
- [x] Reminder to get fresh lists every N days (default 7), auto-import from Downloads, lists
      refreshed (who no longer fits comes off; newcomers offered, never added silently) (2026-11-27)
- [ ] Languages (French, Arabic)

**Phase 3: release**
- [x] README with screenshots (demo data), docs/, Code of Conduct, Security, issue templates, CI workflow
- [x] Installer (PyInstaller one-folder + Inno Setup, per user, start with Windows ticked) (2026-11-29)
- [x] Updates from the app (GitHub latest release, SHA-256 checked, silent install), menu bar with
      Help and feedback (pre-filled GitHub issues), Quit stops the cleanup, Test mode removed (2026-11-29)
- [x] Release workflow: tag `v*` → tests, installer, draft release (2026-11-29)
- [ ] Signed releases. SignPath Foundation declined on 2026-11-30: not enough public visibility yet
      (stars, forks, articles, independent mentions); reapply once those exist. Meanwhile: unsigned,
      with "Verify the installer" (SHA-256) on the website. GitHub repo with a clean history
- [x] Trust and stars (2026-12-01): build attestation, SHA-256 and VirusTotal in each release; the
      website's "Why trust it" section (does / never does, three checks, live GitHub facts, the maker)
      and live star count; a one-time star popup in the app (100 done or a week in)
- [ ] **At 1.0.0: reach (user's decision, 2026-12-01).** winget package; listings on AlternativeTo,
      Softpedia and MajorGeeks (their clean-scan badges); one article (dev.to / Medium), then Show HN,
      r/opensource, r/software (check each one's self-promotion rules); "good first issue" labels.
      Then reapply to SignPath. Not before 1.0.0: the app should be out of preview first

**Phase 4: the rest of the download** (planned 2026-11-27, user's choices)

The full download ("All information", 3 GB on the user's account, can take days) unlocks more;
the quick "Followers and following" download stays the default. Pages that need more show an
"Unlock with the full download" card. Read in the background with a progress bar into a compact
local `activity.json`; chats are indexed (counts, dates, where they are in the zip): their text is never stored, and is only shown on the Messages page while the user reads it (changed on request, 2026-11-27).
Only the user's own actions are in the download: who *you* liked/messaged, not who liked you, so
no "ghost followers" feature.

- [x] Foundation: `activity.py` reads likes, story likes, comments, chats (counts, last date),
      own stories/posts, logins, password changes, 2FA, synced contacts, advertisers, apps,
      profile history, liked hashtags; tests on fake data + real-export counts
- [x] 1. Keep people you engage with: People filter ("liked, commented or messaged in the last N
      months") + a line on each row ("You liked 14 of their posts · last in Oct")
- [x] 2. Year by year (sidebar): followers gained, stories posted, likes given, top hashtags, chats,
      profile history; a shareable image, names only if the user chooses
- [x] 3. Security & privacy (sidebar): logins by device and IP over time, new-device flags,
      password changes, 2FA, synced contacts, advertisers, apps; each with a link to fix it
- [x] 4. Memories (sidebar): stories and posts read straight from the zip, by year, "On this day",
      save all to a folder
- [x] 5. (2026-11-27, user's request) Messages page: every chat read from the zip while shown (the
      user asked to read them; nothing is copied into the data folder), search one chat or all, filters
      by sender / kind / year, media in the viewer. Year by year: who you message most and whose posts
      you like most, per year, click through. Profile history moved to Security; hashtags dropped.
      Memories: thumbnails in a background thread, year chips, kind / photo-video / order filters,
      a full-window viewer with a video player.
- [x] 6. (2026-11-27, user's picks) Story stickers answered (engagement + a Year by year list), Lost
      touch (Year by year, keep them all), saved posts (Memories), what Instagram tracks (Security).
