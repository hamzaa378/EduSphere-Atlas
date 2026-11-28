"""Cohort-pinned registrar certification, using locked published grade records."""
import hashlib,json,re
from collections import defaultdict
from decimal import Decimal,ROUND_HALF_UP
from academics.registration_eligibility import ident,require_role
from core.exceptions import BusinessRuleError,NotFoundError,ValidationError
from .phase45_policy import exact,confirm,text
from .phase68_extensions import dbid
from .phase69_policy import load
from .phase60_progress import policy_preview
from .phase73_grades import reason_value
from .phase47_services import academic_record,student_scope

MAX_SNAPSHOT=400000

def batch_value(value):
    value=text(value,20)
    if len(value.encode('utf8'))>80:raise ValidationError('Invalid cohort identifier.')
    return value

def cohort_state(user,pid,batch,repo):
    require_role(user,'ADMIN');pid=ident(pid);batch=batch_value(batch)
    if not repo.program(pid):raise NotFoundError('Program not found.')
    row=repo.cohort(pid,batch)
    return {'program_id':pid,'batch':batch,'revision':dbid(row['revision']) if row else 0,'policy_revision':dbid(row['policy_revision']) if row else None,'reason':row['reason'] if row else None}

def bind_cohort(user,pid,batch,payload,repo):
    require_role(user,'ADMIN');pid=ident(pid);batch=batch_value(batch);exact(payload,'confirm expected_revision policy_revision reason');expected=confirm(payload);policy_revision=ident(payload['policy_revision']);reason=reason_value(payload['reason'])
    if expected>=1000 or policy_revision>1000:raise ValidationError('Revision exceeds limit.')
    with repo.transaction():
        if not repo.program(pid,True):raise NotFoundError('Program not found.')
        current=cohort_state(user,pid,batch,repo)
        if current['revision']!=expected or current['policy_revision']==policy_revision:raise BusinessRuleError('Cohort changed or policy is unchanged. Reload.')
        if not load(pid,repo,policy_revision)['configured']:raise NotFoundError('Specified program policy revision not found.')
        repo.insert_cohort(pid,batch,expected+1,policy_revision,ident(user.user_id),reason)
        repo.audit(ident(user.user_id),'COHORT_CURRICULUM_BOUND',f'program={pid}; revision={expected+1}; policy={policy_revision}')
        return cohort_state(user,pid,batch,repo)

def encoded(snapshot):
    raw=json.dumps(snapshot,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False)
    if len(raw.encode('ascii'))>MAX_SNAPSHOT:raise BusinessRuleError('Certification snapshot exceeds the supported size.')
    return raw,hashlib.sha256(raw.encode('ascii')).hexdigest()

def cert_state(user,sid,repo):
    sid=student_scope(user,sid);row=repo.latest_certificate(sid)
    if row is None:return {'student_id':sid,'revision':0,'state':'NONE','snapshot':None}
    raw=row['snapshot_json'];digest=row['snapshot_sha256']
    if not isinstance(raw,str) or len(raw)>MAX_SNAPSHOT or not isinstance(digest,str) or not re.fullmatch('[0-9a-f]{64}',digest):raise BusinessRuleError('Invalid stored certification.')
    if not raw.isascii() or hashlib.sha256(raw.encode('ascii')).hexdigest()!=digest:raise BusinessRuleError('Certification integrity mismatch.')
    try:snapshot=json.loads(raw)
    except ValueError as exc:raise BusinessRuleError('Invalid stored certification JSON.') from exc
    if not isinstance(snapshot,dict) or snapshot.get('student_id')!=sid or row['cert_state'] not in ('ISSUED','REVOKED'):raise BusinessRuleError('Certification identity or state mismatch.')
    return {'student_id':sid,'revision':dbid(row['revision']),'state':row['cert_state'],'snapshot':snapshot,'sha256':digest,'issued_at':row['issued_at'],'actor_id':dbid(row['actor_id']),'reason':row['reason'] if user.role=='ADMIN' else None}

def snapshot_for(user,sid,repo):
    require_role(user,'ADMIN');sid=ident(sid)
    student=repo.student(sid)
    if student is None:raise NotFoundError('Student not found.')
    if not student['batch']:raise BusinessRuleError('Student has no cohort identifier.')
    pid=dbid(student['program_id']);batch=batch_value(student['batch']);cohort=repo.cohort(pid,batch)
    if cohort is None:raise BusinessRuleError('Bind this student cohort to a program policy revision first.')
    rev=dbid(cohort['policy_revision']);policy=load(pid,repo,rev)
    if not policy['configured']:raise BusinessRuleError('Cohort policy not found.')
    enrollment=repo.enrollment_readiness(sid)
    if len(enrollment)>1000:raise BusinessRuleError('Enrollment inventory exceeds 1000.')
    if not enrollment:raise BusinessRuleError('No active or completed enrollment records to certify.')
    if any(r['enrollment_status']!='COMPLETED' or not r['published_grade'] or r['lock_state']!='LOCKED' for r in enrollment):raise BusinessRuleError('Every active enrollment must be completed, published and in a locked semester.')
    record=academic_record(user,repo,sid)
    rows=record['records'];expected=[dbid(r['enrollment_id']) for r in enrollment]
    if len(set(expected))!=len(expected) or set(expected)!={r['enrollment_id'] for r in rows} or len(rows)!=len(expected):raise BusinessRuleError('Published record does not match complete enrollment inventory.')
    scenario=policy_preview(record,{'repeat_policy':policy['repeat_policy'],'pass_point':policy['pass_point'],'target_credits':policy['target_credits'],'required_courses':[r['course_code'] for r in policy['required_courses']]},required_ids=[r['course_id'] for r in policy['required_courses']])
    if scenario['status']=='REVIEW_REQUIRED' or scenario['weighted_mean'] is None:raise BusinessRuleError('Resolve duplicate or repeated course review before certification.')
    # Term GPA counts all valid attempts in the term; cumulative uses the cohort's repeat policy.
    terms=defaultdict(list)
    for r in rows:terms[r['semester_id']].append(r)
    sgpa=[]
    for term,items in sorted(terms.items()):
        credits=sum((Decimal(r['credits']) for r in items),Decimal(0));points=sum((Decimal(r['credits'])*Decimal(r['grade_point']) for r in items),Decimal(0))
        if not credits:raise BusinessRuleError('Invalid term credit denominator.')
        sgpa.append({'semester_id':term,'attempted_credits':str(credits),'sgpa':str((points/credits).quantize(Decimal('.01'),rounding=ROUND_HALF_UP))})
    holds=repo.active_hold_count(sid);waiting=repo.waiting(sid)
    result={'format':'EDUSPHERE_ACADEMIC_CERTIFICATE_V1','student_id':sid,'program_id':pid,'batch':batch,'cohort_revision':dbid(cohort['revision']),'policy_revision':rev,'student':{**record['student'],'student_id':sid},'repeat_policy':policy['repeat_policy'],'pass_point':policy['pass_point'],'target_credits':policy['target_credits'],'cgpa':scenario['weighted_mean'],'earned_credits':scenario['qualifying_credits'],'semester_gpa':sgpa,'required_courses':scenario['required_courses'],'selected_attempts':sorted(scenario['selected_attempts'],key=lambda r:r['enrollment_id']),'published_records':sorted(rows,key=lambda r:r['enrollment_id']),'academic_targets_met':scenario['scenario_targets_met'],'active_registration_holds':holds,'pending_waitlist_tickets':waiting,'academic_clearance_eligible':bool(scenario['scenario_targets_met'] and not holds and not waiting),'method':'Term GPA uses all completed term attempts; cumulative GPA and earned credits use the pinned cohort repeat policy. Current grade scale and credits are captured in the snapshot. Academic clearance excludes external financial, disciplinary and degree-conferment checks.'}
    # Scope identifiers and profile must be JSON-safe; repository returns published timestamps as text.
    return result

def preview(user,sid,repo):
    require_role(user,'ADMIN');sid=ident(sid)
    with repo.transaction():
        repo.serialize();repo.lock_student_and_program(sid)
        snap=snapshot_for(user,sid,repo);_,digest=encoded(snap)
        return {'snapshot':snap,'sha256':digest,'current_revision':cert_state(user,sid,repo)['revision'],'official':False}

def issue(user,sid,payload,repo):
    require_role(user,'ADMIN');sid=ident(sid);exact(payload,'confirm expected_revision expected_sha256 grant_academic_clearance reason');rev=confirm(payload);reason=reason_value(payload['reason'])
    digest=payload['expected_sha256'];clear=payload['grant_academic_clearance']
    if rev>=1000 or type(clear) is not bool or not isinstance(digest,str) or not re.fullmatch('[0-9a-f]{64}',digest):raise ValidationError('Invalid certification approval.')
    with repo.transaction():
        repo.serialize();repo.lock_student_and_program(sid)
        old=cert_state(user,sid,repo)
        if old['revision']!=rev:raise BusinessRuleError('Certificate changed. Reload.')
        snap=snapshot_for(user,sid,repo);_,actual=encoded(snap)
        if digest!=actual:raise BusinessRuleError('Certification preview changed. Reload.')
        if clear and not snap['academic_clearance_eligible']:raise BusinessRuleError('Academic clearance requirements are not satisfied.')
        snap['academic_clearance_granted']=clear
        raw,digest=encoded(snap)
        repo.insert_certificate(sid,rev+1,'ISSUED',raw,digest,ident(user.user_id),reason)
        repo.audit(ident(user.user_id),'ACADEMIC_CERTIFICATE_ISSUED',f'student={sid}; revision={rev+1}; academic_clearance={clear}')
        result=cert_state(user,sid,repo)
        if result['revision']!=rev+1 or result['sha256']!=digest or result['state']!='ISSUED':raise BusinessRuleError('Certificate write verification failed.')
        return result

def revoke(user,sid,payload,repo):
    require_role(user,'ADMIN');sid=ident(sid);exact(payload,'confirm expected_revision reason');rev=confirm(payload);reason=reason_value(payload['reason'])
    if rev>=1000:raise ValidationError('Certificate revision limit reached.')
    with repo.transaction():
        repo.serialize();repo.lock_student_and_program(sid)
        old=cert_state(user,sid,repo)
        if old['revision']!=rev or old['state']!='ISSUED':raise BusinessRuleError('No matching active certificate to revoke.')
        raw,digest=encoded(old['snapshot'])
        repo.insert_certificate(sid,rev+1,'REVOKED',raw,digest,ident(user.user_id),reason)
        repo.audit(ident(user.user_id),'ACADEMIC_CERTIFICATE_REVOKED',f'student={sid}; revision={rev+1}')
        result=cert_state(user,sid,repo)
        if result['revision']!=rev+1 or result['state']!='REVOKED':raise BusinessRuleError('Certificate revocation not confirmed.')
        return result
