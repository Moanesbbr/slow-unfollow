# 📥 Getting your Instagram data, and your first cleanup

SlowUnfollow works from Instagram's own data download: the official, complete list of who follows
you and who you follow, with dates. This page walks you through it.

## 1. Ask Instagram for your data

You only need the follower lists, which is small and usually ready within minutes (the full
download is gigabytes and can take days).

1. Open Instagram's **Export your information** page:
   <https://accountscenter.instagram.com/info_and_permissions/dyi/> (or in the app: Settings →
   Accounts Center → Your information and permissions → Export your information). Sign in if
   asked: this is Meta's own site.
2. Press **Create export** → your Instagram account → **Export to device**.
3. **Customize information:** keep only **Followers and following**.
4. Change the two settings Instagram gets wrong for this:
   - **Date range:** All time (Instagram picks *Last year*: then everyone who followed you earlier is
     missing, and would look like they don't follow you back)
   - **Format:** JSON (Instagram picks *HTML*, which SlowUnfollow can't read)
   - **Media quality:** any (there's no media in this part)
5. Press **Start export**. Instagram emails you when it's ready.
6. Back on the same page, under **Available downloads**, press **Download**. You get a file named
   like `instagram-yourname-2026-11-17-AbCdEf.zip` in your Downloads folder.

> [!IMPORTANT]
> SlowUnfollow refuses an HTML download, and a download that's clearly limited to a date range,
> and says so. Nothing is changed when it does.

> [!TIP]
> Already downloaded everything? That works too. A full download can come in several parts
> ("File 1 of 2"): SlowUnfollow only needs the part that contains `connections/followers_and_following/`,
> and it finds the right one itself.

## 2. Let the setup do the rest

Open SlowUnfollow. A 4-step setup explains what will happen and walks you through it:

1. **Your data.** It looks in your Downloads folder and offers the file ("Found in Downloads:
   @yourname"). Or drag the zip onto the window. Reading it takes about a second, and nothing is
   uploaded anywhere.
2. **Your goal.** Three cards, each with the number of people it means:

   | Goal | What happens |
   |---|---|
   | Keep only mutuals | Unfollow people who don't follow you back, remove followers you don't follow |
   | Unfollow non-followers | Only unfollow; your followers stay |
   | Remove fans | Only remove followers you don't follow |

   Below them: **Also cancel your old follow requests**, with how many you have and since when.
   Instagram's app doesn't show you the requests you've sent; they're only in your download.
3. **Who stays.** Everyone the cleanup would touch, in one list. **Star** anyone you want to keep.
   Mutuals and Close Friends are kept automatically.
4. **Sign in.** A Chrome window opens in the middle of your screen, on Instagram's own login page.
   Sign in there (and finish any code step). The app never sees your password; the sign-in stays
   in that window's own folder on your PC.

The last screen sums it up ("Removes 925 followers · about 7 days, only while your PC is on") and
**Start with Windows** is on. Press **Start the cleanup**. Removing followers can't be undone, so
for removals you type how many first.

## 3. While it runs

You can close the window: SlowUnfollow keeps working from the tray, about 150–200 actions a day,
only during your active hours and while the PC is on.

- **Home**: progress and days left, today against the daily limit, your numbers, and the latest
  actions in plain words ("Removed @someone · 3 min ago").
- **People**: your followers and the people you follow. On the left: what to do (each choice says
  how many people it means) and every filter, in folding sections. A filter is a switch; its input
  appears when it's on. The list updates as you go; press **Update cleanup** to apply. Star someone
  to keep them, even mid-cleanup.
- **Requests**: the follow requests you **sent** (Instagram's app doesn't show them) and the ones
  you **received**. Filter by how long they've waited, the year, who follows whom, bot-like names or
  words; the button under the list acts on exactly what you see (stars are skipped): cancel the
  ones you sent, or accept / decline the ones you received (Beta). Quick picks do the common cases
  in one click ("Everything older than a year", "Accept people I follow").
- **Year by year**, **Messages**, **Memories** and **Security** need Instagram's *full* download: on the same
  Instagram page pick **All available information**, format **JSON**, **All time**. It can take a
  few days and several GB. When the parts are in your Downloads folder, open one of those pages and
  press **Read it from Downloads** (a few seconds). It also unlocks **People you engage with** on
  People: keep anyone you liked, commented on or messaged in the last N months. Your chats and
  photos stay in the zip: SlowUnfollow reads them while you look and copies nothing unless you
  press Save. In Year by year, click someone you message a lot to open your chat with them.
- The tray icon's dot is green while working, blue while resting, amber when paused, red when it
  needs you. It pauses by itself on any warning from Instagram (48 h after a block, then half
  speed).

## 4. Keep your lists fresh

Every 7 days (Settings → Fresh lists: off, 7, 14 or 30) Home shows **Get fresh lists**. It opens
Instagram's download page with the four steps from part 1: only **Followers and following**, ready in
minutes. When the zip lands in Downloads, SlowUnfollow updates by itself:

- people who no longer fit come off the cleanup (they followed you back, they left, a request was
  accepted);
- people who newly fit are offered on Home with one button, **Add them to the cleanup** (removals ask
  for the typed number, as always);
- Home says what changed: new followers, who stopped following you.

Requesting your download is Instagram's own feature and you do it yourself, so doing it weekly is
fine. Leave the big **All available information** download for once a year.

## Something wrong?

- **"Instagram is shown in a language SlowUnfollow can't read yet"**: on instagram.com open Settings →
  Language and choose English or Français. The cleanup checks again every few minutes and carries on by itself.
- **"Signed in to a different account"**: Settings → Sign in to Instagram, and sign in as the account
  from your download.
- **Anything else**: Settings → **Copy log** (usernames are replaced by `@user`) and open an issue.
