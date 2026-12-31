"""Check unchanged frame ranges across two same-size, constant-frame-rate exports."""
import argparse
from collections import deque
import json
import math
from pathlib import Path
import subprocess
import sys
import cv2
import numpy as np

from verify import frame_rate, probe


def interval(value):
    parts = value.split(':')
    if len(parts)!=2 or not all(s.isdecimal() for s in parts):
        raise argparse.ArgumentTypeError('Expected START:END in frames, excluding END')
    a,b = map(int,parts)
    if a>=b:
        raise argparse.ArgumentTypeError('Expected START < END')
    return a,b


def fingerprint(path):
    return subprocess.check_output(['ffmpeg','-nostdin','-v','error','-xerror','-i',str(path),
                                    '-map','0:a:0','-c:a','copy','-f','hash','-hash','sha256','-']).strip()


def compare(before, after, holds, limit=5.0, same_audio=False):
    first,a,_=probe(before)
    second,b,_=probe(after)
    rates=[frame_rate(s['avg_frame_rate']) for s in (first,second)]
    if rates[0]!=rates[1] or any(frame_rate(s['r_frame_rate'])!=rates[0] for s in (first,second)):
        raise ValueError('Compare two exports with the same constant frame rate')
    if any(first[k]!=second[k] for k in ('width','height')):
        raise ValueError('Match delivery dimensions before comparing frames')
    if float(first.get('start_time',0))!=float(second.get('start_time',0)):
        raise ValueError('Video start timestamps differ')
    if not holds or any(i<0 or j<=i for i,j in holds) or not math.isfinite(limit) or limit<0:
        raise ValueError('Provide a valid hold and nonnegative finite tolerance')
    size=first['width'],first['height']
    scale=min(1,192/max(size))
    proxy=tuple(max(1,round(x*scale)) for x in size)
    # Decode each requested frame once. Keep two neighbours either side for slip checks.
    videos=[cv2.VideoCapture(str(p)) for p in (before,after)]
    metrics=[dict(count=0,peak=-1,sums=np.zeros(5),samples=0,total=0) for _ in holds]
    ring=deque(maxlen=5)
    try:
        for i in range(max(end for _,end in holds)):
            if not all(v.grab() for v in videos):
                raise ValueError(f'Both films must contain frame {i}')
            active=[n for n,(s,e) in enumerate(holds) if s<=i<e]
            if not active:
                ring.clear()
                continue
            pair=[]
            for video in videos:
                ok,frame=video.retrieve()
                if not ok:
                    raise ValueError(f'Could not decode frame {i}')
                pair.append(cv2.resize(frame,proxy,interpolation=cv2.INTER_AREA))
            ring.append(pair)
            diff=float(cv2.absdiff(*pair).mean())
            for n in active:
                m=metrics[n]
                m['count']+=1
                m['total']+=diff
                if diff>m['peak']:
                    m.update(peak=diff,frame=i)
                if i>=holds[n][0]+4:
                    m['samples']+=1
                    m['sums']+=[cv2.absdiff(ring[2][0],r[1]).mean() for r in ring]
    finally:
        for video in videos:
            video.release()
    checks=[]
    for (start,end),m in zip(holds,metrics):
        errors=m['sums']/max(1,m['samples'])
        winner=int(errors.argmin())
        # Flat holds cannot establish timing. Do not report a spurious -2 frame lead.
        unique=m['samples'] and sorted(errors)[1]-errors[winner]>.02
        offset=winner-2 if unique else None
        checks.append(dict(start=start,end=end,peakFrame=m['frame'],peak=round(m['peak'],3),
                           mean=round(m['total']/m['count'],3),offsetFrames=offset,
                           ok=offset in (0,None) and m['peak']<=limit))
    result=dict(ok=all(c['ok'] for c in checks),fps=rates[0],proxy=proxy,limit=limit,holds=checks)
    if same_audio:
        identical=bool(a and b and a.get('start_time')==b.get('start_time') and
                       fingerprint(before)==fingerprint(after))
        result.update(sameEncodedAudio=identical,ok=result['ok'] and identical)
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--before',required=True,type=Path)
    parser.add_argument('--after',required=True,type=Path)
    parser.add_argument('--hold',action='append',type=interval,required=True)
    parser.add_argument('--tolerance',type=float,default=5.0)
    parser.add_argument('--same-audio',action='store_true')
    args=parser.parse_args()
    try:
        result=compare(args.before.resolve(),args.after.resolve(),args.hold,args.tolerance,args.same_audio)
    except (ValueError, OSError, subprocess.CalledProcessError, cv2.error) as error:
        result=dict(ok=False,errors=[str(error)])
    print(json.dumps(result,allow_nan=False))
    sys.exit(0 if result['ok'] else 1)
