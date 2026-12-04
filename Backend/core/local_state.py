"""Optional single-host supplemental state; no authoritative academic writes.
SQLite file must be in an operator-controlled private existing directory. No
network filesystem or shared deployment claim. Bounded retention and capacity.
"""
import sqlite3
import os
import stat
import time
from contextlib import contextmanager
from pathlib import Path
from django.conf import settings

MAX_MARKERS = 100_000
RETENTION_DAYS = 180


def configured():
    return bool(getattr(settings, 'configured', True) and getattr(settings, 'RC2D_LOCAL_STATE_PATH', ''))


@contextmanager
def connection():
    path = Path(settings.RC2D_LOCAL_STATE_PATH)
    if not path.is_absolute() or not path.parent.is_dir() or path.is_symlink() or path.suffix != '.sqlite3':
        raise ValueError('Local state requires a private absolute SQLite path.')
    root=Path(__file__).resolve().parents[2]
    resolved=path.resolve()
    if resolved==root or root in resolved.parents:
        raise ValueError('Local state must be outside the application source.')
    if os.name!='nt' and stat.S_IMODE(path.parent.stat().st_mode)&0o077:
        raise ValueError('Local state directory must be private.')
    if not path.exists():
        try:
            fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
        except FileExistsError:pass
    if not path.is_file() or path.is_symlink() or (os.name!='nt' and stat.S_IMODE(path.stat().st_mode)&0o077):
        raise ValueError('Local state file must be private.')
    db = sqlite3.connect(str(path), timeout=2)
    try:
        db.execute('PRAGMA busy_timeout=2000')
        db.execute('CREATE TABLE IF NOT EXISTS topic_read (uid INTEGER NOT NULL, oid INTEGER NOT NULL, topic INTEGER NOT NULL, seen INTEGER NOT NULL, updated INTEGER NOT NULL, PRIMARY KEY(uid,oid,topic))')
        db.execute('CREATE TABLE IF NOT EXISTS security_daily (day INTEGER NOT NULL, event TEXT NOT NULL, count INTEGER NOT NULL, PRIMARY KEY(day,event))')
        db.execute('CREATE TABLE IF NOT EXISTS security_hourly (hour INTEGER NOT NULL,event TEXT NOT NULL,count INTEGER NOT NULL,PRIMARY KEY(hour,event))')
        yield db
        db.commit()
    finally:
        db.close()


def save_read(uid, oid, topic, seen, now=None):
    now = int(time.time() if now is None else now)
    with connection() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('DELETE FROM topic_read WHERE updated < ?', (now-RETENTION_DAYS*86400,))
        if not db.execute('SELECT 1 FROM topic_read WHERE uid=? AND oid=? AND topic=?',(uid,oid,topic)).fetchone() and db.execute('SELECT COUNT(*) FROM topic_read').fetchone()[0]>=MAX_MARKERS:
            raise ValueError('Discussion marker capacity reached.')
        db.execute('INSERT INTO topic_read VALUES (?,?,?,?,?) ON CONFLICT(uid,oid,topic) DO UPDATE SET seen=MAX(seen,excluded.seen),updated=excluded.updated',(uid,oid,topic,seen,now))


def read_markers(uid, oid, topics):
    if not topics:return {}
    if len(topics)>50:raise ValueError('Too many topic markers.')
    with connection() as db:
        return dict(db.execute('SELECT topic,seen FROM topic_read WHERE uid=? AND oid=? AND updated>=? AND topic IN ('+','.join('?' for _ in topics)+')',(uid,oid,int(time.time())-RETENTION_DAYS*86400,*topics)))


def record_event(event, now=None):
    from core.security_events import EVENTS
    if event not in EVENTS:raise ValueError('Unknown security event.')
    stamp=int(time.time() if now is None else now)
    day=stamp//86400;hour=stamp//3600
    with connection() as db:
        db.execute('DELETE FROM security_hourly WHERE hour<?',(hour-167,))
        db.execute('INSERT INTO security_hourly VALUES (?,?,1) ON CONFLICT(hour,event) DO UPDATE SET count=count+1',(hour,event))
        db.execute('DELETE FROM security_daily WHERE day<?',(day-89,))
        db.execute('INSERT INTO security_daily VALUES (?,?,1) ON CONFLICT(day,event) DO UPDATE SET count=count+1',(day,event))


def event_history(now=None):
    day=int(time.time() if now is None else now)//86400
    with connection() as db:
        rows=db.execute('SELECT day,event,count FROM security_daily WHERE day BETWEEN ? AND ? ORDER BY day DESC,event',(day-89,day)).fetchall()
    from datetime import datetime,timezone
    return [{'date':datetime.fromtimestamp(d*86400,timezone.utc).date().isoformat(),'event':e,'count':n} for d,e,n in rows]


def hourly_history(now=None):
    """Last seven UTC days, newest first, aggregated event categories only."""
    hour=int(time.time() if now is None else now)//3600
    from datetime import datetime,timezone
    with connection() as db:
        rows=db.execute('SELECT hour,event,count FROM security_hourly WHERE hour BETWEEN ? AND ? ORDER BY hour DESC,event',(hour-167,hour)).fetchall()
    return [{'hour':datetime.fromtimestamp(h*3600,timezone.utc).isoformat(),'event':e,'count':n} for h,e,n in rows]
