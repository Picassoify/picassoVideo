"""Independent mutations of an authored cut. Each test must catch its own fault."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from direction import FORMATS, inspect, read, timeline, bound_report, prepare
from briefing import briefing

class DirectionTest(unittest.TestCase):
    def setUp(self):
        self.book = read(ROOT/'skills/picasso-video/ferry.direction.json')
        for item in self.book['selects']:
            item['rights']='owned'
        self.plan = dict(fps=30,frames=180,shots=[dict(at=0,out=60),dict(at=60,out=110),dict(at=110,out=180)])

    def report(self):
        return inspect(self.book,self.plan,False)

    def test_formats_have_distinct_decisions(self):
        for key in ('question','select','viewerTest'):
            self.assertEqual(len(FORMATS),len({prepare(k,False)[key] for k in FORMATS}))

    def test_binding_is_local(self):
        with tempfile.TemporaryDirectory() as tmp:
            plan = Path(tmp)/'clip.json'
            self.assertIsNone(bound_report(plan,self.plan))
            brief = plan.with_suffix('.direction.json')
            brief.write_text(json.dumps(self.book),encoding='utf-8-sig')
            self.assertTrue(bound_report(plan,self.plan)['ok'])
            self.book['beats'][1]['at']+=1
            brief.write_text(json.dumps(self.book))
            self.assertFalse(bound_report(plan,self.plan)['ok'])

    def test_memory_free_check(self):
        with patch('direction.context',side_effect=RuntimeError):
            self.assertTrue(self.report()['ok'])

    def test_wrong_recording(self):
        self.book['beats'][0]['quote']=True
        self.assertFalse(self.report()['ok'])
        self.book['beats'][0]['source']='Interview reel at 00:06'
        self.assertTrue(self.report()['ok'])

    def test_claim_support(self):
        self.book['beats'][0]['claim']=True
        self.assertFalse(self.report()['ok'])
        self.book['beats'][0]['evidence']='Port schedule 16 September'
        self.assertTrue(self.report()['ok'])

    def test_editorial_exceptions(self):
        self.book['beats'][0]['out']=55
        self.book['beats'][1]['at']=55
        del self.book['beats'][2]['variation']
        self.assertTrue(self.report()['ok'])
        self.assertEqual(2,len(self.report()['notes']))

    def test_duplicate_and_unknown_sources(self):
        self.book['selects'][-1]['id']='stop'
        self.book['beats'][0]['takes']=['bogus']
        self.assertGreaterEqual(len(self.report()['errors']),3)

    def test_trial_without_plan(self):
        del self.book['beats']
        self.assertTrue(inspect(self.book,recall=False)['ok'])
        self.assertFalse(self.report()['ok'])

    def test_legacy_generic(self):
        self.plan['shots']=[dict(frames=60),dict(frames=50),dict(frames=70)]
        self.assertEqual(self.report()['notes'],[])

    def test_coverage(self):
        self.book['beats'][0]['out']=115
        self.book['beats'][1]['at']=115
        self.book['beats'][1]['out']=120
        self.book['beats'][2]['at']=120
        self.assertEqual([(d['firstShot'],d['lastShot']) for d in self.report()['decisions']],[(0,2),(2,2),(2,2)])

    def test_unbound_timeline(self):
        with tempfile.TemporaryDirectory() as tmp, patch('briefing.context',return_value=dict(lessons=[])):
            plan = Path(tmp)/'clip.json'
            self.plan['shots'][0]['source']=[4,4]
            self.plan['dialogue']=[[0,6,'Four full words here']]
            plan.write_text(json.dumps(self.plan))
            self.assertEqual(len(briefing(plan)['alerts']),2)

def case(name, fn):
    fn.__name__='test_'+name
    setattr(DirectionTest,fn.__name__,fn)

def invalid(where,field,bad):
    def check(self):
        target = {'brief':self.book,'reference':self.book['references'][0],
                  'beat':self.book['beats'][1],'select':self.book['selects'][1]}[where]
        target[field]=bad
        report=self.report()
        self.assertFalse(report['ok'],(where,field,bad))
        self.assertTrue(report['errors'])
    return check

for group, fields in {
    'brief':'request audience destination change payoff sound',
    'reference':'source observation use reject',
    'beat':'picture change sound because',
    'select':'id source moment reason'
}.items():
    for field in fields.split():
        for i,value in enumerate([None,'',False,0,'  ','!!!',{},[],'TBD','epic cinematic vibes','viral transition']):
            case(f'{group}_{field}_{i}',invalid(group,field,value))
for field in ('at','out','accent','hold','claim','quote','hero','takes'):
    for i,val in enumerate([None,'12',9.5,[],{},-1,999]):
        case(f'beat_{field}_{i}',invalid('beat',field,val))
for field in ('choice','rights'):
    for i,val in enumerate([False,1,'maybe','',{},None]):
        case(f'select_{field}_{i}',invalid('select',field,val))

def timing_error(field,bad):
    def check(self):
        target=self.plan if field in ('fps','total') else self.plan['shots'][1]
        target['frames' if field=='total' else field]=bad
        with self.assertRaises(ValueError):
            timeline(self.plan)
    return check

for field in ('fps','total','at','out','frames'):
    for i,val in enumerate([False,None,{},[],0,-1,'30',float('inf'),float('nan'),999]):
        case(f'timing_{field}_{i}',timing_error(field,val))

def trial(kind):
    def check(self):
        self.book['format']=kind
        result = self.report()
        self.assertTrue(result['ok'])
        self.assertEqual(result['notes'],[])
        self.assertEqual(result['frames'],180)
        self.assertEqual(result['preset'],FORMATS[kind][0])
    return check

for kind in FORMATS:
    case('route_'+kind,trial(kind))
