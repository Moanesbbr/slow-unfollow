# QA report: SlowUnfollow

**Date:** 2026-11-28 · **Version:** 0.1.0, working tree on `main`

**Scope:**
- the engine and its safety rules
- `browser.py`'s decisions
- the command line
- the real app, driven end to end

Nothing here contacted Instagram or started Chrome:
- **Engine:** driven by `tests/fake_instagram.py` (FakeInstagram + Clock).
- **`browser.py`:** run against a stub web driver whose page answers are scripted.
- **The app:** run in a sandbox where starting the engine or the sign-in window is recorded, not done.

## Summary

| | |
|---|---|
| Before QA | **139 tests: 113 passed, 0 failed, 26 skipped** |
| Now | **210 tests: 184 passed, 0 failed, 26 skipped** (71 new, in `tests/qa/`) |
| App walkthrough | **40 checks, 40 passed**: setup → cleanup → People → Requests → Test mode → pause → themes → full-download pages → Stop |
| Bugs found | 12, **all fixed**, each with a test |
| Open | 1 wording question for the maintainer (below) |

Skipped: 24 tests need a real export (`SLOWUNFOLLOW_REAL_EXPORT=off`), 1 needs the full download,
and 1 live footprint test needs `SLOWUNFOLLOW_RESOURCE_LIVE=1`.

## How to run it

```powershell
$env:SLOWUNFOLLOW_HOME="$PWD\.qa_home"; $env:SLOWUNFOLLOW_NO_FSYNC="1"
$env:SLOWUNFOLLOW_REAL_EXPORT="off"; $env:QT_QPA_PLATFORM="offscreen"
python -m unittest discover -s tests          # everything, ~2.5 min
cd tests; python -m unittest discover -s qa -t .; cd ..   # only the QA tests, ~1.5 min
python tests/qa/app_walkthrough.py e2e-out    # the real app, ~1 min (a window opens; not offscreen)
```

The final run of all tests had `APPDATA` and `USERPROFILE` pointed at empty throwaway folders. Any
test that escaped its data folder, or read `~/Downloads`, would have written there. **Both stayed empty.**

## Bugs found and fixed

| # | Pri | Bug | Fix | Test |
|---|---|---|---|---|
| 1 | P1 | **Test mode used up the list.** After Test mode the app said "all done"; switching it off ran nothing (`queue.json` wasn't re-read). The README tells new users to start with Test mode | The engine re-reads the list when Test mode changes, also after a restart; a Test-mode run ends with "Test mode finished: nothing was clicked" | `test_p0_engine_safety.TestModeTests` (3) + walkthrough |
| 2 | P2 | A file briefly held by a virus scanner/indexer made saving `state.json` fail (seen for real here). Each time the engine closed the browser and waited; 3 in a row = 1 h pause | `store.replace()` tries again for about a second; used for state, keep list, snapshots and saved memories | `test_p2_robustness.RetryTests`, `LockedFileTests` |
| 3 | P2 | `engine_running()` leaked a socket on every check while an engine ran | Closed on failure | `EngineLockTests` |
| 4 | P2 | A follower whose display name or bio says "Try again later" read as an action block (48 h pause, again each time they showed up) | The block/check text is read without other people's rows in an open list and without a profile's header; the matched sentence is logged | `test_p0_browser_checks.PageTextTests`, `TroubleOnTheListTests` |
| 5 | P2 | A `state.json` with wrong types made every step fail, so the engine paused hour after hour, forever | `state.sane()`: such a file is treated as damaged (backup, else the existing safe 24 h wait). Only types the code would crash on are refused, so a working state keeps working | `DamagedFileTests` (3) |
| 6 | P2 | **App:** after a mid-run star, Home showed two different "left" numbers (the engine dropped a starred person only when they reached the front of its list) | The engine drops kept and done people from its whole list at every step (sets, within the CPU budget); the workflow count leaves out the keep list too | `test_p2_app_details.LeftCountTests` + walkthrough |
| 7 | P2 | **App:** the removal confirmation's "Type 247 to confirm" was invisible. Qt hides the placeholder of a centred box while it has focus, and that box has focus from the start; users saw an empty box and a grey button | The instruction is also a line of its own | `AlertTests` + walkthrough |
| 8 | P2 | **App:** Start with Windows failed silently when the Startup folder didn't exist | `install_startup()` creates it | `StartupTests` + walkthrough |
| 9 | P2 | **App:** Requests footer said "0 waiting requests shown" while the chip said "Waiting 1" (a starred one) | "N requests in this list can be cancelled", plus "(starred and already queued ones are left out)" only when some are | walkthrough, preview |
| 10 | P2 | CLI `stop` wrote STOP into the wrong folder and said "stops within a minute" when the engine ran from another data folder | Says where it runs instead | `test_p1_cli` |
| 11 | P2 | CLI: "No snapshot saved for X." gave no next step | Adds "Run: python -m slowunfollow import <export.zip>" | `test_p1_cli` |
| 12 | P2 | Tests: 10 test files removed `SLOWUNFOLLOW_HOME` instead of restoring it, one forgotten line from writing into the real `%APPDATA%` | `tests/isolate.set_home()` restores the previous value | full run with guards |

Also changed:
- README test time (~45 s → ~2 min).
- `.qa_home/` added to `.gitignore`.
- CHANGELOG entries.
- `assets/screenshots/{dark,light}-03-requests.png` re-rendered for the new Requests footer.

## Open: a wording question for the maintainer

The setup's welcome page says: *"Tested on a real account, at this slow pace. About 1,500 unfollows
and removals over two weeks on a real account, at this pace, without a block."* Other places say
something different:
- README: the cleanup "hasn't finished live runs on real accounts yet".
- README FAQ: "ran on a real account for days without a block".
- `config.py`: "5 days of real use".

CLAUDE.md asks for honest wording, and only you know which figure is right, so I didn't change any of them.

## The app walkthrough (`tests/qa/app_walkthrough.py`)

### Sandbox

- **Throwaway folders:** `SLOWUNFOLLOW_HOME`, `APPDATA` (Start with Windows) and `USERPROFILE` (Downloads).
- **Separate window port**, so a real SlowUnfollow app on the PC is never contacted.
- **Recorded, not done:** starting the engine and the sign-in window. "Sign in" pretends the user
  signed in, and links aren't opened.
- **Pretend engine:** the real `Engine` class works through what the app queues, on FakeInstagram at a fast pace.

### What a user does, checked at each step

1. **Setup:**
   - "Let's start" waits for the own-account acknowledgement.
   - The download in Downloads is found and imported.
   - Goal counts are right (keep mutuals: 397 people).
   - "Also cancel your 25 old requests" shows.
   - A star keeps someone.
   - Sign-in moves on to Ready.
   - The removal confirmation says what to type.
   - Start with Windows is installed.
2. **Cleanup starts.** The starred person, Close Friends and mutuals aren't queued; the old requests wait as the next workflow.
3. **The cleanup acts.** Every action is in `done.txt`, and no mutual, Close Friend or star is touched.
4. **People:** search finds someone; starring them mid-run keeps them, and Home's numbers agree right away.
5. **Test mode on:** nothing is clicked, people are still looked up. **Off:** the cleanup carries on.
6. **Pause:** nothing is clicked. **Resume:** it carries on.
7. **Themes and pages:** light theme and narrow sidebar render; Year by year, Messages, Memories and Security explain the full download they need.
8. **Stop:** Settings → Stop stops the cleanup; nobody was acted on twice; no uncaught error in the crash log.

The screenshots of every step were reviewed. Home, People, Requests, Settings, the dialogs and the
light theme all render correctly.

## P0 claims checked (all held)

| Claim (README / `engine.py`) | Result |
|---|---|
| Test mode clicks nothing: a simulated week with every action kind and "everyone" items, 0 clicks, account unchanged | ✅ |
| The keep list is re-read before every action: a star mid-run skips the person at the very next step; per-feature lists; a damaged keep list stops every action | ✅ |
| Session check before any action: 7 other languages stop; English variants and an unstated language go on; wrong account, signed out, security check never click; a block at the check pauses 48 h; an account switch while the browser is closed is caught | ✅ |
| Two checks must agree: with 40 of 120 changed since the export, only the 80 still qualifying are touched, and at every click the account agrees; "remove everyone" is the only way to remove a follower you follow; a check that can't tell never clicks | ✅ |
| Recorded before the click: at every click `state.json` on disk already held the matching pending record | ✅ |
| `browser.py`: `other_account` only when another name is visible, unclear = `login`; remove only with "Follow" next to "Remove"; unfollow never when in Followers; no row/button/clear search = no click; only the app's own Chrome is ever closed | ✅ |

## Coverage gaps left

`coverage` isn't installed (it isn't in `requirements.txt`), so this map comes from reading the
code and seeing which modules the tests import.

| Area | Status |
|---|---|
| `browser.py`'s JavaScript (`JS_ROW_BUTTON`, `JS_TROUBLE_TEXT`, …) | Decisions are tested; the scripts themselves need saved Instagram pages in a headless browser |
| `session.py` (the sign-in window) | Needs a browser; the `login.json` states could be tested with a stub |
| `pace.py` `Uptime` weekday/weekend learning | Only through the engine simulations |
| `notify.py` Discord webhook | Not tested |
