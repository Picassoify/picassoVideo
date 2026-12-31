"""Local editing context and cut review. Only explicit project bindings are read."""
import argparse, json, sqlite3, hashlib, subprocess
from memory import context
from direction import timeline
from receipts import review_receipt
from pathlib import Path

PRESETS = {
    'portrait': (0.45, 3, 'Follow the gaze or gesture across the cut. Hold the strongest look. Inspect face crops and source text.'),
    'story': (0.8, 2, 'Identify what changes for the subject. Check caption reading time and dialogue over each cut.'),
    'action': (0.25, 4, 'Follow movement direction and impact. Leave a recovery shot after a burst.')
}
def stamp(path):
    if not path.is_file():
        return None
    stat = path.stat()
    return [stat.st_size, stat.st_mtime_ns]

def run(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['warm','status','review','play'])
    parser.add_argument('--project', type=Path, required=True)
    for name in ['plan','film','preset','intent','feedback']:
        parser.add_argument('--'+name, choices=list(PRESETS) if name=='preset' else None)
    parser.add_argument('--preference')
    parser.add_argument('--keep')
    parser.add_argument('--avoid')
    parser.add_argument('--sources-only',action='store_true')
    args = parser.parse_args(argv)
    root = args.project.resolve(strict=True)
    state = root/'.picasso-video'
    if not root.is_dir() or state.is_symlink():
        parser.error('Choose a local project directory')
    if (state/'context.sqlite').is_symlink():
        parser.error('Refusing linked context database')
    if args.command!='warm' and not (state/'context.sqlite').is_file():
        parser.error('Bind this project with warm first')
    state.mkdir(exist_ok=True)
    db = sqlite3.connect(state/'context.sqlite', timeout=15)
    try:
        return process(db,root,state,args,parser)
    finally:
        db.close()


def process(db,root,state,args,parser):
    db.execute('CREATE TABLE IF NOT EXISTS context (id INTEGER PRIMARY KEY, data TEXT)')
    if args.command in ('warm','review'):
        db.execute('BEGIN IMMEDIATE')
    row = db.execute('SELECT data FROM context WHERE id=1').fetchone()
    data = json.loads(row[0]) if row else {'preset':'portrait','feedback':[]}
    def local(name):
        path = (root/name).resolve()
        return path.relative_to(root).as_posix()
    if args.command!='warm' and any([args.preference,args.keep,args.avoid,args.intent,args.feedback,args.plan,args.film,args.preset]):
        parser.error('Use warm to change bindings')
    if args.sources_only and (args.command!='warm' or any([args.preference,args.keep,args.avoid,args.feedback,args.intent,args.plan,args.film,args.preset])):
        parser.error('Automatic warmup only refreshes a registered project')
    if args.command=='warm':
        if args.plan and local(args.plan)!=data.get('plan'):
            # A replacement timeline has its own intent and private feedback.
            data = {'preset':'portrait','feedback':[]}
        for k in ['plan','film','intent','preset']:
            value = getattr(args,k)
            if value:
                data[k] = local(value) if k in ['plan','film'] else value
        if args.feedback and args.feedback not in data['feedback']:
            data['feedback'].append(args.feedback)
    if 'plan' not in data:
        parser.error('Start with warm --project DIR --plan edit.json')
    plan = root/local(data['plan'])
    from direction import read
    doc = read(plan)
    fps, cuts = timeline(doc)
    shots = doc['shots']
    base = plan.parent/doc.get('root','media' if any('reel' in shot for shot in shots) else '.')
    paths = [plan]
    # Additional dependencies for authored scripts: stems, custom graphics, LUTs.
    dependencies = doc.get('dependencies',[])
    if not isinstance(dependencies,list) or not all(isinstance(name,str) and name.strip() for name in dependencies):
        parser.error('Use a list of project-relative files for dependencies')
    paths.extend(plan.parent/name for name in dependencies)
    authored = plan.with_name(plan.stem+'.direction.json')
    editorial = None
    if authored.exists() or authored.is_symlink():
        from direction import bound_report
        editorial = bound_report(plan,doc)
        paths.append(authored)
        if args.preset and args.preset!=editorial['preset']:
            parser.error('The authored format determines the preset. Update the brief or omit --preset.')
        data['preset']=editorial['preset']
    for asset in doc.get('assets',{}).values():
        for field in ('file','matte'):
            if field in asset:
                paths.append(base/asset[field])
    for a in (doc.get('audio') or {}).values():
        for item in a if isinstance(a,list) else [a]:
            if isinstance(item,dict) and 'file' in item:
                paths.append(base/item['file'])
    if doc.get('opening'):
        paths.append(plan.parent/doc['opening'])
    if doc.get('mix'):
        paths.append(plan.parent/doc['mix'])
    bindings = plan.parent/'reels.json'
    mapping = {}
    if bindings.is_file():
        paths.append(bindings)
        mapping = json.loads(bindings.read_text(encoding='utf-8-sig'))
    for s in shots:
        if 'reel' in s and s['reel'] not in doc.get('composites',[]):
            reel = s['reel']
            if Path(reel).name != reel:
                parser.error('Invalid reel name')
            if reel in mapping:
                items = mapping[reel]
                if not isinstance(items,list) or not items or not all(isinstance(x,str) and x for x in items):
                    parser.error('Use a list of media files for '+reel)
                paths.extend(base/item for item in items)
                continue
            candidates = [base/(reel+ext) for ext in ['.mp4','.mov','.jpg','.png','.webm']]
            paths.append(next((p for p in candidates if p.is_file()), candidates[0]))
    if data.get('film'):
        paths.append(root/local(data['film']))
    inputs = {}
    for file in paths:
        name = local(file)
        inputs.setdefault(name,stamp(root/name))
    # Small JSON bindings can be rewritten with equal size and preserved timestamps.
    fingerprints = {name:hashlib.sha256((root/name).read_bytes()).hexdigest()
                    for name in inputs if inputs[name] and Path(name).suffix.lower()=='.json'}
    if None in inputs.values():
        parser.error('Missing files '+str([p for p in inputs if inputs[p] is None]))
    # Invalidate stale reports when the inspector or paper cut changes.
    logic = {name:stamp(Path(__file__).with_name(name)) for name in
             ('session.py','watch.py','direction.py','selects.py')}
    version = hashlib.sha256(json.dumps([inputs,logic,fingerprints,data.get('intent'),data['feedback'],data['preset'],PRESETS[data['preset']]],sort_keys=True).encode()).hexdigest()[:16]
    duration,limit,prompt = PRESETS[data['preset']]
    bursts = []
    for a,b in zip(cuts,cuts[1:]):
        if b-a>=duration*fps:
            continue
        if bursts and bursts[-1][-1]==a:
            bursts[-1].append(b)
        else:
            bursts.append([a,b])
    result = dict(project=str(root),context=data,revision=version,frames=cuts[-1],reviewPrompt=prompt,
                  inspectBursts=[[b[0],b[-1],len(b)-1] for b in bursts if len(b)>limit])
    if editorial:
        result['direction']=editorial
        if args.command=='review' and not editorial['ok']:
            parser.error('Fix direction first. '+' | '.join(editorial['errors']))
    if editorial and not editorial['ok'] and args.command=='warm':
        parser.error('Fix direction first. '+' | '.join(editorial['errors']))
    if args.command=='warm':
        import cv2, numpy
        result['runtime']=[cv2.__version__,numpy.__version__]
        result['cacheHit']=version==data.get('warm')
        if not result['cacheHit']:
            probes={}
            previous = data.get('inputStamps',{})
            for name in inputs:
                if Path(name).suffix.lower() in ['.mp4','.mov','.webm','.mkv','.avi','.m4v']:
                    if previous.get(name)==inputs[name] and name in data.get('probes',{}):
                        probes[name]=data['probes'][name]
                        continue
                    cap=cv2.VideoCapture(str(root/name))
                    try:
                        ok, _ = cap.read()
                        if not ok:
                            parser.error('Cannot decode '+name)
                        probes[name]=[cap.get(3),cap.get(4),cap.get(5),cap.get(7)]
                    finally:
                        cap.release()
            data.update(warm=version,probes=probes,inputStamps=inputs)
    if args.command=='play':
        if not data.get('film') or data.get('warm')!=version:
            parser.error('Warm this revision with --film first')
        db.commit()
        subprocess.run(['ffplay','-v','error','-autoexit','-sync','audio','-volume','55','-x','405','-y','720',str(root/data['film'])],check=True)
    if args.command=='review':
        if version!=data.get('warm') or not data.get('film'):
            parser.error('Warm the current plan and film together first')
        import cv2 as cv, numpy as np
        film=root/data['film']
        cap=cv.VideoCapture(str(film))
        if abs(cap.get(5)-fps)>.01 or int(cap.get(7))!=cuts[-1]:
            cap.release()
            parser.error('Export timing differs from bound plan')
        out=state/version
        if out.is_symlink():
            parser.error('Refusing linked review directory')
        out.mkdir(exist_ok=True)
        for target in [out/'motion-audio.json',*(out/f'cuts-{i:02}.jpg' for i in range((len(shots)+4)//5))]:
            if target.is_symlink():
                parser.error('Refusing linked proof file')
        points=[[(n+d)%cuts[-1] for d in [-3,-1,0,1,3]] for n in cuts[:-1]]
        wanted={n for group in points for n in group}
        frames={}
        from watch import analyze
        result['motionAudio']=analyze(film,fps,cuts,out,cap,wanted,frames)
        if editorial:
            import watch
            result['accents']=watch.check_accents(editorial, out, fps)
        rows=[]
        for group in points:
            tiles=[]
            for i in group:
                tile=cv.copyMakeBorder(frames[i],0,22,0,0,cv.BORDER_CONSTANT)
                cv.putText(tile,str(i),(3,len(tile)-6),0,.45,(170,224,245),1,cv.LINE_AA)
                tiles.append(tile)
            rows.append(np.hstack(tiles))
        for i in range(0,len(rows),5):
            sheet=np.vstack(rows[i:i+5])
            target=out/f'cuts-{i//5:02}.jpg'
            if not cv.imwrite(str(target),sheet):
                raise IOError(out)
            if i==0:
                ids=list(doc.get('assets',{}))
                ids.extend(dict.fromkeys(shot['reel'] for shot in shots if shot.get('reel')))
                result['receipt']=review_receipt("review",target,sheet.shape[1],sheet.shape[0],
                    hashlib.sha256(target.read_bytes()).hexdigest(),ids,"sheet")
        result['proofs']=str(out)
        data['proofRevision']=version
    result['warm']=data.get('warm')==version
    result['proofsCurrent'] = (data.get('proofRevision')==version
                               and (state/version/'motion-audio.json').is_file()
                               and all((state/version/f'cuts-{i:02}.jpg').is_file()
                                       for i in range((len(shots)+4)//5)))
    if args.command in ('warm','review'):
        if any(stamp(root/name)!=value for name,value in inputs.items()):
            parser.error('Source changed during the operation. Refresh again.')
        db.execute('INSERT OR REPLACE INTO context VALUES(1,?)',(json.dumps(data),))
    db.commit()
    if args.command=='warm' and not args.sources_only:
        result['lessons']=context(root,data['preset'],{'user':args.preference,'keep':args.keep,'avoid':args.avoid},project=root)['lessons']
    elif not args.sources_only:
        result['lessons']=context(preset=data['preset'],project=root)['lessons']
    return result
if __name__=='__main__':
    try:
        print(json.dumps(run()))
    except (ValueError,KeyError,TypeError,OSError,sqlite3.Error,subprocess.SubprocessError) as error:
        raise SystemExit(str(error))
