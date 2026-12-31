"""Measure motion and sound on a constant-rate export. No listening or taste score."""
import json
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np

from verify import probe

RATE = 12000


def decode_audio(film, target, seconds):
    # Fixed-size disk-backed scratch bounds memory even on long programmes.
    subprocess.run([
        'ffmpeg','-v','error','-xerror','-nostdin','-copyts','-start_at_zero','-i',str(film),
        '-map','0:a:0','-af',f'aresample={RATE}:async=1:first_pts=0','-ac','1',
        '-t',str(seconds+1),'-f','f32le','-'],stdout=target,check=True)
    return target.tell()//4


def measure(samples):
    if not len(samples) or not np.isfinite(samples).all():
        raise ValueError('Missing or nonfinite audio samples')
    level = 10*np.log10(1e-10 + np.mean(samples.astype(float)**2))
    # This is an approximate windowed band measurement, especially for short frames.
    spectrum = np.fft.rfft(samples*np.hanning(len(samples)),max(1200,len(samples)))
    freq = np.fft.rfftfreq((len(spectrum)-1)*2,1/RATE)
    band = spectrum[(freq>=30)&(freq<=150)] / len(samples)
    low = 10*np.log10(1e-10+np.sum(abs(band)**2))
    return float(level),float(low)


def analyze(film, fps, cuts, directory, capture=None, wanted=None, frames=None):
    if not 0 < fps <= 120 or len(cuts)<2 or cuts[0]!=0 or any(
            type(n)!=int or n<=a for a,n in zip(cuts,cuts[1:])):
        raise ValueError('Check timing before measuring cuts')
    _, stream, _ = probe(Path(film))
    changes, levels, bass = [], [], []
    previous = None
    video = capture if capture is not None else cv2.VideoCapture(str(film))
    try:
        if abs(video.get(5)-fps)>.01 or int(video.get(7))!=cuts[-1]:
            raise ValueError('Export timing differs from the plan')
        with tempfile.TemporaryFile(dir=directory) as decoded:
            count = decode_audio(film,decoded,cuts[-1]/fps) if stream else 0
            decoded.seek(0)
            for i in range(cuts[-1]):
                ok, picture = video.read()
                if not ok:
                    raise ValueError(f'Missing picture at {i}')
                h,w=picture.shape[:2]
                if wanted is not None and i in wanted:
                    scale=min(190/w,285/h)
                    frames[i]=cv2.resize(picture,None,fx=scale,fy=scale,interpolation=cv2.INTER_AREA)
                scale=96/max(h,w)
                small = cv2.resize(picture,(max(1,round(w*scale)),max(1,round(h*scale))),
                                   interpolation=cv2.INTER_AREA)
                changes.append(float(cv2.absdiff(previous,small).mean()) if previous is not None else 0)
                previous=small
                if stream:
                    length=round((i+1)*RATE/fps)-round(i*RATE/fps)
                    block=np.frombuffer(decoded.read(4*length),dtype='<f4')
                    if len(block)<length and i<cuts[-1]-1:
                        raise ValueError(f'Audio ended before frame {i}')
                    level,low=measure(block)
                    levels.append(level)
                    bass.append(low)
            if video.grab():
                raise ValueError('Additional frames after planned end')
    finally:
        video.release()

    def lift(values,n):
        width=max(1,round(.1*fps))
        return round(float(np.mean(values[n:n+width])-np.mean(values[max(0,n-width):n])),1)

    report=[]
    for n in cuts[1:-1]:
        entry=dict(frame=n,seconds=round(n/fps,3),pictureChange=round(changes[n],2))
        if stream:
            entry.update(bassChangeDb=lift(bass,n),levelChangeDb=lift(levels,n),
                         incomingRmsDb=round(levels[n],1))
        report.append(entry)
    result=dict(frames=len(changes),hasAudio=bool(stream),audioSeconds=count/RATE,
                cuts=report,frameChange=np.round(changes,2).tolist(),
                rmsDb=np.round(levels,2).tolist(),bassDb=np.round(bass,2).tolist())
    target=directory/'motion-audio.json'
    target.write_text(json.dumps(result,allow_nan=False),encoding='utf-8')
    entries = sorted(report,key=lambda row:row['bassChangeDb'],reverse=True) if stream else []
    return dict(report=str(target),hasAudio=bool(stream),
                strongestBassEntries=[e for e in entries if e['bassChangeDb']>0][:3])


def check_accents(treatment, directory, fps):
    """Show the neighborhood. An audio lead or a deliberate pause can be correct."""
    report = json.loads((directory/'motion-audio.json').read_text(encoding='utf-8'))
    radius = max(1,round(.12*fps))
    results = []
    for n in treatment['accents']:
        start, end = max(0,n-radius), min(report['frames'],n+radius+1)
        offsets = list(range(start,end))
        window = dict(frame=n,seconds=round(n/fps,4),window=[start,end])
        motion = report['frameChange']
        window['maxPictureDeltaAt'] = max(offsets,key=lambda i:motion[i])
        if report['hasAudio']:
            levels=report['rmsDb']
            def increase(i):
                return levels[i]-levels[max(0,i-1)]
            peak=max(offsets,key=increase)
            if increase(peak) > 0:
                window['largestRiseAt']=peak
                window['riseDb']=round(increase(peak),2)
                window['offsetFrames']=peak-n
        results.append(window)
    return results
