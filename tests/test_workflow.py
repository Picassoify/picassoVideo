"""Portable regressions from editing revisions. Fixtures contain no client media."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from briefing import briefing
from memory import context
from revision import compare, interval
from survey import survey


class Workflow(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        env=patch.dict(os.environ,PICASSO_VIDEO_HOME=str(self.home/'db'))
        env.start()
        self.addCleanup(env.stop)
        self.folder=self.home/'current'
        self.folder.mkdir()
        self.plan=self.folder/'cut.json'
        self.plan.write_text(json.dumps(dict(fps=30,shots=[
            dict(frames=11,layers=[dict(lock='rim',to=[.5,.5,.3,10],end=[.5,.5,.4,0],ease=False)]),
            dict(frames=11,layers=[dict(lock='rim',to=[.5,.5,.4,0],end=[.5,.5,.5,20],ease=False)])])))

    def test_scope_and_motion(self):
        context(self.home/'other','story',{'user':'Do not leak this'})
        from session import run
        run(['warm','--project',str(self.folder),'--plan','cut.json','--preset','story','--keep','Match the rim'])
        result=briefing(self.plan)
        self.assertEqual([x['note'] for x in result['lessons']],['Match the rim'])
        self.assertEqual(result['timeline']['frames'],22)
        seam=result['motion']['largestRotationChange']
        self.assertEqual(seam['degreesPerFrame'],[-1,2])
        self.assertEqual(seam['frame'],11)
        self.assertEqual(briefing()['lessons'],[])

    def test_direct_excludes_local_notes(self):
        context(self.folder,'story',{'user':'Private client instruction'})
        result=subprocess.run(['node',str(ROOT/'src/cli.mjs'),'direct','--format','ad'],
                              capture_output=True,text=True,check=True)
        self.assertNotIn('Private client instruction',result.stdout+result.stderr)
        self.assertTrue(json.loads(result.stdout)['trials'])

    def test_survey_does_not_read_brief_or_execute(self):
        (self.folder/'brief.md').write_text('Secret text')
        (self.folder/'export.py').write_text('raise RuntimeError("do not execute")')
        (self.folder/'broken.json').write_text('{')
        data=survey(self.home)
        self.assertEqual(data['timelines'],1)
        self.assertEqual(data['projectsByFeature']['match'],1)
        self.assertEqual(data['projects'][0]['skipped'],['broken.json'])
        self.assertNotIn('Secret text',json.dumps(data))

    def movie(self,name,offset=0):
        import cv2
        import numpy as np
        p=self.folder/name
        w=cv2.VideoWriter(str(p),cv2.VideoWriter_fourcc(*'MJPG'),30,(96,96))
        for i in range(20):
            w.write(np.full((96,96,3),10*(i-offset+1),dtype=np.uint8))
        w.release()
        return p

    def test_one_frame_slip_and_missing_audio(self):
        a=self.movie('a.avi')
        b=self.movie('b.avi',1)
        self.assertTrue(compare(a,a,[interval('1:12'),interval('14:20')])['ok'])
        self.assertFalse(compare(a,a,[(0,20)],same_audio=True)['ok'])
        report=compare(a,b,[(0,20)],limit=20)
        self.assertFalse(report['ok'])
        self.assertEqual(report['holds'][0]['offsetFrames'],1)
        with self.assertRaises(ValueError):
            compare(a,b,[(0,21)])
        with self.assertRaises(ValueError):
            compare(a,b,[(0,10)],limit=float('nan'))
