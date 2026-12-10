import os
import tempfile
import unittest
from pathlib import Path
os.environ["CLIPHUNTER_USER"]="test"
os.environ["CLIPHUNTER_PASSWORD"]="test-only-password"
import main
from fastapi.testclient import TestClient

class ProgressTests(unittest.TestCase):
    def test_progress(self):
        job_id="a"*32
        auth=("test","test-only-password")
        with TestClient(main.app) as client, tempfile.TemporaryDirectory() as d:
            url="/api/export/progress/"+job_id
            self.assertEqual(client.get(url).status_code,401)
            self.assertEqual(client.get(url,auth=auth).json()["state"],"pending")
            try:
                main.jobs[job_id]=("queued",0,None)
                self.assertEqual(client.get(url,auth=auth).json(),{"state":"queued","percent":0})
                p=Path(d)/"progress.txt"
                p.write_text("out_time_us=1000000\nprogress=continue\nout_time_us=5000000\n")
                main.jobs[job_id]=("rendering",10,p)
                self.assertEqual(client.get(url,auth=auth).json(),{"state":"rendering","percent":50})
                p.write_text("out_time_us=10000000\nprogress=end\n")
                self.assertEqual(client.get(url,auth=auth).json()["percent"],99)
            finally:
                main.jobs.pop(job_id,None)
