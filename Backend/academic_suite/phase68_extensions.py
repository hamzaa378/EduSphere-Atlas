"""Individual deadline grants. Existing late-submission policy is unchanged."""
from datetime import datetime,date
from academics.registration_eligibility import ident,require_role
from accounts.oracle_identity import oracle_identity
from core.exceptions import BusinessRuleError,NotFoundError,ValidationError,PermissionDeniedError
from .phase45_policy import exact,confirm,text
from .phase43_policy import local_timestamp

def dbid(v):
    try:return ident(oracle_identity(v))
    except (ValueError,ValidationError):raise BusinessRuleError('Invalid stored identity.') from None

def effective_due(base,grant):
    if grant is None:return base
    if not isinstance(base,datetime) or not isinstance(grant,datetime) or (base.tzinfo is None)!=(grant.tzinfo is None):raise BusinessRuleError('Invalid deadline timestamp basis.')
    return max(base,grant)

def state(user,aid,sid,repo,lock=False):
    aid=ident(aid);sid=ident(sid)
    if user.role=='STUDENT':
        require_role(user,'STUDENT')
        if sid!=ident(user.student_id):raise PermissionDeniedError('Own deadline only.')
    else:require_role(user,'ADMIN')
    row=repo.context(aid,lock)
    if not row or not repo.enrolled(sid,dbid(row['offering_id']),lock):raise NotFoundError('Assignment or eligible enrollment not found.')
    prior=repo.latest(aid,sid)
    base=local_timestamp(row['due_local']); grant_state=prior.get('grant_state','GRANTED') if prior else None
    if grant_state not in (None,'GRANTED','REVOKED'):raise BusinessRuleError('Invalid stored grant state.')
    grant=local_timestamp(prior['due_local']) if prior and grant_state=='GRANTED' else None
    result={'assignment_id':aid,'student_id':sid,'revision':dbid(prior['revision']) if prior else 0,'base_due_local':base.isoformat(timespec='microseconds'),'effective_due_local':effective_due(base,grant).isoformat(timespec='microseconds'),'grant_due_local':prior['due_local'] if grant_state=='GRANTED' else None,'grant_state':grant_state,'offering_status':row['offering_status'],'term_end':row['term_end']}
    if user.role=='ADMIN':result['reason']=prior['reason'] if prior else None
    return result,row

def grant(user,aid,sid,payload,repo):
    require_role(user,'ADMIN');exact(payload,'expected_revision confirm new_due_local reason');expected=confirm(payload)
    new=local_timestamp(payload['new_due_local']);reason=text(payload['reason'],200)
    if len(reason)<10 or len(reason.encode('utf8'))>600:raise ValidationError('Reason must be 10–200 characters and at most 600 bytes.')
    with repo.transaction():
        old,row=state(user,aid,sid,repo,True)
        if old['revision']!=expected:raise BusinessRuleError('Deadline grant changed. Reload.')
        if expected>=100:raise BusinessRuleError('Deadline grant history limit reached.')
        if row['offering_status']!='OPEN' or new<=local_timestamp(old['effective_due_local']) or new<=local_timestamp(row['now_local']) or new.date()>date.fromisoformat(row['term_end']):raise ValidationError('Use a later future deadline within an open semester.')
        repo.insert(aid,sid,expected+1,payload['new_due_local'],reason,ident(user.user_id))
        repo.audit(ident(user.user_id),'INDIVIDUAL_DEADLINE_GRANTED',f'assignment={aid}; student={sid}; revision={expected+1}')
        return state(user,aid,sid,repo)[0]
