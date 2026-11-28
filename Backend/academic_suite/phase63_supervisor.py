"""Revision-guarded administrator reassignment; no new project or milestone rows."""
from academics.registration_eligibility import ident,require_role
from core.exceptions import BusinessRuleError,NotFoundError,ValidationError
from .phase45_policy import exact,confirm,text

def reassign(user,sid,term,payload,repo):
    require_role(user,'ADMIN');sid,term=ident(sid),ident(term)
    exact(payload,'expected_revision confirm supervisor_id reason');expected=confirm(payload)
    sup=ident(payload['supervisor_id']);reason=text(payload['reason'],160)
    if len(reason)<10:raise ValidationError('Provide a 10–160 character reason.')
    with repo.transaction():
        row=repo.project(sid,term,lock=True)
        if not row:raise NotFoundError('Project not found.')
        if row['status']!='ACTIVE' or int(row['revision'])!=expected or expected>=2147483647:raise BusinessRuleError('Project changed or is completed. Reload.')
        old=int(row['supervisor_id'])
        if old==sup:raise ValidationError('Select a different supervisor.')
        if not repo.active_supervisor(sup):raise BusinessRuleError('Active instructor account required.')
        repo.reassign(sid,term,sup,expected)
        repo.audit(ident(user.user_id),'RESEARCH_SUPERVISOR_REASSIGNED',f'student={sid}; semester={term}; old={old}; new={sup}; revision={expected+1}; reason={reason}')
    return {'student_id':sid,'semester_id':term,'supervisor_id':sup,'revision':expected+1,'status':'ACTIVE'}
