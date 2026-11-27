# 📥 Getting your Instagram data, and your first cleanup

SlowUnfollow works from Instagram's own data download: the official, complete list of who follows
you and who you follow, with dates. This page walks you through it.

## 1. Ask Instagram for your data

You only need the follower lists, which is small and usually ready within minutes (the full
download is gigabytes and can take days).

1. Open Instagram's **Download your information** page:
   <https://accountscenter.instagram.com/info_and_permissions/dyi/> (or in the app: Settings →
   Accounts Center → Your information and permissions → Download your information). Sign in if
   asked: this is Instagram's own site.
2. Choose **Download or transfer information** → your Instagram account → **Some of your information**.
3. Tick only **Followers and following**.
4. Choose **Download to device**, then:
   - **Date range:** All time
   - **Format:** JSON (not HTML)
   - **Media quality:** any (there's no media in this part)
5. Press **Create files**. Instagram emails you when it's ready.
6. Back on the same page, press **Download**. You get a file named like
   `instagram-yourname-2026-11-17-AbCdEf.zip` in your Downloads folder.

> [!TIP]
> Already downloaded everything? That works too. A full download can come in several parts
> ("File 1 of 2"): SlowUnfollow only needs the part that contains `connections/followers_and_following/`,
> and it finds the right one itself.

## 2. Import it

Open SlowUnfollow. It looks in your Downloads folder and offers the file ("Found in Downloads:
@yourname, export of …"). Or drag the zip onto the window. Reading it takes about a second,
and nothing is uploaded anywhere.

## 3. Look before you clean

**Insights** shows your followers, who doesn't follow you back, fans (people who follow you but
you don't follow), your pending requests, followers per year and busy days. **Safe list** lets you
protect anyone: family, work, friends. Use the ⭐ import buttons to protect all your Close Friends
or favorites in one click.

## 4. Choose a cleanup

On **Cleanup**, pick a goal:

| Goal | What happens |
|---|---|
| Keep mutuals | Unfollow people who don't follow you back, remove followers you don't follow |
| Unfollow non-followers | Only unfollow; your followers stay |
| Remove fans | Only remove followers you don't follow |
| Cancel requests | Cancel follow requests you sent that were never accepted |

Add **Keep** filters (Close Friends, follows newer than 14 days, names containing…, verified
accounts) and press **Preview**. You see every account with the reason it's on the list. Untick
anyone you want to keep. "Unticked → safe list" protects them for good.

Press **Start cleanup**. Removing followers can't be undone, so for removals you type how many
before anything is queued.

## 5. Sign in on Instagram's own page

The first time, SlowUnfollow opens a separate Chrome window on Instagram's login page. Sign in
there (and finish any code step Instagram asks for). The app never sees your password; Instagram's
sign-in stays in that window's own profile folder on your PC.

Then you can close the app window. The cleanup keeps going from the tray icon, at about 150–200
actions a day, only during your active hours and while the PC is on.

## 6. While it runs

- **Home** shows progress, the next accounts, the pace and when your PC is usually on.
- The tray icon's dot is green while working, blue while resting, amber when paused, red when it
  needs you.
- It pauses by itself on any warning from Instagram (48 h after a block, then half speed).
- **Pause** any time (tray menu or Home). **Test mode** in Settings looks everything up and clicks
  nothing.

## Something wrong?

- **"Instagram is shown in another language"**: on instagram.com open Settings → Language and choose
  English. The cleanup checks again every few minutes and carries on by itself.
- **"Signed in to a different account"**: Settings → Sign in to Instagram, and sign in as the account
  from your download.
- **Anything else**: Settings → **Copy log** (usernames are replaced by `@user`) and open an issue.
