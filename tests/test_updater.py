import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import updater

class UpdateTests(unittest.TestCase):
    def test_versions(self):
        self.assertGreater(updater.version_tuple("v0.10.0"), updater.version_tuple("0.5.0"))
        with self.assertRaises(ValueError):
            updater.version_tuple("v0.5.0-beta")

    def test_unsigned_install_rejected_before_network(self):
        with tempfile.TemporaryDirectory() as tmp, patch("updater.current_signer", return_value=None), patch("updater.urlopen") as network:
            with self.assertRaises(ValueError):
                updater.download_verified({}, tmp)
            network.assert_not_called()

    def test_digest_and_publisher(self):
        content=b"test installer"
        release={"url":"https://example.invalid", "size":len(content), "sha256":hashlib.sha256(content).hexdigest()}
        with tempfile.TemporaryDirectory() as tmp, patch("updater.current_signer", return_value="publisher"), patch("updater.urlopen", side_effect=lambda *a,**kw:io.BytesIO(content)):
            with patch("updater.signer", return_value="wrong"):
                with self.assertRaises(ValueError):
                    updater.download_verified(release,tmp)
            self.assertEqual(list(Path(tmp).iterdir()),[])
            with patch("updater.signer", return_value="publisher"):
                path=updater.download_verified(release,tmp)
                self.assertEqual(path.read_bytes(),content)
