"""Build small fake Instagram exports (same shapes as Meta's 2026 JSON export) for tests."""

import json
import os
import zipfile

P = "connections/followers_and_following/"
DAY = 86400
T0 = 1_700_000_000          # 2023-11-14


def _sld(users, wrapper=None, with_value=True):
    """string_list_data shape (followers: bare list with value; following: wrapped, title only)."""
    items = []
    for u, ts in users.items():
        if with_value:
            items.append({"title": "", "media_list_data": [],
                          "string_list_data": [{"href": f"https://www.instagram.com/{u}", "value": u, "timestamp": ts}]})
        else:
            items.append({"title": u, "string_list_data": [{"href": f"https://www.instagram.com/_u/{u}", "timestamp": ts}]})
    return {wrapper: items} if wrapper else items


def _lv(users):
    """label_values shape; users: {username: (timestamp, name, fbid)}."""
    out = []
    for u, (ts, name, fbid) in users.items():
        out.append({"timestamp": ts, "media": [], "fbid": fbid,
                    "label_values": [{"label": "URL", "value": ""}, {"label": "Name", "value": name},
                                     {"label": "Username", "value": u}]})
    return out


def lv(*users, ts=T0):
    return {u: (ts, u.title(), f"id_{u}") for u in users}


def make(path, owner="me.account", followers=None, following=None, close_friends=None,
         requests_sent=None, requests_received=None, favorites=None, split_followers=False,
         media_only_part=None, private=False):
    """Write a fake export .zip at `path`. followers/following: {username: timestamp}."""
    files = {}
    followers = followers or {}
    if split_followers and len(followers) > 1:
        items = list(followers.items())
        half = len(items) // 2
        files[P + "followers_1.json"] = _sld(dict(items[:half]))
        files[P + "followers_2.json"] = _sld(dict(items[half:]))
    else:
        files[P + "followers_1.json"] = _sld(followers)
    files[P + "following.json"] = _sld(following or {}, "relationships_following", with_value=False)
    files[P + "close_friends.json"] = _lv(close_friends or {})
    files[P + "pending_follow_requests.json"] = _lv(requests_sent or {})
    files[P + "follow_requests_you've_received.json"] = _lv(requests_received or {})
    fav = _lv(favorites or {})
    files[P + "profiles_you've_favorited.json"] = fav[0] if len(fav) == 1 else fav
    files["personal_information/personal_information/personal_information.json"] = {
        "profile_user": [{"title": "", "string_map_data": {"Username": {"href": "", "value": owner, "timestamp": 0}}}]}
    files["security_and_login_information/login_and_profile_creation/profile_privacy_changes.json"] = {
        "account_history_account_privacy_history": [
            {"title": "Switched to Private" if private else "Switched to Public", "string_list_data": [{"timestamp": T0}]}]}
    with zipfile.ZipFile(path, "w") as z:
        for name, data in files.items():
            z.writestr(name, json.dumps(data))
    if media_only_part:
        with zipfile.ZipFile(media_only_part, "w") as z:
            z.writestr("media/posts/1.jpg", b"x")
            z.writestr("your_instagram_activity/likes/liked_posts.json", "[]")
    return path


def named(folder, owner, date):
    return os.path.join(folder, f"instagram-{owner}-{date}-abc123.zip")
