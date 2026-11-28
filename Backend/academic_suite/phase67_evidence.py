"""Persistent versioned textual research evidence, independent of milestone approval."""
from academics.registration_eligibility import ident, require_role
from core.exceptions import BusinessRuleError, NotFoundError, PermissionDeniedError, ValidationError
from .phase45_policy import project_access, exact, confirm
from attendance.phase53_review import number

MAX_VERSIONS = 20

def bounded_text(value, limit):
    if not isinstance(value,str) or not value.strip() or len(value.strip().encode('utf-8')) > limit or any(ord(c)<32 and c not in '\n\t' for c in value):
        raise ValidationError('Invalid or oversized text.')
    return value.strip()

def context(user,sid,term,num,repo,lock=False):
    sid,term,num=map(ident,(sid,term,num))
    row=repo.project(sid,term,lock=lock);project_access(user,row)
    milestone=next((m for m in repo.milestones(sid,term) if number(m['milestone_no'])==num),None)
    if milestone is None:raise NotFoundError('Milestone not found.')
    return row,milestone

def history(repo,sid,term,num):
    rows=repo.evidence(sid,term,num)
    if len(rows)>MAX_VERSIONS:raise BusinessRuleError('Evidence inventory exceeds limit.')
    for i,r in enumerate(rows,1):
        if number(r['version_no'])!=i or r['status'] not in ('SUBMITTED','ACKNOWLEDGED','REVISION_REQUIRED') or (i<len(rows) and r['status']!='REVISION_REQUIRED'):
            raise BusinessRuleError('Inconsistent evidence history.')
    return rows

def versions(user,sid,term,num,repo):
    # Parent lock keeps access and evidence projection consistent with reassignment.
    with repo.transaction():
        p,m=context(user,sid,term,num,repo,True)
        rows=history(repo,sid,term,num)
        items=[{**{k:r[k] for k in ('body','status','feedback','submitted_at','reviewed_at')},'version_no':number(r['version_no'])} for r in rows]
        return {'project_revision':number(p['revision']),'project_status':p['status'],'milestone_status':m['status'],'items':items,'max_versions':MAX_VERSIONS}

def submit(user,sid,term,num,payload,repo):
    require_role(user,'STUDENT');exact(payload,'expected_revision confirm body');expected=confirm(payload)
    body=bounded_text(payload['body'],3000)
    with repo.transaction():
        p,m=context(user,sid,term,num,repo,True)
        if p['status']!='ACTIVE' or m['status']=='ACCEPTED' or number(p['revision'])!=expected:raise BusinessRuleError('Project or milestone changed. Reload.')
        rows=history(repo,sid,term,num)
        if len(rows)>=MAX_VERSIONS:raise BusinessRuleError('Evidence version limit reached.')
        if rows and rows[-1]['status']!='REVISION_REQUIRED':raise BusinessRuleError('Wait for review or a revision request before submitting again.')
        v=len(rows)+1
        repo.insert_evidence(sid,term,num,v,body,ident(user.user_id))
        repo.bump(sid,term,expected)
        repo.audit(ident(user.user_id),'RESEARCH_EVIDENCE_SUBMITTED',f'student={sid}; semester={term}; milestone={num}; version={v}')
    return {'version_no':v,'status':'SUBMITTED','project_revision':expected+1}

def review(user,sid,term,num,payload,repo):
    if not getattr(user,'is_authenticated',False) or user.role not in ('ADMIN','INSTRUCTOR'):raise PermissionDeniedError('Staff only.')
    exact(payload,'expected_revision confirm version_no status feedback');expected=confirm(payload);v=ident(payload['version_no'])
    status=payload['status'];feedback=bounded_text(payload['feedback'],1000)
    if status not in ('ACKNOWLEDGED','REVISION_REQUIRED'):raise ValidationError('Invalid evidence review status.')
    with repo.transaction():
        p,m=context(user,sid,term,num,repo,True)
        if p['status']!='ACTIVE' or m['status']=='ACCEPTED' or number(p['revision'])!=expected:raise BusinessRuleError('Project or milestone changed. Reload.')
        rows=history(repo,sid,term,num)
        if not rows or number(rows[-1]['version_no'])!=v or rows[-1]['status']!='SUBMITTED':raise BusinessRuleError('Only the latest pending evidence can be reviewed.')
        repo.review_evidence(sid,term,num,v,status,feedback,ident(user.user_id))
        repo.bump(sid,term,expected)
        repo.audit(ident(user.user_id),'RESEARCH_EVIDENCE_REVIEWED',f'student={sid}; semester={term}; milestone={num}; version={v}; status={status}')
    return {'version_no':v,'status':status,'project_revision':expected+1}


def portfolio(user,sid,term,repo):
    """One authorized, revision-consistent export of all textual evidence.
    No submission changes or approval, and no attachments or hidden identifiers.
    """
    sid,term=map(ident,(sid,term))
    with repo.transaction():
        p=repo.project(sid,term,lock=True);project_access(user,p)
        milestones=repo.milestones(sid,term)
        if len(milestones)>20:raise BusinessRuleError('Milestone inventory exceeds export limit.')
        seen=set();items=[]
        for m in milestones:
            n=ident(number(m['milestone_no']))
            if n in seen:raise BusinessRuleError('Duplicate milestone.')
            seen.add(n)
            rows=history(repo,sid,term,n)
            items.append({'milestone_no':n,**{k:m[k] for k in ('title','due_date','status','feedback')},'evidence':[{'version_no':number(r['version_no']),**{k:r[k] for k in ('body','status','feedback','submitted_at','reviewed_at')}} for r in rows]})
        return {'format':'EDUSPHERE_RESEARCH_EVIDENCE_V1','student_id':sid,'semester_id':term,'project_revision':number(p['revision']),'title':p['title'],'project_status':p['status'],'milestones':items,'official':False,'note':'Private textual evidence export. Not a thesis defense approval or degree certificate.'}
