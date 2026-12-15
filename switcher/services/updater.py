"""Update checks against Claude Desktop Account Manager's GitHub Releases. No Qt, no account data: the only request is an anonymous GET
of the public release list, and downloads go to a folder you can see.

Trust: the .sha256 file sits next to the AppImage in the same release, so it catches a damaged or incomplete
download, not a forged release. Releases are not signed (yet).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import socket
import ssl
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path

from switcher import __version__

REPO = "EduardoBojer98/claude-desktop-account-manager"
API = f"https://api.github.com/repos/{REPO}/releases?per_page=20"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
DOWNLOAD_PREFIX = f"https://github.com/{REPO}/releases/download/"
ARCH = "x86_64"
DAY = 24 * 3600
MAX_JSON = 2 * 1024 * 1024
TIMEOUT = 15
VERSION_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?$")
SHA_RE = re.compile(r"^([0-9a-fA-F]{64})(?:\s+\*?(\S+))?\s*$")

# A bundled OpenSSL looks for CA certificates where its build system keeps them (Ubuntu: /usr/lib/ssl).
# Other distributions keep them elsewhere, so fall back to the usual system bundles.
CA_FILES = ("/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt", "/etc/ssl/ca-bundle.pem",
            "/etc/ssl/cert.pem")


def ssl_context(paths=None, candidates=CA_FILES) -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    d = paths or ssl.get_default_verify_paths()
    if not d.cafile and not d.capath:  # both None when the compiled-in locations don't exist
        f = next((f for f in candidates if os.path.isfile(f)), None)
        if f:
            ctx.load_verify_locations(cafile=f)
    return ctx


def urlopen(request, timeout: float = TIMEOUT):
    return urllib.request.urlopen(request, timeout=timeout, context=ssl_context())


class UpdateError(Exception):
    """kind: offline, timeout, rate_limited, http, malformed, no_asset, checksum, disk, download, install."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


# ------------------------------------------------------------------ versions
def parse_version(text) -> tuple | None:
    """(major, minor, patch, prerelease-parts) or None. Accepts an optional leading v and ignores +build."""
    m = VERSION_RE.match(text.strip()) if isinstance(text, str) else None
    if not m:
        return None
    pre = tuple(int(p) if p.isdigit() else p for p in m.group(4).split(".")) if m.group(4) else ()
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), pre


def compare(a: str, b: str) -> int:
    """-1, 0 or 1 by semantic-versioning precedence. Raises ValueError for an invalid version."""
    va, vb = parse_version(a), parse_version(b)
    if va is None or vb is None:
        raise ValueError(f"not a version: {a if va is None else b!r}")
    if va[:3] != vb[:3]:
        return -1 if va[:3] < vb[:3] else 1
    pa, pb = va[3], vb[3]
    if pa == pb:
        return 0
    if not pa or not pb:              # a release ranks above its prereleases
        return 1 if not pa else -1
    for x, y in zip(pa, pb):
        if x == y:
            continue
        if isinstance(x, int) != isinstance(y, int):
            return -1 if isinstance(x, int) else 1   # numeric identifiers rank lower
        return -1 if x < y else 1
    return -1 if len(pa) < len(pb) else 1


# ------------------------------------------------------------------ release metadata
@dataclass
class Asset:
    name: str
    url: str
    size: int


@dataclass
class Release:
    version: str
    tag: str
    name: str
    notes: str
    published: str
    page: str
    prerelease: bool
    appimage: Asset | None = None
    checksum: Asset | None = None


def _asset(raw, name: str) -> Asset | None:
    for a in raw if isinstance(raw, list) else []:
        if not isinstance(a, dict) or a.get("name") != name:
            continue
        url, size = a.get("browser_download_url"), a.get("size")
        if isinstance(url, str) and url.startswith(DOWNLOAD_PREFIX) and isinstance(size, int) and size > 0:
            return Asset(name, url, size)
    return None


def parse_release(item) -> Release | None:
    if not isinstance(item, dict) or item.get("draft"):
        return None
    tag = item.get("tag_name")
    if parse_version(tag) is None:
        return None
    version = tag[1:] if tag.startswith("v") else tag
    page = item.get("html_url") if isinstance(item.get("html_url"), str) else RELEASES_PAGE
    if not page.startswith(f"https://github.com/{REPO}/"):
        page = RELEASES_PAGE
    name = f"Claude-Desktop-Account-Manager-{version}-{ARCH}.AppImage"
    return Release(version=version, tag=tag, name=str(item.get("name") or tag),
                   notes=str(item.get("body") or ""), published=str(item.get("published_at") or ""), page=page,
                   prerelease=bool(item.get("prerelease")), appimage=_asset(item.get("assets"), name),
                   checksum=_asset(item.get("assets"), name + ".sha256"))


def pick(items, include_prereleases: bool = False) -> Release | None:
    """The newest published release (no drafts; prereleases only if you asked for them)."""
    best = None
    for item in items:
        r = parse_release(item)
        if r is None or (r.prerelease and not include_prereleases):
            continue
        if best is None or compare(r.version, best.version) > 0:
            best = r
    return best


# ------------------------------------------------------------------ network
def _request(url: str, accept: str):
    return urllib.request.Request(url, headers={"Accept": accept, "User-Agent": f"claude-desktop-account-manager/{__version__}",
                                                "X-GitHub-Api-Version": "2022-11-28"})


def fetch_releases(opener=urlopen, timeout: float = TIMEOUT) -> list:
    try:
        with opener(_request(API, "application/vnd.github+json"), timeout=timeout) as r:
            body = r.read(MAX_JSON + 1)
    except urllib.error.HTTPError as e:
        if e.code in (403, 429) and (e.headers.get("X-RateLimit-Remaining") == "0" or e.code == 429):
            reset = e.headers.get("X-RateLimit-Reset")
            when = time.strftime("%H:%M", time.localtime(int(reset))) if reset and reset.isdigit() else "later"
            raise UpdateError("rate_limited", f"GitHub's request limit was reached; try again after {when}.")
        if e.code == 404:
            return []   # repository not reachable as public: same as "nothing published"
        raise UpdateError("http", f"GitHub answered {e.code}.")
    except (TimeoutError, socket.timeout):
        raise UpdateError("timeout", "GitHub did not answer in time.")
    except (urllib.error.URLError, OSError) as e:
        if isinstance(getattr(e, "reason", None), (TimeoutError, socket.timeout)):
            raise UpdateError("timeout", "GitHub did not answer in time.")
        raise UpdateError("offline", "Couldn't reach GitHub. Check your internet connection.")
    if len(body) > MAX_JSON:
        raise UpdateError("malformed", "GitHub's answer was unexpectedly large.")
    try:
        data = json.loads(body)
    except (ValueError, UnicodeDecodeError):
        raise UpdateError("malformed", "GitHub's answer could not be read.")
    if not isinstance(data, list):
        raise UpdateError("malformed", "GitHub's answer was not a list of releases.")
    return data


@dataclass
class CheckResult:
    state: str                    # up_to_date, available, no_release, failed
    message: str
    checked_at: float = 0
    release: Release | None = None
    current: str = __version__

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d) -> "CheckResult | None":
        try:
            rel = d.get("release")
            if rel:
                rel = Release(**{**rel, "appimage": Asset(**rel["appimage"]) if rel.get("appimage") else None,
                                 "checksum": Asset(**rel["checksum"]) if rel.get("checksum") else None})
            return cls(d["state"], d["message"], float(d.get("checked_at", 0)), rel, d.get("current", __version__))
        except (TypeError, KeyError, ValueError, AttributeError):
            return None


def check(current: str = __version__, include_prereleases: bool = False, opener=urlopen,
          clock=time.time) -> CheckResult:
    try:
        rel = pick(fetch_releases(opener), include_prereleases)
    except UpdateError as e:
        return CheckResult("failed", str(e), clock())
    if rel is None:
        return CheckResult("no_release", "No release has been published yet.", clock())
    if compare(rel.version, current) > 0:
        return CheckResult("available", f"Claude Desktop Account Manager {rel.version} is available.", clock(), rel, current)
    return CheckResult("up_to_date", f"You have the latest version ({current}).", clock(), rel, current)


def due(last: CheckResult | None, now: float, current: str = __version__) -> bool:
    """Automatic checks: at most once a day, and again after the app itself was updated."""
    return last is None or last.current != current or now - last.checked_at >= DAY or now < last.checked_at


class Cache:
    """The last result, so a restart doesn't contact GitHub again. Never holds anything about your accounts."""

    def __init__(self, path: Path):
        self.path = path

    def load(self) -> CheckResult | None:
        try:
            return CheckResult.from_dict(json.loads(self.path.read_text()))
        except (OSError, ValueError):
            return None

    def save(self, result: CheckResult) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            json.dump(result.to_dict(), f)
        os.replace(tmp, self.path)


# ------------------------------------------------------------------ download
def _open_https(opener, url: str, timeout: float):
    if not url.startswith(DOWNLOAD_PREFIX):
        raise UpdateError("download", "The download address is not this project's GitHub releases.")
    try:
        r = opener(_request(url, "application/octet-stream"), timeout=timeout)
    except (urllib.error.URLError, OSError) as e:
        raise UpdateError("download", f"The download failed: {getattr(e, 'reason', e)}")
    final = getattr(r, "geturl", lambda: url)()
    if not str(final).startswith("https://"):
        r.close()
        raise UpdateError("download", "The download was redirected away from HTTPS.")
    return r


def expected_sha256(release: Release, opener=urlopen, timeout: float = TIMEOUT) -> str:
    if release.checksum is None:
        raise UpdateError("no_asset", "This release has no checksum file, so its download can't be verified.")
    with _open_https(opener, release.checksum.url, timeout) as r:
        text = r.read(4096).decode("utf-8", "replace").strip()
    m = SHA_RE.match(text.splitlines()[0] if text else "")
    if not m or (m.group(2) and m.group(2) != release.appimage.name):
        raise UpdateError("checksum", "The release's checksum file could not be read.")
    return m.group(1).lower()


def download(release: Release, folder: Path, opener=urlopen, timeout: float = TIMEOUT,
             progress=None) -> Path:
    """Download and verify the AppImage into folder. Nothing but the verified file is left behind."""
    a = release.appimage
    if a is None:
        raise UpdateError("no_asset", f"Claude Desktop Account Manager {release.version} has no Linux {ARCH} AppImage to download.")
    sha = expected_sha256(release, opener, timeout)
    folder.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(folder).free < a.size + 20 * 1024 * 1024:
        raise UpdateError("disk", f"Not enough free space in {folder} for the {a.size // 1_000_000} MB download.")
    final = folder / a.name
    part = folder / f".{a.name}.part"
    part.unlink(missing_ok=True)        # a leftover from an interrupted download of this same file
    h, done = hashlib.sha256(), 0
    try:
        fd = os.open(part, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as out, _open_https(opener, a.url, timeout) as r:
            while chunk := r.read(1024 * 256):
                done += len(chunk)
                if done > a.size:
                    raise UpdateError("download", "The download is larger than the release says.")
                h.update(chunk)
                out.write(chunk)
                if progress:
                    progress(done, a.size)
            out.flush()
            os.fsync(out.fileno())
        if done != a.size:
            raise UpdateError("download", f"The download stopped early ({done} of {a.size} bytes).")
        if h.hexdigest() != sha:
            raise UpdateError("checksum", "The download doesn't match the release's checksum. It was deleted.")
        os.chmod(part, 0o755)
        os.replace(part, final)
    except UpdateError:
        part.unlink(missing_ok=True)
        raise
    except OSError as e:
        part.unlink(missing_ok=True)
        raise UpdateError("download", f"The download failed: {e.strerror or e}")
    return final


# ------------------------------------------------------------------ install (AppImage only)
def is_appimage(path: Path) -> bool:
    """ELF file with the AppImage type-2 magic ("AI\\x02" at offset 8)."""
    try:
        with open(path, "rb") as f:
            head = f.read(11)
    except OSError:
        return False
    return head[:4] == b"\x7fELF" and head[8:11] == b"AI\x02"


def version_of(path: Path, timeout: float = 60) -> str:
    """Runs the verified file with --version in a clean environment (no Qt window opens)."""
    from switcher.platform import child_env
    r = subprocess.run([str(path), "--version"], capture_output=True, text=True, timeout=timeout,
                       env={**child_env(), "QT_QPA_PLATFORM": "offscreen"}, stdin=subprocess.DEVNULL)
    return r.stdout.strip()


@dataclass
class InstallResult:
    ok: bool
    message: str
    previous: str = ""
    steps: list = field(default_factory=list)


def install(new: Path, target: Path, version: str, check_version=version_of) -> InstallResult:
    """Replace the AppImage at target with the verified download new, keeping the old one as <target>.previous.

    The replacement is one rename in target's folder, so target is always either the old or the new file. A running
    Account Manager keeps its own copy open and goes on working until it restarts. Settings and backups are not touched.
    """
    if not target.is_file() or not is_appimage(target):
        return InstallResult(False, f"{target} is not an AppImage, so it can't be updated in place.")
    if not is_appimage(new):
        return InstallResult(False, "The download is not a valid AppImage. Nothing changed.")
    try:
        got = check_version(new)
    except (OSError, subprocess.SubprocessError) as e:
        return InstallResult(False, f"The new version could not be started to check it ({e}). Nothing changed.")
    if got != version:
        return InstallResult(False, f"The download reports version {got or 'nothing'}, not {version}. Nothing changed.")
    staged = target.with_name(f".{target.name}.new")
    previous = target.with_name(target.name + ".previous")
    try:
        staged.unlink(missing_ok=True)
        shutil.copyfile(new, staged)
        os.chmod(staged, 0o755)
        with open(staged, "rb") as f:
            os.fsync(f.fileno())
        previous.unlink(missing_ok=True)
        try:
            os.link(target, previous)        # the old version stays, under a second name
        except OSError:
            shutil.copy2(target, previous)   # file systems without hard links
        os.replace(staged, target)
    except OSError as e:
        staged.unlink(missing_ok=True)
        if not target.exists() and previous.exists():
            os.replace(previous, target)
        return InstallResult(False, f"Could not replace {target.name}: {e.strerror or e}. The installed version "
                                    "is unchanged.")
    return InstallResult(True, f"Claude Desktop Account Manager {version} is installed. Restart Account Manager to use it.", str(previous))


def roll_back(target: Path) -> InstallResult:
    previous = target.with_name(target.name + ".previous")
    if not previous.is_file():
        return InstallResult(False, "There is no previous version to go back to.")
    os.replace(previous, target)
    return InstallResult(True, "The previous version is back. Restart Account Manager to use it.")
