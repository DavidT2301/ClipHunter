import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

spec = importlib.util.spec_from_file_location("installer", Path(__file__).resolve().parents[1] / "installer/install.py")
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)
ROOT = Path(__file__).resolve().parents[1]

class InstallerTests(unittest.TestCase):
    def test_install_and_commands(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "ClipHunter"
            runner, shortcut = Mock(), Mock()
            installer.install(ROOT, target, runner=runner, shortcut=shortcut)
            for p in installer.FILES:
                self.assertEqual((ROOT/p).read_bytes(), (target/p).read_bytes())
            self.assertTrue((target/"launch.py").is_file())
            self.assertEqual(runner.call_count, 3)
            shortcut.assert_called_once()
            self.assertIn("https://pypi.org/simple", runner.call_args_list[1].args[0])
    def test_existing_data_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "ClipHunter"
            target.mkdir()
            (target/"clip.mp4").write_bytes(b"existing")
            with self.assertRaises(FileExistsError):
                installer.install(ROOT, target, runner=Mock())
            self.assertEqual((target/"clip.mp4").read_bytes(), b"existing")
    def test_failure_rolls_back(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "ClipHunter"
            with self.assertRaises(RuntimeError):
                installer.install(ROOT, target, runner=Mock(side_effect=RuntimeError("failed")))
            self.assertFalse(target.exists())
    def test_missing_source(self):
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / "ClipHunter"
            with self.assertRaises(FileNotFoundError):
                installer.install(Path(d), target, runner=Mock())
            self.assertFalse(target.exists())
