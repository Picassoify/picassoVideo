"""Exercise the actual CLI, the optional treatment, project persistence and playback analysis."""
from pathlib import Path
import json
import os
import sys
import tempfile
import unittest
import subprocess
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from direction import read, inspect, bound_report
from memory import context
from watch import check_accents

class Release(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.environment=patch.dict(os.environ,dict(PICASSO_VIDEO_HOME=str(self.root/'isolated')))
        self.environment.start()
        self.addCleanup(self.environment.stop)
        self.plan=read(ROOT/'skills/picasso-video/ferry.json')
        self.book=read(ROOT/'skills/picasso-video/ferry.direction.json')
        self.file = self.root/'cut.json'
        self.sidecar=self.file.with_suffix('.direction.json')
        self.write()

    def write(self):
        self.file.write_text(json.dumps(self.plan))
        self.sidecar.write_text(json.dumps(self.book))

    def cli(self,*args,code=0):
        result=subprocess.run(['node',str(ROOT/'src/cli.mjs'),*args],text=True,
                              capture_output=True,timeout=40,cwd=self.root)
        self.assertEqual(result.returncode,code,result.stderr+result.stdout[:200])
        return json.loads(result.stdout)

    def test_rights_are_a_warning_in_an_exercise(self):
        opt=['direct','--brief',str(self.sidecar),'--plan',str(self.file)]
        self.assertTrue(self.cli(*opt)['bound'])
        self.assertFalse(self.cli(*opt,'--strict',code=1)['ok'])

    def test_previous_exercises_do_not_satisfy_current_cut(self):
        self.book['beats'][-1]['answers']='abandoned idea'
        self.assertFalse(inspect(self.book,self.plan,False)['ok'])

    def test_missing_payoff(self):
        del self.book['beats'][-1]['answers']
        self.assertTrue(inspect(self.book,self.plan,False)['unanswered'])

    def test_unmotivated_effect(self):
        self.book['beats'][1]['effect']='flare on the rail'
        self.assertTrue(any('effect' in s for s in inspect(self.book,self.plan,False)['notes']))

    def test_partial_references(self):
        self.book['references']=[None]
        self.assertFalse(inspect(self.book,self.plan,False)['ok'])

    def test_short_hold(self):
        self.book['beats'][-1]['hold']=55
        self.assertFalse(inspect(self.book,self.plan,False)['ok'])

    def test_motif_with_change(self):
        self.assertFalse(any('repeats' in s for s in inspect(self.book,self.plan,False)['notes']))

    def test_cue_after_out(self):
        self.book['beats'][0]['traces']=[dict(at=10,out=61,detail='The apron turns')]
        self.assertFalse(inspect(self.book,self.plan,False)['ok'])

    def test_caption_trial(self):
        self.book['beats'][0]['traces']=[dict(at=1,out=9,detail='Skylight',text='She has missed the boat again')]
        self.assertTrue(any('reading' in s for s in inspect(self.book,self.plan,False)['notes']))

    def test_frame_binding_remembers_revision(self):
        warm=['warm','--project',str(self.root),'--plan','cut.json']
        result=self.cli(*warm,'--feedback','Local only','--keep','Rising gate')
        self.assertEqual('story',result['context']['preset'])
        self.assertEqual('Rising gate',result['lessons'][0]['note'])
        self.assertTrue(self.cli('start','--plan',str(self.file))['warmed'][0]['hit'])
        self.book['beats'][0]['picture']='Hold the apron on the passenger seat.'
        self.write()
        self.assertFalse(self.cli(*warm)['cacheHit'])
        self.book['beats'][0]['out']=10
        self.write()
        malformed=self.cli('start','--plan',str(self.file),code=1)
        self.assertTrue(malformed['warmed'][0]['error'])
        self.assertFalse(malformed['ok'])
        self.assertNotIn('Local only',str(malformed['lessons']))

    def test_missing_source_is_not_overwritten(self):
        self.plan['assets']={'a':{'file':'inside.jpg'}}
        self.write()
        asset=self.root/'inside.jpg'
        asset.write_bytes(b'opaque dependency')
        self.cli('warm','--project',str(self.root),'--plan','cut.json')
        asset.unlink()
        result=self.cli('start')
        self.assertIn('inside.jpg',result['warmed'][0]['error'])
        asset.write_bytes(b'new stamp')
        self.assertFalse(self.cli('start')['warmed'][0]['hit'])

    def test_invalid_binding_does_not_escape(self):
        self.plan['assets']={'a':{'file':'../outside'}}
        self.write()
        result=subprocess.run([sys.executable,str(ROOT/'src/session.py'),'warm','--project',str(self.root),'--plan','cut.json'],capture_output=True)
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(context()['projects'],[])

    def test_user_feedback_first(self):
        context(self.root,'action',{'user':'Keep the wide angle'})
        context(self.root,'story',{'avoid':'Trim the reaction'})
        context(self.root,'portrait',{'keep':'Try the reverse angle'})
        rows=context(preset='story')['lessons']
        self.assertEqual([r['kind'] for r in rows],['user','avoid','keep'])

    def test_timing_offset_is_signed(self):
        proof=self.root/'motion-audio.json'
        proof.write_text(json.dumps(dict(frames=12,frameChange=[0]*6+[99]+[0]*5,
                                         hasAudio=True,rmsDb=[-50]*5+[-16]*7)))
        event=check_accents(dict(accents=[6]),self.root,30)[0]
        self.assertEqual(event['offsetFrames'],-1)
        self.assertEqual(event['maxPictureDeltaAt'],6)

    def test_mute_has_no_sound_peak(self):
        proof=self.root/'motion-audio.json'
        proof.write_text(json.dumps(dict(frames=1,hasAudio=False,frameChange=[0])))
        event=check_accents(dict(accents=[0]),self.root,30)[0]
        self.assertNotIn('largestRiseAt',event)

    def test_real_bound_run(self):
        # Small silent export exercises the whole intake, review, proof and invalidation path.
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=s=96x144:r=30:d=6',
                        '-an','-c:v','libx264','-preset','ultrafast',str(self.root/'draft.mp4')],check=True)
        self.cli('warm','--project',str(self.root),'--plan','cut.json','--film','draft.mp4')
        result=self.cli('review','--project',str(self.root))
        self.assertEqual(result['accents'][0]['frame'],129)
        self.assertFalse(result['motionAudio']['hasAudio'])
        self.assertTrue(result['proofsCurrent'])
        proof=Path(result['proofs'])/'cuts-00.jpg'
        proof.unlink()
        self.assertFalse(self.cli('status','--project',str(self.root))['proofsCurrent'])

