import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
os.environ["CLIPHUNTER_USER"]="test"
os.environ["CLIPHUNTER_PASSWORD"]="test-only-password"
import main
from fastapi.testclient import TestClient

class SocialTests(unittest.TestCase):
    def test_private_upload_requires_confirmation_and_token(self):
        filename="export_abcdef12_"+"a"*32+".mp4"
        auth=("test","test-only-password")
        with TestClient(main.app) as client, tempfile.TemporaryDirectory() as d:
            p=Path(d)/filename
            p.write_bytes(b"mock-video")
            payload={"filename":filename,"title":"Test","confirmed":True}
            url="/api/publish/youtube"
            with patch.object(main,"CLIPS",Path(d)),patch.dict(os.environ,{"CLIPHUNTER_YOUTUBE_TOKEN":""}):
                self.assertEqual(client.post(url,json=payload).status_code,401)
                self.assertEqual(client.post(url,json={**payload,"confirmed":False},auth=auth).status_code,400)
                self.assertEqual(client.post(url,json=payload,auth=auth).status_code,503)
                self.assertEqual(client.post(url,json={**payload,"filename":"../secret.mp4"},auth=auth).status_code,422)
                with patch.dict(os.environ,{"CLIPHUNTER_YOUTUBE_TOKEN":"mock-token"}),patch.object(main,"upload_youtube",return_value="mock-id") as upload:
                    r=client.post(url,json=payload,auth=auth)
                    self.assertEqual(r.json(),{"id":"mock-id","privacy":"private"})
                    upload.assert_called_once_with(p,"mock-token","Test","")
