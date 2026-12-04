# Read-only instructor grading workload from real submitted records.
# Returns aggregate/latest-version status only; never identities, marks or answers.
from core.exceptions import PermissionDeniedError, BusinessRuleError, ValidationError
from database.query import fetch_all
from database.schema import object_name as t
from academics.repository import instructor_offerings
from .policy import identifier

MAX_OFFERINGS=40
MAX_ACTIVITIES=100

def safe_identifier(value, label):
    try:
        return identifier(value,label)
    except ValueError as exc:
        raise ValidationError('Invalid offering or activity identifier.') from exc

def project_workload(kind, offerings, rows):
    # Pure safe projection that drops arbitrary database columns.
    safe=[]
    for r in rows:
        if len(safe) >= MAX_ACTIVITIES: raise BusinessRuleError('Activity limit exceeded; select a smaller class.')
        task_id=safe_identifier(r['activity_id'],'activity_id')
        submitted=int(r.get('submitted_count') or 0)
        pending=int(r.get('pending_count') or 0)
        reviewed=int(r.get('reviewed_count') or 0)
        if min(submitted,pending,reviewed)<0 or pending+reviewed>submitted:
            raise BusinessRuleError('Inconsistent grading status; review the course directly.')
        safe.append({'id':task_id,'kind':kind,'title':str(r.get('title') or '')[:160],
                     'submitted_count':submitted,'pending_count':pending,'reviewed_count':reviewed,
                     'offering_id':offerings['offering_id'],
                     'course_code':str(offerings['course_code'])[:32],
                     'section_code':str(offerings['section_code'])[:32],
                     'to':('/instructor/quizzes/'+str(task_id)+'/grading') if kind=='QUIZ' else '/offerings/'+str(offerings['offering_id'])})
    return safe

def grading_workload(user, offering_id=None):
    if getattr(user,'role',None)!='INSTRUCTOR' or not getattr(user,'instructor_id',None):
        raise PermissionDeniedError('Only assigned instructors can inspect grading workload.')
    all_offerings=instructor_offerings(int(user.user_id))
    if offering_id in (None,'') and len(all_offerings)>MAX_OFFERINGS:
        raise BusinessRuleError('More than 40 assigned classes. Open an individual class instead.')
    allowed=[]
    for o in all_offerings:
        allowed.append({'offering_id':safe_identifier(o['offering_id'],'offering_id'),
                        'course_code':str(o.get('course_code') or ''),
                        'section_code':str(o.get('section_code') or '')})
    if offering_id not in (None,''):
        wanted=safe_identifier(offering_id,'offering_id')
        if wanted not in {o['offering_id'] for o in allowed}:
            raise PermissionDeniedError('Not assigned to that class.')
        allowed=[o for o in allowed if o['offering_id']==wanted]
    activities=[]
    for off in allowed:
        oid=off['offering_id']
        # Latest version only: earlier resubmissions must not inflate the queue.
        assignments=fetch_all(f'''SELECT a.ASSIGNMENT_ID AS ACTIVITY_ID,
            a.ASSIGNMENT_TITLE AS TITLE,
            COUNT(lat.SUBMISSION_STATUS) AS SUBMITTED_COUNT,
            SUM(CASE WHEN lat.SUBMISSION_STATUS IN ('SUBMITTED','LATE') THEN 1 ELSE 0 END) AS PENDING_COUNT,
            SUM(CASE WHEN lat.SUBMISSION_STATUS IN ('GRADED','RETURNED') THEN 1 ELSE 0 END) AS REVIEWED_COUNT
          FROM {t('ASSIGNMENT')} a
          LEFT JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=a.COMPONENT_ID
          LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
          LEFT JOIN (
            SELECT x.ASSIGNMENT_ID,x.SUBMISSION_STATUS FROM (
              SELECT s.ASSIGNMENT_ID,s.SUBMISSION_STATUS,
              ROW_NUMBER() OVER (PARTITION BY s.ASSIGNMENT_ID,s.STUDENT_ID
                ORDER BY s.SUBMISSION_VERSION DESC,s.SUBMISSION_ID DESC) AS RN
              FROM {t('ASSIGNMENT_SUBMISSION')} s
              JOIN {t('ASSIGNMENT')} scoped_a ON scoped_a.ASSIGNMENT_ID=s.ASSIGNMENT_ID
              LEFT JOIN {t('ASSESSMENT_COMPONENT')} scoped_ac ON scoped_ac.COMPONENT_ID=scoped_a.COMPONENT_ID
              LEFT JOIN {t('GRADING_SCHEME')} scoped_gs ON scoped_gs.SCHEME_ID=scoped_ac.SCHEME_ID
              WHERE COALESCE(scoped_gs.OFFERING_ID,scoped_a.OFFERING_ID)=?) x WHERE x.RN=1
          ) lat ON lat.ASSIGNMENT_ID=a.ASSIGNMENT_ID
          WHERE COALESCE(gs.OFFERING_ID,a.OFFERING_ID)=?
          GROUP BY a.ASSIGNMENT_ID,a.ASSIGNMENT_TITLE
          ORDER BY a.ASSIGNMENT_ID FETCH FIRST 101 ROWS ONLY''',(oid,oid))
        quizzes=fetch_all(f'''SELECT q.QUIZ_ID AS ACTIVITY_ID,q.QUIZ_TITLE AS TITLE,
          COUNT(CASE WHEN qa.SUBMITTED_AT IS NOT NULL THEN 1 END) AS SUBMITTED_COUNT,
          SUM(CASE WHEN qa.SUBMITTED_AT IS NOT NULL AND (g.GRADING_ID IS NULL OR g.GRADING_STATUS NOT IN ('REVIEWED','RELEASED') OR g.GRADING_STATUS IS NULL) THEN 1 ELSE 0 END) AS PENDING_COUNT,
          SUM(CASE WHEN qa.SUBMITTED_AT IS NOT NULL AND g.GRADING_STATUS IN ('REVIEWED','RELEASED') THEN 1 ELSE 0 END) AS REVIEWED_COUNT
          FROM {t('QUIZ')} q
          LEFT JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=q.COMPONENT_ID
          LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
          LEFT JOIN {t('QUIZ_ATTEMPT')} qa ON qa.QUIZ_ID=q.QUIZ_ID
          LEFT JOIN {t('QUIZ_GRADING')} g ON g.ATTEMPT_ID=qa.ATTEMPT_ID
          WHERE COALESCE(gs.OFFERING_ID,q.OFFERING_ID)=?
          GROUP BY q.QUIZ_ID,q.QUIZ_TITLE
          ORDER BY q.QUIZ_ID FETCH FIRST 101 ROWS ONLY''',(oid,))
        activities.extend(project_workload('ASSIGNMENT',off,assignments))
        activities.extend(project_workload('QUIZ',off,quizzes))
    activities.sort(key=lambda x:(-x['pending_count'],x['course_code'],x['title']))
    return {'activities':activities,'offerings':allowed,
            'totals':{'pending':sum(x['pending_count'] for x in activities),
                      'submitted':sum(x['submitted_count'] for x in activities),
                      'reviewed':sum(x['reviewed_count'] for x in activities)},
            'semantics':'Assignment counts reflect latest submission per student. Quiz pending counts include submitted attempts not yet reviewed or released, including auto-graded attempts awaiting release review. These are not individual marks.',
            'limit_per_kind_per_offering':MAX_ACTIVITIES}
