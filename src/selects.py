"""Check the editor's source decisions and map decisions to timeline shots."""
from collections import defaultdict
from bisect import bisect_right

def review_selects(book,plan,cuts,errors,notes,valid):
    selects = book.get('selects')
    if selects is None:
        return []
    if not isinstance(selects,list) or not selects:
        errors.append('Use a nonempty list of auditioned takes')
        return []
    keys = {}
    for i,item in enumerate(selects):
        if not isinstance(item,dict):
            errors.append(f'selects[{i}] must be an object')
            continue
        key = item.get('id')
        if not valid(key) or key in keys:
            errors.append(f'Use a unique take id at selects[{i}]')
            continue
        keys[key]=item
        for field in ('source','moment','reason'):
            if not valid(item.get(field)):
                errors.append(f'{key} needs {field}')
        if 'range' in item:
            pair=item['range']
            if (not isinstance(pair,list) or len(pair)!=2 or
                any(type(t) not in (int,float) for t in pair) or not 0<=pair[0]<pair[1]<float('inf')):
                errors.append(f'{key} needs increasing source seconds in range')
        if item.get('rights') not in ('owned','licensed','review','unknown'):
            errors.append(f'{key} needs a rights status')
        if item.get('choice') not in ('use','reserve','reject'):
            errors.append(f'{key} needs a decision')
    if plan is None:
        return []
    decisions = []
    chosen = set()
    credited = set()
    gestures = defaultdict(list)
    linked = {}
    for i, beat in enumerate(book.get('beats') or []):
        if not isinstance(beat,dict):
            continue
        start, stop = beat.get('at'),beat.get('out')
        if type(start)!=int or type(stop)!=int or not 0<=start<stop<=cuts[-1]:
            continue
        first = bisect_right(cuts,start)-1
        last = bisect_right(cuts,stop-1)-1
        takes = beat.get('takes')
        if not isinstance(takes,list) or not takes or not all(valid(k) for k in takes):
            errors.append(f'Beat {i} needs take ids')
            continue
        if len(set(takes))!=len(takes):
            errors.append(f'Frame {start} lists a take twice')
        for key in takes:
            if key not in keys or keys[key].get('choice')!='use':
                errors.append(f'Frame {start} binds unavailable take {key}')
                continue
            chosen.add(key)
            # Only check explicit ids. A beat can cover multiple shots or a composite.
            linked.setdefault(key,[]).append((first,last))
            if keys[key].get('rights') in ('review','unknown') and key not in credited:
                credited.add(key)
                notes.append(f'{key} at {start} requires rights review before publication.')
            if keys[key].get('rights')=='licensed' and not valid(keys[key].get('license')):
                notes.append(f'{key} needs the applicable license record before release.')
            gesture = keys[key].get('gesture')
            if valid(gesture):
                gestures[gesture.casefold().strip()].append(start)
        decisions.append(dict(at=start,out=stop,firstShot=first,lastShot=last,
                              takes=takes,change=beat.get('change'),because=beat.get('because')))
    for index,shot in enumerate(plan['shots']):
        if 'take' not in shot:
            continue
        key=shot['take']
        if not valid(key) or not any(a<=index<=b for a,b in linked.get(key,[])):
            errors.append(f'Shot {index} has no matching beat for its take')
            continue
        item = keys[key]
        if 'reel' in item and item['reel']!=shot.get('reel'):
            errors.append(f'Shot {index} uses a different reel for {key}')
        limits = item.get('range')
        if isinstance(limits,list) and len(limits)==2 and all(type(t) in (int,float) for t in limits):
            knots=shot.get('seconds')
            if not isinstance(knots,list) or not knots or any(
                    type(t) not in (int,float) or not limits[0]<=t<limits[1] for t in knots):
                errors.append(f'Shot {index} needs source times within {key}')
    for key,item in keys.items():
        if item.get('choice')=='use' and key not in chosen:
            errors.append(f'No beat uses selected take {key}')
    for gesture,entries in gestures.items():
        if len(entries)>=3:
            notes.append(f'{gesture} returns at frames {entries}. Check the strongest two without the rest.')
    return decisions
