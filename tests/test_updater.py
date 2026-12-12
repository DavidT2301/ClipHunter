import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import updater

class UpdateTests(unittest.TestCase):
    def test_integrity_rechecked_after_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "update.exe"
            path.write_bytes(b"original")
            digest = hashlib.sha256(b"original").hexdigest()
            self.assertTrue(updater.verify_integrity(path, 8, digest))
            path.write_bytes(b"modified")
            self.assertFalse(updater.verify_integrity(path, 8, digest))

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

    def test_release_discovery_and_bad_metadata(self):
        import json
        tag="v99.0.0"
        asset={"name":updater.ASSET,"browser_download_url":f"https://github.com/{updater.REPO}/releases/download/{tag}/{updater.ASSET}","digest":"sha256:"+"a"*64,"size":123}
        release={"tag_name":tag,"draft":False,"prerelease":False,"assets":[asset]}
        def response():
            return io.BytesIO(json.dumps(release).encode())
        with patch("updater.urlopen",side_effect=lambda *a,**kw:response()):
            self.assertEqual(updater.release_info()["version"],"99.0.0")
            release["prerelease"]=True
            self.assertIsNone(updater.release_info())
            release["prerelease"]=False
            release["tag_name"]="v"+updater.VERSION
            self.assertIsNone(updater.release_info())
            release["tag_name"]=tag
            asset["digest"]=None
            with self.assertRaises(ValueError):
                updater.release_info()

    def test_transient_network_retry(self):
        from urllib.error import URLError
        import json
        payload = {"tag_name": "v"+updater.VERSION, "assets": []}
        with patch("updater.urlopen", side_effect=[URLError("temporary"), io.BytesIO(json.dumps(payload).encode())]) as network, patch("updater.time.sleep"):
            self.assertIsNone(updater.release_info())
            self.assertEqual(network.call_count, 2)

    def test_signer_failure_does_not_block_discovery(self):
        import subprocess
        with patch.object(updater.sys, "frozen", True, create=True), patch("updater.signer", side_effect=subprocess.TimeoutExpired("powershell", 30)):
            self.assertIsNone(updater.current_signer())

    def test_download_integrity_without_signature(self):
        content = b"test installer"
        release = {"url": "https://example.invalid", "size": len(content), "sha256": hashlib.sha256(content).hexdigest()}
        progress = []
        with tempfile.TemporaryDirectory() as tmp, patch("updater.urlopen", side_effect=lambda *a, **kw: io.BytesIO(content)), patch("updater.signer") as signature:
            path = updater.download_integrity(release, tmp, lambda n, total: progress.append((n,total)))
            self.assertEqual(path.read_bytes(), content)
            self.assertEqual(progress, [(len(content),len(content))])
            signature.assert_not_called()
            release["sha256"] = "0"*64
            with self.assertRaises(ValueError):
                updater.download_integrity(release, tmp)
            self.assertEqual(list(Path(tmp).iterdir()), [path])
