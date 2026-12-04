"""Private advisory activity plan. Bounded source projections, no grades or predictions."""
from datetime import datetime,timedelta,timezone
from django.conf import settings
from core.exceptions import PermissionDeniedError,BusinessRuleError
from .services import schedule,_course_ids
from .phase55_tasks import enrich_student_schedule
from .phase64_productivity import historical_tasks
from learning.services import dashboard


def _id(value):
    try:
        n=int(value)
        if isinstance(value,bool) or n!=value or not 1<=n<=2147483647:raise ValueError()
        return n
    except (ValueError,TypeError,OverflowError):raise BusinessRuleError('Invalid course or activity identifier.')


def instant(value):
    try:
        dt=datetime.fromisoformat(value)
        if dt.tzinfo is None:raise ValueError()
        return dt.astimezone(timezone.utc)
    except (ValueError,TypeError,OverflowError):raise BusinessRuleError('Invalid activity timestamp.')


def build(learning,upcoming,history,scope,now):
    if len(learning['courses'])>100 or len(upcoming['events'])>250 or len(history['items'])>30:raise BusinessRuleError('Planning inventory exceeds supported size.')
    courses={};seen=set();actions=[];partial=bool(learning.get('truncated') or upcoming.get('truncated') or history.get('has_more') or history.get('limit_reached'))
    for row in learning['courses']:
        oid=_id(row['offering_id'])
        if oid not in scope or oid in courses:raise BusinessRuleError('Course inventory changed. Refresh your plan.')
        total,done=row['total_lessons'],row['completed_lessons']
        if type(total) is not int or type(done) is not int or not 0<=done<=total:raise BusinessRuleError('Invalid lesson progress.')
        goal=row.get('weekly_minutes')
        courses[oid]={'offering_id':oid,'course_code':str(row['course_code']),'course_name':str(row['course_name']), 'published_lessons':total,'recorded_completed':done,'weekly_goal_minutes':int(goal) if goal is not None else None,'due_7_days':0,'past_due_review':0}
    def add(row,kind,aid,at,reason):
        oid=_id(row['offering_id']); key=(oid,kind,aid)
        if oid not in scope:raise BusinessRuleError('Course access changed. Refresh your plan.')
        if key in seen:return
        seen.add(key)
        if oid not in courses:raise BusinessRuleError('Course inventory changed. Refresh your plan.')
        field='due_7_days' if reason=='UPCOMING' else 'past_due_review'
        courses[oid][field]+=1
        actions.append({'offering_id':oid,'kind':kind,'activity_id':aid,'title':str(row['title'])[:200], 'at':at.isoformat(),'reason':reason,'course_code':courses[oid]['course_code']})
    for row in upcoming['events']:
        if _id(row['offering_id']) not in scope:raise BusinessRuleError('Course access changed. Refresh your plan.')
        if row['kind'] not in ('ASSIGNMENT','QUIZ_CLOSE') or row.get('is_practice') is not False or row.get('progress') not in ('NO_SUBMISSION_RECORDED','STARTED_OR_DRAFT'):continue
        at=instant(row['at'])
        if now<=at<=now+timedelta(days=7):
            prefix,aid=row['id'].split(':',1)
            if prefix!=row['kind'] or not aid.isascii() or not aid.isdigit():raise BusinessRuleError('Invalid schedule identifier.')
            add(row,'QUIZ' if prefix=='QUIZ_CLOSE' else prefix,_id(int(aid)),at,'UPCOMING')
    for row in history['items']:
        if _id(row['offering_id']) not in scope:raise BusinessRuleError('Course access changed. Refresh your plan.')
        if row['kind'] not in ('ASSIGNMENT','QUIZ') or row.get('is_practice')!='N' or row.get('progress') not in ('NO_SUBMISSION_RECORDED','STARTED_OR_DRAFT'):continue
        at=instant(row['deadline'])
        if now-timedelta(days=14)<=at<now:add(row,row['kind'],_id(row['activity_id']),at,'REVIEW_PAST_DEADLINE')
    actions.sort(key=lambda r:(r['reason']!='UPCOMING',r['at'],r['offering_id'],r['kind'],r['activity_id']))
    return {'generated_at':now.isoformat(),'partial':partial or len(actions)>25,'courses':list(courses.values()),'actions':actions[:25], 'note':'Advisory submission evidence only. Group submissions and accommodations may require instructor confirmation. Lesson completion is self-reported; no eligibility, grade or risk prediction.'}


def report(user):
    if user.role!='STUDENT' or not user.student_id:raise PermissionDeniedError('Student identity required.')
    scope=set(_course_ids(user));now=datetime.now(timezone.utc)
    if len(scope)>100:raise BusinessRuleError('Too many active classes for a combined plan. Open individual courses.')
    learning=dashboard(user);upcoming=enrich_student_schedule(user,schedule(user))
    history=historical_tasks(user,14,extensions_enabled=bool(getattr(settings,'EDU69_INSTITUTIONAL_ENABLED',False)),revocations_enabled=bool(getattr(settings,'EDU75_FINAL_WORKFLOWS_ENABLED',False)))
    if scope!=set(_course_ids(user)):raise BusinessRuleError('Course access changed. Refresh your plan.')
    return build(learning,upcoming,history,scope,now)
