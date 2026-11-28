# Read-only reusable course activity outline, never an answer/test export.
from core.exceptions import BusinessRuleError, PermissionDeniedError
from database.query import fetch_all
from database.schema import object_name as t
from learning.services import _offering_access

MAX_ITEMS = 100

def safe_projection(kind, rows):
    if len(rows)>MAX_ITEMS:
        raise BusinessRuleError('Too many activities for a single blueprint. Export a smaller class.')
    return [{
        'kind':kind,
        'title':str(r.get('title') or '')[:160],
        'description':str(r.get('description') or '')[:2000] if kind=='ASSIGNMENT' else '',
        'component_name':str(r.get('component_name') or '')[:160],
        'practice':r.get('component_id') is None,
        'allow_resubmission':str(r.get('allow_resubmission') or 'N')=='Y' if kind=='ASSIGNMENT' else None,
        'submission_mode':str(r.get('submission_mode') or 'ANY') if kind=='ASSIGNMENT' else None,
        'duration_minutes':int(r['duration_minutes']) if kind=='QUIZ' and r.get('duration_minutes') is not None else None,
        'max_attempts':int(r['max_attempts']) if kind=='QUIZ' and r.get('max_attempts') is not None else None,
    } for r in rows]

def teaching_blueprint(user, offering_id):
    if getattr(user,'role',None)!='INSTRUCTOR':
        raise PermissionDeniedError('Only assigned instructors can export course teaching outlines.')
    oid=_offering_access(user,offering_id)
    assignments=fetch_all(f'''SELECT a.ASSIGNMENT_TITLE AS TITLE,
       DBMS_LOB.SUBSTR(a.ASSIGNMENT_DESCRIPTION,2000,1) AS DESCRIPTION,
       a.COMPONENT_ID,ac.COMPONENT_NAME,a.ALLOW_RESUBMISSION,a.SUBMISSION_MODE
       FROM {t('ASSIGNMENT')} a
       LEFT JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=a.COMPONENT_ID
       LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
       WHERE COALESCE(gs.OFFERING_ID,a.OFFERING_ID)=?
       ORDER BY a.ASSIGNMENT_ID FETCH FIRST 101 ROWS ONLY''',(oid,))
    quizzes=fetch_all(f'''SELECT q.QUIZ_TITLE AS TITLE,q.COMPONENT_ID,
       ac.COMPONENT_NAME,q.DURATION_MINUTES,q.MAX_ATTEMPTS
       FROM {t('QUIZ')} q
       LEFT JOIN {t('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=q.COMPONENT_ID
       LEFT JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
       WHERE COALESCE(gs.OFFERING_ID,q.OFFERING_ID)=?
       ORDER BY q.QUIZ_ID FETCH FIRST 101 ROWS ONLY''',(oid,))
    return {'schema':'edusphere-teaching-blueprint-v1',
      'source_offering_id':oid,
      'assignments':safe_projection('ASSIGNMENT',assignments),
      'quizzes':safe_projection('QUIZ',quizzes),
      'draft_only':True,'import_supported':False,
      'excludes':['answers','hidden_tests','question_ids','attempts','submissions','students',
                  'marks','feedback','enrollments','dates','files','coding_config'],
      'note':'Planning and manual reuse only. Import and live publication are not enabled; verify dates and grading before creating activities.'}
