# Changelog

All notable changes. Dates are YYYY-MM-DD.

## [0.1.0] - unreleased

First public version (not yet released: waiting for live runs on test accounts).

### Added
- Read Instagram's data download: both JSON shapes, multi-part zips, folders, Meta's broken text
  encoding; finds a new download in the Downloads folder.
- Insights, comparison of two downloads (renames detected), safe list with autocomplete and tags.
- Cleanup presets and filters with a preview you tick; typed confirmation before removals.
- Background cleanup engine at human pace: limits per hour and 24 h, breaks, quiet hours, learned
  PC hours, self-tests, automatic pauses after blocks, crash-safe bookkeeping.
- Account and language check at the start of every browser session.
- Crash log for the app, the engine and the sign-in window; "Copy log" with usernames hidden.
- Desktop app with dark and light themes, collapsible sidebar, tray icon, start with Windows.
- `python -m slowunfollow.app.preview`: every page as PNG with demo data.
- Tests on fake downloads, a simulated Instagram over days, the UI offscreen, and (locally) a real export.

### Changed
- Lighter in the background (measured, see `docs/PERFORMANCE.md`):
  - the engine writes ~26 MB a day instead of ~1.1 GB (the queue has its own, rarely written file);
  - Chrome closes during long breaks (open ~4.5 h a day instead of ~8.3 h for the same actions),
    waits on a blank page between actions, and its cache is capped at 100 MB;
  - the app builds pages only when shown, frees them 10 minutes after going to the tray and gives
    the memory back to Windows; the tray refresh re-reads only files that changed, every 15 s.
- Renamed from "Mutuals" to **SlowUnfollow**. The data folder moves from `%APPDATA%\Mutuals` to
  `%APPDATA%\SlowUnfollow` by itself, and an old "start with Windows" entry is replaced.
- One Instagram account per install.

### Fixed
- Display names whose last character is `à` or some Arabic letters stayed garbled (found on a real
  export: 17 of 1,985 names).
- Start no longer says "Cleanup started" when nothing started; Stop reaches the engine that runs.
