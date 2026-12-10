import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from desktop import migrate_workspace


class StoreMigrationTests(unittest.TestCase):
    def test_sqlite_handles_closed_before_directory_rename(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy = root / "legacy"
            legacy.mkdir()
            (legacy / "clips").mkdir()
            (legacy / "clips" / "clip.mp4").write_bytes(b"demo")
            (legacy / "onboarding-v1.done").touch()
            with sqlite3.connect(legacy / "workspace.sqlite3") as db:
                db.execute("CREATE TABLE project (name TEXT)")
                db.execute("INSERT INTO project VALUES ('demo')")
            db.close()
            real_connect = sqlite3.connect
            connections = []
            def connect(*args, **kwargs):
                conn = real_connect(*args, **kwargs)
                connections.append(conn)
                return conn
            real_rename = Path.rename
            def rename(path, dest):
                self.assertEqual(len(connections), 2)
                for conn in connections:
                    with self.assertRaises(sqlite3.ProgrammingError):
                        conn.execute("SELECT 1")
                return real_rename(path, dest)
            target = root / "LocalState" / "data"
            with patch("sqlite3.connect", side_effect=connect), patch.object(Path, "rename", rename):
                self.assertEqual(migrate_workspace(legacy, target), target)
            with sqlite3.connect(target / "workspace.sqlite3") as db:
                self.assertEqual(db.execute("SELECT name FROM project").fetchone(), ("demo",))
            db.close()
            self.assertEqual((target / "clips" / "clip.mp4").read_bytes(), b"demo")
            self.assertTrue((legacy / "clips" / "clip.mp4").exists())
            self.assertTrue((target / "onboarding-v1.done").exists())

    def test_transient_rename_denial_retries_without_removing_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy, target = root / "legacy", root / "LocalState" / "data"
            legacy.mkdir()
            real_rename = Path.rename
            calls = []
            def rename(path, dest):
                calls.append(path)
                if len(calls) == 1:
                    raise PermissionError("simulated Windows lock")
                return real_rename(path, dest)
            with patch.object(Path, "rename", rename), patch("desktop.time.sleep"):
                self.assertEqual(migrate_workspace(legacy, target), target)
            self.assertEqual(len(calls), 2)
            self.assertTrue(legacy.exists())

    def test_existing_workspace_not_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "data"
            target.mkdir()
            (target / "keep").write_text("original")
            self.assertEqual(migrate_workspace(root / "legacy", target), target)
            self.assertEqual((target / "keep").read_text(), "original")

    def test_persistent_denial_keeps_legacy_and_cleans_staging(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy, target = root / "legacy", root / "LocalState" / "data"
            legacy.mkdir()
            (legacy / "onboarding-v1.done").touch()
            with patch.object(Path, "rename", side_effect=PermissionError("locked")), patch("desktop.time.sleep"):
                with self.assertRaises(PermissionError):
                    migrate_workspace(legacy, target)
            self.assertTrue((legacy / "onboarding-v1.done").exists())
            self.assertFalse(target.exists())
            self.assertEqual(list(target.parent.glob("migration-*")), [])
