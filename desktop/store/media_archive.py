"""Create and verify the media source archive and its cached build outputs."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import tarfile

ROOT = Path.cwd()
VENDOR = ROOT / "vendor"
ARCHIVE = VENDOR / "ffmpeg-corresponding-source.tar.gz"
MANIFEST = VENDOR / "media-manifest.json"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def archive_sources():
    sources = sorted((VENDOR / "vcpkg/buildtrees").glob("*/src"))
    downloads = VENDOR / "vcpkg/downloads"
    inputs = [VENDOR / "vcpkg-recipes.zip", VENDOR / "build-media.ps1",
              VENDOR / "media_archive.py"]
    # Downloaded build tools are not corresponding library source.
    inputs += sorted(p for p in downloads.iterdir() if p.is_file())
    inputs += sources
    if not sources or not any(p.is_file() for p in downloads.iterdir()):
        raise RuntimeError("Missing corresponding source inputs")
    temporary = ARCHIVE.with_suffix(".tmp")
    try:
        with tarfile.open(temporary, "w:gz", compresslevel=3) as output:
            for path in inputs:
                output.add(path, arcname=path.relative_to(VENDOR).as_posix())
        # Read the entire gzip stream to check its CRC and truncation.
        with gzip.open(temporary, "rb") as stream:
            while stream.read(1024 * 1024):
                pass
        with tarfile.open(temporary, "r:gz") as archive:
            names = set(archive.getnames())
            if any(p.relative_to(VENDOR).as_posix() not in names for p in inputs):
                raise RuntimeError("Incomplete source archive")
        temporary.replace(ARCHIVE)
    finally:
        temporary.unlink(missing_ok=True)


def outputs():
    notices = sorted((ROOT / "static/native-licenses").glob("*.txt"))
    required = [ROOT / "tools/ffmpeg.exe", ROOT / "tools/ffprobe.exe",
                ROOT / "tools/LICENSE", ARCHIVE]
    if not notices:
        raise RuntimeError("Missing native license notices")
    return {p.relative_to(ROOT).as_posix(): digest(p) for p in required + notices}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["archive", "record", "verify"])
    mode = parser.parse_args().mode
    if mode == "archive":
        archive_sources()
    elif mode == "record":
        MANIFEST.write_text(json.dumps(outputs(), indent=2), encoding="utf-8")
    elif json.loads(MANIFEST.read_text(encoding="utf-8")) != outputs():
        raise RuntimeError("Media cache integrity check failed")


if __name__ == "__main__":
    main()
