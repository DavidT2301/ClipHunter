"""Isolate desktop environment from existing web-mode tests."""
import os
import subprocess
import sys
import tempfile
import unittest

class DesktopAuth(unittest.TestCase):
    def test_one_time_login(self):
        with tempfile.TemporaryDirectory() as data:
            env = dict(os.environ, CLIPHUNTER_DESKTOP="1",
                       CLIPHUNTER_BOOTSTRAP="synthetic-token",
                       CLIPHUNTER_HOST="testserver", CLIPHUNTER_DATA=data)
            subprocess.run([sys.executable, "-c", """
from fastapi.testclient import TestClient
import main
with TestClient(main.app) as c:
    assert c.get('/').status_code == 403
    assert c.get('/desktop-login?token=bad').status_code == 403
    assert c.get('/desktop-login?token=synthetic-token').status_code == 200
    assert c.get('/api/status').status_code == 200
    assert c.get('/desktop-login?token=synthetic-token').status_code == 403
    assert c.post('/api/load', headers={'origin':'https://example.org'}, json={'url':'x'}).status_code == 403
    assert c.get('/', headers={'host':'evil.test'}).status_code == 403
"""], env=env, check=True)
