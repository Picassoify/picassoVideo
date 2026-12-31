import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

class ContextTest(unittest.TestCase):
    def test_memory_and_invalidation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = Path(__file__).resolve().parents[1]/'src'
            def call(module,*args):
                raw = subprocess.check_output([sys.executable,str(src/module),*args],
                    env=dict(os.environ,PICASSO_VIDEO_HOME=str(root/'private')))
                return json.loads(raw)
            plan = root/'edit.json'
            plan.write_text(json.dumps(dict(shots=[{'frames':4}]*5,fps=30)))
            warm = ['warm','--project',tmp,'--plan','edit.json','--avoid','Avoid the repeated gesture']
            self.assertFalse(call('session.py',*warm)['cacheHit'])
            self.assertTrue(call('session.py',*warm)['cacheHit'])
            other = root/'other.json'
            other.write_text(plan.read_text())
            brief = call('memory.py',str(other))
            self.assertTrue(brief['warmed'][0]['hit'])
            self.assertEqual([n['note'] for n in brief['lessons']],['Avoid the repeated gesture'])
            plan.write_text(plan.read_text()+' ')
            self.assertFalse(call('memory.py')['warmed'][0]['hit'])
            self.assertTrue(call('memory.py')['warmed'][0]['hit'])
            self.assertFalse(call('session.py','status','--project',tmp)['proofsCurrent'])

