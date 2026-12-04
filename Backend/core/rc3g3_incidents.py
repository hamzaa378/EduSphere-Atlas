"""Bounded local review queue for aggregate security signals, not confirmed attacks."""
from uuid import uuid4, UUID
from time import time

THRESHOLDS={'auth_limited':50,'shared_auth_unavailable':1,'mfa_rejected':10,'upload_rejected':20,'authorization_denied':100}
MAX_CASES=500
RETENTION=90*86400


def initialize(db):
    db.execute('''CREATE TABLE IF NOT EXISTS security_review (
        id TEXT PRIMARY KEY, hour INTEGER NOT NULL, event TEXT NOT NULL,
        peak INTEGER NOT NULL, state TEXT NOT NULL CHECK(state IN ('OPEN','ACKNOWLEDGED','CLOSED')),
        updated INTEGER NOT NULL, UNIQUE(hour,event))''')


def refresh(db, now):
    initialize(db)
    db.execute("DELETE FROM security_review WHERE state='CLOSED' AND updated<?",(now-RETENTION,))
    for event,threshold in THRESHOLDS.items():
        rows=db.execute('SELECT hour,count FROM security_hourly WHERE event=? AND hour BETWEEN ? AND ? AND count>=?',(event,now//3600-167,now//3600,threshold)).fetchall()
        for hour,count in rows:
            old=db.execute('SELECT id,peak FROM security_review WHERE hour=? AND event=?',(hour,event)).fetchone()
            if old:
                if count>old[1]:db.execute('UPDATE security_review SET peak=?,updated=? WHERE id=?',(count,now,old[0]))
            elif db.execute('SELECT COUNT(*) FROM security_review').fetchone()[0]<MAX_CASES:
                db.execute('INSERT INTO security_review VALUES (?,?,?,?,?,?)',(str(uuid4()),hour,event,count,'OPEN',now))


def summary(db):
    initialize(db)
    rows=db.execute('SELECT id,hour,event,peak,state FROM security_review ORDER BY hour DESC,id LIMIT 100').fetchall()
    counts=dict(db.execute('SELECT state,COUNT(*) FROM security_review GROUP BY state'))
    return {'counts':{k:counts.get(k,0) for k in ('OPEN','ACKNOWLEDGED','CLOSED')},'items':[dict(zip(('id','hour_utc_epoch','event','peak_count','state'),r)) for r in rows], 'capacity_reached':sum(counts.values())>=MAX_CASES,'truncated':sum(counts.values())>100,'note':'Aggregate signals only, not verified incidents. Single-host operator review.'}


def transition(db, case_id, action, now):
    if type(case_id) is not str or str(UUID(case_id))!=case_id or action not in ('acknowledge','close'):
        raise ValueError('Invalid review transition.')
    before,after={'acknowledge':('OPEN','ACKNOWLEDGED'),'close':('ACKNOWLEDGED','CLOSED')}[action]
    if db.execute('UPDATE security_review SET state=?,updated=? WHERE id=? AND state=?',(after,now,case_id,before)).rowcount!=1:
        raise ValueError('Review case missing or state changed.')


def stored_summary():
    from .local_state import connection
    with connection() as db:
        # Read-only dashboard: do not create or refresh review cases on GET.
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='security_review'").fetchone():return {'status':'not_initialized'}
        return {'status':'available',**summary(db)}
