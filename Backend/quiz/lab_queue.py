"""Opt-in single-host practice queue. Never writes official grades or attempts.
A claim is not replayed after an uncertain execution. Expiration fences late
results, but does not itself terminate a surviving container; the existing
judge timeout and operator container cleanup remain necessary.
"""
import hashlib
import json
import os
import sqlite3
import stat
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID, uuid4

from django.conf import settings
from core.exceptions import BusinessRuleError, ValidationError, NotFoundError
from quiz.coding_judge import LANGUAGES, run_custom_code, select_scratch_runtime
from quiz.rc3c_source_validation import strict_unpack as unpack

MAX_RECORDS = 200
MAX_ACTIVE_ACCOUNT = 4
MAX_ACCOUNT_RECORDS = 25
MAX_RUNNING = 2
QUEUE_SECONDS = 900
LEASE_SECONDS = 180
RETENTION_SECONDS = 86400
TERMINAL = ('COMPLETED', 'FAILED', 'CANCELLED', 'EXPIRED')


def enabled():
    return bool(getattr(settings, 'RC3C_LAB_QUEUE_ENABLED', False))


def uuid_text(value):
    try:
        if not isinstance(value, str) or str(UUID(value)) != value:
            raise ValueError()
        return value
    except (TypeError, ValueError, AttributeError):
        raise ValidationError('Invalid request identifier.') from None


@contextmanager
def connection():
    if not enabled():
        raise BusinessRuleError('Practice queue is disabled.')
    path = Path(getattr(settings, 'RC3C_LAB_QUEUE_PATH', ''))
    root = Path(__file__).resolve().parents[2]
    if (not path.is_absolute() or path.suffix != '.sqlite3' or not path.parent.is_dir()
            or path.is_symlink() or root in path.resolve().parents):
        raise BusinessRuleError('Practice queue storage is unavailable.')
    if os.name != 'nt' and stat.S_IMODE(path.parent.stat().st_mode) & 0o077:
        raise BusinessRuleError('Practice queue requires a private directory.')
    try:
        if not path.exists():
            try:
                fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(fd)
            except FileExistsError:
                pass
        if not path.is_file() or path.is_symlink() or (os.name != 'nt' and stat.S_IMODE(path.stat().st_mode) & 0o077):
            raise OSError('Invalid private file')
        db = sqlite3.connect(str(path), timeout=3)
        db.row_factory = sqlite3.Row
        try:
            db.execute('PRAGMA busy_timeout=3000')
            db.execute('PRAGMA secure_delete=ON')
            db.execute('''CREATE TABLE IF NOT EXISTS lab_job (
                id TEXT PRIMARY KEY, uid INTEGER NOT NULL, sid TEXT NOT NULL,
                role TEXT NOT NULL, request_id TEXT NOT NULL, fingerprint TEXT NOT NULL,
                language TEXT NOT NULL, payload TEXT, state TEXT NOT NULL CHECK(state IN
                ('QUEUED','RUNNING','COMPLETED','FAILED','CANCELLED','EXPIRED')),
                created INTEGER NOT NULL, updated INTEGER NOT NULL, lease TEXT, expires INTEGER,
                result TEXT, reason TEXT, UNIQUE(uid,sid,request_id))''')
            db.execute('BEGIN IMMEDIATE')
            yield db
            db.commit()
        finally:
            db.close()
    except (OSError, sqlite3.Error):
        raise BusinessRuleError('Practice queue storage is unavailable.') from None


def cleanup(db, now):
    db.execute("UPDATE lab_job SET state='EXPIRED',payload=NULL,reason='queue_expired',updated=? WHERE state='QUEUED' AND created<=?", (now, now-QUEUE_SECONDS))
    db.execute("UPDATE lab_job SET state='FAILED',payload=NULL,lease=NULL,expires=NULL,reason='execution_uncertain',updated=? WHERE state='RUNNING' AND expires<=?", (now, now))
    db.execute("DELETE FROM lab_job WHERE state NOT IN ('QUEUED','RUNNING') AND updated<=?", (now-RETENTION_SECONDS,))


def normalize(data):
    if not isinstance(data, dict) or set(data) != {'request_id','language','code','input'}:
        raise ValidationError('Provide request_id, language, code and input only.')
    request_id = uuid_text(data['request_id'])
    language, code, stdin = (data[k] for k in ('language','code','input'))
    try:
        if type(language) is not str or language not in LANGUAGES or type(stdin) is not str or len(stdin.encode('utf-8')) > 4096:
            raise ValueError()
        unpack(language, code)
        payload = json.dumps({'language':language,'code':code,'input':stdin}, ensure_ascii=False, separators=(',',':'))
        digest = hashlib.sha256(payload.encode('utf-8')).hexdigest()
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise ValidationError('Invalid or oversized practice source or input.') from None
    return request_id, language, payload, digest


def _public(row, detail=False):
    result = {k:row[k] for k in ('id','language','state','created','updated','reason')}
    if detail:
        result['result'] = json.loads(row['result']) if row['result'] else None
    return result


def submit(uid, sid, role, data):
    sid = uuid_text(sid)
    if role not in ('STUDENT','INSTRUCTOR'):
        raise ValidationError('Practice queue requires an academic account.')
    request_id, language, payload, digest = normalize(data)
    now = int(time.time())
    with connection() as db:
        cleanup(db, now)
        old = db.execute('SELECT * FROM lab_job WHERE uid=? AND sid=? AND request_id=?', (uid,sid,request_id)).fetchone()
        if old:
            if old['fingerprint'] != digest or old['role'] != role:
                raise BusinessRuleError('Request identifier already belongs to another practice payload.')
            return _public(old)
        if db.execute('SELECT COUNT(*) FROM lab_job').fetchone()[0] >= MAX_RECORDS:
            raise BusinessRuleError('Practice queue storage capacity reached.')
        if db.execute('SELECT COUNT(*) FROM lab_job WHERE uid=?',(uid,)).fetchone()[0]>=MAX_ACCOUNT_RECORDS:
            raise BusinessRuleError('Practice history quota reached; wait for older records to expire.')
        if db.execute("SELECT COUNT(*) FROM lab_job WHERE uid=? AND state IN ('QUEUED','RUNNING')", (uid,)).fetchone()[0] >= MAX_ACTIVE_ACCOUNT:
            raise BusinessRuleError('Too many active practice jobs.')
        jid = str(uuid4())
        db.execute('INSERT INTO lab_job(id,uid,sid,role,request_id,fingerprint,language,payload,state,created,updated) VALUES(?,?,?,?,?,?,?,?,?,?,?)', (jid,uid,sid,role,request_id,digest,language,payload,'QUEUED',now,now))
        return _public(db.execute('SELECT * FROM lab_job WHERE id=?',(jid,)).fetchone())


def listing(uid, sid, role):
    with connection() as db:
        cleanup(db, int(time.time()))
        rows = db.execute('SELECT id,language,state,created,updated,reason FROM lab_job WHERE uid=? AND sid=? AND role=? ORDER BY created DESC,id DESC LIMIT 25', (uid,uuid_text(sid),role)).fetchall()
        return [_public(row) for row in rows]


def detail(uid, sid, role, jid, cancel=False):
    with connection() as db:
        now = int(time.time())
        cleanup(db,now)
        scope = (uuid_text(jid),uid,uuid_text(sid),role)
        query = 'SELECT * FROM lab_job WHERE id=? AND uid=? AND sid=? AND role=?'
        row = db.execute(query,scope).fetchone()
        if not row:
            raise NotFoundError('Practice job not found.')
        if cancel:
            if row['state'] not in ('QUEUED','CANCELLED'):
                raise BusinessRuleError('Only queued practice jobs can be cancelled.')
            db.execute("UPDATE lab_job SET state='CANCELLED',payload=NULL,updated=?,reason='cancelled' WHERE id=? AND uid=? AND sid=? AND role=? AND state='QUEUED'",(now,*scope))
            row=db.execute(query,scope).fetchone()
        return _public(row,detail=True)


def claim():
    now = int(time.time())
    with connection() as db:
        cleanup(db,now)
        if db.execute("SELECT COUNT(*) FROM lab_job WHERE state='RUNNING'").fetchone()[0]>=MAX_RUNNING:
            return None
        row=db.execute("SELECT * FROM lab_job WHERE state='QUEUED' ORDER BY created,id LIMIT 1").fetchone()
        if not row:return None
        token=str(uuid4())
        db.execute("UPDATE lab_job SET state='RUNNING',lease=?,expires=?,updated=?,payload=NULL WHERE id=? AND state='QUEUED'",(token,now+LEASE_SECONDS,now,row['id']))
        # Clear persistent source at claim. An interrupted execution is not replayed.
        return {**dict(row),'lease':token}


def claim_current(job):
    now=int(time.time())
    with connection() as db:
        cleanup(db,now)
        return db.execute("SELECT 1 FROM lab_job WHERE id=? AND state='RUNNING' AND lease=? AND expires>?",(job['id'],job['lease'],now)).fetchone() is not None


def finish(job, result=None, reason=None):
    now=int(time.time())
    with connection() as db:
        cleanup(db,now)
        return db.execute("UPDATE lab_job SET state=?,result=?,reason=?,lease=NULL,expires=NULL,updated=? WHERE id=? AND state='RUNNING' AND lease=? AND expires>?",('COMPLETED' if result is not None else 'FAILED',result,reason,now,job['id'],job['lease'],now)).rowcount==1


def authorized(job):
    from accounts.repository import get_user_by_id, get_student_id_by_user_id, get_instructor_id_by_user_id
    from accounts.auth_sessions import session_is_active
    from accounts.oracle_identity import oracle_identity
    from database.connection import close_thread_connection
    try:
        user=get_user_by_id(job['uid'])
        if not user or user['account_status']!='ACTIVE' or user['role']!=job['role'] or oracle_identity(user['user_id'])!=job['uid']:
            return False
        lookup={'STUDENT':get_student_id_by_user_id,'INSTRUCTOR':get_instructor_id_by_user_id}.get(job['role'])
        return bool(lookup and oracle_identity(lookup(job['uid'])) and session_is_active(job['uid'],job['sid']))
    finally:
        close_thread_connection()


def safe_result(report):
    if not isinstance(report,dict) or report.get('status') not in ('success','compile_error','runtime_error','time_limit','output_limit','execution_error'):
        raise ValueError('Unexpected result')
    stdout,stderr,code=report.get('stdout'),report.get('stderr'),report.get('exit_code')
    if type(stdout) is not str or type(stderr) is not str or len(stdout.encode('utf-8'))>131072 or len(stderr.encode('utf-8'))>16384 or (code is not None and (type(code) is not int or abs(code)>2**31)):
        raise ValueError('Unexpected result')
    encoded=json.dumps({'status':report['status'],'stdout':stdout,'stderr':stderr,'exit_code':code},ensure_ascii=False,separators=(',',':'))
    if len(encoded.encode('utf-8'))>196608:raise ValueError('Result size')
    return encoded


def work_one():
    job=claim()
    if job is None:return False
    result=None;reason='judge_unavailable'
    try:
        if not authorized(job):reason='authorization_expired'
        elif not claim_current(job):reason='execution_uncertain'
        else:
            payload=json.loads(job['payload'])
            _,language,_,digest=normalize({'request_id':job['request_id'],**payload})
            if language!=job['language'] or digest!=job['fingerprint']:
                raise ValueError('Practice payload integrity mismatch')
            # Never accept an image, command, debug trace or DS profile here.
            report=run_custom_code(payload['language'],payload['code'],payload['input'],runtime_profile='standard')
            if authorized(job):result=safe_result(report);reason=None
            else:reason='authorization_expired'
    except Exception:
        # No source, credentials, paths or exception messages in the queue record.
        result=None
    finish(job,result,reason)
    return True


def maintenance():
    """Expire stale claims without replay; no source, session or account data returned."""
    with connection() as db:
        now=int(time.time())
        cleanup(db,now)
        counts=dict(db.execute('SELECT state,COUNT(*) FROM lab_job GROUP BY state'))
        return {'counts':{state:counts.get(state,0) for state in ('QUEUED','RUNNING',*TERMINAL)},'uncertain':db.execute("SELECT COUNT(*) FROM lab_job WHERE reason='execution_uncertain'").fetchone()[0],'note':'No uncertain execution replayed; inspect surviving containers separately.'}
