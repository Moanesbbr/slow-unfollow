"""Your own stories and posts, read straight from the full download's zip parts (nothing is
copied unless you save it). No Qt here."""

from __future__ import annotations

import os
import shutil
import zipfile
from collections import Counter
from datetime import datetime

from .activity import PartReader, inside
from .store import replace

VIDEO = (".mp4", ".mov")
KIND_WORDS = {"story": "Story", "post": "Post", "reel": "Reel", "archived": "Archived post",
              "profile": "Profile photo", "other": "Other"}


def items(act):
    """[{kind, ts, uri, part, video}] oldest first (from activity.json)."""
    return [{"kind": k, "ts": ts or 0, "uri": uri, "part": part, "video": uri.lower().endswith(VIDEO)}
            for k, ts, uri, part in (act or {}).get("media", [])]


def years(media):
    return Counter(datetime.fromtimestamp(m["ts"]).year for m in media if m["ts"])


def on_this_day(media, today=None, days=0):
    """What you posted on this day (give or take `days`) in earlier years, newest year first."""
    today = today or datetime.now()
    out = []
    for m in media:
        if not m["ts"]:
            continue
        d = datetime.fromtimestamp(m["ts"])
        if d.year >= today.year:
            continue
        try:
            same = today.replace(year=d.year)
        except ValueError:                          # 29 February
            same = today.replace(year=d.year, day=28)
        if abs((d.date() - same.date()).days) <= days:
            out.append(m)
    return sorted(out, key=lambda m: -m["ts"])


def pick(media, year=None, kind=None):
    return [m for m in media if (not year or (m["ts"] and datetime.fromtimestamp(m["ts"]).year == year))
            and (not kind or m["kind"] == kind or (kind == "post" and m["kind"] == "archived"))]


def file_name(m):
    """'2019-06-14 2130 story.jpg' (sorts by date in any file browser)."""
    ext = os.path.splitext(m["uri"])[1].lower() or ".jpg"
    when = datetime.fromtimestamp(m["ts"]).strftime("%Y-%m-%d %H%M") if m["ts"] else "undated"
    return f"{when} {m['kind']}{ext}"


class Source(PartReader):
    """Opens the zip parts (or folders) of the download once and reads media from them."""

    def read(self, m):
        """The file's bytes, or None when it can't be found. A chat photo may sit in another zip
        part than its chat: the other parts are tried too."""
        part = m.get("part")
        order = ([part] if isinstance(part, int) else []) + [i for i in range(len(self.paths)) if i != part]
        for i in order:
            try:
                return self.read_bytes(m["uri"], i)
            except (IndexError, KeyError, OSError, zipfile.BadZipFile, TypeError):
                continue
        return None

    def save_all(self, media, folder, progress=None):
        """Copy media into folder/<year>/<date kind.ext>; files already there are skipped.
        progress(done, total) may return False to stop. Returns (saved, skipped, failed)."""
        saved = skipped = failed = 0
        for i, m in enumerate(media):
            year = str(datetime.fromtimestamp(m["ts"]).year) if m["ts"] else "undated"
            d = os.path.join(folder, year)
            dest = os.path.join(d, file_name(m))
            base, ext = os.path.splitext(dest)
            n = 2
            while os.path.exists(dest) and os.path.getsize(dest) != self.size(m):
                dest, n = f"{base} ({n}){ext}", n + 1
            if os.path.exists(dest):
                skipped += 1
            else:
                try:
                    os.makedirs(d, exist_ok=True)
                    self.copy(m, dest)
                    saved += 1
                except OSError:
                    failed += 1
            if progress and progress(i + 1, len(media)) is False:
                break
        return saved, skipped, failed

    def size(self, m):
        try:
            p = self.paths[m["part"]]
            if os.path.isdir(p):
                return os.path.getsize(inside(p, m["uri"]))
            return self.zip_part(m["part"]).getinfo(m["uri"]).file_size
        except (IndexError, KeyError, OSError, zipfile.BadZipFile, TypeError):
            return -1

    def copy(self, m, dest):
        tmp = dest + ".part"
        try:
            p = self.paths[m["part"]]
            if os.path.isdir(p):
                shutil.copyfile(inside(p, m["uri"]), tmp)
            else:
                with self.zip_part(m["part"]).open(m["uri"]) as src, open(tmp, "wb") as out:
                    shutil.copyfileobj(src, out, 1 << 20)
        except (IndexError, KeyError, TypeError):        # not in that part (a chat photo): look everywhere
            data = self.read(m)
            if data is None:
                raise OSError(f"not in the download: {os.path.basename(m['uri'])}")
            with open(tmp, "wb") as out:
                out.write(data)
        replace(tmp, dest)

    def total_size(self, media):
        return sum(max(0, self.size(m)) for m in media)
