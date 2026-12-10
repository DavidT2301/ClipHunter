import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["CLIPHUNTER_USER"] = "test"
os.environ["CLIPHUNTER_PASSWORD"] = "test-only-password"
import main
from fastapi.testclient import TestClient

class MediumTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(main.app)
        self.auth = ("test", "test-only-password")

    def tearDown(self):
        self.client.close()

    def test_invalid_clip_ranges(self):
        for payload in [{"back":0},{"back":-1},{"back":601},{"end_offset":-1}]:
            self.assertEqual(self.client.post("/api/clip",json=payload,auth=self.auth).status_code,422)
        with patch.object(main,"read_segments",return_value=[(Path("a.ts"),2)]):
            self.assertEqual(self.client.post("/api/clip",json={"end_offset":2},auth=self.auth).status_code,400)

    def test_invalid_export_ranges(self):
        for payload in [{"start":-1},{"end":0},{"end":-1}]:
            self.assertEqual(self.client.post("/api/export",json={"clip_id":"abcdef12",**payload},auth=self.auth).status_code,422)

    def test_queue_full(self):
        for _ in range(4): self.assertTrue(main.export_slots.acquire(blocking=False))
        try:
            self.assertEqual(self.client.post("/api/export",json={"clip_id":"abcdef12"},auth=self.auth).status_code,429)
        finally:
            for _ in range(4): main.export_slots.release()

    def test_distinct_exports_and_timeout(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            src=root/"clip_abcdef12.mp4"
            subprocess.run(["ffmpeg","-v","error","-y","-f","lavfi","-i","testsrc2=s=160x90:r=10","-t","1","-c:v","libx264",str(src)],check=True)
            with patch.object(main,"CLIPS",root),patch.object(main,"DATA",root):
                req=main.ExportReq(clip_id="abcdef12",end=0.5,layout="C")
                first=main.export(req)
                second=main.export(req)
                self.assertNotEqual(first["url"],second["url"])
                self.assertTrue((root/first["url"].split("/")[-1]).exists())
                self.assertTrue((root/second["url"].split("/")[-1]).exists())
                original=main.run
                def timeout(cmd,**kw):
                    if kw.get("timeout")==main.EXPORT_TIMEOUT:
                        Path(cmd[-1]).touch()
                        raise subprocess.TimeoutExpired(cmd,main.EXPORT_TIMEOUT)
                    return original(cmd,**kw)
                with patch.object(main,"run",side_effect=timeout):
                    r=self.client.post("/api/export",json={"clip_id":"abcdef12","end":0.5},auth=self.auth)
                    self.assertEqual(r.status_code,504)
                self.assertEqual(len(list(root.glob("export_*.mp4"))),2)

if __name__=="__main__":
    unittest.main()
