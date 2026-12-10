"""Collect installed package notices and versions before packaging."""
from importlib import metadata
from pathlib import Path
import sys

def collect():
    lines = ["ClipsHunter — third-party notices", sys.version, ""]
    for dist in sorted(metadata.distributions(), key=lambda d: d.metadata["Name"].lower()):
        name = dist.metadata["Name"]
        lines.extend([f"\n=== {name} {dist.version} ===", dist.metadata.get("License-Expression") or dist.metadata.get("License") or "See bundled notices / upstream project"])
        for file in dist.files or ():
            if any(x in file.name.lower() for x in ("license", "licence", "notice", "copying", "copyright")):
                path = dist.locate_file(file)
                if path.is_file():
                    lines.extend([str(file), path.read_text(encoding="utf-8", errors="replace")])
    for path in [Path(sys.base_prefix)/"LICENSE.txt", Path("tools/LICENSE"), Path("static/hls-LICENSE.txt")]:
        if path.is_file():
            lines.extend([f"\n=== {path.name} ===", path.read_text(encoding="utf-8", errors="replace")])
        else:
            raise RuntimeError(f"Required notice missing: {path}")
    for path in sorted(Path("static/native-licenses").glob("*.txt")):
        lines.extend([f"\n=== {path.name} ===", path.read_text(encoding="utf-8-sig", errors="replace")])
    Path("static/third-party-notices.txt").write_text("\n".join(lines), encoding="utf-8")

if __name__ == "__main__":
    collect()
