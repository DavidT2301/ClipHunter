"""Build a version-specific incremental Inno Setup payload from release manifests."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import sys

def manifest(root):
    result = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            with p.open("rb") as source:
                result[p.relative_to(root).as_posix()] = hashlib.file_digest(source, "sha256").hexdigest()
    return result

def safe(name):
    p = PurePosixPath(name)
    if not name or p.is_absolute() or any(x in ("", ".", "..") for x in name.split("/")) or any(c in name for c in '\\:";*?<>|\n\r'):
        raise ValueError("Invalid manifest path")
    return p

def build(root, previous, output):
    current = manifest(root)
    for name in previous:
        safe(name)
    for name, digest in current.items():
        if previous.get(name) != digest:
            target = output / safe(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / name, target)
    return sorted(set(previous) - set(current))

if __name__ == "__main__":
    root = Path("dist/ClipHunter")
    release = Path("release")
    release.mkdir(exist_ok=True)
    (release / "ClipHunter-files.json").write_text(json.dumps(manifest(root), sort_keys=True), encoding="utf-8")
    if len(sys.argv) == 2:
        old = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
        removed = build(root, old, Path("dist/patch"))
        if removed or not any(p.is_file() for p in Path("dist/patch").rglob("*")):
            print("Patch skipped: layout removed files or no files changed; full installer required.")
            sys.exit(2)
