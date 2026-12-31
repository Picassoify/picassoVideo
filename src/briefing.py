"""Present the cut and its actual risks before spending render time."""
import json
from pathlib import Path
from direction import bound_report, timeline, read
from memory import context


def handoffs(plan, cuts):
    """Compare per-frame motion on both sides of an explicitly shared contour."""
    from matchcut import interpolate, read_plan
    previous = {}
    rows = []
    for i,shot in enumerate(read_plan(plan)['shots']):
        current = {}
        frames = cuts[i+1]-cuts[i]
        for layer in shot.get('layers',[]):
            key = layer.get('lock')
            if not isinstance(key,str) or frames<2:
                continue
            dt = 1/(frames-1)
            def speed(t,u):
                a,b = interpolate(layer,t),interpolate(layer,u)
                return (round((b[2]/a[2]-1)*100,3),round(b[3]-a[3],3))
            if key in previous:
                incoming = speed(0,dt)
                outgoing = previous[key]
                rows.append(dict(frame=cuts[i],lock=key,
                                 zoomPercentPerFrame=[outgoing[0],incoming[0]],
                                 degreesPerFrame=[outgoing[1],incoming[1]]))
            current[key] = speed(1-dt,1)
        previous=current
    return rows


def briefing(plan=None):
    if not plan:
        return {'preset': None, 'alerts': [], 'lessons': []}
    path = Path(plan).resolve()
    doc = read(path)
    fps, cuts = timeline(doc)
    shots = doc['shots']
    report = bound_report(path,doc)
    if not report:
        report = dict(preset=None,lessons=[],errors=[],notes=[])
    if not report['preset']:
        state = path.parent/'.picasso-video'/'context.sqlite'
        if state.is_file() and not state.is_symlink():
            import sqlite3
            from contextlib import closing
            with closing(sqlite3.connect(state.as_uri()+'?mode=ro',uri=True)) as db:
                row = db.execute('SELECT data FROM context WHERE id=1').fetchone()
                if row:
                    report['preset'] = json.loads(row[0]).get('preset')
    report['lessons']=context(preset=report['preset'],project=path.parent)['lessons'] if (path.parent/".picasso-video"/"context.sqlite").is_file() else []
    report['timeline'] = dict(shots=len(shots), fps=fps, frames=cuts[-1], seconds=round(cuts[-1]/fps,3))
    prompts = report.pop('errors') + report.pop('notes')
    if any(isinstance(s.get('layers'),list) and any(isinstance(layer,dict) and layer.get('lock')
           for layer in s['layers']) for s in shots):
        try:
            seams = handoffs(path,cuts)
            if seams:
                worst = max(seams,key=lambda s:abs(s['degreesPerFrame'][0]-s['degreesPerFrame'][1]))
                zoom = max(seams,key=lambda s:abs(s['zoomPercentPerFrame'][0]-s['zoomPercentPerFrame'][1]))
                report['motion'] = dict(lockedCuts=len(seams),largestRotationChange=worst,largestZoomChange=zoom,
                                        inspect='Compare the outgoing and incoming speeds at these frames. Keep intentional changes.')
        except (TypeError,ValueError,AttributeError,ArithmeticError,KeyError) as error:
            prompts.append(f'Cannot measure locked motion. Check the plan before rendering. {error}')
    for i,shot in enumerate(shots):
        source = shot.get('source')
        if isinstance(source,list) and len(source)==2 and source[0]==source[1] and cuts[i+1]-cuts[i]>=fps:
            prompts.append(f"Frame {cuts[i]} holds a single source picture for at least a second. Check motion and intent.")
    for cue in doc.get('musicDownbeats') or []:
        if type(cue) is int and cue not in cuts:
            prompts.append(f'Frame {cue} has a downbeat inside a take. Identify the physical accent there.')
    for title in doc.get('dialogue') or []:
        if isinstance(title,list) and len(title)>2 and all(type(t) in (int,float) for t in title[:2]) and title[1]>title[0]:
            count = sum(len(str(item).split()) for item in title[2:])
            if count*fps/(title[1]-title[0])>4:
                prompts.append(f"Frame {title[0]} exceeds four words per second. Try reading on a phone.")
    for i,(start,end) in enumerate(zip(cuts,cuts[1:])):
        if i>=2 and end-start<=fps*.15 and all(b-a<=fps*.15 for a,b in zip(cuts[i-2:i],cuts[i-1:i+1])):
            if i==2 or cuts[i-2]-cuts[i-3]>fps*.15:
                prompts.append(f'Frames {cuts[i-2]} to {end} have three very short views. Trace one point through the burst and compare a single continuous take.')
    for i in range(2,len(shots)):
        reel = shots[i].get('reel')
        if reel and reel==shots[i-1].get('reel')==shots[i-2].get('reel'):
            if i==2 or reel!=shots[i-3].get('reel'):
                prompts.append(f"Frame {cuts[i]} begins a third shot from one reel. Check whether each gesture changes.")
    report['alerts']=prompts
    return report
