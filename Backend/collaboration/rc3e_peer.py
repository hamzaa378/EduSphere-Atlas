"""Opt-in practice text peer review, separate from authoritative marks.
Consent binds one exact submitted revision; reviewer receives no identity metadata.
Oracle candidate, disabled until native authorization/transaction acceptance.
"""
import hashlib
from django.conf import settings
from core.exceptions import ValidationError,PermissionDeniedError,NotFoundError,BusinessRuleError
from core.audit import log_activity
from database.query import fetch_one,fetch_all,execute
from database.connection import oracle_transaction
from database.schema import object_name as t
from assignments.repository import get_assignment,lock_assignment_for_submission
from .services import offering_access
from insights.phase64_productivity import integer

TABLE='RC3E_PRACTICE_REVIEW'
DIMENSIONS=('clarity','reasoning','completeness')

def enabled():return bool(getattr(settings,'RC3E_PRACTICE_REVIEW_ENABLED',False))
def ident(value):return integer(str(value) if type(value) is int else value)
def dbid(value):
    try:
        n=int(value)
        if isinstance(value,bool) or n!=value:raise ValueError()
        return ident(n)
    except (ValueError,TypeError,OverflowError):raise BusinessRuleError('Invalid persisted identity.')

def access(user,oid,write=False):
    if user.role not in ('STUDENT','INSTRUCTOR'):raise PermissionDeniedError('Course participant required.')
    oid=ident(oid);offering_access(user,oid,write=write,instructor=user.role=='INSTRUCTOR' and write)
    return oid

def active(oid,sid):
    return bool(fetch_one(f"SELECT 1 AS OK FROM {t('ENROLLMENT')} WHERE OFFERING_ID=? AND STUDENT_ID=? AND ENROLLMENT_STATUS='ENROLLED'",(oid,sid)))

def assignment(oid,aid):
    a=get_assignment(aid)
    if not a or dbid(a['offering_id'])!=oid or a['component_id'] is not None or a['submission_mode']=='CODE_ONLY' or a.get('web_project_mode')=='Y':raise NotFoundError('Eligible practice text assignment not found.')
    return a

def source(aid,sid,subid):
    row=fetch_one(f"""SELECT DBMS_LOB.SUBSTR(SUBMISSION_TEXT,4000,1) AS BODY,DBMS_LOB.GETLENGTH(SUBMISSION_TEXT) AS CHAR_COUNT
        FROM {t('ASSIGNMENT_SUBMISSION')} WHERE ASSIGNMENT_ID=? AND STUDENT_ID=? AND SUBMISSION_ID=? AND SUBMISSION_KIND='TEXT' AND SUBMISSION_STATUS IN ('SUBMITTED','LATE','GRADED','RETURNED')""",(aid,sid,subid))
    if not row or not isinstance(row['body'],str):raise NotFoundError('Eligible text submission not found.')
    body=row['body'];data=body.encode('utf8')
    if not body.strip() or len(body)!=int(row['char_count']) or not 1<=len(data)<=4000 or '\x00' in body:raise ValidationError('Only complete text submissions of up to 4000 UTF-8 bytes are supported.')
    return body,hashlib.sha256(data).hexdigest()

def check_source(row):
    body,digest=source(dbid(row['assignment_id']),dbid(row['author_id']),dbid(row['submission_id']))
    if digest!=row['source_sha256']:raise BusinessRuleError('Consented submission changed; review unavailable.')
    return body

def audit(user,event,rid):log_activity(user.user_id,event,f'practice_review={rid}')

def offer(user,oid,payload):
    oid=access(user,oid,True)
    if not enabled():raise BusinessRuleError('Practice peer review candidate is disabled.')
    if user.role!='STUDENT':raise PermissionDeniedError('Student consent required.')
    if not isinstance(payload,dict) or set(payload)!={'assignment_id','submission_id','confirm'} or payload['confirm'] is not True:raise ValidationError('Explicit consent required.')
    aid,subid=ident(payload['assignment_id']),ident(payload['submission_id']);sid=dbid(user.student_id)
    assignment(oid,aid)
    with oracle_transaction():
        if not lock_assignment_for_submission(aid):raise NotFoundError('Assignment not found.')
        access(user,oid,True);assignment(oid,aid)
        body,digest=source(aid,sid,subid)
        if fetch_one(f'SELECT REVIEW_ID FROM {t(TABLE)} WHERE ASSIGNMENT_ID=? AND AUTHOR_ID=?',(aid,sid)):raise BusinessRuleError('An offer already exists for this assignment.')
        count=fetch_one(f'SELECT COUNT(*) AS N FROM {t(TABLE)} WHERE ASSIGNMENT_ID=?',(aid,))
        if int(count['n'])>=200:raise BusinessRuleError('Practice review capacity reached.')
        rid=dbid(fetch_one(f'SELECT {t("RC3E_REVIEW_SEQ")}.NEXTVAL AS ID FROM DUAL')['id'])
        if execute(f"INSERT INTO {t(TABLE)} (REVIEW_ID,OFFERING_ID,ASSIGNMENT_ID,SUBMISSION_ID,AUTHOR_ID,SOURCE_SHA256,STATUS) VALUES (?,?,?,?,?,?,'OFFERED')",(rid,oid,aid,subid,sid,digest))!=1:raise BusinessRuleError('Consent write not confirmed.')
        audit(user,'PRACTICE_REVIEW_OFFERED',rid)
    return {'review_id':rid,'status':'OFFERED'}

def project(user,row):
    item={k:row[k] for k in ('review_id','assignment_id','status')}
    if row['status']=='SUBMITTED':item.update({k:row[k] for k in (*DIMENSIONS,'feedback')})
    if user.role=='INSTRUCTOR':item.update(author_id=row['author_id'],reviewer_id=row['reviewer_id'],submission_id=row['submission_id'])
    else:
        item['my_role']='AUTHOR' if dbid(row['author_id'])==user.student_id else 'REVIEWER'
    return item

def scoped(user,oid,rid=None,locked=False,before=None):
    sql=f'SELECT REVIEW_ID,OFFERING_ID,ASSIGNMENT_ID,SUBMISSION_ID,AUTHOR_ID,REVIEWER_ID,SOURCE_SHA256,STATUS,CLARITY,REASONING,COMPLETENESS,FEEDBACK FROM {t(TABLE)} WHERE OFFERING_ID=?';params=(oid,)
    if user.role=='STUDENT':sql+=' AND (AUTHOR_ID=? OR REVIEWER_ID=?)';params+=(user.student_id,user.student_id)
    if rid is not None:
        return fetch_one(sql+' AND REVIEW_ID=?'+(' FOR UPDATE' if locked else ''),(*params,rid))
    if before is not None:sql+=' AND REVIEW_ID<?';params+=(ident(before),)
    return fetch_all(sql+' ORDER BY REVIEW_ID DESC FETCH FIRST 26 ROWS ONLY',params)

def listing(user,oid,before=None):
    oid=access(user,oid)
    if not enabled():return {'enabled':False,'items':[]}
    rows=scoped(user,oid,before=before)
    return {'enabled':True,'items':[project(user,r) for r in rows[:25]],'next_before':dbid(rows[24]['review_id']) if len(rows)>25 else None,'note':'Practice only; reviewer and author identities omitted from student metadata, but text may identify its author.'}

def detail(user,oid,rid):
    oid=access(user,oid);rid=ident(rid)
    if not enabled():raise BusinessRuleError('Practice peer review candidate is disabled.')
    row=scoped(user,oid,rid)
    if not row:raise NotFoundError('Practice review not found.')
    item=project(user,row);assignment(oid,dbid(row['assignment_id']))
    if user.role=='STUDENT' and item['my_role']=='REVIEWER' and row['status']=='ASSIGNED' and active(oid,user.student_id) and active(oid,dbid(row['author_id'])):
        item['text']=check_source(row)
        current=scoped(user,oid,rid)
        if not current or current['status']!='ASSIGNED' or current['source_sha256']!=row['source_sha256'] or not active(oid,user.student_id) or not active(oid,dbid(row['author_id'])):raise BusinessRuleError('Review access changed. Reload.')
    access(user,oid)
    return item

def feedback(payload):
    if set(payload)!={'action','clarity','reasoning','completeness','feedback','confirm'} or payload['confirm'] is not True:raise ValidationError('Confirm final rubric feedback.')
    if any(type(payload[k]) is not int or not 1<=payload[k]<=5 for k in DIMENSIONS):raise ValidationError('Rubric scores must be integers from 1 to 5.')
    text=payload['feedback']
    if not isinstance(text,str) or not text.strip() or '\x00' in text or len(text.strip().encode('utf8'))>2000:raise ValidationError('Feedback must contain 1–2000 UTF-8 bytes.')
    return tuple(payload[k] for k in DIMENSIONS)+(text.strip(),)

def action(user,oid,rid,payload):
    oid=access(user,oid,True);rid=ident(rid)
    if not enabled():raise BusinessRuleError('Practice peer review candidate is disabled.')
    if not isinstance(payload,dict):raise ValidationError('Invalid action.')
    op=payload.get('action');prior=scoped(user,oid,rid)
    if not prior:raise NotFoundError('Practice review not found.')
    aid=dbid(prior['assignment_id'])
    with oracle_transaction():
        if not lock_assignment_for_submission(aid):raise NotFoundError('Assignment not found.')
        access(user,oid,True);assignment(oid,aid);row=scoped(user,oid,rid,True)
        if not row or dbid(row['assignment_id'])!=aid:raise NotFoundError('Practice review not found.')
        author=dbid(row['author_id']);state=row['status']
        if op=='assign' and user.role=='INSTRUCTOR' and state=='OFFERED' and set(payload)=={'action','reviewer_id'}:
            reviewer=ident(payload['reviewer_id'])
            if reviewer==author or not active(oid,reviewer) or not active(oid,author):raise ValidationError('Choose another currently enrolled student.')
            check_source(row)
            workload=fetch_one(f"SELECT COUNT(*) AS N FROM {t(TABLE)} WHERE ASSIGNMENT_ID=? AND REVIEWER_ID=? AND STATUS IN ('ASSIGNED','SUBMITTED')",(aid,reviewer))
            if int(workload['n'])>=3:raise BusinessRuleError('Reviewer already has three assignments for this activity.')
            values=(reviewer,'ASSIGNED');sql='REVIEWER_ID=?,STATUS=?'
        elif op=='withdraw' and user.role=='STUDENT' and user.student_id==author and state in ('OFFERED','ASSIGNED') and set(payload)=={'action'}:
            values=('WITHDRAWN',);sql='STATUS=?'
        elif op=='cancel' and user.role=='INSTRUCTOR' and state in ('OFFERED','ASSIGNED') and set(payload)=={'action'}:
            values=('CANCELLED',);sql='STATUS=?'
        elif op=='submit' and user.role=='STUDENT' and row['reviewer_id']==user.student_id and state=='ASSIGNED':
            if not active(oid,author) or not active(oid,user.student_id):raise PermissionDeniedError('Both participants must remain enrolled.')
            check_source(row);values=(*feedback(payload),'SUBMITTED');sql='CLARITY=?,REASONING=?,COMPLETENESS=?,FEEDBACK=?,STATUS=?'
        else:raise PermissionDeniedError('Review action unavailable.')
        if execute(f'UPDATE {t(TABLE)} SET {sql} WHERE REVIEW_ID=? AND OFFERING_ID=? AND STATUS=?',(*values,rid,oid,state))!=1:raise BusinessRuleError('Review state changed. Reload.')
        audit(user,'PRACTICE_REVIEW_'+op.upper(),rid)
    return {'review_id':rid,'status':values[-1]}
