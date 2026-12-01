# Changelog

All notable changes. Dates are YYYY-MM-DD.

## [0.3.0] - 2026-12-01

### Added
- **One question, once: a GitHub star.** After the cleanup has done 100 accounts, or a week after its
  first one, a popup over Home asks whether SlowUnfollow helped and offers to open its GitHub page.
  Stars are how people find a free app, and they help it get signed so Windows stops warning. "No
  thanks", Esc or starring from the Help menu ends it for good. It only opens a link: nothing is sent.
- **Every release can be checked three ways.** The release notes now list the installer's SHA-256, a
  build attestation from GitHub (proof it was built by GitHub Actions from the public code; check it
  with `gh attestation verify`) and, when the project's VirusTotal key is set, a link to its scan.

## [0.2.0] - 2026-12-01

### Fixed
- **Lists read by an older version are read again by themselves.** Updating to 0.1.9 didn't fix lists
  already saved from a download in another language: they were saved when they were read. Saved lists
  now remember which version read them; when it was an older one and that download is still in your
  Downloads folder, SlowUnfollow reads it again within a minute of starting and brings the cleanup up
  to date (a Close Friend who was queued comes off; nothing new is added without you). Home says so.

## [0.1.9] - 2026-12-01

### Fixed
- **Downloads from an Instagram account set to another language read fully.** Meta translates the
  labels inside the download (French: "Nom de profil" instead of "Username"), and SlowUnfollow only
  knew the English ones: the follow requests you sent showed 0, and Close Friends, Favorites, Blocked,
  Restricted and the requests you received came out empty, so "keep Close Friends" protected no one.
  The username is now found whatever the language. The same goes for a full download's likes, story
  likes, stickers and comments ("keep people you interacted with") and for the private/public history.
  English downloads read exactly as before.

## [0.1.8] - 2026-12-01

### Added
- **Unsaved changes are said plainly on the People page.** When the choices on the left differ from the
  ones the cleanup uses, the bar at the bottom says "Unsaved changes", with **Revert** and **Save and
  update cleanup**. Switching something off and on again isn't a change. Leaving the page with unsaved
  changes while a cleanup runs asks: Save, Discard changes, or Stay.
- **A recap before the cleanup starts or changes:** what it does (how many to remove and unfollow, how
  long, in which order), who stays (mutuals, stars, Close Friends... with counts; verified and big
  accounts; a warning when famous accounts aren't kept), and which "Only these" filters narrow it.

### Changed
- **Big accounts** is picked from four choices (10k+, 30k+, 100k+, 1M+) instead of a number box.
- **Active hours default to 08:00–02:00** (were 08:00–23:30). Settings that still had the old default
  move to the new one; hours you set yourself stay. The daily limits don't change.

## [0.1.7] - 2026-11-30

### Added
- **Instagram in French.** The cleanup now reads Instagram's buttons in French as well as English, so
  it no longer stops and asks French users to switch Instagram to English. Every check is unchanged: a
  button text that isn't recognised is never clicked, and the log now names the buttons the row showed.
  French follower counts ("1 234", "12,3 k") are read correctly.
- **Who always stays is asked before the cleanup starts.** Many people asked how to keep famous
  accounts: the switches were only in the People page's side panel. The "Who stays" setup step now shows
  them (verified accounts, big accounts, Close Friends, Favorites, followers you asked to follow, recent
  follows). The Ready step lists what stays and offers "Keep them" when famous accounts aren't kept. The
  People page's "Start the cleanup?" says what stays too, with a "Keep famous accounts" button.

### Changed
- **"Unlock with your full download" explains itself.** It says why the page is locked (SlowUnfollow only
  reads what Instagram puts in a download, and the quick one has only followers and following), then gives
  three numbered steps next to the video. The video tiles show a still from the video instead of a
  gradient. On the People page, "People you engage with" says it's locked and opens the same explanation.
- **French on Instagram, checked live** (signed in, read only): the lists, their buttons, the search and
  the counts are read correctly. The "profile isn't available" page is now recognised in French too.

### Fixed
- **Downloads requested for "Last year"** are caught. Instagram cuts the followers list to the date range
  but still gives the whole following list, and the check looked at both, so such a download passed as
  complete. People who followed you before the range then showed as "Doesn't follow you back". Only the
  followers list counts now, and such a download is refused. If your lists already come from one, Home
  says so and asks for an All time download. A complete download of the same day may replace them.

## [0.1.6] - 2026-11-30

### Fixed
- **Import a newer download** no longer squashes its rows together when the page is taller than the
  window: it scrolls. When your lists already come from the newest download, it says "Your lists are up
  to date" instead of "Nothing here can be used".

## [0.1.5] - 2026-11-30

### Added
- **Start over** (Settings, at the bottom): removes everything SlowUnfollow saved on this PC (your lists,
  the cleanup and its history, stars, settings, logs, Start with Windows and the Instagram sign-in) and
  opens the app as if just installed. Nothing on Instagram changes. Replaces "Delete everything for this
  account".
- **Google Chrome missing?** The sign-in screens say so up front, with a button to Google's download
  page, and notice by themselves once it's installed.
- **While Chrome opens**, the whole window is blurred with a spinner and says what it's waiting for, until
  the Chrome window is on your screen.

### Fixed
- **Choosing your download.** A tester had an older download (June) next to the new one, and the setup
  screen listed the oldest first. Now every download in Downloads is one row, newest first and ticked,
  with its date, how many followers / following and how far back it goes; an older one says so, and ones
  that can't be used say why (HTML format, older than your lists, another account). Files from two
  different downloads are never read together any more (their lists used to be merged), and a download
  older than your lists is refused instead of reported as imported.
- **Only one SlowUnfollow at a time.** Starting it again while it was still opening (a second click, or
  Start with Windows plus a click) could open two or three copies, each with its own tray icon.
- **"Sign in" showing while you're signed in.** Closing the sign-in window quickly no longer counts as
  signed out, the cleanup now records each time it finds you signed in, and Settings shows a quiet "Sign
  in again" instead of a call to action.

### Changed
- **People says the list is a snapshot.** A tester saw "doesn't follow you back" for someone who
  follows her: they followed after her download was made. Under the stay/go summary: "From your
  download of …; Instagram may have changed since. Right before each unfollow or removal, SlowUnfollow
  checks your lists on Instagram and skips anyone who follows you now." (It always did; now it says so.)
- Someone the live check keeps because they follow you now shows as **Follows you now** in Done and on
  Home, instead of a plain "Kept".

## [0.1.4] - 2026-11-30

### Changed
- **People says plainly who stays and who goes.** A tester picked "Keep only mutuals", saw mutuals under
  "All" and thought they would go too. Now:
  - a summary above the list: "314 stay" (mutuals, and who your choices and stars keep) and "1,306 go"
    (how many you unfollow, how many followers are removed), with a bar; a click shows those people;
  - no "All" tab mixing everyone: each chip is one kind of person (*Will unfollow*, *Will remove*,
    *Stays*, *Done*, *Unfollowed you*); mutuals are only under **Stays**, and the list opens on the
    first chip that has anyone;
  - the goal cards say "1,306 go", not a bare number that read as "1,306 kept";
  - badges say *Will unfollow* / *Will remove* / *Stays*, so a badge no longer looks like a button that
    acts at once; "Left you" is now "Unfollowed you".
- **Your waiting follow requests lead Home:** right under the status, in the accent colour, with the
  number big ("240 waiting"), a "Not shown in Instagram's app" badge, since when the oldest waits, and
  See them / Cancel them all.
- **A star says what it did:** "@name is starred: SlowUnfollow will never unfollow, remove or cancel
  them. They're under Stays now." (with a link there); their row says "Starred: never unfollowed or
  removed", and the star explains itself on hover.
- **"Big accounts" and "Verified accounts" show on the list.** The download has no follower counts, so
  these are checked on the profile right before acting, and the list used to look as if the switch did
  nothing. Rows now say "stays if 30,000+ followers (checked first)", and the summary says "up to N go".
- **Every list shows that a name opens the profile:** an "open" icon after each @name, which turns into
  a link on hover; one click opens it on Instagram (double-click still works).
- Help menu: **★ Star SlowUnfollow on GitHub**. Stars are how other people find it.

## [0.1.3] - 2026-11-30

### Added
- **One bar at the top:** File, View and Help sit in the window's own title bar with minimise,
  maximise and close (like VS Code), instead of a second bar under Windows' title bar. Dragging,
  double-click to maximise, snapping, resizing from the edges, the shadow and rounded corners work as
  in any Windows window.
- **Your PC's rhythm** on Home: what SlowUnfollow has learned about when this PC is usually on (a
  24-hour strip with "now", the usual hours, how many days it's learned from) and how today's pace
  follows from it ("likely on about 7.5 h more, so the 61 actions left are spread over those hours").
- **Two short how-to videos, played inside the app:** requesting only "Followers and following"
  (setup's "Watch how it's done", the step-by-step dialog) and requesting the full download (the Year
  by year, Messages, Memories and Security pages). Real screen recordings of Instagram's export page
  with names, photos, email and password blurred; they replace the link to a YouTube video, so
  nothing loads from the internet.

### Changed
- **Setup follows Instagram's new export page** (Create export → Export to device → Customize
  information, Date range, Format → Start export), in the steps and in the animated walkthrough, and
  says up front: choose **JSON** and **All time**, not Instagram's defaults (HTML, Last year).

### Fixed
- **A download limited to a date range is no longer used.** With "Last year" (Instagram's default),
  everyone who followed you earlier is missing from the list and would have looked like someone who
  doesn't follow you back. A newer download that clearly lacks older followers is refused; a first
  download whose lists only go back about a year asks first ("my account is that new" uses it).
- An HTML download (Instagram's default format) gets a clear "SlowUnfollow needs the JSON one" instead
  of "no followers/following lists", and setup says so when one is in Downloads instead of waiting.

## [0.1.2] - 2026-11-30

### Added
- **An update bar at the bottom of the window** when a new version is out: which version, what it
  brings in one line, What's new, and **Update** (downloads and installs at once). × hides it for that
  version; the small Update button in the top bar stays.

### Fixed
- **The cleanup and the sign-in work again in the installed app.** 0.1.0 and 0.1.1 were built without
  some of the parts that start Chrome (the newest Selenium loads them in a way the build tool didn't
  see), so every turn failed and the cleanup paused each hour with "repeated errors
  (ModuleNotFoundError)". Nothing was done on Instagram while it failed, and your lists and counters
  are as they were; the cleanup carries on after this update.
- Every build now checks itself before it becomes an installer: each part is there, and it starts
  Chrome. A build that fails the check is never released.
- When the cleanup pauses after errors, it now says what happened and what to do (for example
  "Google Chrome did not start..." or "no internet"), instead of the error's technical name.

## [0.1.1] - 2026-11-30

### Fixed
- **No usage statistics.** Selenium Manager, which finds Chrome and fetches a matching ChromeDriver,
  sent anonymous usage statistics (browser, Windows and Selenium version) to plausible.io each time
  the cleanup started Chrome. The app now turns that off, as its "no telemetry" rule says.

## [0.1.0] - 2026-11-30

First public version: an early preview. Download `SlowUnfollow-setup.exe` from the release and run
it; no Python or administrator rights needed.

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

- From Instagram's full download ("All available information"), read in a few seconds into a small
  local summary (no message text): keep people you liked, commented on or messaged in the last N
  months, with a line on each row saying how; **Year by year** (followers, likes, comments,
  messages, stories, posts; who you message most and whose posts you like most, per year; a
  shareable image, names only if you choose); **Messages** (every chat, read from the zip while
  you look: search one chat or all of them, filter by sender, kind and year, photos and videos open
  in the app); **Memories** (stories and posts from the zip: year chips, kind and photo/video
  filters, On this day, a full-window viewer with a video player, save all to a folder);
  **Security** (two-factor, password age, new devices, synced contacts, advertisers, apps, profile
  history, each with a link to Instagram's own settings page). Pages that need it show how to get it.
- Setup's first screen lists the cleanup and the "your own data" pages side by side; the risk note is
  plain and calm (what was tested on a real account, Test mode to watch first) and still honest.
- Setup's data step is simpler: a "watch how it's done" video (opens on YouTube in your browser), three
  short steps with the two settings that matter (Followers and following, JSON), one button.
- Setup: an animated walkthrough of how to get the zip (drawn screens, a cursor showing what to click,
  plays by itself; also behind Home's "Get fresh lists" → Show me how). The data step notices the zip
  in Downloads within seconds; a zip can be dropped anywhere on it.
- The window's title bar takes the app's colours (dark or light) on Windows 11, without the repeated
  title; the sidebar shows a "slowunfollow" wordmark.
- **Fresh lists**: a reminder after 7 days (Settings: off / 7 / 14 / 30) with one button to
  Instagram's download page and short steps (only "Followers and following"); a new download in
  Downloads is imported by itself and the lists are brought up to date: who no longer fits comes off,
  who newly fits is offered on Home ("Add them"), removals keep their typed confirmation.
- Chat bubbles: one-line messages were measured a pixel short and could lose their second line;
  measured and drawn the same way now (checked on 55,079 real messages).
- Also from the full download: story stickers you answered (polls, quizzes, sliders) count as
  engaging and get their own list in Year by year; **Lost touch** (people you used to message a lot,
  not for a year: open the chat or keep them all); **saved posts** on Memories; **what Instagram
  tracks** on Security (suggested profiles opened, posts and videos seen, ads, links opened).

### Changed
- A simpler app: three screens (Home, People, Settings) instead of eight. Lists are modern rows
  (initial, @name, a line of detail, a coloured pill, a star to keep someone), with search and
  filter chips; no tables or checkboxes. A 4-step first-run setup explains what will happen;
  Start with Windows is on by default. The sign-in window opens in the middle of the screen.
- People: every choice and filter beside the list in a panel (no "More options"), goals in plain
  sentences with counts, switches that show their input only when on. New filters: followers from a
  follow wave, chosen years, a real date range.
- Requests page: the requests you sent and the ones you received, with their own filters (waiting
  longer than, year, who follows whom, bot-like names, words) and actions on exactly what's shown;
  accept/decline received requests is Beta.
- The follow requests you sent are front and centre: Instagram's app doesn't show this list, so
  Home and People show every waiting request and since when, and "Cancel them all" cancels them
  slowly after the rest of the cleanup.
- Lighter in the background (measured, see `docs/PERFORMANCE.md`):
  - the engine writes ~26 MB a day instead of ~1.1 GB (the queue has its own, rarely written file);
  - Chrome closes during long breaks (open ~4.5 h a day instead of ~8.3 h for the same actions),
    waits on a blank page between actions, and its cache is capped at 100 MB;
  - the app builds pages only when shown, frees them 10 minutes after going to the tray and gives
    the memory back to Windows; the tray refresh re-reads only files that changed, every 15 s.
- Renamed from "Mutuals" to **SlowUnfollow**. The data folder moves from `%APPDATA%\Mutuals` to
  `%APPDATA%\SlowUnfollow` by itself, and an old "start with Windows" entry is replaced.
- One Instagram account per install.
- **Windows installer** (`SlowUnfollow-<version>-setup.exe`): no Python or administrator rights
  needed, installs for your user only; "Start with Windows" is ticked by default. Uninstalling
  stops the cleanup and asks whether to delete your data.
- **Updates from the app:** a daily check of GitHub's latest release (nothing about you is sent;
  Settings → Check for updates turns it off), an "Update to x.y.z" button in the top bar, and one
  click to install. The installer is checked against GitHub's SHA-256 before it runs, the cleanup
  pauses for the update and carries on after it.
- A **menu bar**: File (data folder, Settings, Quit), View (theme, sidebar), Help (how to use it,
  questions and answers, what's new, send feedback, report a problem, check for updates, about).
  Feedback and bug reports open a pre-filled GitHub form; the app sends nothing itself.

### Changed
- **Quit stops everything.** The tray's Quit (and File → Quit) stops the cleanup too; it stays
  stopped, also after a reboot, until you press Start. Closing the window keeps SlowUnfollow in the
  tray, and says so the first time.
- **Test mode is gone:** the cleanup acts from the start. A list Test mode had gone through runs
  again in full (no one skipped, no one done twice).
- "Start with Windows" is a normal shortcut in the Startup folder instead of a script (antivirus
  programs flagged a new app writing a script there).

### Fixed
- Display names whose last character is `à` or some Arabic letters stayed garbled (found on a real
  export: 17 of 1,985 names).
- Start no longer says "Cleanup started" when nothing started; Stop reaches the engine that runs.
- A file held for a moment by a virus scanner or indexer no longer trips the engine (saves are tried
  again for about a second).
- A follower whose name or bio says "Try again later" no longer reads as an action block.
- A `state.json` with wrong types is treated as damaged (backup, else the 24 h wait) instead of
  pausing forever; the engine lock check no longer leaks a socket.
- A star counts at once: Home's "left" numbers agree, and the starred person leaves the list right away.
- The removal confirmation shows "Type N to confirm" (the hint was hidden while the box had focus).
- Start with Windows creates a missing Startup folder instead of failing silently.
- `stop` no longer claims to stop an engine from another data folder; "no snapshot" says to import.
- Tests restore `SLOWUNFOLLOW_HOME` instead of removing it; QA tests in `tests/qa/` (see `QA_REPORT.md`).
