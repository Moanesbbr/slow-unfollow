"""Add the rest of a full download (likes, chats, logins, media...) to a fake export zip, in the
shapes of Meta's 2026 JSON download. Made-up names only."""

import json
import zipfile

A = "your_instagram_activity/"
S = "security_and_login_information/login_and_profile_creation/"
SECRET = "this text must never be stored"
ME = "Me Account"
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010806000000"
                    "1f15c4890000000d49444154789c6360f8cf000000030101002c8f6ad50000000049454e44ae426082")


def _owner_lv(user, tags=()):
    lv = [{"title": "Owner", "dict": [{"dict": [{"label": "URL", "value": ""}, {"label": "Name", "value": user.title()},
                                                 {"label": "Username", "value": user}]}]}]
    if tags:
        lv.append({"title": "Hashtags", "dict": [{"dict": [{"label": "Name", "value": f"#{t}"}]} for t in tags]})
    return lv


def add(path, likes=(), story_likes=(), comments=(), chats=None, logins=(), password_changes=(),
        two_factor=True, contacts=0, media=(), precise_location=False, group=(), polls=(), saved=(),
        tracked=False):
    """likes/story_likes/comments: [(owner, ts)]; chats: {handle: [ts, ...]}; logins: [(ts, user_agent, ip)];
    media: [(kind_file, uri, ts)] e.g. ("stories", "media/stories/202301/a.png", ts)."""
    files = {
        A + "likes/liked_posts.json": [{"timestamp": ts, "media": [], "label_values": _owner_lv(u, ("travel", "food"))}
                                       for u, ts in likes],
        A + "story_interactions/story_likes.json": [{"timestamp": ts, "label_values": _owner_lv(u)}
                                                    for u, ts in story_likes],
        A + "comments/post_comments_1.json": [{"string_map_data": {"Comment": {"value": SECRET},
                                                                    "Media Owner": {"value": u},
                                                                    "Time": {"timestamp": ts}}} for u, ts in comments],
        S + "login_activity.json": {"account_history_login_history": [
            {"title": "", "string_map_data": {"Time": {"timestamp": ts}, "User Agent": {"value": ua},
                                              "IP Address": {"value": ip}}} for ts, ua, ip in logins]},
        S + "logout_activity.json": {"account_history_logout_history": [{"string_map_data": {}}]},
        S + "password_change_activity.json": {"account_history_password_change_history": [
            {"string_map_data": {"Time": {"timestamp": ts}}} for ts in password_changes]},
        S + "signup_details.json": {"account_history_registration_info": [
            {"string_map_data": {"Time": {"timestamp": 1_400_000_000}}}]},
        "personal_information/personal_information/profile_changes.json": {"profile_profile_change": [
            {"string_map_data": {"Changed": {"value": "Username"}, "Previous value": {"value": "old.name"},
                                 "New value": {"value": "new.name"}, "Change date": {"timestamp": 1_600_000_000}}},
            {"string_map_data": {"Changed": {"value": "Email"}, "Previous value": {"value": "a@example.com"},
                                 "New value": {"value": "b@example.com"}, "Change date": {"timestamp": 1_650_000_000}}}]},
        "connections/contacts/synced_contacts.json": {"contacts_contact_info": [{"x": i} for i in range(contacts)]},
        "ads_information/instagram_ads_and_businesses/advertisers_using_your_activity_or_information.json": {
            "label_values": [{"label": "Advertisers whose store you visited", "vec": [{"value": "Shop"}] * 3}]},
    }
    if polls:                                       # [(owner, ts)]: polls you answered on their stories
        files[A + "story_interactions/polls.json"] = [
            {"timestamp": ts, "label_values": [{"label": "Question", "value": "?"}] + _owner_lv(u)} for u, ts in polls]
    if saved:                                       # [(owner, ts, caption)]
        files[A + "saved/saved_posts.json"] = [
            {"timestamp": ts, "label_values": [{"label": "URL", "value": "https://www.instagram.com/p/x/",
                                                "href": "https://www.instagram.com/p/x/"},
                                               {"label": "Caption", "value": cap}] + _owner_lv(u)}
            for u, ts, cap in saved]
    if tracked:
        ads = "ads_information/ads_and_topics/"
        files[ads + "suggested_profiles_viewed.json"] = [{"timestamp": 1_700_000_000 + i, "label_values": []}
                                                         for i in range(5)]
        files[ads + "ads_viewed.json"] = [{"timestamp": 1_700_000_000, "label_values": [
            {"label": "Username", "value": "brand.one"}]}] * 3
        files["logged_information/link_history/link_history.json"] = [
            {"timestamp": 1_700_000_000, "label_values": [{"label": "Website link you visited",
                                                           "value": "https://www.example.com/page"}]}] * 2
    if two_factor:
        files["personal_information/device_information/two-factor_authentication.json"] = [
            {"timestamp": 1_600_000_000, "label_values": [{"label": "Device name", "value": "Phone"}]}]
    if precise_location:
        files[S + "last_known_location.json"] = {"account_history_imprecise_last_known_location": [
            {"string_map_data": {"Precise Latitude": {"value": "1.0"}, "GPS Time Uploaded": {"timestamp": 1_700_000_000}}}]}
    for i, (handle, stamps) in enumerate((chats or {}).items()):
        # alternate senders; the first message is a photo, the second a link, the rest text (newest first,
        # as in a real download). Names with Meta's broken encoding: "Zoë" stored as UTF-8 read as Latin-1.
        them = handle.title() + " Zo\u00c3\u00ab"
        msgs = []
        for j, ts in enumerate(stamps):
            m = {"sender_name": ME if j % 2 else them, "timestamp_ms": ts * 1000}
            if j == 0:
                m["photos"] = [{"uri": f"{A}messages/inbox/{handle}_{1000 + i}/photos/p{j}.png"}]
            elif j == 1:
                m["share"] = {"link": "https://example.com/x"}
                m["content"] = "look"
            else:
                m["content"] = SECRET
            msgs.append(m)
        files[f"{A}messages/inbox/{handle}_{1000 + i}/message_1.json"] = {
            "participants": [{"name": them}, {"name": ME}], "title": them, "messages": list(reversed(msgs))}
    if group:
        files[f"{A}messages/inbox/friends_9999/message_1.json"] = {
            "participants": [{"name": n} for n in (ME, "A", "B")], "title": "Friends",
            "messages": [{"sender_name": "A", "timestamp_ms": t * 1000, "content": "group hello"} for t in group]}
    by_file = {}
    for kind_file, uri, ts in media:
        by_file.setdefault(kind_file, []).append({"uri": uri, "creation_timestamp": ts, "title": ""})
    for kind_file, items in by_file.items():
        key = "ig_stories" if kind_file == "stories" else "ig_posts"
        files[f"{A}media/{kind_file}.json"] = {key: items} if kind_file == "stories" else [{"media": items}]
    with zipfile.ZipFile(path, "a") as z:
        for name, data in files.items():
            z.writestr(name, json.dumps(data))
        for _, uri, _ in media:
            z.writestr(uri, PNG)
        for i, handle in enumerate(chats or {}):
            z.writestr(f"{A}messages/inbox/{handle}_{1000 + i}/photos/p0.png", PNG)
    return path
