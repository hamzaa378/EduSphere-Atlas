"""Assigned formative reviews of public discussion topics, not official assessment.
Optional single-host SQLite state. Oracle remains authoritative for course scope.
No access to private submissions, attachments or marks. No anonymous review.
"""
import sqlite3
import time
from contextlib import contextmanager
from core import local_state
from django.conf import settings
from core.exceptions import BusinessRuleError, NotFoundError, PermissionDeniedError, ValidationError
from database.query import fetch_all, fetch_one
from database.schema import object_name as t
from learning.services import positive
from .services import offering_access

def enabled():return bool(getattr(settings,'RC2E_ASSIGNED_REVIEWS_ENABLED',False) and local_state.configured())

MAX_COURSE=500
MAX_TOTAL=10000
PAGE=25

@contextmanager
def store(write=False):
    if not enabled():
        raise BusinessRuleError('Assigned peer reviews are disabled.')
    try:
        with local_state.connection() as db:
            db.row_factory=sqlite3.Row
            db.execute('''CREATE TABLE IF NOT EXISTS peer_review_v1 (
                id INTEGER PRIMARY KEY AUTOINCREMENT, oid INTEGER NOT NULL, topic INTEGER NOT NULL,
                author INTEGER NOT NULL, reviewer INTEGER NOT NULL, assigned_by INTEGER NOT NULL,
                instructions TEXT NOT NULL, feedback TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL CHECK(status IN ('ASSIGNED','SUBMITTED','CANCELLED')),
                created INTEGER NOT NULL, updated INTEGER NOT NULL,
                UNIQUE(oid,topic,reviewer), CHECK(author<>reviewer))''')
            if write:db.execute('BEGIN IMMEDIATE')
            yield db
    except (sqlite3.Error,OSError,ValueError):
        raise BusinessRuleError('Assigned peer-review store unavailable.') from None


def text(value,label,limit):
    if not isinstance(value,str) or not value.strip() or len(value.encode('utf-8',errors='surrogatepass'))>limit or any(0xd800<=ord(c)<=0xdfff for c in value) or any(ord(c)<32 and c not in '\n\r\t' for c in value):
        raise ValidationError(f'{label} must be nonempty text within {limit} UTF-8 bytes.')
    return value.strip()


def active_students(oid,ids):
    ids=sorted(set(ids))
    if not ids:return set()
    rows=fetch_all(f'''SELECT DISTINCT e.STUDENT_ID FROM {t('ENROLLMENT')} e
      JOIN {t('STUDENT')} s ON s.STUDENT_ID=e.STUDENT_ID JOIN {t('LMS_USER')} u ON u.USER_ID=s.USER_ID
      WHERE e.OFFERING_ID=? AND e.ENROLLMENT_STATUS='ENROLLED' AND u.ROLE='STUDENT'
      AND u.ACCOUNT_STATUS='ACTIVE' AND s.STUDENT_STATUS='ACTIVE' AND e.STUDENT_ID IN ({','.join('?' for _ in ids)})''',(oid,*ids))
    return {int(r['student_id']) for r in rows}


def topics(oid,ids):
    ids=sorted(set(ids))
    if not ids:return {}
    rows=fetch_all(f'''SELECT p.POST_ID,p.TITLE,p.BODY,p.POST_STATUS,s.STUDENT_ID FROM {t('EDU15_POST')} p
      JOIN {t('LMS_USER')} u ON u.USER_ID=p.AUTHOR_USER_ID JOIN {t('STUDENT')} s ON s.USER_ID=u.USER_ID
      WHERE p.OFFERING_ID=? AND p.PARENT_POST_ID IS NULL AND p.POST_KIND='DISCUSSION'
      AND u.ROLE='STUDENT' AND p.POST_ID IN ({','.join('?' for _ in ids)})''',(oid,*ids))
    return {int(r['post_id']):r for r in rows if r['student_id'] is not None}


def access(user,oid,write=False,instructor=False):
    if user.role not in ('STUDENT','INSTRUCTOR') or instructor and user.role!='INSTRUCTOR':
        raise PermissionDeniedError('Assigned course instructor or student required.')
    oid=positive(oid,'offering_id')
    offering_access(user,oid,write=write,instructor=instructor)
    return oid


def eligible(oid,row,*,write=False):
    topic=topics(oid,[row['topic']]).get(row['topic'])
    if not topic or int(topic['student_id'])!=row['author']:
        raise NotFoundError('Review topic unavailable.')
    if write and (topic['post_status']!='OPEN' or active_students(oid,[row['author'],row['reviewer']])!={row['author'],row['reviewer']}):
        raise BusinessRuleError('Review requires an open topic and two active enrolled students.')
    return topic


def assign(user,oid,data):
    oid=access(user,oid,True,True)
    if not isinstance(data,dict) or set(data)!={'topic_id','reviewer_student_id','instructions'}:raise ValidationError('Invalid review assignment fields.')
    tid=positive(data['topic_id'],'topic_id');reviewer=positive(data['reviewer_student_id'],'reviewer_student_id')
    instructions=text(data['instructions'],'Instructions',2000)
    topic=topics(oid,[tid]).get(tid)
    if not topic:raise NotFoundError('Student discussion topic unavailable.')
    author=int(topic['student_id'])
    if author==reviewer:raise ValidationError('Self-review is not permitted.')
    eligible(oid,{'topic':tid,'author':author,'reviewer':reviewer},write=True)
    with store(True) as db:
        if db.execute('SELECT COUNT(*) FROM peer_review_v1 WHERE oid=?',(oid,)).fetchone()[0]>=MAX_COURSE or db.execute('SELECT COUNT(*) FROM peer_review_v1').fetchone()[0]>=MAX_TOTAL:raise BusinessRuleError('Peer-review capacity reached; operator archival required.')
        if db.execute('SELECT 1 FROM peer_review_v1 WHERE oid=? AND topic=? AND reviewer=?',(oid,tid,reviewer)).fetchone():raise BusinessRuleError('This reviewer already has a record for the topic.')
        now=int(time.time());cur=db.execute('INSERT INTO peer_review_v1(oid,topic,author,reviewer,assigned_by,instructions,status,created,updated) VALUES(?,?,?,?,?,?,\'ASSIGNED\',?,?)',(oid,tid,author,reviewer,int(user.user_id),instructions,now,now))
        return {'review_id':cur.lastrowid,'status':'ASSIGNED'}


def page(user,oid,before=None):
    oid=access(user,oid)
    if not enabled():return {'enabled':False,'items':[],'next_before':None}
    sql='SELECT * FROM peer_review_v1 WHERE oid=?';args=[oid]
    if user.role=='STUDENT':
        sid=positive(user.student_id,'student_id');sql+=' AND (reviewer=? OR (author=? AND status=\'SUBMITTED\'))';args.extend([sid,sid])
    if before is not None:sql+=' AND id<?';args.append(positive(before,'before'))
    with store() as db:rows=[dict(r) for r in db.execute(sql+' ORDER BY id DESC LIMIT ?',(*args,PAGE+1))]
    candidates=rows[:PAGE];known=topics(oid,[r['topic'] for r in candidates]);items=[]
    for row in candidates:
        topic=known.get(row['topic'])
        if not topic or int(topic['student_id'])!=row['author']:continue
        items.append({'review_id':row['id'],'topic_id':row['topic'],'topic_title':topic['title'],'topic_body':str(topic.get('body') or '')[:4000],'reviewer_student_id':row['reviewer'],'author_student_id':row['author'],'instructions':row['instructions'],'feedback':row['feedback'],'status':row['status'],'created':row['created'],'updated':row['updated'],'can_submit':user.role=='STUDENT' and user.student_id==row['reviewer'] and row['status']=='ASSIGNED' and topic['post_status']=='OPEN','can_cancel':user.role=='INSTRUCTOR' and row['status']=='ASSIGNED'})
    return {'enabled':True,'items':items,'next_before':candidates[-1]['id'] if len(rows)>PAGE else None}


def decide(user,oid,rid,data):
    if not isinstance(data,dict):raise ValidationError('Invalid review action.')
    action=data.get('action')
    if action=='submit' and set(data)=={'action','feedback'} and user.role=='STUDENT':
        feedback=text(data['feedback'],'Feedback',4000);status='SUBMITTED'
    elif action=='cancel' and set(data)=={'action'} and user.role=='INSTRUCTOR':feedback='';status='CANCELLED'
    else:raise PermissionDeniedError('Review action not permitted.')
    oid=access(user,oid,True,action=='cancel');rid=positive(rid,'review_id')
    with store(True) as db:
        row=db.execute('SELECT * FROM peer_review_v1 WHERE oid=? AND id=?',(oid,rid)).fetchone()
        if not row or user.role=='STUDENT' and row['reviewer']!=user.student_id:raise NotFoundError('Assigned review not found.')
        if row['status']!='ASSIGNED':raise BusinessRuleError('Review is already finalized.')
        if action=='submit':eligible(oid,row,write=True)
        db.execute('UPDATE peer_review_v1 SET status=?,feedback=?,updated=? WHERE id=? AND oid=? AND status=\'ASSIGNED\'',(status,feedback,int(time.time()),rid,oid))
    return {'review_id':rid,'status':status}
