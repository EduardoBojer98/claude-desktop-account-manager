"""Update checker: mocked HTTP and temp folders only. Nothing is downloaded from the network or executed."""
import email.message
import hashlib
import io
import json
import os
import socket
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from switcher.services import updater as U

from .fakes import tmpdir

APPIMAGE = b"\x7fELF\x02\x01\x01\x00AI\x02" + b"\x00" * 1000


def asset(name, size, url=None):
    return {"name": name, "size": size, "browser_download_url": url or U.DOWNLOAD_PREFIX + "v0.2.0/" + name}


def release(tag="v0.2.0", draft=False, prerelease=False, data=APPIMAGE, assets=None):
    v = tag.lstrip("v")
    name = f"Claude-Desktop-Account-Manager-{v}-x86_64.AppImage"
    return {"tag_name": tag, "name": f"Claude Desktop Account Manager {v}", "draft": draft, "prerelease": prerelease,
            "body": "## Changes\n- things", "published_at": "2026-12-15T10:00:00Z",
            "html_url": f"https://github.com/{U.REPO}/releases/tag/{tag}",
            "assets": assets if assets is not None else [
                asset(name, len(data), U.DOWNLOAD_PREFIX + f"{tag}/{name}"),
                asset(name + ".sha256", 90, U.DOWNLOAD_PREFIX + f"{tag}/{name}.sha256")]}


class Response(io.BytesIO):
    def __init__(self, data, url="https://objects.githubusercontent.com/x"):
        super().__init__(data)
        self.url = url

    def geturl(self):
        return self.url


class Opener:
    """urlopen stand-in: maps a URL to bytes, an exception, or a Response."""

    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, req, timeout=None):
        url = req.full_url
        self.calls.append((url, dict(req.header_items())))
        r = self.routes[url]
        if isinstance(r, BaseException):
            raise r
        return r if isinstance(r, Response) else Response(r)


def http_error(code, headers=None):
    h = email.message.Message()
    for k, v in (headers or {}).items():
        h[k] = v
    return urllib.error.HTTPError(U.API, code, "x", h, None)


def routes_for(rel, data=APPIMAGE, sha=None):
    name = rel["assets"][0]["name"]
    return {U.API: json.dumps([rel]).encode(),
            rel["assets"][0]["browser_download_url"]: data,
            rel["assets"][1]["browser_download_url"]: f"{sha or hashlib.sha256(data).hexdigest()}  {name}\n".encode()}


class Versions(unittest.TestCase):
    def test_comparison(self):
        for a, b, want in (("0.2.0", "0.1.0", 1), ("0.1.0", "0.2.0", -1), ("v0.1.0", "0.1.0", 0),
                           ("1.0.0", "1.0.0-rc.1", 1), ("1.0.0-rc.1", "1.0.0-rc.2", -1),
                           ("1.0.0-alpha", "1.0.0-alpha.1", -1), ("1.0.0-1", "1.0.0-alpha", -1),
                           ("0.10.0", "0.9.9", 1), ("1.0.0+build.5", "1.0.0", 0)):
            self.assertEqual(U.compare(a, b), want, (a, b))

    def test_invalid_and_missing(self):
        for bad in ("", "1.0", "1.0.0.0", "latest", None, "v1.x.0"):
            self.assertIsNone(U.parse_version(bad), bad)
        with self.assertRaises(ValueError):
            U.compare("nope", "0.1.0")


class Checking(unittest.TestCase):
    def run_check(self, routes, current="0.1.0", pre=False):
        return U.check(current, pre, Opener(routes), clock=lambda: 1000.0)

    def test_update_available_without_token_or_account_data(self):
        op = Opener({U.API: json.dumps([release(), release("v0.1.0")]).encode()})
        r = U.check("0.1.0", opener=op, clock=lambda: 5.0)
        self.assertEqual((r.state, r.release.version, r.checked_at), ("available", "0.2.0", 5.0))
        self.assertTrue(r.release.appimage and r.release.checksum)
        url, headers = op.calls[0]
        self.assertTrue(url.startswith("https://api.github.com/repos/EduardoBojer98/claude-desktop-account-manager/"))
        self.assertNotIn("Authorization", headers)
        self.assertEqual(set(headers), {"Accept", "User-agent", "X-github-api-version"})

    def test_up_to_date_and_no_release(self):
        self.assertEqual(self.run_check({U.API: json.dumps([release("v0.1.0")]).encode()}).state, "up_to_date")
        self.assertEqual(self.run_check({U.API: b"[]"}).state, "no_release")
        self.assertEqual(self.run_check({U.API: http_error(404)}).state, "no_release")

    def test_drafts_and_prereleases(self):
        items = json.dumps([release("v0.3.0", draft=True), release("v0.2.0-rc.1", prerelease=True),
                            release("v0.1.5")]).encode()
        self.assertEqual(self.run_check({U.API: items}).release.version, "0.1.5")
        self.assertEqual(self.run_check({U.API: items}, pre=True).release.version, "0.2.0-rc.1")
        self.assertEqual(self.run_check({U.API: json.dumps([release("v9.9.9", draft=True)]).encode()}).state,
                         "no_release")

    def test_failures_are_reported_not_raised(self):
        cases = {"rate_limited": http_error(403, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "1900000000"}),
                 "http": http_error(500),
                 "timeout": socket.timeout("slow"),
                 "offline": urllib.error.URLError("Name or service not known"),
                 "malformed": b"{not json"}
        for kind, route in cases.items():
            r = self.run_check({U.API: route})
            self.assertEqual(r.state, "failed", kind)
            self.assertTrue(r.message, kind)
        self.assertEqual(self.run_check({U.API: b'{"message": "x"}'}).state, "failed")
        self.assertEqual(self.run_check({U.API: urllib.error.URLError(TimeoutError())}).state, "failed")

    def test_assets_must_match_name_architecture_and_origin(self):
        r = U.pick([release(assets=[asset("Claude-Desktop-Account-Manager-0.2.0-aarch64.AppImage", 10)])])
        self.assertIsNone(r.appimage, "other architectures are never picked")
        r = U.pick([release(assets=[asset("Claude-Desktop-Account-Manager-0.2.0-x86_64.AppImage", 10, "https://evil.example/x")])])
        self.assertIsNone(r.appimage, "only this repository's release downloads")
        r = U.pick([release(assets=[asset("Claude-Desktop-Account-Manager-0.2.0-x86_64.AppImage", 0)])])
        self.assertIsNone(r.appimage, "a size is required")
        r = U.pick([release(assets=[])])
        self.assertEqual((r.version, r.appimage, r.checksum), ("0.2.0", None, None))

    def test_daily_schedule_and_cache(self):
        last = U.CheckResult("up_to_date", "ok", checked_at=1000.0, current="0.1.0")
        self.assertFalse(U.due(last, 1000.0 + 3600, "0.1.0"))
        self.assertTrue(U.due(last, 1000.0 + U.DAY, "0.1.0"))
        self.assertTrue(U.due(last, 1000.0 + 60, "0.2.0"), "check again after the app was updated")
        self.assertTrue(U.due(None, 0))
        cache = U.Cache(tmpdir(self) / "update-check.json")
        self.assertIsNone(cache.load())
        r = self.run_check({U.API: json.dumps([release()]).encode()})
        cache.save(r)
        self.assertEqual(cache.path.stat().st_mode & 0o777, 0o600)
        again = cache.load()
        self.assertEqual((again.state, again.release.appimage.name), ("available", "Claude-Desktop-Account-Manager-0.2.0-x86_64.AppImage"))
        cache.path.write_text("garbage")
        self.assertIsNone(cache.load())


class Downloading(unittest.TestCase):
    def setUp(self):
        self.dir = tmpdir(self) / "downloads"
        self.rel = release()
        self.r = U.pick([self.rel])

    def test_verified_download(self):
        seen = []
        path = U.download(self.r, self.dir, Opener(routes_for(self.rel)), progress=lambda d, t: seen.append(d))
        self.assertEqual(path.read_bytes(), APPIMAGE)
        self.assertEqual(path.stat().st_mode & 0o777, 0o755)
        self.assertEqual(seen[-1], len(APPIMAGE))
        self.assertEqual([p.name for p in self.dir.iterdir()], [path.name])

    def test_wrong_checksum_leaves_nothing(self):
        with self.assertRaises(U.UpdateError) as e:
            U.download(self.r, self.dir, Opener(routes_for(self.rel, sha="0" * 64)))
        self.assertEqual(e.exception.kind, "checksum")
        self.assertEqual(list(self.dir.iterdir()), [])

    def test_corrupted_or_interrupted_download(self):
        bad = APPIMAGE[:-1] + b"X"
        routes = routes_for(self.rel)
        routes[self.rel["assets"][0]["browser_download_url"]] = bad
        with self.assertRaises(U.UpdateError) as e:
            U.download(self.r, self.dir, Opener(routes))
        self.assertEqual(e.exception.kind, "checksum")
        routes[self.rel["assets"][0]["browser_download_url"]] = APPIMAGE[:500]
        with self.assertRaises(U.UpdateError) as e:
            U.download(self.r, self.dir, Opener(routes))
        self.assertIn("stopped early", str(e.exception))
        routes[self.rel["assets"][0]["browser_download_url"]] = APPIMAGE + b"more"
        with self.assertRaises(U.UpdateError):
            U.download(self.r, self.dir, Opener(routes))
        routes[self.rel["assets"][0]["browser_download_url"]] = ConnectionResetError("reset")
        with self.assertRaises(U.UpdateError):
            U.download(self.r, self.dir, Opener(routes))
        self.assertEqual(list(self.dir.iterdir()), [], "partial files are always removed")

    def test_missing_checksum_or_asset(self):
        no_sum = U.pick([release(assets=[self.rel["assets"][0]])])
        with self.assertRaises(U.UpdateError) as e:
            U.download(no_sum, self.dir, Opener({}))
        self.assertEqual(e.exception.kind, "no_asset")
        with self.assertRaises(U.UpdateError) as e:
            U.download(U.pick([release(assets=[])]), self.dir, Opener({}))
        self.assertEqual(e.exception.kind, "no_asset")
        routes = routes_for(self.rel)
        routes[self.rel["assets"][1]["browser_download_url"]] = b"not a checksum"
        with self.assertRaises(U.UpdateError) as e:
            U.download(self.r, self.dir, Opener(routes))
        self.assertEqual(e.exception.kind, "checksum")

    def test_invalid_url_and_https_downgrade(self):
        self.r.appimage.url = "http://github.com/EduardoBojer98/claude-desktop-account-manager/releases/download/x"
        with self.assertRaises(U.UpdateError):
            U.download(self.r, self.dir, Opener(routes_for(self.rel)))
        r = U.pick([self.rel])
        routes = routes_for(self.rel)
        routes[self.rel["assets"][0]["browser_download_url"]] = Response(APPIMAGE, "http://mirror.example/x")
        with self.assertRaises(U.UpdateError) as e:
            U.download(r, self.dir, Opener(routes))
        self.assertIn("HTTPS", str(e.exception))

    def test_not_enough_disk_space(self):
        full = mock.Mock(free=10)
        with mock.patch.object(U.shutil, "disk_usage", return_value=full), self.assertRaises(U.UpdateError) as e:
            U.download(self.r, self.dir, Opener(routes_for(self.rel)))
        self.assertEqual(e.exception.kind, "disk")


class Installing(unittest.TestCase):
    def setUp(self):
        root = tmpdir(self)
        self.target = root / "bin" / "claude-desktop-account-manager"
        self.target.parent.mkdir()
        self.target.write_bytes(APPIMAGE + b"old")
        self.new = root / "Claude-Desktop-Account-Manager-0.2.0-x86_64.AppImage"
        self.new.write_bytes(APPIMAGE + b"new")
        self.config = root / "config"
        self.config.mkdir()
        (self.config / "settings.json").write_text('{"theme": "light"}')
        (self.config / "backups").mkdir()
        (self.config / "backups" / "b.tar.gz").write_bytes(b"backup")

    def untouched_data(self):
        self.assertEqual((self.config / "settings.json").read_text(), '{"theme": "light"}')
        self.assertEqual((self.config / "backups" / "b.tar.gz").read_bytes(), b"backup")

    def test_replaces_atomically_and_keeps_the_previous_version(self):
        r = U.install(self.new, self.target, "0.2.0", check_version=lambda p: "0.2.0")
        self.assertTrue(r.ok, r.message)
        self.assertEqual(self.target.read_bytes(), APPIMAGE + b"new")
        self.assertEqual(Path(r.previous).read_bytes(), APPIMAGE + b"old")
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o755)
        self.assertEqual(sorted(p.name for p in self.target.parent.iterdir()),
                         ["claude-desktop-account-manager", "claude-desktop-account-manager.previous"])
        self.untouched_data()
        self.assertTrue(U.roll_back(self.target).ok)
        self.assertEqual(self.target.read_bytes(), APPIMAGE + b"old")

    def test_a_running_copy_keeps_working(self):
        with open(self.target, "rb") as running:      # what the AppImage runtime holds open
            self.assertTrue(U.install(self.new, self.target, "0.2.0", check_version=lambda p: "0.2.0").ok)
            self.assertEqual(running.read(), APPIMAGE + b"old")

    def test_refusals_change_nothing(self):
        self.assertFalse(U.install(self.new, self.target, "0.2.0", check_version=lambda p: "0.1.9").ok)
        self.new.write_bytes(b"#!/bin/sh\n")
        self.assertFalse(U.install(self.new, self.target, "0.2.0", check_version=lambda p: "0.2.0").ok)
        self.new.write_bytes(APPIMAGE + b"new")

        def boom(p):
            raise OSError("exec format error")
        self.assertFalse(U.install(self.new, self.target, "0.2.0", check_version=boom).ok)
        script = self.target.with_name("from-source")
        script.write_text("#!/bin/sh\n")
        self.assertFalse(U.install(self.new, script, "0.2.0", check_version=lambda p: "0.2.0").ok,
                         "a source install is never replaced")
        self.assertEqual(self.target.read_bytes(), APPIMAGE + b"old")
        self.untouched_data()

    def test_failed_replacement_or_permission_error_keeps_the_old_version(self):
        with mock.patch.object(U.os, "replace", side_effect=PermissionError(13, "Permission denied")):
            r = U.install(self.new, self.target, "0.2.0", check_version=lambda p: "0.2.0")
        self.assertFalse(r.ok)
        self.assertIn("unchanged", r.message)
        self.assertEqual(self.target.read_bytes(), APPIMAGE + b"old")
        self.assertFalse(self.target.with_name(".claude-desktop-account-manager.new").exists(), "staged copy removed")
        self.untouched_data()

    def test_leftovers_of_an_interrupted_update_are_cleaned(self):
        self.target.with_name(".claude-desktop-account-manager.new").write_bytes(b"half")
        self.assertTrue(U.install(self.new, self.target, "0.2.0", check_version=lambda p: "0.2.0").ok)
        self.assertFalse(self.target.with_name(".claude-desktop-account-manager.new").exists())
        self.assertFalse(U.roll_back(self.target.with_name("other")).ok)

    @unittest.skipIf(os.geteuid() == 0, "root ignores permissions")
    def test_read_only_folder(self):
        os.chmod(self.target.parent, 0o555)
        self.addCleanup(os.chmod, self.target.parent, 0o755)
        r = U.install(self.new, self.target, "0.2.0", check_version=lambda p: "0.2.0")
        self.assertFalse(r.ok)
        self.assertEqual(self.target.read_bytes(), APPIMAGE + b"old")


SYSTEM_CA = next((f for f in U.CA_FILES if os.path.isfile(f)), None)


@unittest.skipUnless(SYSTEM_CA, "a system CA bundle")
class Certificates(unittest.TestCase):
    """An AppImage built on Ubuntu carries an OpenSSL that looks in /usr/lib/ssl, which other distributions lack."""

    def test_falls_back_to_the_system_bundle_when_the_built_in_locations_are_missing(self):
        missing = mock.Mock(cafile=None, capath=None)
        ctx = U.ssl_context(missing, ("/nonexistent/ca.pem", SYSTEM_CA))
        self.assertGreater(ctx.cert_store_stats()["x509_ca"], 0)

    def test_requests_use_that_context(self):
        with mock.patch.object(U.urllib.request, "urlopen") as op:
            U.urlopen("https://example.invalid", timeout=3)
        self.assertIsInstance(op.call_args.kwargs["context"], U.ssl.SSLContext)
