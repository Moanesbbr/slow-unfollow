"""updates.py: reading GitHub's latest release, comparing versions, the daily check, and refusing an
installer that doesn't match what GitHub lists. No network: urlopen is replaced."""

import hashlib
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from slowunfollow import updates  # noqa: E402

PAYLOAD = b"pretend installer " * 1000
DL = f"https://github.com/{updates.REPO}/releases/download/v0.2.0/SlowUnfollow-0.2.0-setup.exe"


def release(**kw):
    asset = {"name": "SlowUnfollow-0.2.0-setup.exe", "browser_download_url": DL, "size": len(PAYLOAD),
             "digest": "sha256:" + hashlib.sha256(PAYLOAD).hexdigest()}
    asset.update(kw.pop("asset", {}))
    d = {"tag_name": "v0.2.0", "body": "## What's new\n- faster", "html_url": "https://example.invalid/rel",
         "draft": False, "prerelease": False, "assets": [{"name": "Source code.zip"}, asset]}
    d.update(kw)
    return d


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class VersionTests(unittest.TestCase):
    def test_versions_compare_as_numbers(self):
        self.assertEqual(updates.parse_version("v0.10.2"), (0, 10, 2))
        self.assertTrue(updates.is_newer("0.10.0", "0.9.9"))
        self.assertTrue(updates.is_newer("v0.1.1", "0.1.0"))
        self.assertFalse(updates.is_newer("0.1.0", "0.1.0"))
        self.assertFalse(updates.is_newer("0.1", "0.1.0"))
        self.assertFalse(updates.is_newer("0.0.9", "0.1.0"))
        self.assertFalse(updates.is_newer("nightly", "0.1.0"))


class ReleaseTests(unittest.TestCase):
    def test_the_installer_and_its_checksum_are_found(self):
        r = updates.parse_release(release())
        self.assertEqual(r["version"], "0.2.0")
        self.assertEqual(r["asset_url"], DL)
        self.assertEqual(r["sha256"], hashlib.sha256(PAYLOAD).hexdigest())
        self.assertIn("faster", r["notes"])

    def test_drafts_prereleases_and_releases_without_an_installer_are_ignored(self):
        self.assertIsNone(updates.parse_release(release(prerelease=True)))
        self.assertIsNone(updates.parse_release(release(draft=True)))
        self.assertIsNone(updates.parse_release(release(assets=[{"name": "notes.txt"}])))
        self.assertIsNone(updates.parse_release("not json"))

    def test_the_request_says_nothing_about_the_user(self):
        seen = {}

        def fake_open(req, timeout):
            seen["url"], seen["headers"] = req.full_url, dict(req.header_items())
            return FakeResponse(b'{"tag_name": "v0.2.0", "assets": []}')
        with mock.patch("urllib.request.urlopen", fake_open):
            updates.latest()
        self.assertEqual(seen["url"], updates.API_LATEST)
        self.assertEqual(seen["headers"].get("User-agent"), updates.USER_AGENT)
        self.assertEqual(set(seen["headers"]), {"User-agent", "Accept"})


class DueTests(unittest.TestCase):
    def test_once_a_day_and_only_when_on(self):
        self.assertTrue(updates.due({}, now=1e9))
        self.assertFalse(updates.due({"update_checked_at": 1e9 - 3600}, now=1e9))
        self.assertTrue(updates.due({"update_checked_at": 1e9 - 25 * 3600}, now=1e9))
        self.assertFalse(updates.due({"check_updates": False}, now=1e9))


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        p = mock.patch("tempfile.gettempdir", return_value=self.tmp.name)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def download(self, info, body=PAYLOAD):
        with mock.patch("urllib.request.urlopen", lambda req, timeout: FakeResponse(body)):
            return updates.download(info)

    def test_a_matching_installer_is_kept(self):
        path = self.download(updates.parse_release(release()))
        with open(path, "rb") as fh:
            self.assertEqual(fh.read(), PAYLOAD)

    def test_a_changed_installer_is_refused_and_deleted(self):
        with self.assertRaises(ValueError):
            self.download(updates.parse_release(release()), body=PAYLOAD[:-1] + b"X")
        folder = os.path.join(self.tmp.name, "SlowUnfollow-update")
        self.assertEqual(os.listdir(folder), [])

    def test_no_checksum_or_another_site_is_refused(self):
        with self.assertRaises(ValueError):
            self.download(updates.parse_release(release(asset={"digest": None})))
        with self.assertRaises(ValueError):
            self.download(updates.parse_release(release(asset={
                "browser_download_url": "https://example.invalid/SlowUnfollow-0.2.0-setup.exe"})))


if __name__ == "__main__":
    unittest.main()
