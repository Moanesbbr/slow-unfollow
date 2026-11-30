# 🪶 How light SlowUnfollow is

A cleanup runs for weeks, so it has to be something you forget is there. These are measurements,
not estimates, and the tests keep them that way.

Measured 2026-11-27 on a Windows 11 PC (20 logical CPUs, 32 GB RAM) with a demo account the size
of a big real one: 3,700 followers, 1,225 following, a 4,169-action cleanup queue.

## What runs, and what it costs

| Part | When | RAM in use | CPU | Disk writes |
|---|---|---|---|---|
| **App**, in the tray | always (after a minute in the tray) | **10 MB** | **0.00 %** | none |
| **Cleanup engine** | while a cleanup is planned | **33 MB** | **0.00 %** between actions | **~26 MB a day** |
| **Chrome**, waiting between actions | ~4.5 h a day, in sittings | ~600 MB | **1.3 %** of one core | ~5 KB/s |
| **Chrome**, loading a page for an action | a few seconds per action | ~650–750 MB | ~45 % of one core while loading | cache, capped at 100 MB |

CPU is "% of one core": 1.3 % of one core is under 0.1 % of this PC, and about 0.3 % of a 4-core
laptop. RAM in use is the figure Task Manager shows.

**Outside its sittings (about 19.5 hours a day) Chrome isn't running at all**: the engine closes
it whenever the next action is more than 10 minutes away (breaks, the hourly and daily limits,
nights, pauses). What's left is the app and the engine: about 43 MB and no measurable CPU.

## A day of cleanup, roughly

```
00:00 ── 02:00 ─────── 08:00 ──────────────────────────────────────────────── 24:00
 ▓▓░░▓▓│  night        │▓▓▓░░▓▓▓▓░░░░▓▓▓▓▓░░░▓▓▓░░░░░▓▓▓▓░░▓▓▓░░░░▓▓▓░░▓▓░│
               ▓ Chrome open (a sitting, ~4.5 h in all)    ░ closed (breaks)
```

About 170 actions a day, in ~9 sittings. Each sitting starts a fresh Chrome, which first checks
that the right account is signed in and that Instagram is in English or French.

## What made it light

| Change | Before | After |
|---|---|---|
| The queue in its own file, written when it changes (≤ every 10 min), not with the counters every minute | 1,113 MB/day written | **26 MB/day** |
| Same, CPU per engine loop turn | 10.9 ms | **~2 ms** |
| Chrome closes when the next action is 10+ min away (not only at night) | open 8.3 h/day | **4.5 h/day** |
| Chrome waits on a blank page between actions (every action loads a fresh page anyway) | 6–10 % CPU, ~1 MB/s disk | **1.3 % CPU, ~5 KB/s** |
| Chrome's disk cache capped | grows with use | **≤ 100 MB** |
| App pages built when first shown, freed 10 min after going to the tray, memory given back to Windows | 151 MB in the tray | **10 MB** |
| The tray refresh re-reads only files that changed, every 15 s when hidden | parsed ~1.2 MB of JSON every 3 s | **0 files** while nothing changes |

### Messages and Memories (measured on a real full download: 240,099 messages, 3,756 stories and posts)

Only while those pages are open; nothing runs in the tray.

| | |
|---|---|
| Open the biggest chat (66,772 messages) | **0.4 s** (the newest 1,000 are laid out; older ones load as you scroll up) |
| Search every chat | **1.2–1.4 s**, in the background |
| Memories: scrolling through all 3,756 | longest pause **11 ms** (thumbnails are made in a background thread; before: ~43 ms stalls while scrolling) |
| RAM with Memories open | +45 MB (at most 150 thumbnails kept) |
| RAM with the biggest chat open | +150 MB, while it's open |
| Playing a video | +130 MB while playing (the video decoder) |
| Back in the tray | pages freed and memory given back to Windows; **0 % CPU** |

Not done on purpose: running Chrome without graphics acceleration or with fewer processes would
save more memory but changes what Instagram sees of the browser. SlowUnfollow doesn't disguise
itself, so Chrome runs as a normal Chrome.

## Measure it yourself

```
python tests/measure_footprint.py                  # the app in the tray and the engine
python tests/measure_footprint.py --chrome         # + Chrome on instagram.com, signed out, throwaway profile
```

The budgets are tests (`tests/test_resources.py`) and fail if a change makes SlowUnfollow heavier:

| Budget | Limit | Measured |
|---|---|---|
| Engine disk writes per simulated day | < 80 MB | 26 MB |
| `state.json` size | < 32 KB | 7 KB |
| CPU per engine loop turn | < 15 ms | 2–5 ms |
| Engine memory growth per simulated day | < 5 MB | +0.1 MB |
| Chrome open per simulated day | < 6 h | 4.5 h |
| Tray refresh | < 10 ms, no file re-read | 0.2–0.6 ms, 0 re-reads |
| App in the tray (live, `SLOWUNFOLLOW_RESOURCE_LIVE=1`) | < 60 MB, < 1 % CPU | 10 MB, 0.00 % |
| Engine between actions (live) | < 120 MB, < 0.5 % CPU | 33 MB, 0.00 % |

Also tested: after a crash or power cut, nothing is ever done twice, even though the queue file
can be a few minutes old (`done.txt` decides).
