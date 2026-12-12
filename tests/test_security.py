import os
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["CLIPHUNTER_PASSWORD"] = "test-only-password"
os.environ["CLIPHUNTER_USER"] = "test"
import main
from fastapi.testclient import TestClient

class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.assets = self.root / "assets"
        self.assets.mkdir()
        self.patches = [patch.object(main, "DATA", self.root), patch.object(main, "ASSETS", self.assets)]
        for p in self.patches: p.start()
        self.client = TestClient(main.app)
        self.auth = ("test", "test-only-password")

    def tearDown(self):
        self.client.close()
        for p in self.patches: p.stop()
        self.tmp.cleanup()

    def test_all_routes_protected(self):
        for url in ["/", "/api/status", "/api/clips", "/api/assets",
                    "/files/test.mp4", "/buffer/index.m3u8", "/assets/test.png", "/docs"]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 401)

    def test_authentication(self):
        self.assertEqual(self.client.get("/", auth=self.auth).status_code, 200)
        self.assertEqual(self.client.get("/", auth=("test", "wrong")).status_code, 401)
        self.assertEqual(self.client.get("/", headers={"Authorization":"Basic !!!"}).status_code, 401)

    def upload(self, name, data):
        return self.client.post("/api/assets", params={"name":name}, content=data, auth=self.auth)

    def test_reject_invalid_upload(self):
        for name, data in [("fake.png", b"not an image"), ("empty.png", b""), ("file.exe", b"test")]:
            with self.subTest(name=name):
                self.assertEqual(self.upload(name, data).status_code, 400)
        self.assertEqual(list(self.assets.iterdir()), [])

    def test_reject_excessive_dimensions_before_decode(self):
        info = {"format": {"format_name": "png_pipe"}, "streams": [
            {"codec_type": "video", "width": 100000, "height": 100000}]}
        with patch.object(main, "run", return_value=subprocess.CompletedProcess([], 0, json.dumps(info), "")) as run:
            self.assertEqual(self.upload("huge.png", b"synthetic").status_code, 400)
            self.assertEqual(run.call_count, 1)

    def test_source_protocol_and_option_rejection(self):
        for source in ("file:///tmp/video.mp4", "--exec=ignored", "https://user:secret@example.org/video.mp4", "concat:foo"):
            with patch.object(main, "run") as run:
                with self.assertRaises(main.HTTPException):
                    main.resolve_source(source)
                run.assert_not_called()
        self.assertEqual(main.resolve_source("https://example.org/video.mp4"), ["https://example.org/video.mp4"])

    def test_media_process_does_not_inherit_application_secrets(self):
        with patch.dict(os.environ, {"CLIPHUNTER_YOUTUBE_TOKEN": "synthetic"}), patch.object(main.subprocess, "Popen") as popen:
            child = main.start_media(["ffprobe"])
            try:
                self.assertNotIn("CLIPHUNTER_YOUTUBE_TOKEN", popen.call_args.kwargs["env"])
                self.assertNotIn("CLIPHUNTER_PASSWORD", popen.call_args.kwargs["env"])
            finally:
                main.MEDIA_PROCESSES.discard(child)

    def test_export_and_source_limits(self):
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):
            main.ExportReq(clip_id="12345678", texts=[{"text": "x"}] * 33)
        with self.assertRaises(ValidationError):
            main.LoadReq(url="x" * 8193)

    def test_source_error_does_not_expose_provider_details(self):
        with patch.object(main, "run", return_value=subprocess.CompletedProcess([], 1, "", "synthetic-secret")):
            with self.assertLogs("main", level="WARNING") as logs:
                with self.assertRaises(main.HTTPException) as error:
                    main.resolve_source("https://example.org/watch")
            self.assertNotIn("synthetic-secret", str(error.exception.detail))
            self.assertNotIn("synthetic-secret", str(logs.output))

    def test_valid_media(self):
        for name, args in [
            ("image.png", ["-f","lavfi","-i","color=red:s=64x64","-frames:v","1","-threads","1"]),
            ("audio.wav", ["-f","lavfi","-i","sine=frequency=440","-t","0.5"]),
            ("video.mp4", ["-f","lavfi","-i","testsrc2=s=64x64:r=10","-t","0.5","-c:v","libx264"]),
        ]:
            with self.subTest(name=name):
                path = self.root / name
                subprocess.run(["ffmpeg","-v","error","-y"]+args+[str(path)],check=True)
                self.assertEqual(self.upload(name,path.read_bytes()).status_code,200)
                self.assertEqual(self.upload("wrong.gif",path.read_bytes()).status_code,400)

if __name__ == "__main__":
    unittest.main()
