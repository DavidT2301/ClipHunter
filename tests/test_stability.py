import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from subprocess import CompletedProcess
import main

class StabilityTests(unittest.TestCase):
    def test_probe_cache_invalidation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"clip.mp4"
            p.write_bytes(b"x")
            with patch.object(main,"run",return_value=CompletedProcess([],0,"2.5","")) as run:
                self.assertEqual(main.probe_duration(p),2.5)
                self.assertEqual(main.probe_duration(p),2.5)
                self.assertEqual(run.call_count,1)
                p.write_bytes(b"xx")
                self.assertEqual(main.probe_duration(p),2.5)
                self.assertEqual(run.call_count,2)

    def test_saved_snapshot_reopens_database(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            (p/"clip_abcdef12.mp4").touch()
            with patch.object(main,"DATA",p),patch.object(main,"CLIPS",p):
                main.store_edit("abcdef12",main.Snapshot(snapshot='{"texts":[{"text":"hola"}]}'))
                with main.db() as conn:
                    self.assertEqual(conn.execute("SELECT snapshot FROM edits").fetchone()[0],'{"texts":[{"text":"hola"}]}')

    def test_shutdown_stops_owned_process_and_prevents_new_process(self):
        import sys
        from fastapi import HTTPException
        with patch.object(main, "MEDIA_PROCESSES", set()), patch.object(main, "MEDIA_CLOSING", False), patch.object(main, "proc", None):
            child = main.start_media([sys.executable, "-c", "import time; time.sleep(60)"])
            try:
                main.shutdown_media()
                self.assertIsNotNone(child.poll())
                self.assertFalse(main.MEDIA_PROCESSES)
                with self.assertRaises(HTTPException):
                    main.start_media([sys.executable, "-c", "pass"])
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait()
