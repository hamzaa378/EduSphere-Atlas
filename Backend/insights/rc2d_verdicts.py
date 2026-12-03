"""Staff-only bounded evidence, scoped by real submission/attempt ownership.
Historical optional audit rows, not authoritative official grades. Only validated
case categories are returned; raw activity descriptions are never exposed.
"""
import json
import re
from collections import Counter
from core.exceptions import PermissionDeniedError,ValidationError
from database.query import fetch_all
from database.schema import object_name as t
from .services import _access
from quiz.verdict_summary import OUTCOMES
from quiz.verdict_history import evidence_payload


def decode_evidence(raw):
    try:
        if not isinstance(raw,str) or len(raw.encode('utf8'))>1000:return None
        def unique(pairs):
            obj={}
            for k,v in pairs:
                if k in obj:raise ValueError('duplicate')
                obj[k]=v
            return obj
        obj=json.loads(raw,object_pairs_hook=unique)
        if type(obj.get('v')) is not int or obj['v']!=1 or not re.fullmatch('[0-9a-f]{64}',obj.get('config_sha256','')):return None
        kind=obj['kind'];keys={'assignment':{'assignment_id','student_id','version'},'quiz':{'attempt_id','question_id','grading_id'}}[kind]
        if set(obj)!=keys|{'v','kind','config_sha256','cases'}:return None
        diagnostics=[]
        for row in obj['cases']:
            if not isinstance(row,list) or len(row)!=4 or any(type(x) is not int for x in row):return None
            idx,hidden,weight,outcome=row
            if hidden not in (0,1) or not 0<=outcome<len(OUTCOMES):return None
            diagnostics.append(dict(case_number=idx,hidden=bool(hidden),weight=weight,outcome=OUTCOMES[outcome],earned_weight=weight if OUTCOMES[outcome]=='pass' else 0))
        ids={k:obj[k] for k in keys}
        evidence_payload(kind,ids,'validation',diagnostics)
        return {'kind':kind,**ids,'config_sha256':obj['config_sha256'],'cases':diagnostics}
    except (ValueError,TypeError,AttributeError,KeyError,UnicodeError,IndexError):return None


def report(user,offering_id,before=None,*,summary=False):
    if user.role not in ('INSTRUCTOR','ADMIN'):raise PermissionDeniedError('Only course staff can access verdict history.')
    oid=_access(user,offering_id)
    # JSON_VALUE returns NULL for malformed values. Correlate all IDs with
    # actual authoritative objects and the audit actor before returning a row.
    from learning.services import positive
    if type(summary) is not bool or (summary and before is not None):raise ValidationError('Invalid verdict history scope.')
    cursor=positive(before,'before') if before is not None else None
    limit=2000 if summary else 50
    def j(key,number=True):
        return f"JSON_VALUE(al.ACTIVITY_DESCRIPTION, '$.{key}' RETURNING {'NUMBER' if number else 'VARCHAR2(30)'} NULL ON ERROR)"
    rows=fetch_all(f'''SELECT al.LOG_ID,al.ACTIVITY_DATE_TIME,al.ACTIVITY_DESCRIPTION,
      st.STUDENT_ID AS SCOPED_STUDENT_ID FROM {t('ACTIVITY_LOG')} al JOIN {t('STUDENT')} st ON st.USER_ID=al.USER_ID
      WHERE al.ACTIVITY_TYPE='PROGRAMMING_VERDICT_V1'
        AND al.ACTIVITY_DATE_TIME>=LOCALTIMESTAMP-INTERVAL '84' DAY
        {'AND al.LOG_ID<?' if cursor is not None else ''}
        AND (({j('kind',False)}='assignment' AND {j('student_id')}=st.STUDENT_ID AND EXISTS (
          SELECT 1 FROM {t('ASSIGNMENT')} a JOIN {t('ASSIGNMENT_SUBMISSION')} s ON s.ASSIGNMENT_ID=a.ASSIGNMENT_ID
          LEFT JOIN {t('ASSESSMENT_COMPONENT')} c ON c.COMPONENT_ID=a.COMPONENT_ID LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=c.SCHEME_ID
          WHERE COALESCE(gs.OFFERING_ID,a.OFFERING_ID)=? AND a.ASSIGNMENT_ID={j('assignment_id')} AND s.STUDENT_ID=st.STUDENT_ID AND s.SUBMISSION_VERSION={j('version')}))
        OR ({j('kind',False)}='quiz' AND EXISTS (
          SELECT 1 FROM {t('QUIZ')} q JOIN {t('QUIZ_ATTEMPT')} qa ON qa.QUIZ_ID=q.QUIZ_ID
          JOIN {t('QUIZ_GRADING')} g ON g.ATTEMPT_ID=qa.ATTEMPT_ID
          JOIN {t('QUIZ_QUESTION_GRADE')} qg ON qg.GRADING_ID=g.GRADING_ID
          LEFT JOIN {t('ASSESSMENT_COMPONENT')} c ON c.COMPONENT_ID=q.COMPONENT_ID LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=c.SCHEME_ID
          WHERE COALESCE(gs.OFFERING_ID,q.OFFERING_ID)=? AND qa.STUDENT_ID=st.STUDENT_ID AND qa.ATTEMPT_ID={j('attempt_id')}
          AND g.GRADING_ID={j('grading_id')} AND qg.QUESTION_ID={j('question_id')})))
        ORDER BY al.LOG_ID DESC FETCH FIRST {limit+1} ROWS ONLY''',((*((cursor,) if cursor is not None else ()),oid,oid)))
    items=[];counts=Counter();malformed=0;learners=set();groups={k:Counter() for k in ('assignment','quiz')};valid_records=0
    for row in rows[:limit]:
        parsed=decode_evidence(row['activity_description'])
        if parsed is None or (parsed['kind']=='assignment' and parsed['student_id']!=int(row['scoped_student_id'])):
            malformed+=1;continue
        learners.add(int(row['scoped_student_id']))
        counts.update(c['outcome'] for c in parsed['cases'])
        groups[parsed['kind']].update(c['outcome'] for c in parsed['cases']);valid_records+=1
        if summary:continue
        items.append({'log_id':int(row['log_id']),'recorded_at':row['activity_date_time'],'student_id':int(row['scoped_student_id']),**parsed})
    if summary:
        return {'offering_id':oid,'window_days':84,'valid_records':valid_records,'invalid_records':malformed,'learners':len(learners),'truncated':len(rows)>limit,'counts':{k:counts[k] for k in OUTCOMES},'by_kind':{kind:{k:group[k] for k in OUTCOMES} for kind,group in groups.items()},'note':'Recorded private evidence only, up to the latest 2,000 matching records in 84 days. Repeated evaluations count separately; absent evidence is not zero performance.'}
    return {'offering_id':oid,'items':items,'next_before':int(rows[49]['log_id']) if len(rows)>50 else None,
            'page_counts':{k:counts[k] for k in OUTCOMES},'page_learners':len(learners),'invalid_records':malformed,
            'note':'Private staff-only historical evidence, last 84 days. Totals cover this page only; repeated runs may be present. No raw source or answer keys.'}
