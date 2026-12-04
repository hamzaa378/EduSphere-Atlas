"""Candidate course-scoped shared teaching library and least-privilege support roles.
No existing role is elevated. Oracle remains authoritative; no official marks are written.
"""
import json,re,hashlib
from django.conf import settings
from core.exceptions import ValidationError, PermissionDeniedError, BusinessRuleError, NotFoundError
from database.query import fetch_one,fetch_all,execute
from database.connection import oracle_transaction
from database.schema import object_name as t
from learning.services import _offering_access
from learning.rc3a_delivery import export_template
from academic_suite.teaching_blueprint import teaching_blueprint
from quiz.rc3b_views import export_questions
from assignments.workflows import AssignmentWorkflow
from assignments.rubrics import normalize_rubric
from .productivity import teacher,config_template,archive_preview
from core.audit import log_activity

KINDS=('LEARNING','QUESTIONS','RUBRIC','CONFIG','ARCHIVE')
def enabled():
    if not getattr(settings,'RC3F_TEACHING_LIBRARY_ENABLED',False):raise BusinessRuleError('Teaching library candidate is disabled.')
def support_enabled():
    if not getattr(settings,'RC3F_COURSE_SUPPORT_ENABLED',False):raise BusinessRuleError('Course support candidate is disabled.')
def positive(x,zero=False):
    if type(x) is not int or not (0 if zero else 1)<=x<=2147483647:raise ValidationError('Invalid identifier or revision.')
    return x

def title(x):
    if not isinstance(x,str) or not 1<=len(x.strip().encode('utf8'))<=100 or any(ord(c)<32 for c in x):raise ValidationError('Title must be 1–100 UTF-8 bytes.')
    return x.strip()

def lock(oid):
    if not fetch_one(f'SELECT OFFERING_ID FROM {t("COURSE_OFFERING")} WHERE OFFERING_ID=? FOR UPDATE',(oid,)):raise NotFoundError('Class not found.')

def source(user,oid,kind,selection):
    if kind=='LEARNING' and selection=={}:return export_template(user,oid)
    if kind=='CONFIG' and selection=={}:return config_template(user,oid)
    if kind=='ARCHIVE' and selection=={}:
        r=archive_preview(user,oid)
        if r['status'] not in ('CLOSED','COMPLETED'):raise BusinessRuleError('Teaching archive retention requires a closed or completed class.')
        return r
    if kind=='QUESTIONS':
        if not isinstance(selection,dict) or set(selection)!={'question_ids','confirm'} or selection['confirm'] is not True:raise ValidationError('Confirm answer-key sharing.')
        ids=selection['question_ids']
        if not isinstance(ids,list) or not 1<=len(ids)<=50:raise ValidationError('Select 1–50 questions.')
        # Only creator-owned questions may be deliberately shared into another course.
        for qid in ids:
            positive(qid)
            if not fetch_one(f'SELECT 1 AS OK FROM {t("ACTIVITY_LOG")} WHERE USER_ID=? AND ACTIVITY_DESCRIPTION=? FETCH FIRST 1 ROW ONLY',(int(user.user_id),f'QUESTION_ID={qid};CREATED')):raise PermissionDeniedError('Only creator-owned questions can be shared.')
        return export_questions(user,selection)
    if kind=='RUBRIC' and isinstance(selection,dict) and set(selection)=={'assignment_id'}:
        aid=positive(selection['assignment_id']);r=AssignmentWorkflow.rubric(aid,user.role,instructor_id=user.instructor_id)['rubric']
        if not r:raise ValidationError('Source rubric not configured.')
        return normalize_rubric({'criteria':r['criteria']})
    raise ValidationError('Unsupported teaching source selection.')

def list_items(user,oid):
    teacher(user);enabled();oid=_offering_access(user,oid)
    rows=fetch_all(f'''SELECT KIND,TITLE,MAX(REVISION) AS REVISION FROM {t('RC3F_TEACHING_ITEM')}
       WHERE OFFERING_ID=? GROUP BY KIND,TITLE ORDER BY KIND,TITLE FETCH FIRST 101 ROWS ONLY''',(oid,))
    if len(rows)>100:raise BusinessRuleError('Library inventory exceeds limit.')
    _offering_access(user,oid)
    return {'items':[{'kind':r['kind'],'title':r['title'],'revision':int(r['revision'])} for r in rows], 'shared_scope':'Assigned instructors of this offering only.'}

def save(user,oid,p):
    teacher(user);enabled();oid=_offering_access(user,oid)
    if not isinstance(p,dict) or set(p)!={'kind','title','expected_revision','selection','confirm'} or p['confirm'] is not True or p['kind'] not in KINDS:raise ValidationError('Confirm sharing a selected teaching snapshot with all assigned instructors.')
    kind,name,expected=p['kind'],title(p['title']),positive(p['expected_revision'],True)
    if expected>=10:raise BusinessRuleError('Maximum ten versions per teaching item.')
    edit=kind!='ARCHIVE'
    with oracle_transaction():
        lock(oid);_offering_access(user,oid,edit=edit)
        # Capture on the server; never accept an arbitrary student record or JSON upload.
        data=source(user,oid,kind,p['selection']);raw=json.dumps(data,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(',',':'))
        if len(raw.encode('utf8'))>250000:raise BusinessRuleError('Teaching snapshot exceeds 250 KB.')
        r=fetch_one(f'SELECT MAX(REVISION) AS REVISION FROM {t("RC3F_TEACHING_ITEM")} WHERE OFFERING_ID=? AND KIND=? AND TITLE=?',(oid,kind,name))
        rev=int(r['revision'] or 0)
        if rev!=expected:raise BusinessRuleError('Library version changed; reload.')
        total=fetch_one(f'SELECT COUNT(*) AS N FROM {t("RC3F_TEACHING_ITEM")} WHERE OFFERING_ID=?',(oid,))
        if int(total['n'])>=100:raise BusinessRuleError('Maximum 100 retained versions per class.')
        _offering_access(user,oid,edit=edit)
        sha=hashlib.sha256(raw.encode('utf8')).hexdigest()
        execute(f'''INSERT INTO {t('RC3F_TEACHING_ITEM')}(OFFERING_ID,KIND,TITLE,REVISION,PAYLOAD,PAYLOAD_SHA256,ACTOR_USER_ID) VALUES (?,?,?,?,?,?,?)''',(oid,kind,name,rev+1,raw,sha,int(user.user_id)))
        log_activity(user.user_id,'TEACHING_SNAPSHOT_CREATED',f'Offering {oid}; kind {kind}; revision {rev+1}')
    return {'kind':kind,'title':name,'revision':rev+1,'sha256':sha}

def read(user,oid,kind,name,rev):
    teacher(user);enabled();oid=_offering_access(user,oid)
    if kind not in KINDS:raise ValidationError('Invalid library kind.')
    name=title(name);rev=positive(rev)
    row=fetch_one(f'SELECT PAYLOAD,PAYLOAD_SHA256 FROM {t("RC3F_TEACHING_ITEM")} WHERE OFFERING_ID=? AND KIND=? AND TITLE=? AND REVISION=?',(oid,kind,name,rev))
    if not row:raise NotFoundError('Teaching snapshot not found.')
    raw=row['payload']
    if not isinstance(raw,str) or len(raw.encode('utf8'))>250000 or hashlib.sha256(raw.encode('utf8')).hexdigest()!=row['payload_sha256']:raise BusinessRuleError('Stored snapshot integrity check failed.')
    _offering_access(user,oid)
    return {'kind':kind,'title':name,'revision':rev,'snapshot':json.loads(raw),'sha256':row['payload_sha256'],'draft_only':True}

def member(oid,sid):
    return fetch_one(f'''SELECT 1 AS OK FROM {t('ENROLLMENT')} e JOIN {t('STUDENT')} s ON s.STUDENT_ID=e.STUDENT_ID JOIN {t('LMS_USER')} u ON u.USER_ID=s.USER_ID
       WHERE e.OFFERING_ID=? AND e.STUDENT_ID=? AND e.ENROLLMENT_STATUS='ENROLLED' AND s.STUDENT_STATUS='ACTIVE' AND u.ACCOUNT_STATUS='ACTIVE' AND u.ROLE='STUDENT' ''',(oid,sid))

def support_list(user,oid):
    teacher(user);support_enabled();oid=_offering_access(user,oid)
    rows=fetch_all(f'SELECT STUDENT_ID,TUTORIAL_GROUP,IS_ASSISTANT,REVISION FROM {t("RC3F_COURSE_SUPPORT")} WHERE OFFERING_ID=? ORDER BY STUDENT_ID FETCH FIRST 201 ROWS ONLY',(oid,))
    if len(rows)>200:raise BusinessRuleError('Support inventory exceeds limit.')
    items=[{'student_id':int(r['student_id']),'tutorial_group':r['tutorial_group'],'assistant':r['is_assistant']=='Y','revision':int(r['revision']),'currently_eligible':bool(member(oid,int(r['student_id'])))} for r in rows]
    _offering_access(user,oid)
    return {'items':items}

def support_save(user,oid,p):
    teacher(user);support_enabled();oid=_offering_access(user,oid,edit=True)
    if not isinstance(p,dict) or set(p)!={'student_id','tutorial_group','assistant','expected_revision','confirm'} or type(p['assistant']) is not bool or p['confirm'] is not True:raise ValidationError('Exact support assignment and explicit confirmation required.')
    sid=positive(p['student_id']);rev=positive(p['expected_revision'],True);group=p['tutorial_group']
    if not isinstance(group,str) or (group and not re.fullmatch('[A-Za-z0-9][A-Za-z0-9 _-]{0,31}',group)):raise ValidationError('Tutorial label must be empty or 1–32 safe characters.')
    with oracle_transaction():
        lock(oid);_offering_access(user,oid,edit=True)
        if not member(oid,sid) and (p['assistant'] or group):raise PermissionDeniedError('Active enrollment required.')
        old=fetch_one(f'SELECT REVISION FROM {t("RC3F_COURSE_SUPPORT")} WHERE OFFERING_ID=? AND STUDENT_ID=?',(oid,sid))
        if old is None and not member(oid,sid):raise PermissionDeniedError('Active enrollment required for new support record.')
        if int(old['revision'] if old else 0)!=rev:raise BusinessRuleError('Support assignment changed; reload.')
        if old:
            n=execute(f'UPDATE {t("RC3F_COURSE_SUPPORT")} SET TUTORIAL_GROUP=?,IS_ASSISTANT=?,REVISION=REVISION+1,ACTOR_USER_ID=? WHERE OFFERING_ID=? AND STUDENT_ID=? AND REVISION=?',(group or None,'Y' if p['assistant'] else 'N',int(user.user_id),oid,sid,rev))
            if n!=1:raise BusinessRuleError('Support assignment changed.')
        else:
            count=fetch_one(f'SELECT COUNT(*) AS N FROM {t("RC3F_COURSE_SUPPORT")} WHERE OFFERING_ID=?',(oid,))
            if int(count['n'])>=200:raise BusinessRuleError('Support assignment limit reached.')
            execute(f'INSERT INTO {t("RC3F_COURSE_SUPPORT")}(OFFERING_ID,STUDENT_ID,TUTORIAL_GROUP,IS_ASSISTANT,REVISION,ACTOR_USER_ID) VALUES (?,?,?,?,1,?)',(oid,sid,group or None,'Y' if p['assistant'] else 'N',int(user.user_id)))
        log_activity(user.user_id,'COURSE_SUPPORT_UPDATED',f'Offering {oid}; student {sid}; revision {rev+1}')
    return {'student_id':sid,'revision':rev+1,'assistant':p['assistant'],'tutorial_group':group}

def assistant_overview(user,oid):
    support_enabled()
    if user.role!='STUDENT' or user.account_status!='ACTIVE' or not user.student_id:raise PermissionDeniedError('Enrolled student required.')
    oid=_offering_access(user,oid);sid=int(user.student_id)
    def authorization():
        if not member(oid,sid):raise PermissionDeniedError('Current enrollment required.')
        r=fetch_one(f'SELECT IS_ASSISTANT,TUTORIAL_GROUP FROM {t("RC3F_COURSE_SUPPORT")} WHERE OFFERING_ID=? AND STUDENT_ID=?',(oid,sid))
        if not r or r['is_assistant']!='Y':raise PermissionDeniedError('Delegated support assignment required.')
        return r
    r=authorization()
    # A deliberately tiny new capability: no submissions, grades, names or answer keys.
    counts=fetch_one(f'''SELECT (SELECT COUNT(*) FROM {t('EDU18_MODULE')} WHERE OFFERING_ID=? AND STATUS='PUBLISHED' AND (PUBLISH_AT IS NULL OR PUBLISH_AT<=LOCALTIMESTAMP)) AS PUBLISHED_MODULES,
       (SELECT COUNT(*) FROM {t('RC3F_COURSE_SUPPORT')} cs WHERE cs.OFFERING_ID=? AND cs.TUTORIAL_GROUP IS NOT NULL AND EXISTS (SELECT 1 FROM {t('ENROLLMENT')} e JOIN {t('STUDENT')} s ON s.STUDENT_ID=e.STUDENT_ID JOIN {t('LMS_USER')} u ON u.USER_ID=s.USER_ID WHERE e.OFFERING_ID=cs.OFFERING_ID AND e.STUDENT_ID=cs.STUDENT_ID AND e.ENROLLMENT_STATUS='ENROLLED' AND s.STUDENT_STATUS='ACTIVE' AND u.ACCOUNT_STATUS='ACTIVE' AND u.ROLE='STUDENT')) AS TUTORIAL_ASSIGNMENTS FROM DUAL''',(oid,oid))
    r=authorization()
    return {'offering_id':oid,'tutorial_group':r['tutorial_group'],'published_modules':int(counts['published_modules']),'tutorial_assignments':int(counts['tutorial_assignments']),'scope':'Aggregate support only; no instructor or grading permission.'}
