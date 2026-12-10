import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi import HTTPException
import main
import smartclips

class SmartTests(unittest.TestCase):
    def test_rank_and_nonoverlap(self):
        audio = [(i,-40) for i in range(90)] + [(10,-10),(65,-8)]
        results = smartclips.suggest(90,audio,[(10,.9),(65,.8)],20)
        self.assertEqual(len(results),2)
        self.assertTrue(all(0 <= r["start"] < r["end"] <=90 for r in results))
        self.assertTrue(all(len(r["reasons"])==2 for r in results))
        self.assertEqual(smartclips.suggest(20,[(i,-30) for i in range(20)],[],10),[])
    def test_metadata(self):
        self.assertEqual(list(smartclips.metadata("frame:0 pts:1 pts_time:1.5\nlavfi.scene_score=0.6\nframe:1 pts:2 pts_time:2\nlavfi.scene_score=nan","lavfi.scene_score")),[(1.5,.6)])
    def test_missing_source(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(main,"CLIPS",Path(tmp)):
            with self.assertRaises(HTTPException) as e:
                main.smart_analyze(main.SmartRequest(source="clip",id="abcdef12"))
            self.assertEqual(e.exception.status_code,404)
    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg unavailable")
    def test_real_video_analysis_and_cut(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(main,"CLIPS",Path(tmp)):
            p=Path(tmp)/"clip_abcdef12.mp4"
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","color=black:s=160x120:r=10:d=4","-f","lavfi","-i","color=white:s=160x120:r=10:d=4","-f","lavfi","-i","sine=frequency=440:duration=8","-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0[v];[2:a]volume='if(between(t,3,5),1,0.08)':eval=frame[a]","-map","[v]","-map","[a]","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(p)],check=True,timeout=30)
            r=main.smart_analyze(main.SmartRequest(source="clip",id="abcdef12",length=5))
            self.assertTrue(r["suggestions"],r)
            item=r["suggestions"][0]
            c=main.smart_cut(main.SmartCut(source="clip",id="abcdef12",start=item["start"],end=item["end"],length=5))
            self.assertTrue((Path(tmp)/f"clip_{c['id']}.mp4").is_file())
            self.assertAlmostEqual(c["duration"],5,delta=.3)
            self.assertTrue(p.is_file())
