import importlib.util
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
import desktop
import updater

spec = importlib.util.spec_from_file_location("patch_builder", Path(__file__).resolve().parents[1] / "desktop" / "patch.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

class IncrementalTests(unittest.TestCase):
    def test_only_changed_and_added_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "app"
            root.mkdir()
            (root / "ffmpeg.exe").write_bytes(b"unchanged")
            (root / "app.exe").write_bytes(b"old")
            previous = builder.manifest(root)
            (root / "app.exe").write_bytes(b"new")
            (root / "new.txt").write_text("new")
            output = Path(tmp) / "patch"
            self.assertEqual(builder.build(root, previous, output), [])
            self.assertEqual(sorted(p.name for p in output.iterdir()), ["app.exe", "new.txt"])

    def test_removed_and_unsafe_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(builder.build(root, {"old.dll": "hash"}, root / "patch"), ["old.dll"])
            with self.assertRaises(ValueError):
                builder.build(root, {"../escape": "hash"}, root / "patch")

    def test_prefer_matching_patch(self):
        tag = "v99.0.0"
        def asset(name):
            return {"name": name, "browser_download_url": f"https://github.com/{updater.REPO}/releases/download/{tag}/{name}", "digest": "sha256:"+"a"*64, "size": 100}
        matching = f"ClipHunter-Patch-{updater.VERSION}-x64.exe"
        payload = {"tag_name":tag, "assets":[asset(updater.ASSET), asset(matching)]}
        with patch("updater.urlopen", side_effect=lambda *a, **k: io.BytesIO(json.dumps(payload).encode())):
            self.assertTrue(updater.release_info()["incremental"])
            payload["assets"][1] = asset("ClipHunter-Patch-0.1.0-x64.exe")
            self.assertFalse(updater.release_info()["incremental"])

class CloseTests(unittest.TestCase):
    def test_close_callback_returns_before_renderer_and_saves(self):
        started, unblock, destroyed = threading.Event(), threading.Event(), threading.Event()
        class Window:
            def evaluate_js(self, script):
                started.set()
                unblock.wait(2)
                return {"clip": "snapshot"}
            def destroy(self):
                destroyed.set()
        snapshots = {}
        c = desktop.CloseCoordinator(Window(), snapshots)
        self.assertFalse(c.request())
        try:
            self.assertTrue(started.wait(2))
            self.assertFalse(c.request())
            self.assertFalse(destroyed.is_set())
        finally:
            unblock.set()
        self.assertTrue(destroyed.wait(2))
        self.assertEqual(snapshots, {"clip":"snapshot"})
        self.assertTrue(c.request())

class CleanupTests(unittest.TestCase):
    def test_cleanup_only_stale_generated_installers(self):
        import os
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            names = ["update-abcdefgh.exe", "update-12345678.exe", "important.exe", "update-custom-name.exe"]
            for name in names:
                (root / name).touch()
            now = 2_000_000_000
            for name in (names[0], names[2], names[3]):
                os.utime(root / name, (now-8*86400, now-8*86400))
            os.utime(root / names[1], (now, now))
            updater.cleanup_old_downloads(root, now=now)
            self.assertEqual(sorted(p.name for p in root.iterdir()), sorted(names[1:]))
