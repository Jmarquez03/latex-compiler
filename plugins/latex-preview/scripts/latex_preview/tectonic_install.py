"""Download the official Tectonic release binary into the plugin's data folder.

Only run this after the user has agreed. The download comes from the
tectonic-typesetting/tectonic GitHub releases and is checked against the
sha256 digest GitHub publishes for the asset.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import platform
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Optional, Tuple

from . import env

API = "https://api.github.com/repos/tectonic-typesetting/tectonic/releases?per_page=40"
UA = {"User-Agent": "latex-preview-plugin", "Accept": "application/vnd.github+json"}


def target_suffix() -> Optional[str]:
    machine = platform.machine().lower()
    arm = machine in ("arm64", "aarch64")
    x64 = machine in ("x86_64", "amd64")
    if sys.platform == "win32" and x64:
        return "x86_64-pc-windows-msvc.zip"
    if sys.platform == "darwin":
        return "aarch64-apple-darwin.tar.gz" if arm else "x86_64-apple-darwin.tar.gz"
    if sys.platform.startswith("linux"):
        if arm:
            return "aarch64-unknown-linux-musl.tar.gz"
        if x64:
            return "x86_64-unknown-linux-musl.tar.gz"
    return None


def _get(url: str) -> bytes:
    headers = dict(UA)
    token = os.environ.get("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = "Bearer " + token  # avoids API rate limits in CI
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def find_asset() -> Tuple[str, str, str, Optional[str]]:
    """(tag, asset name, download url, sha256 hex or None)."""
    suffix = target_suffix()
    if not suffix:
        raise RuntimeError("No prebuilt Tectonic binary for %s/%s" % (sys.platform, platform.machine()))
    releases = json.loads(_get(API).decode("utf-8"))
    for rel in releases:
        if rel.get("draft") or rel.get("prerelease") or not rel.get("tag_name", "").startswith("tectonic@"):
            continue
        for a in rel.get("assets", []):
            if a["name"].endswith(suffix):
                digest = a.get("digest") or ""
                sha = digest.split(":", 1)[1] if digest.startswith("sha256:") else None
                return rel["tag_name"], a["name"], a["browser_download_url"], sha
    raise RuntimeError("Could not find a Tectonic release asset ending in %s" % suffix)


def install(data: Path) -> Path:
    tag, name, url, sha = find_asset()
    print("Downloading %s (%s)" % (name, tag))
    blob = _get(url)
    got = hashlib.sha256(blob).hexdigest()
    if sha:
        if got != sha:
            raise RuntimeError("Checksum mismatch for %s: expected %s, got %s" % (name, sha, got))
        print("sha256 verified: %s" % got)
    else:
        print("warning: GitHub published no digest for this asset; sha256 is %s" % got)

    exe_name = "tectonic.exe" if sys.platform == "win32" else "tectonic"
    dest_dir = env.bin_dir(data)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / exe_name
    payload = None
    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(blob)) as z:
            for info in z.infolist():
                if Path(info.filename).name == exe_name:
                    payload = z.read(info)
                    break
    else:
        with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as t:
            for m in t.getmembers():
                if m.isfile() and Path(m.name).name == exe_name:
                    f = t.extractfile(m)
                    payload = f.read() if f else None
                    break
    if payload is None:
        raise RuntimeError("%s not found inside %s" % (exe_name, name))
    dest.write_bytes(payload)
    if sys.platform != "win32":
        dest.chmod(0o755)
    print("Installed Tectonic to %s" % dest)
    print("Note: on its first build Tectonic downloads the TeX packages it needs, so the first build is slower.")
    return dest
