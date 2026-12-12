"""Desktop update checks. Never execute unsigned or untrusted installers."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import logging
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

VERSION = "0.7.5"
REPO = "DavidT2301/ClipHunter"
RELEASE_API = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASE_PAGE = f"https://github.com/{REPO}/releases"
ASSET = "ClipHunter-Desktop-Setup-x64.exe"
MAX_BYTES = 800 * 1024 * 1024

def version_tuple(value):
    match = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", value)
    if not match:
        raise ValueError("Versión inválida")
    return tuple(map(int, match.groups()))

def release_info():
    req = Request(RELEASE_API, headers={"User-Agent": "ClipsHunter-Updater", "Accept": "application/vnd.github+json"})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=10) as response:
                release = json.loads(response.read(2_000_000))
            break
        except HTTPError as exc:
            if exc.code == 404:
                return None
            if exc.code not in (408, 429, 500, 502, 503, 504) or attempt == 2:
                raise
            # Respect server rate limiting rather than retrying too early.
            if exc.headers and exc.headers.get("Retry-After"):
                raise
        except (URLError, TimeoutError, ConnectionError):
            if attempt == 2:
                raise
        time.sleep(0.5 * 2 ** attempt)
    tag = release.get("tag_name", "")
    if release.get("draft") or release.get("prerelease") or version_tuple(tag) <= version_tuple(VERSION):
        return None
    assets = release.get("assets", [])
    patch = f"ClipHunter-Patch-{VERSION}-x64.exe"
    selected = patch if any(a.get("name") == patch for a in assets) else ASSET
    for asset in assets:
        if asset.get("name") != selected:
            continue
        expected = f"https://github.com/{REPO}/releases/download/{tag}/{selected}"
        digest = asset.get("digest", "")
        size = asset.get("size", 0)
        if asset.get("browser_download_url") != expected or not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest) or type(size) is not int or not 0 < size <= MAX_BYTES:
            raise ValueError("Metadatos de actualización inválidos")
        return {"version": tag.lstrip("v"), "url": expected, "sha256": digest[7:], "size": size, "incremental": selected == patch, "notes": str(release.get("body") or "")[:4000]}
    return None

def signer(path):
    """Use Windows Authenticode trust validation, then pin the signer certificate."""
    if os.name != "nt":
        return None
    ps = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    env = dict(os.environ, CLIPHUNTER_VERIFY_PATH=str(path))
    script = ("$ErrorActionPreference='Stop'; "
              "$s=Get-AuthenticodeSignature -LiteralPath $env:CLIPHUNTER_VERIFY_PATH; "
              "if ($s.Status -ne 'Valid' -or !$s.SignerCertificate) {exit 1}; "
              "$s.SignerCertificate.GetCertHashString([System.Security.Cryptography.HashAlgorithmName]::SHA256)")
    # Windows PowerShell 5.1 may not expose GetCertHashString(SHA256); use SHA256 over DER.
    script = script.replace("$s.SignerCertificate.GetCertHashString([System.Security.Cryptography.HashAlgorithmName]::SHA256)",
                            "([BitConverter]::ToString([Security.Cryptography.SHA256]::Create().ComputeHash($s.SignerCertificate.RawData))).Replace('-','')")
    result = subprocess.run([str(ps), "-NoProfile", "-NonInteractive", "-Command", script],
                            env=env, capture_output=True, text=True, timeout=30, creationflags=0x08000000)
    value = result.stdout.strip().lower()
    return value if result.returncode == 0 and re.fullmatch(r"[0-9a-f]{64}", value) else None

def current_signer():
    try:
        return signer(Path(sys.executable)) if getattr(sys, "frozen", False) else None
    except (OSError, subprocess.SubprocessError, KeyError):
        logging.getLogger(__name__).warning("Authenticode verification unavailable", exc_info=True)
        return None

def cleanup_old_downloads(directory, now=None):
    """Only remove our own stale temporary installers, never user projects."""
    cutoff = (time.time() if now is None else now) - 7 * 86400
    for path in Path(directory).glob("update-*.exe"):
        try:
            if (re.fullmatch(r"update-[a-z0-9_]{8}\.exe", path.name)
                    and not path.is_symlink() and path.is_file()
                    and path.stat().st_mtime < cutoff):
                path.unlink()
        except OSError:
            logging.getLogger(__name__).warning("Could not clean stale update", exc_info=True)


def download_integrity(release, directory, progress=lambda n, total: None):
    """Download only; integrity is not publisher authentication."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="update-", suffix=".exe", dir=directory)
    path = Path(name)
    try:
        digest = hashlib.sha256()
        total = 0
        req = Request(release["url"], headers={"User-Agent": "ClipsHunter-Updater"})
        with os.fdopen(fd, "wb") as output, urlopen(req, timeout=30) as source:
            while chunk := source.read(1024*1024):
                total += len(chunk)
                if total > release["size"]:
                    raise ValueError("Tamaño incorrecto")
                output.write(chunk)
                digest.update(chunk)
                progress(total, release["size"])
        if total != release["size"] or digest.hexdigest() != release["sha256"]:
            raise ValueError("La descarga no coincide con el SHA-256 publicado")
        return path
    except Exception:
        path.unlink(missing_ok=True)
        raise


def verify_integrity(path, expected_size, expected_hash):
    if not isinstance(expected_size, int) or not 0 < expected_size <= MAX_BYTES:
        return False
    if not isinstance(expected_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
        return False
    try:
        if path.is_symlink() or path.stat().st_size != expected_size:
            return False
        with path.open("rb") as stream:
            return hashlib.file_digest(stream, "sha256").hexdigest() == expected_hash
    except OSError:
        return False


def download_verified(release, directory):
    trusted = current_signer()
    if not trusted:
        raise ValueError("La instalación actual no tiene una firma de confianza.")
    path = download_integrity(release, directory)
    try:
        if signer(path) != trusted:
            raise ValueError("Firma inválida o publicador distinto")
        return path
    except Exception:
        path.unlink(missing_ok=True)
        raise
