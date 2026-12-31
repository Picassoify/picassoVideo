"""Source-accurate timelines and production entry points."""
import io
import json
import os
import sys
import unittest
import tempfile
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch
from contextlib import redirect_stdout

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from direction import inspect, read, bound_report
from matchcut import render
from check import run_check
from session import run
from memory import context

class Integration(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir=Path(tmp.name)
        env=patch.dict(os.environ,PICASSO_VIDEO_HOME=str(self.dir/'home'))
        env.start()
        self.addCleanup(env.stop)
        self.doc=read(ROOT/'skills/picasso-video/ferry.json')
        self.book=read(ROOT/'skills/picasso-video/ferry.direction.json')
        self.plan=self.dir/'rough.json'
        self.guide=self.plan.with_suffix('.direction.json')
        self.project=['--project',str(self.dir)]
        self.warm=['warm',*self.project,'--plan','rough.json']
        self.save()

    def save(self):
        self.plan.write_text(json.dumps(self.doc))
        self.guide.write_text(json.dumps(self.book))

    def report(self):
        return inspect(self.book,self.doc,False)

    def test_export_block_before_encoding(self):
        self.book['beats'][1]['out']=112
        self.save()
        with self.assertRaisesRegex(ValueError,'Direction check failed'):
            render(Namespace(plan=self.plan,out=self.dir/'screen.mp4',work=self.dir/'proofs',preview=True))
        self.assertFalse((self.dir/'screen.mp4').exists())

    def test_check_surfaces_broken_structure(self):
        self.book['beats'][0]['out']=62
        self.save()
        with redirect_stdout(io.StringIO()):
            report=run_check(self.plan,self.dir/'proofs')
        self.assertFalse(report['ok'])
        self.assertTrue(report['direction']['errors'])

    def test_duplicate_fields(self):
        self.guide.write_text('{"request":"one","request":"two"}')
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            read(self.guide)

    def test_broken_note_never_looks_approved(self):
        self.guide.write_text('{"fps":NaN}')
        with self.assertRaisesRegex(ValueError,'Nonfinite'):
            read(self.guide)

    def test_return_gesture_across_sources(self):
        for take in self.book['selects'][:3]:
            take['gesture']='gloved hand'
        self.assertTrue(any('gloved hand' in n for n in self.report()['notes']))

    def test_wrong_reel(self):
        self.book['selects'][0]['reel']='boat'
        self.doc['shots'][0].update(take='stop',reel='station')
        self.assertFalse(self.report()['ok'])

    def test_other_beat(self):
        self.doc['shots'][1]['take']='stop'
        self.assertFalse(self.report()['ok'])

    def test_wrong_duration(self):
        self.book['frames']=181
        self.assertFalse(self.report()['ok'])

    def test_retimes(self):
        self.doc['shots'][2].update(take='catch',seconds=[4.99,4.5,4.,3.7,3.8,3.9])
        self.book['selects'][2]['range']=[3.7,5]
        self.assertTrue(self.report()['ok'])
        self.doc['shots'][2]['seconds'][2]=5
        self.assertFalse(self.report()['ok'])

    def test_notes_do_not_take_over_format(self):
        with self.assertRaises(SystemExit),patch('sys.stderr',io.StringIO()):
            run(self.warm+['--preset','action'])
        self.assertEqual(run(self.warm)['context']['preset'],'story')

    def test_binding_never_leaks_into_other_cut(self):
        run(self.warm+['--intent','Separate project','--feedback','Specific request'])
        other=self.dir/'other.json'
        other.write_bytes(self.plan.read_bytes())
        change=run(['warm',*self.project,'--plan',other.name])
        self.assertNotIn('intent',change['context'])
        self.assertEqual(change['context']['feedback'],[])

    def test_json_cache(self):
        run(self.warm)
        before=self.guide.stat()
        self.guide.write_text(self.guide.read_text().replace('ferry','craft'))
        os.utime(self.guide,ns=(before.st_atime_ns,before.st_mtime_ns))
        self.assertEqual(before.st_size,self.guide.stat().st_size)
        self.assertFalse(run(self.warm)['cacheHit'])

    def test_preflight_exception_keeps_existing_project(self):
        first=run(self.warm)
        self.book['beats'][0]['out']+=1
        self.save()
        with patch('sys.stderr',io.StringIO()),self.assertRaises(SystemExit):
            run(self.warm+['--preference','Discard this note'])
        self.assertEqual(context()['lessons'],[])
        self.book['beats'][0]['out']-=1
        self.save()
        self.assertEqual(first['context']['plan'],run(['status',*self.project])['context']['plan'])

    def test_registry_refresh_cannot_publish(self):
        run(self.warm)
        with patch('sys.stderr',io.StringIO()),self.assertRaises(SystemExit):
            run(['warm',*self.project,'--sources-only','--keep','unwanted'])
        self.assertEqual(context()['lessons'],[])

    def test_inspector_invalidation(self):
        extra=self.dir/'look.cube'
        extra.write_text('LUT')
        self.doc['dependencies']=[extra.name]
        self.save()
        self.assertTrue(run(self.warm)['warm'])
        extra.write_text('LUT revised')
        self.assertFalse(run(['status',*self.project])['warm'])

    def test_missing_first_source(self):
        self.book['selects']=[{}]
        self.assertFalse(self.report()['ok'])

    def test_missing_first_beat(self):
        self.book['beats']=[None,self.book['beats'][-1]]
        self.assertFalse(self.report()['ok'])

    def test_credit_proof_missing(self):
        self.book['selects'][0]['rights']='licensed'
        self.assertTrue(any('license' in note for note in self.report()['notes']))
