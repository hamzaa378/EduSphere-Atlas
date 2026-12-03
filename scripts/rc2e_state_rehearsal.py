"""Copy a private supplemental SQLite store and rehearse restore into a NEW file.
Never restores Oracle or replaces live state; no raw content is printed.
"""
import argparse,hashlib,json,os,sqlite3,stat,time
from contextlib import closing
from pathlib import Path


def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def snapshot(source,dest):
    source=Path(source);dest=Path(dest)
    if not source.is_absolute() or not dest.is_absolute() or not source.is_file() or source.is_symlink() or source.resolve()==dest.resolve() or not dest.parent.is_dir() or dest.exists():raise ValueError('Use distinct absolute source and fresh private destination paths.')
    if os.name!='nt' and (stat.S_IMODE(source.stat().st_mode)&0o077 or stat.S_IMODE(dest.parent.stat().st_mode)&0o077):raise ValueError('Private source and destination directory required.')
    if source.stat().st_size>256*1024*1024:raise ValueError('Store exceeds rehearsal bound.')
    root=Path(__file__).resolve().parents[1]
    if root in source.resolve().parents or root in dest.resolve().parents:raise ValueError('Use private locations outside the application.')
    deadline=time.monotonic()+60
    def progress(status,remaining,total):
        if time.monotonic()>deadline:raise TimeoutError('State snapshot deadline exceeded.')
    fd=os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
    try:
        src=sqlite3.connect(source.as_uri()+'?mode=ro',uri=True,timeout=2);out=sqlite3.connect(str(dest),timeout=2)
        try:
            src.backup(out,pages=128,sleep=.05,progress=progress)
            if out.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:raise ValueError('Copied state failed integrity check.')
        finally:src.close();out.close()
    except Exception:
        dest.unlink(missing_ok=True);raise
    return {'sha256':digest(dest),'bytes':dest.stat().st_size}


def rehearse(source,backup,restored):
    a=snapshot(source,backup);b=snapshot(backup,restored)
    # Compare logical state through SQLite read-only SQL rather than requiring identical page headers.
    def fingerprint(path):
        with closing(sqlite3.connect(Path(path).as_uri()+'?mode=ro',uri=True)) as db:
            h=hashlib.sha256()
            for line in db.iterdump():h.update(line.encode('utf-8'));h.update(b'\n')
            return h.hexdigest()
    if fingerprint(backup)!=fingerprint(restored):raise ValueError('Restored logical state differs.')
    return {'status':'PASS_LOCAL_STATE_REHEARSAL','backup':a,'restored':b,'logical_state_matches':True,'oracle_restore':'NOT_RUN'}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',type=Path,required=True);p.add_argument('--backup',type=Path,required=True);p.add_argument('--restored',type=Path,required=True);p.add_argument('--confirm-private-copy',action='store_true');a=p.parse_args()
    if not a.confirm_private_copy:p.error('Confirm private backup and restore rehearsal destination.')
    print(json.dumps(rehearse(a.source,a.backup,a.restored),indent=2))
