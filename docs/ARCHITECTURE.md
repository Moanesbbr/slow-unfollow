# 📐 Architecture

SlowUnfollow is three small processes that talk through files in the account's data folder.

```mermaid
flowchart TB
    subgraph app["App window (PySide6)  ·  pythonw -m slowunfollow app"]
        UI["Home · People · Settings, and the first-run setup"]
    end
    subgraph engine["Cleanup engine  ·  python -m slowunfollow run"]
        E["engine.py: queue, live checks, pauses"] --> P["pace.py: limits, gaps, breaks, PC hours"]
        E --> B["browser.py: the only code that knows Instagram's pages"]
    end
    subgraph login["Sign-in window  ·  python -m slowunfollow login"]
        S["session.py: Instagram's own login page"]
    end
    UI -- "queue.json · PAUSE · STOP" --> E
    E -- "state.json · activity.log · done.txt" --> UI
    UI -- "LOGIN_IN_PROGRESS" --> S
    B --> C[("Chrome, own profile<br/>%APPDATA%\SlowUnfollow\account\browser")]
    S --> C
```

- **Closing the window never stops a cleanup.** The engine is its own process (one per PC, lock on
  port 47713). The app restarts it after a reboot if a cleanup was running.
- **The engine is single-threaded and step-based.** `Engine.step()` returns how long to sleep;
  tests drive it with a fake clock and a pretend Instagram to simulate days in seconds.
- **Every write is atomic** (`store.write_json`: temp file, flush, replace). `state.json` has a
  backup; if both are unreadable the engine waits 24 h rather than restart its counters at zero.

## Modules

| Module | Role |
|---|---|
| `snapshot.py` | Reads Meta's export: both JSON shapes, multi-part zips, folders, Meta's broken text encoding |
| `stats.py`, `compare.py` | Insights, and what changed between two downloads (renames matched by follow time or account id) |
| `rules.py` | Presets and filters → an ordered plan, with a reason for every account kept |
| `safelist.py` | Safe list, tags, per-feature scope, autocomplete |
| `engine.py` | The cleanup loop: session check, self-tests, live checks, block handling, crash-safe bookkeeping |
| `pace.py`, `state.py` | Limits per hour and 24 h, human gaps and breaks, learned PC hours; the persisted counters |
| `browser.py` | Chrome via Selenium: every assumption about Instagram's pages, each one failing safe |
| `session.py` | The visible sign-in window; checks the signed-in account matches the download |
| `notify.py` | Windows toasts and an optional Discord webhook |
| `crashlog.py` | Uncaught errors to `logs\`; errors the app catches and keeps going after; the redacted "Copy log" text |
| `store.py`, `config.py` | Data folder, compact snapshots, settings with defaults |
| `activity.py` | Reads the full download into `activity.json`: engagement per account (counts, last date), counts per year, sign-ins, profile history, where each story/post is in the zip. Never message text |
| `refresh.py` | A newer download came in: takes off the lists who no longer fits, offers who newly fits (never adds by itself) |
| `insights.py`, `memories.py`, `chats.py` | Year by year and the security check-up; Memories and chats read straight from the zip while shown (filters, search every chat), save to a folder |
| `words.py` | `plural()`: the one place a count picks its word |
| `app/` | The desktop app: `home.py`, `people.py` (+ `people_list.py`, `people_data.py`), `requests.py`, `years.py` (+ `rank_list.py`), `messages_page.py`, `memories_page.py` (+ `media_view.py`: thumbnails in a background thread, the viewer and video player), `security.py`, `unlock.py` (the "full download" card), `fresh.py` (fresh-lists reminder, auto-import, Home banner), `setup.py` (first run), Settings in `pages.py`; `theme.py` is the one design system, `preview.py` renders every screen to PNG |

## The safety layers, outermost first

1. **You choose.** You see everyone first and star who stays; removals need a typed count.
2. **Keep list (stars) and done list**, re-read before every action.
3. **Session check** each time the browser starts: the right account, Instagram in English or French.
4. **Live check** right before each click (still not following back? still a follower? still requested?).
5. **Verification** right after each click, and two unverified clicks in a row = a silent block.
6. **Self-test** every 10 actions: known mutuals found, last removal still gone.
7. **Limits and pauses**: per hour, per 24 h, quiet hours, 48 h after a block, half speed after.

## When Instagram changes its pages

All page knowledge is in `browser.py`: the JavaScript snippets at the top (`JS_*`) and the button
texts they look for, per language (`WORDS`: English, French). The rule for every change there: **if it can't find exactly what it
expects, it clicks nothing** and returns an `error_*` / `unknown` result; three in a row pause the
engine for an hour. Contributors can fix a selector without touching the engine or its rules.
