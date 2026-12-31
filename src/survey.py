"""Aggregate local project evidence. Never run project scripts or read media or prompts."""
import argparse
from collections import Counter
import json
from pathlib import Path

from direction import read, timeline
from briefing import handoffs


def inspect_project(folder):
    files = [p for p in folder.iterdir() if not p.is_symlink() and p.is_file()]
    plans, invalid = [], []
    for file in sorted(files):
        if file.suffix.lower() != '.json' or file.stat().st_size > 8 * 1024 * 1024:
            continue
        try:
            doc = read(file)
            if not isinstance(doc, dict) or 'shots' not in doc:
                continue
            fps, cuts = timeline(doc)
        except (ValueError, OSError, RecursionError):
            invalid.append(file.name)
            continue
        shots = doc['shots']
        traits = set()
        if file.with_suffix('.direction.json').is_file():
            traits.add('direction')
        if any(s.get('layers') for s in shots):
            traits.add('composite')
        if any(layer.get('lock') for shot in shots if isinstance(shot.get('layers'), list)
               for layer in shot['layers'] if isinstance(layer, dict)):
            traits.add('match')
        if any(s.get('reel') or s.get('source') for s in shots):
            traits.add('footage')
        if doc.get('dialogue') or doc.get('intertitles'):
            traits.add('speech')
        if doc.get('musicDownbeats'):
            traits.add('downbeats')
        short = sum(b-a <= .15*fps for a,b in zip(cuts,cuts[1:]))
        row = dict(plan=file.name, frames=cuts[-1], fps=fps, shots=len(shots),
                   shortViews=short, features=sorted(traits))
        if 'match' in traits:
            try:
                seams = handoffs(file,cuts)
                if seams:
                    row['peakAngularChange'] = round(max(abs(a-b) for a,b in
                                                    (s['degreesPerFrame'] for s in seams)),3)
            except (OSError,TypeError,ValueError,AttributeError,ArithmeticError,KeyError):
                row['motionUnreadable'] = True
        plans.append(row)
    names = [p.stem.lower() for p in files if p.suffix.lower() in ('.py','.mjs','.js')]
    work = [label for label, keys in {
        'sound':['mix','audio','beats','peaks','listen'],
        'proof':['review','inspect','dailies','sheet','verification','compare'],
        'delivery':['deliver','export','master','credits','package'],
        'revision':['changes','timing','upgrade','tune','conform'],
    }.items() if any(key in n for key in keys for n in names)]
    return dict(project=folder.name, plans=plans, skipped=invalid, scripts=len(names), work=work)


def survey(root):
    rows = [inspect_project(p) for p in sorted(root.iterdir())
            if not p.name.startswith('.') and p.is_dir() and not p.is_symlink()]
    traits = Counter()
    for row in rows:
        traits.update(set(row['work']).union(*(p['features'] for p in row['plans'])))
    return dict(folders=len(rows), timelines=sum(len(r['plans']) for r in rows),
                projectsByFeature=dict(sorted(traits.items())), projects=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--root', type=Path, default=Path(__file__).resolve().parents[1]/'scratch')
    try:
        print(json.dumps(survey(parser.parse_args().root)))
    except OSError as e:
        parser.error(str(e))
