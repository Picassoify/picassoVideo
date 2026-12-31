"""Editorial preflight for an authored treatment and the timeline it describes."""
import argparse
import json
import math
import re
from pathlib import Path

from memory import context
from selects import review_selects

# Format, session preset, first editorial decision, source to seek, final audience test.
FORMATS = {
    "portrait": ("portrait", "Which public habit will take on a second meaning?",
        "Find the gesture before the pose and the unguarded reaction after it.",
        "Can a stranger tell why this particular person owns the reveal?"),
    "trailer": ("story", "Whose choice makes the danger personal?",
        "Pair a threat with a visible cost and reserve the outcome.",
        "Can a newcomer say who stands to lose what without learning the ending?"),
    "ad": ("story", "What hesitation can the product resolve on camera?",
        "Find the same task before and after, with the actual product doing the work.",
        "Can the viewer name the product, the evidence and the next step?"),
    "tutorial": ("story", "What should the viewer be able to do unaided?",
        "Record the starting state, exact input, waiting state and result at readable scale.",
        "Can a new viewer repeat the action and recognize success?"),
    "documentary": ("story", "Whose account are we hearing and what complicates it?",
        "Log complete answers with handles and locate independent context.",
        "Would the speaker recognize their meaning and the order of events?"),
    "sports": ("action", "What makes this attempt different from the previous one?",
        "Keep anticipation, point of contact and reaction in separate selects.",
        "Can someone follow direction of play and explain the result?"),
    "comedy": ("portrait", "What expectation will the performer overturn?",
        "Log the straight read, the interruption and the listener's delayed reaction.",
        "Does the picture give away the joke before the line?"),
    "fashion": ("portrait", "How does the silhouette change when the wearer moves?",
        "Track a seam through a turn and hold the fabric as it settles.",
        "Can the viewer see fit, texture and attitude without a label?"),
    "food": ("action", "What changes the ingredient into something worth tasting?",
        "Find pressure, break, steam and the first honest response.",
        "Can you tell what changed inside the food?"),
    "music": ("action", "Where does the performance change its emotional register?",
        "Choose a phrase, a physical accent and a contrasting sustained movement.",
        "Does the picture phrase still make sense on mute?"),
    "archive": ("action", "What does the returning shape come to mean?",
        "Compare contours at actual scale, archive context and provenance.",
        "Can the viewer follow one landmark and explain the final association?"),
    "atmosphere": ("portrait", "What changes in the viewer's sense of this place?",
        "Find light, distance or room tone that evolves within a take.",
        "Can you describe the change without relying on a title?"),
    "explainer": ("story", "Which mistaken prediction will the viewer revise?",
        "Find comparable scales, a controlled change and its observed effect.",
        "Can someone predict the next example and state the limits?"),
    "narrative": ("story", "Who wants what, and which decision costs them something?",
        "Find the choice, the witness and the consequence in performance.",
        "Can a viewer explain why the last image means more than the first?")
}

def read(path):
    def unique_fields(pairs):
        obj = {}
        for name,value in pairs:
            if name in obj:
                raise ValueError('Duplicate field '+name)
            obj[name]=value
        return obj
    def invalid(value):
        raise ValueError('Nonfinite number '+value)
    return json.loads(Path(path).read_text(encoding='utf-8-sig'),
                      object_pairs_hook=unique_fields,parse_constant=invalid)

def meaningful(value):
    if not isinstance(value, str):
        return False
    words = re.findall(r"\w+", value.casefold(), re.UNICODE)
    return bool(words) and not set(words) <= {
        "epic","cool","cinematic","amazing","vibes","vibe","hard","tbd","todo",
        "placeholder","awesome","transition","viral","dynamic","n","a","shot",
        "nice","slop","banger","a","the","and","cut","to","beat","drop"
    }

# Share transferable checks only. Private project feedback belongs to start --plan.
# The derivation and measured examples are in the skill's field guide.
TRIALS = {
    'ad': ['Follow one working control from input to result. Remove the surrounding demo chrome and compare legibility.',
           'Inspect the frame before the click, the click and the first clean reveal. Check every replay tile for removed content.'],
    'archive': ['Overlay the last and first visible contours. Compare the change in diameter and rotation one frame either side of the seam.'],
    'portrait': ['Play the opening without the bed. Compare the first downbeat against a visible action and remove repeated gestures.'],
    'music': ['Mute the chorus and follow one recurring object. Switch between held shots and shorter beats where the phrase changes.'],
    'trailer': ['Test the order without the intertitle. Preserve the speaker and the reaction across a change in time.'],
    'narrative': ['Keep the question and answer intelligible across the bridge. Inspect the frame that establishes the new time or place.'],
    'tutorial': ['Show one complete interaction, including the state after the pointer leaves.'],
    'explainer': ['Compare the short cut with captions alone. Keep the spoken consequence visible long enough to read.'],
    'documentary': ['Compare the short version with the full statement. Check the first and last word against the caption range.'],
}

def prepare(kind, recall=True):
    preset, question, select, test = FORMATS[kind]
    return dict(format=kind, preset=preset, question=question, select=select,
                viewerTest=test, lessons=[], trials=TRIALS.get(kind, []) if recall else [])

def timeline(doc):
    if not isinstance(doc,dict):
        raise ValueError("Expected an edit object")
    fps = doc.get('fps')
    if type(fps) not in (int,float) or not 0 < fps <= 120 or not math.isfinite(fps):
        raise ValueError("Use a finite fps above zero through 120")
    shots = doc.get("shots")
    if not isinstance(shots,list) or not shots:
        raise ValueError("Provide at least one shot")
    cuts = [0]
    for i, shot in enumerate(shots):
        if not isinstance(shot,dict):
            raise ValueError(f"Shot {i} must be an object")
        start = shot.get("at",cuts[-1])
        if type(start) is not int or start != cuts[-1]:
            raise ValueError(f"Expected shot {i} at frame {cuts[-1]}")
        length = shot.get("frames")
        stop = shot.get("out")
        if "out" in shot and (type(stop) is not int or stop <= start):
            raise ValueError(f"Invalid exclusive out at shot {i}")
        if 'frames' not in shot and stop is not None:
            length = stop-start
        if type(length) is not int or length<=0 or ("out" in shot and start+length!=stop):
            raise ValueError(f"Check frame count at shot {i}")
        cuts.append(start+length)
    if 'frames' in doc and (type(doc['frames']) is not int or doc['frames']!=cuts[-1]):
        raise ValueError("The shot durations disagree with total frames")
    return fps,cuts

def inspect(book, plan=None, recall=True):
    """Errors are contradictions. Notes are questions for the editor."""
    if not isinstance(book,dict) or not isinstance(book.get('format'),str) or book['format'] not in FORMATS:
        raise ValueError('Select a format from '+', '.join(FORMATS))
    result = prepare(book['format'], recall)
    errors, notes = [], []
    def require(obj, fields, where):
        for field in fields.split():
            if not meaningful(obj.get(field)):
                errors.append(f"{where}.{field} needs a concrete decision")
    require(book,'request audience destination change payoff sound','brief')
    references = book.get('references')
    if not isinstance(references,list) or not references:
        errors.append('Describe a reference, supplied footage or a direct observation')
    else:
        for i,ref in enumerate(references):
            if not isinstance(ref,dict):
                errors.append(f'references[{i}] must be an object')
                continue
            require(ref,'source observation use reject',f'references[{i}]')
    # A brief can be reviewed before footage or timeline exists.
    if meaningful(book.get('change')) and book['change'].strip().casefold()==str(book.get('payoff')).strip().casefold():
        notes.append('The ending repeats the premise. Name the image that proves it.')
    if 'selects' in book and book['selects'] is None:
        errors.append('Source decisions must be an array when provided')
    if 'turn' in book and not meaningful(book['turn']):
        errors.append('Describe a specific turn or omit it')
    if 'beats' in book and not isinstance(book['beats'],list):
        errors.append('Beats must be a list')
    if plan is None:
        review_selects(book,None,None,errors,notes,meaningful)
        result.update(ok=not errors,stage='brief',errors=errors,notes=notes)
        return result
    fps,cuts = timeline(plan)
    beats = book.get('beats')
    if not isinstance(beats,list) or not beats:
        errors.append('Bind decisions to the plan with beats')
        beats=[]
    last = 0
    seen = {}
    labels = []
    boundaries = set(cuts)
    coverage = []
    if 'fps' in book and (type(book['fps']) not in (float,int) or book['fps']!=fps):
        errors.append('Treatment and edit use different frame rates')
    if 'frames' in book and (type(book['frames']) is not int or book['frames']!=cuts[-1]):
        errors.append('Treatment and edit use different durations')
    outcomes = {}
    reserved = set()
    turns = []
    for index,beat in enumerate(beats):
        where = f'beats[{index}]'
        if not isinstance(beat,dict):
            errors.append(where+' must be an object')
            continue
        require(beat,'picture change sound',where)
        if index:
            require(beat,'because',where)
        a,b = beat.get('at'),beat.get('out')
        if type(a) is not int or type(b) is not int or a!=last or b<=a or b>cuts[-1]:
            errors.append(f'{where} must start at {last} and end within the cut')
            continue
        if a not in boundaries:
            notes.append(f'{a} changes the beat inside a shot. Inspect the performance there.')
        coverage.append([a,b])
        if beat.get('turn') is True:
            turns.append(index)
        if 'id' in beat:
            label=beat['id']
            if not meaningful(label) or label in outcomes:
                errors.append(f'{where} needs a distinct beat id')
            else:
                outcomes[label] = index
        if 'answers' in beat:
            setup = beat['answers']
            if not meaningful(setup) or setup not in outcomes or outcomes[setup]>=index:
                errors.append(f'{where} must answer an earlier named beat')
            else:
                reserved.discard(setup)
        if beat.get('setup') is True:
            if not meaningful(beat.get('id')):
                errors.append(f'{where} needs an id for the setup')
            else:
                reserved.add(beat['id'])
        if 'traces' in beat:
            spans=beat['traces']
            if not isinstance(spans,list) or not spans:
                errors.append(f'{where} needs a visible cue to inspect')
            else:
                for span in spans:
                    if not isinstance(span,dict):
                        errors.append(f'{where} cue must be an object')
                        continue
                    require(span,'detail',where+'.traces')
                    start,stop=span.get('at'),span.get('out')
                    if type(start)!=int or type(stop)!=int or not a<=start<stop<=b:
                        errors.append(f'{where} cue must be visible inside the beat')
                        continue
                    if 'text' in span:
                        if not meaningful(span['text']):
                            errors.append(f'{where} needs readable copy')
                        elif len(span['text'].split())*fps/(stop-start)>4:
                            notes.append(f'{start} check reading time after subtracting entrances and exits.')
        if 'effect' in beat and not meaningful(beat.get('purpose')):
            notes.append(f'{a} try removing the effect. Which change becomes harder to see?')
        if index and str(beat.get('because','')).strip().casefold()==str(beat.get('picture','')).strip().casefold():
            notes.append(f'{a} describes the incoming image twice. What did the last shot make us want to see?')
        if 'claim' in beat and beat['claim'] is True and 'selects' in book and not beat.get('takes'):
            errors.append(f'{where} needs a take that demonstrates the claim')
        if 'hold' in beat and 'accent' in beat and type(beat['hold']) is int and type(beat['accent']) is int:
            if beat['accent']+beat['hold']>b:
                errors.append(f'{where} has insufficient time after the accent for its hold')
        last=b
        for flag in ('hero', 'quote', 'claim', 'setup', 'turn'):
            if flag in beat and type(beat[flag]) is not bool:
                errors.append(f'{where}.{flag} must be true or false')
        if 'variation' in beat and not meaningful(beat['variation']):
            errors.append(f'{where}.variation needs a specific difference')
        if 'hold' in beat:
            hold = beat['hold']
            if type(hold) is not int or not 0 < hold <= b-a:
                errors.append(f'{where}.hold must fit inside the beat')
        motif = beat.get('motif')
        if motif is not None:
            if not meaningful(motif):
                errors.append(where+'.motif needs a visible detail')
            else:
                key = ' '.join(motif.casefold().split())
                if key in seen and not meaningful(beat.get('variation')):
                    notes.append(f'{a} repeats {motif} from {seen[key]}. Describe the difference or trim the return.')
                seen[key]=a
        change = str(beat.get('change','')).strip().casefold()
        if change in labels:
            notes.append(f'{a} repeats an earlier outcome. Try the cut without it.')
        labels.append(change)
        if beat.get('claim') and not meaningful(beat.get('evidence')):
            errors.append(f'{where} needs evidence for the claim')
        if beat.get('quote') and not meaningful(beat.get('source')):
            errors.append(f'{where} needs the recording and in-point for the quote')
        if 'accent' in beat:
            accent=beat['accent']
            if type(accent) is not int or not a<=accent<b:
                errors.append(f'{where} accent falls outside the beat')
        if beat.get('hero') is True and (b-a)<.5*fps:
            notes.append(f'{a} gives the main reveal under half a second. Try a longer reaction.')
    for missing in sorted(reserved):
        notes.append(f'No later beat answers {missing}. Identify the intended open question or add its consequence.')
    if len(turns)>1:
        notes.append(f'Multiple turning points at beats {turns}. Decide which one earns the longest look.')
    result['unanswered'] = sorted(reserved)
    if last!=cuts[-1]:
        errors.append(f'Account for the ending through frame {cuts[-1]}')
    result['accents'] = [b['accent'] for b in beats if isinstance(b,dict) and type(b.get('accent')) is int]
    result['decisions'] = review_selects(book,plan,cuts,errors,notes,meaningful)
    if len(beats)==1:
        notes.append('Identify the change within this continuous beat on playback.')
    if len(beats)>1 and len(set(labels))==1:
        notes.append('All beats have the same stated effect. Which one earns the ending?')
    if not turns and str(book.get('change','')).strip().casefold() not in labels and not meaningful(book.get('turn')):
        notes.append('Name the decisive beat with turn or echo the brief change in one beat.')
    result.update(coverage=coverage,stage='cut',frames=cuts[-1],ok=not errors,errors=errors,notes=notes)
    return result

def bound_report(plan_path, doc):
    """Only opt in when the editor supplied a sibling treatment."""
    path = Path(plan_path).with_suffix('.direction.json')
    if not path.exists() and not path.is_symlink():
        return None
    if path.is_symlink() or not path.is_file():
        raise ValueError('Use a regular direction file inside the project')
    return inspect(read(path),doc,recall=False)

def main():
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--format',choices=sorted(FORMATS))
    parser.add_argument('--brief',type=Path)
    parser.add_argument('--plan',type=Path)
    parser.add_argument('--strict',action='store_true')
    args=parser.parse_args()
    try:
        if args.brief:
            if args.format:
                parser.error('Read format from the brief or choose --format alone')
            data=inspect(read(args.brief),read(args.plan) if args.plan else None)
            if args.plan and (args.plan.resolve().parent/'.picasso-video'/'context.sqlite').is_file():
                data['lessons']=context(project=args.plan.resolve().parent,preset=data['preset'])['lessons']
        elif args.format and not args.plan and not args.strict:
            data=prepare(args.format)
        else:
            parser.error('Choose --format NAME or --brief FILE [--plan FILE]')
        if args.plan and args.brief:
            data['binding'] = str(args.plan.with_suffix('.direction.json'))
            data['bound'] = args.brief.resolve()==args.plan.with_suffix('.direction.json').resolve()
        if args.strict and data.get('notes'):
            data['ok']=False
    except (ValueError,OSError,TypeError,OverflowError) as err:
        data=dict(ok=False,errors=[str(err)])
    print(json.dumps(data, allow_nan=False))
    return 0 if data.get('ok',True) else 1

if __name__=='__main__':
    raise SystemExit(main())
