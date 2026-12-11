import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from fastapi import HTTPException
import main
import desktop

class VeyClipTests(unittest.TestCase):
    def test_folder_and_clip_rename_preserve_edits_and_media(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            clip = root / "clip_abcdef12.mp4"
            clip.write_bytes(b"fixture")
            with patch.object(main, "DATA", root), patch.object(main, "CLIPS", root), patch.object(main, "probe_duration", return_value=10):
                folder = main.create_folder(main.FolderName(name="Before"))
                main.move_clip("abcdef12", main.MoveClip(folder=folder["id"]))
                main.store_edit("abcdef12", main.Snapshot(snapshot='{"trim":1}'))
                main.rename_clip("abcdef12", main.FolderName(name="New title"))
                main.rename_folder(folder["id"], main.FolderName(name="After"))
                self.assertEqual(main.folders()[0]["name"], "After")
                main.delete_folder(folder["id"])
                item = main.list_clips()[0]
                self.assertEqual(item["name"], "New title")
                self.assertEqual(item["snapshot"], '{"trim":1}')
                self.assertIsNone(item["folder"])
                self.assertEqual(clip.read_bytes(), b"fixture")
                export = root / "export_abcdef12_123.mp4"
                export.write_bytes(b"export")
                main.delete_clip("abcdef12")
                self.assertFalse(clip.exists())
                self.assertTrue(export.exists())
                with main.db() as conn:
                    self.assertEqual(conn.execute("SELECT count(*) FROM clip_names").fetchone()[0], 0)
                    self.assertEqual(conn.execute("SELECT count(*) FROM edits").fetchone()[0], 0)

    def test_invalid_rename(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(main, "CLIPS", Path(temp)):
            for name, status in [(" ",400), ("valid",404)]:
                with self.assertRaises(HTTPException) as error:
                    main.rename_clip("abcdef12", main.FolderName(name=name))
                self.assertEqual(error.exception.status_code,status)

    def test_fullscreen_toggle_and_escape(self):
        control = desktop.WindowControls()
        control.window = Mock()
        self.assertFalse(control.set_fullscreen(True))
        self.assertTrue(control.set_fullscreen())
        self.assertFalse(control.set_fullscreen(True))
        self.assertEqual(control.window.toggle_fullscreen.call_count, 2)

    def test_native_bridge_exposes_only_fullscreen_callable(self):
        import ast
        source = ast.parse(Path(desktop.__file__).read_text(encoding="utf-8"))
        calls = [node for node in ast.walk(source) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Attribute)]
        create = next(node for node in calls if node.func.attr == "create_window")
        self.assertNotIn("js_api", [kw.arg for kw in create.keywords])
        expose = [node for node in calls if node.func.attr == "expose"]
        self.assertEqual(len(expose), 1)
        self.assertEqual(ast.unparse(expose[0].args[0]), "controls.set_fullscreen")
