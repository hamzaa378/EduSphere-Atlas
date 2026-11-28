"""Bounded, private cross-course resource and deadline review on Migration 30."""
from core.exceptions import PermissionDeniedError, ValidationError
from database.query import fetch_all
from database.schema import object_name as t
from .services import _iso

PAGE = 30
MATERIAL_TYPES = ('PDF','PPT','DOC','VIDEO','LINK','NOTE','LAB_MANUAL','OTHER')


def integer(value, low=1, high=2147483647):
    if isinstance(value, bool) or not isinstance(value,(int,str)) or not str(value).isascii() or not str(value).isdigit() or len(str(value))>10:
        raise ValidationError('Invalid numeric filter.')
    n=int(value)
    if not low<=n<=high:
        raise ValidationError('Numeric filter out of range.')
    return n


def term(value):
    if not isinstance(value,str) or len(value)>160 or any(ord(c)<32 for c in value):
        raise ValidationError('Invalid search text (maximum 160 characters).')
    return value.strip().lower()


def resource_library(user, search='', kind='ALL', before=None, *, bookmarks_enabled=False, saved_only=False):
    role=getattr(user,'role',None)
    if role not in ('STUDENT','INSTRUCTOR','ADMIN'):
        raise PermissionDeniedError('Authorized academic account required.')
    params=[]
    clauses=[]
    if role=='STUDENT':
        sid=getattr(user,'student_id',None)
        if not sid: raise PermissionDeniedError('Student identity required.')
        clauses.append(f"EXISTS (SELECT 1 FROM {t('ENROLLMENT')} e WHERE e.OFFERING_ID=m.OFFERING_ID AND e.STUDENT_ID=? AND e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED'))")
        params.append(integer(int(sid)))
    elif role=='INSTRUCTOR':
        iid=getattr(user,'instructor_id',None)
        if not iid: raise PermissionDeniedError('Instructor identity required.')
        clauses.append(f"EXISTS (SELECT 1 FROM {t('OFFERING_INSTRUCTOR')} i WHERE i.OFFERING_ID=m.OFFERING_ID AND i.INSTRUCTOR_ID=?)")
        params.append(integer(int(iid)))
    q=term(search)
    if kind!='ALL':
        if kind not in MATERIAL_TYPES: raise ValidationError('Unknown material type.')
        clauses.append('m.MATERIAL_TYPE=?');params.append(kind)
    if q:
        clauses.append('(INSTR(LOWER(m.MATERIAL_TITLE),?)>0 OR INSTR(LOWER(c.COURSE_CODE),?)>0 OR INSTR(LOWER(c.COURSE_NAME),?)>0)');params.extend([q]*3)
    if before is not None:
        clauses.append('m.MATERIAL_ID<?');params.append(integer(before))
    if saved_only and not bookmarks_enabled:raise ValidationError('Bookmarks are not enabled.')
    extra=''
    if bookmarks_enabled:
        uid=integer(user.user_id)
        extra=f", CASE WHEN EXISTS (SELECT 1 FROM {t('EDU67_BOOKMARK')} b WHERE b.USER_ID=? AND b.MATERIAL_ID=m.MATERIAL_ID) THEN 1 ELSE 0 END AS SAVED"
        params.insert(0,uid)
        if saved_only:
            clauses.append(f"EXISTS (SELECT 1 FROM {t('EDU67_BOOKMARK')} b WHERE b.USER_ID=? AND b.MATERIAL_ID=m.MATERIAL_ID)");params.append(uid)
    rows=fetch_all(f'''SELECT m.MATERIAL_ID,m.OFFERING_ID,m.MATERIAL_TITLE,m.MATERIAL_TYPE,m.MATERIAL_URL,m.UPLOADED_AT,c.COURSE_CODE,c.COURSE_NAME{extra}
        FROM {t('COURSE_MATERIAL')} m JOIN {t('COURSE_OFFERING')} co ON co.OFFERING_ID=m.OFFERING_ID
        JOIN {t('COURSE')} c ON c.COURSE_ID=co.COURSE_ID
        WHERE {' AND '.join(clauses) if clauses else '1=1'} ORDER BY m.MATERIAL_ID DESC FETCH FIRST 31 ROWS ONLY''',tuple(params))
    page=[{k:r[k] for k in ('material_id','offering_id','material_title','material_type','material_url','uploaded_at','course_code','course_name')} for r in rows[:PAGE]]
    if bookmarks_enabled:
        for item,row in zip(page,rows):item['saved']=row['saved']==1
    return {'items':page,'has_more':len(rows)>PAGE,'next_cursor':int(page[-1]['material_id']) if len(rows)>PAGE else None,**({'bookmarks_enabled':True} if bookmarks_enabled else {})}


def historical_tasks(user, days=90, kind='ALL', progress='ALL', offset=0, *, extensions_enabled=False, revocations_enabled=False):
    """Past deadlines for currently enrolled courses, from enrollment onward.
    A submission at any time is evidence only, not an on-time/official grade decision.
    Practice activities included and explicitly labeled. Exams excluded.
    """
    if getattr(user,'role',None)!='STUDENT' or not getattr(user,'student_id',None):
        raise PermissionDeniedError('Student identity required.')
    sid=integer(int(user.student_id));days=integer(days,1,365);offset=integer(offset,0,6000)
    if offset%PAGE: raise ValidationError('Invalid page offset.')
    if kind not in ('ALL','ASSIGNMENT','QUIZ') or progress not in ('ALL','NO_SUBMISSION_RECORDED','STARTED_OR_DRAFT','SUBMISSION_RECORDED'):
        raise ValidationError('Invalid task filter.')
    def part(table, alias, idcol, title, deadline, family, submitted, opened, evidence, fk):
        a=alias
        due=f'{a}.{deadline}'
        joins=''
        if family=='ASSIGNMENT' and extensions_enabled:
            agg="MAX(CASE WHEN GRANT_STATE='GRANTED' THEN DUE_DATE END) KEEP (DENSE_RANK LAST ORDER BY REVISION)" if revocations_enabled else 'MAX(DUE_DATE)' 
            joins=f"LEFT JOIN (SELECT ASSIGNMENT_ID,{agg} AS GRANT_DUE FROM {t('EDU68_EXTENSION')} WHERE STUDENT_ID=? GROUP BY ASSIGNMENT_ID) dx ON dx.ASSIGNMENT_ID=a.ASSIGNMENT_ID"
            due='GREATEST(a.DUE_DATE,NVL(dx.GRANT_DUE,a.DUE_DATE))'
        return f'''SELECT '{family}' AS KIND, {a}.{idcol} AS ACTIVITY_ID,{a}.{title} AS TITLE,{due} AS DEADLINE, {a}.{deadline} AS CLASS_DEADLINE,
          c.COURSE_CODE,co.OFFERING_ID,CASE WHEN {a}.COMPONENT_ID IS NULL THEN 'Y' ELSE 'N' END AS IS_PRACTICE,
          CASE WHEN EXISTS (SELECT 1 FROM {t(evidence)} s WHERE s.{fk}={a}.{idcol} AND s.STUDENT_ID=? AND {submitted}) THEN 'SUBMISSION_RECORDED'
          WHEN EXISTS (SELECT 1 FROM {t(evidence)} s WHERE s.{fk}={a}.{idcol} AND s.STUDENT_ID=? AND {opened}) THEN 'STARTED_OR_DRAFT'
          ELSE 'NO_SUBMISSION_RECORDED' END AS PROGRESS
          FROM {t(table)} {a} LEFT JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID={a}.COMPONENT_ID
          LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
          JOIN {t('COURSE_OFFERING')} co ON co.OFFERING_ID=COALESCE(gs.OFFERING_ID,{a}.OFFERING_ID)
          JOIN {t('COURSE')} c ON c.COURSE_ID=co.COURSE_ID
          {joins}
          WHERE co.OFFERING_STATUS IN ('OPEN','PLANNED') AND {due}<LOCALTIMESTAMP
          AND {due}>=LOCALTIMESTAMP-NUMTODSINTERVAL(?,'DAY')
          AND EXISTS (SELECT 1 FROM {t('ENROLLMENT')} e WHERE e.OFFERING_ID=co.OFFERING_ID AND e.STUDENT_ID=? AND e.ENROLLMENT_STATUS='ENROLLED' AND {due}>=TRUNC(e.ENROLLMENT_DATE))'''
    queries=[];params=[]
    if kind in ('ALL','ASSIGNMENT'):
        queries.append(part('ASSIGNMENT','a','ASSIGNMENT_ID','ASSIGNMENT_TITLE','DUE_DATE','ASSIGNMENT',"s.SUBMISSION_STATUS IN ('SUBMITTED','LATE','GRADED','RETURNED')","s.SUBMISSION_STATUS='DRAFT'",'ASSIGNMENT_SUBMISSION','ASSIGNMENT_ID'));params.extend((sid,sid,sid,days,sid) if extensions_enabled else (sid,sid,days,sid))
    if kind in ('ALL','QUIZ'):
        queries.append(part('QUIZ','q','QUIZ_ID','QUIZ_TITLE','CLOSE_AT','QUIZ','s.SUBMITTED_AT IS NOT NULL','s.SUBMITTED_AT IS NULL','QUIZ_ATTEMPT','QUIZ_ID'));params.extend((sid,sid,days,sid))
    sql='SELECT KIND,ACTIVITY_ID,TITLE,DEADLINE,CLASS_DEADLINE,COURSE_CODE,OFFERING_ID,IS_PRACTICE,PROGRESS FROM ('+' UNION ALL '.join(queries)+')'
    if progress!='ALL': sql+=' WHERE PROGRESS=?';params.append(progress)
    sql+=' ORDER BY DEADLINE DESC,KIND,ACTIVITY_ID DESC OFFSET ? ROWS FETCH NEXT 31 ROWS ONLY';params.append(offset)
    rows=fetch_all(sql,tuple(params))
    page=[{**{k:r[k] for k in ('kind','activity_id','title','course_code','offering_id','is_practice','progress')},'deadline':_iso(r['deadline'])} for r in rows[:PAGE]]
    if extensions_enabled:
        for item,row in zip(page,rows):
            item['class_deadline']=_iso(row['class_deadline'])
            item['individual_extension']=row['kind']=='ASSIGNMENT' and row['deadline']>row['class_deadline']
    more=len(rows)>PAGE
    return {'items':page,'has_more':more and offset<6000,'limit_reached':more and offset>=6000,'offset':offset,'days':days}


def student_directory(user, search='', after=None):
    """Minimal admin-only student selector; no 1,000-record inventory cap."""
    if getattr(user,'role',None)!='ADMIN':
        raise PermissionDeniedError('Administrator required.')
    q=term(search);params=[];clauses=[]
    if q:
        clauses.append('(INSTR(LOWER(STUDENT_NAME),?)>0 OR INSTR(LOWER(ADMISSION_NO),?)>0)');params.extend((q,q))
    if after is not None:
        clauses.append('STUDENT_ID>?');params.append(integer(after))
    rows=fetch_all(f'''SELECT STUDENT_ID,STUDENT_NAME,ADMISSION_NO FROM {t('STUDENT')}
      WHERE {' AND '.join(clauses) if clauses else '1=1'} ORDER BY STUDENT_ID FETCH FIRST 31 ROWS ONLY''',tuple(params))
    page=[{k:r[k] for k in ('student_id','student_name','admission_no')} for r in rows[:PAGE]]
    return {'items':page,'has_more':len(rows)>PAGE,'next_cursor':int(page[-1]['student_id']) if len(rows)>PAGE else None}
