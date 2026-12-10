import subprocess
import sys
import tempfile
from pathlib import Path
import unittest
import tarfile

SCRIPT = Path(__file__).resolve().parents[1] / "desktop/store/media_archive.py"


class MediaArchiveTests(unittest.TestCase):
    def test_archive_and_cache_integrity(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            files = ["vendor/vcpkg-recipes.zip", "vendor/build-media.ps1",
                     "vendor/media_archive.py", "vendor/vcpkg/downloads/source.zip",
                     "vendor/vcpkg/buildtrees/ffmpeg/src/source.c",
                     "tools/ffmpeg.exe", "tools/ffprobe.exe", "tools/LICENSE",
                     "static/native-licenses/ffmpeg.txt"]
            for name in files:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"fixture")
            def run(mode):
                return subprocess.run([sys.executable, str(SCRIPT), mode],
                                      cwd=root, capture_output=True)
            self.assertEqual(run("archive").returncode, 0)
            with tarfile.open(root / "vendor/ffmpeg-corresponding-source.tar.gz") as archive:
                self.assertIn("vcpkg/buildtrees/ffmpeg/src/source.c", archive.getnames())
            self.assertEqual(run("record").returncode, 0)
            self.assertEqual(run("verify").returncode, 0)
            (root / "tools/ffmpeg.exe").write_bytes(b"corrupt")
            self.assertNotEqual(run("verify").returncode, 0)
            (root / "vendor/vcpkg/downloads/source.zip").unlink()
            self.assertNotEqual(run("archive").returncode, 0)
