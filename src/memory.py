"""Explicit editorial notes shared across local projects on this machine."""
import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

def context(root=None, preset=None, notes=None, *, project=None):
    home = Path(os.environ.get('PICASSO_VIDEO_HOME', Path.home()/'.picasso-video'))
    home.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(home/'library.sqlite', timeout=12)) as db, db:
        db.execute('CREATE TABLE IF NOT EXISTS projects(path TEXT PRIMARY KEY, preset TEXT)')
        db.execute('CREATE TABLE IF NOT EXISTS notes(project TEXT, preset TEXT, kind TEXT, note TEXT, UNIQUE(project,preset,kind,note))')
        if root:
            db.execute('INSERT OR REPLACE INTO projects VALUES(?,?)',(str(root),preset))
            for kind,note in (notes or {}).items():
                if note and note.strip():
                    db.execute('INSERT OR IGNORE INTO notes VALUES(?,?,?,?)',(str(root),preset,kind,note.strip()))
        query = ('SELECT project,preset,kind,note FROM notes '
                 'ORDER BY kind=? DESC,preset=? DESC,rowid DESC')
        if project is not None:
            rows = db.execute('SELECT project,preset,kind,note FROM notes WHERE project=? '
                              'ORDER BY kind=? DESC,rowid DESC LIMIT 10',
                              (str(Path(project).resolve()),'user')).fetchall()
        else:
            rows = db.execute(query,('user',preset)).fetchall()
        if preset:
            # Prioritize one explicit preference, then genre-specific evidence.
            priority = [r for r in rows if r[2]=='user'][:1]
            relevant = [r for r in rows if r[1]==preset and r not in priority]
            rows = priority + relevant + [r for r in rows if r[1]!=preset and r not in priority]
        return dict(projects=([str(Path(project).resolve())] if project is not None else
                              [r[0] for r in db.execute('SELECT path FROM projects ORDER BY rowid DESC')]),
                    lessons=[dict(project=Path(p).name,preset=s,kind=k,note=n) for p,s,k,n in rows])

def startup():
    import sys
    from briefing import briefing
    from session import run
    import contextlib, io
    brief = briefing(sys.argv[1] if len(sys.argv)>1 else None)
    # An explicit plan scopes both recall and refresh. Bare start retains batch refresh.
    projects = ([str(Path(sys.argv[1]).resolve().parent)] if len(sys.argv)>1 else context()['projects'])
    results=[]
    for path in projects:
        project = Path(path)
        state = project/'.picasso-video'
        if state.is_symlink() or project.is_symlink() or not (state/'context.sqlite').is_file():
            continue
        try:
            log = io.StringIO()
            with contextlib.redirect_stderr(log):
                info = run(['warm','--project',path,'--sources-only'])
            results.append(dict(project=path,hit=info['cacheHit'],revision=info['revision']))
        except (Exception,SystemExit) as error:
            detail = log.getvalue().strip().splitlines()
            results.append(dict(project=path,error=detail[-1] if detail else str(error)))
    print(json.dumps(dict(warmed=results,**brief)))

if __name__=='__main__':
    try:
        startup()
    except (OSError,ValueError,sqlite3.Error) as error:
        print(json.dumps(dict(ok=False,alerts=[str(error)],lessons=[],warmed=[])))
