import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from subprocess import CompletedProcess
os.environ["CLIPHUNTER_USER"]="test"
os.environ["CLIPHUNTER_PASSWORD"]="test-only-password"
import main

class EncoderTests(unittest.TestCase):
    def test_options_and_fallback(self):
        cmd=["ffmpeg","-i","a","-c:v","libx264","-threads","2","-preset","veryfast","-crf","20","-c:a","aac","b"]
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with patch.dict(os.environ,{"CLIPHUNTER_ENCODER":"nvenc"}),patch.object(main,"run",side_effect=[CompletedProcess([],1),CompletedProcess([],0)]) as run:
                result,encoder=main.run_encoder(cmd,root,root/"out",root/"progress")
                self.assertEqual(encoder,"cpu")
                self.assertEqual(result.returncode,0)
                self.assertIn("h264_nvenc",run.call_args_list[0].args[0])
                self.assertIn("libx264",run.call_args_list[1].args[0])
            with patch.dict(os.environ,{"CLIPHUNTER_ENCODER":"qsv"}),patch.object(main,"run",return_value=CompletedProcess([],0)):
                self.assertEqual(main.run_encoder(cmd,root,root/"out",root/"progress")[1],"qsv")
