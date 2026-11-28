"""Versioned program policies. Calculations use current published records, not certification."""
from academics.registration_eligibility import ident,require_role,decimal_value
from core.exceptions import BusinessRuleError,NotFoundError,ValidationError
from .phase45_policy import exact,confirm,text
from .phase60_progress import policy_preview
from .phase68_extensions import dbid

def normalize(payload):
    exact(payload,'expected_revision confirm repeat_policy pass_point target_credits required_course_ids reason')
    revision=confirm(payload);mode=payload['repeat_policy']
    if mode not in ('REVIEW','HIGHEST_GRADE'):raise ValidationError('Invalid repeat policy.')
    point=decimal_value(payload['pass_point'],10);credits=decimal_value(payload['target_credits'],1000)
    if not point or not credits:raise ValidationError('Positive threshold and target required.')
    ids=payload['required_course_ids']
    if not isinstance(ids,list) or len(ids)>100:raise ValidationError('At most 100 required courses.')
    ids=[ident(c) for c in ids]
    if len(set(ids))!=len(ids):raise ValidationError('Duplicate required course.')
    reason=text(payload['reason'],200)
    if len(reason)<10 or len(reason.encode('utf8'))>600:raise ValidationError('Provide a policy reason of 10–200 characters, at most 600 bytes.')
    return revision,mode,point,credits,sorted(ids),reason

def load(pid,repo,revision=None):
    row=repo.latest_policy(pid) if revision is None else repo.policy_revision(pid,revision)
    if row is None:return {'program_id':pid,'revision':0,'configured':False}
    actual=dbid(row['revision'])
    if revision is not None and actual!=revision:raise BusinessRuleError('Requested policy revision mismatch.')
    revision=actual;items=repo.requirements(pid,revision)
    if row['repeat_policy'] not in ('REVIEW','HIGHEST_GRADE') or not decimal_value(row['pass_point'],10) or not decimal_value(row['target_credits'],1000):raise BusinessRuleError('Invalid stored policy.')
    if len(items)>100 or decimal_value(row['required_count'],100)!=len(items):raise BusinessRuleError('Policy requirements exceed limit.')
    if any(dbid(r['program_id'])!=pid for r in items):raise BusinessRuleError('Required course no longer belongs to program. Review policy.')
    ids=[dbid(r['course_id']) for r in items]
    if len(set(ids))!=len(ids):raise BusinessRuleError('Duplicate required course.')
    return {'program_id':pid,'revision':revision,'configured':True,'repeat_policy':row['repeat_policy'],'pass_point':str(decimal_value(row['pass_point'],10)),'target_credits':str(decimal_value(row['target_credits'],1000)),'required_courses':[{'course_id':dbid(r['course_id']),'course_code':r['course_code'],'course_name':r['course_name']} for r in items],'reason':row['reason']}

def admin_policy(user,pid,repo,payload=None):
    require_role(user,'ADMIN');pid=ident(pid)
    if payload is None:
        if not repo.program(pid):raise NotFoundError('Program not found.')
        return load(pid,repo)
    expected,mode,point,credits,ids,reason=normalize(payload)
    with repo.transaction():
        if not repo.program(pid,True):raise NotFoundError('Program not found.')
        previous=load(pid,repo)
        if previous['revision']!=expected:raise BusinessRuleError('Policy changed. Reload.')
        if expected>=1000:raise BusinessRuleError('Policy revision limit reached.')
        if not repo.valid_courses(pid,ids):raise ValidationError('Required courses must belong to this program.')
        repo.insert_policy(pid,expected+1,mode,point,credits,reason,ident(user.user_id),ids)
        repo.audit(ident(user.user_id),'PROGRAM_PROGRESS_POLICY_SAVED',f'program={pid}; revision={expected+1}')
        return load(pid,repo)

def report(user,sid,repo,record_loader):
    if sid is None:require_role(user,'STUDENT');target=ident(user.student_id)
    else:require_role(user,'ADMIN');target=ident(sid)
    pid=repo.student_program(target)
    if pid is None:raise NotFoundError('Student program not found.')
    policy=load(dbid(pid),repo)
    if not policy['configured']:return {'policy':policy,'report':None,'official':False}
    record=record_loader(user,sid)
    if repo.student_program(target)!=pid:raise BusinessRuleError('Student program changed. Reload.')
    scenario=policy_preview(record,{'repeat_policy':policy['repeat_policy'],'pass_point':policy['pass_point'],'target_credits':policy['target_credits'],'required_courses':[r['course_code'] for r in policy['required_courses']]},required_ids=[r['course_id'] for r in policy['required_courses']])
    scenario['note']='Saved program policy applied to current published completed attempts and current credit/grade scale. No cohort-specific curriculum, official transcript, graduation approval or historical grade-scale snapshot.'
    return {'policy':{k:v for k,v in policy.items() if k!='reason' or user.role=='ADMIN'},'report':scenario,'official':False}
