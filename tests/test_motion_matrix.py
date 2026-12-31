"""Across real FFmpeg encodes, check source order, onset and silent exports."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import watch

class MediaTrials(unittest.TestCase):
    def test_silence_floor(self):
        self.assertEqual(watch.measure(watch.np.zeros(400)),(-100,-100))

    def test_empty_audio(self):
        with self.assertRaises(ValueError):
            watch.measure(watch.np.array([]))

    def test_nonfinite(self):
        with self.assertRaises(ValueError):
            watch.measure(watch.np.array([float('nan')]))

def trial(rate,shape,frequency,point):
    def check(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            film = folder/'actual.mp4'
            frame = round(rate*point)
            cmd = ['ffmpeg','-v','error','-nostdin','-f','lavfi','-i',
                   f'color=black:s={shape}:r={rate}:d=1']
            if frequency:
                cmd.extend(['-f','lavfi','-i',
                    f'aevalsrc=if(gte(t\\,{frame/rate})\\,0.35*sin(2*PI*{frequency}*t)\\,0):s=48000:d=1',
                    '-c:a','aac'])
            cmd.extend(['-vf',f"negate=enable='gte(n,{frame})'",'-c:v','libx264','-preset','ultrafast',str(film)])
            subprocess.run(cmd,check=True,timeout=20)
            report=watch.analyze(film,rate,[0,frame,rate],folder)
            data=json.loads(Path(report['report']).read_text())
            self.assertEqual(data['frames'],rate)
            self.assertEqual(data['frameChange'].index(max(data['frameChange'])),frame)
            self.assertGreater(data['cuts'][0]['pictureChange'],200)
            if frequency:
                self.assertEqual(len(data['rmsDb']),rate)
                self.assertGreater(data['cuts'][0]['levelChangeDb'],35)
                self.assertGreater(data['rmsDb'][frame],-18)
                self.assertLess(data['rmsDb'][frame-2],-53)
                if frequency==80:
                    self.assertGreater(data['cuts'][0]['bassChangeDb'],34)
            else:
                self.assertEqual(report['strongestBassEntries'],[])
                self.assertFalse(report['hasAudio'])
    return check

if os.environ.get('PICASSO_VIDEO_MATRIX')=='1':
    for fps in (24,25,30,60):
        for dims in ('64x96','96x64','72x72'):
            for hz in (0,80,1200):
                for position in (.25,.5,.75):
                    name = f'test_{fps}_{dims}_{hz}_{int(position*100)}'
                    setattr(MediaTrials,name,trial(fps,dims,hz,position))

