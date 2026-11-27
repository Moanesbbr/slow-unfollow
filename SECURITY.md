# Security policy

## Reporting a problem

Please **don't open a public issue** for a security problem. Use GitHub's private report instead:
the repository's **Security → Report a vulnerability**. You'll get an answer within a week.

Never include a real export, log or screenshot that shows usernames, and never a password or a
cookie.

## What SlowUnfollow keeps on your PC

| What | Where | Notes |
|---|---|---|
| Your Instagram sign-in (cookies) | `%APPDATA%\SlowUnfollow\<account>\browser\` | Chrome's own profile; Chrome encrypts cookies for your Windows user |
| Lists from your download | `...\<account>\snapshots\` | Usernames and follow dates only |
| What the cleanup did | `done.txt`, `activity.log`, `state.json` | Usernames and times |
| Errors | `%APPDATA%\SlowUnfollow\logs\` | No passwords; usernames may appear |

- The app **never sees or stores your password**: you type it into Instagram's own page.
- **Nothing is sent anywhere**, except the notifications you choose (a Discord webhook URL you
  paste in Settings).
- "Copy log" replaces every username with `@user` and your Windows user folder with `~` before
  copying. Read it before you paste it anywhere.
- Settings → **Delete everything for this account** removes the folder, including the sign-in.

Anyone with access to your Windows account can use the stored Instagram sign-in, as with any
browser. Don't run SlowUnfollow on a shared Windows account.

## In scope

Anything that could leak the sign-in, a password, an export or usernames off the PC; make the app
act on an account the user didn't choose; or bypass the safe list, the preview or the limits.

## Supported versions

Only the latest release gets fixes.
