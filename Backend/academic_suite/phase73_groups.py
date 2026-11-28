"""Official text group submissions. Every member confirms the same immutable version."""
from academics.registration_eligibility import ident,require_role
from core.exceptions import ValidationError,BusinessRuleError,NotFoundError,PermissionDeniedError
from .phase45_policy import exact,text
from .phase68_extensions import dbid
from .phase73_grades import reason_value


def authenticated_role(user):
    role=getattr(user,'role',None)
    if role not in ('STUDENT','INSTRUCTOR'):raise PermissionDeniedError('Assigned instructor or team member required.')
    require_role(user,role);return role

def team_context(user,team_id,repo,write=False):
    role=authenticated_role(user);team_id=ident(team_id);team=repo.team(team_id)
    if not team:raise NotFoundError('Official group not found.')
    aid= dbid(team['assignment_id']);oid=dbid(team['offering_id'])
    assignment=repo.assignment(aid)
    if not assignment or dbid(assignment['offering_id'])!=oid or assignment['component_id'] is None:raise BusinessRuleError('Official group assignment context invalid.')
    members=repo.members(team_id)
    ids=[dbid(m['student_id']) for m in members]
    if not 2<=len(ids)<=10 or len(ids)!=len(set(ids)):raise BusinessRuleError('Invalid official group membership.')
    if role=='INSTRUCTOR':
        if not repo.owns(ident(user.instructor_id),oid):raise PermissionDeniedError('Assigned instructor required.')
    elif ident(user.student_id) not in ids or not repo.access(user.student_id,oid,write):raise PermissionDeniedError('Current course membership required.')
    if write and (assignment['submission_mode']!='ANY' or assignment['web_project_mode']!='N' or assignment['allow_resubmission']!='N' or team['team_status']!='OPEN' or not repo.open_offering(oid)):raise BusinessRuleError('This group assignment is not open for official text submissions.')
    return team,assignment,members

def group_list(user,oid,repo):
    role=authenticated_role(user);oid=ident(oid)
    if role=='INSTRUCTOR' and not repo.owns(ident(user.instructor_id),oid):raise PermissionDeniedError('Assigned instructor required.')
    if role=='STUDENT' and not repo.access(ident(user.student_id),oid,False):raise PermissionDeniedError('Course access required.')
    rows=repo.groups(oid,ident(user.student_id) if role=='STUDENT' else None)
    if len(rows)>200:raise BusinessRuleError('Group inventory exceeds 200; select an offering with fewer groups.')
    return {'items':[{'team_id':dbid(r['team_id']),'assignment_id':dbid(r['assignment_id']),'team_name':r['team_name']} for r in rows]}

def create_group(user,oid,payload,repo):
    require_role(user,'INSTRUCTOR');oid=ident(oid);exact(payload,'assignment_id team_name member_ids confirm')
    aid=ident(payload['assignment_id']);name=text(payload['team_name'],100);members=payload['member_ids']
    if payload['confirm'] is not True or not isinstance(members,list) or not 2<=len(members)<=10 or len(name.encode('utf8'))>100:raise ValidationError('Confirm 2–10 frozen members and a team name.')
    members=sorted(ident(v) for v in members)
    if len(set(members))!=len(members):raise ValidationError('Duplicate member.')
    if not repo.owns(ident(user.instructor_id),oid):raise PermissionDeniedError('Assigned instructor required.')
    with repo.transaction():
        repo.lock_assignment(aid);repo.serialize()
        a=repo.assignment(aid)
        if not a or dbid(a['offering_id'])!=oid or a['component_id'] is None or a['submission_mode']!='ANY' or a['web_project_mode']!='N' or a['allow_resubmission']!='N' or not repo.open_offering(oid):raise ValidationError('Choose an open official non-web, non-coding assignment with resubmission disabled.')
        if not repo.owns(ident(user.instructor_id),oid):raise PermissionDeniedError('Assigned instructor required.')
        for sid in members:
            if not repo.access(sid,oid,True) or repo.member_exists(aid,sid) or repo.prior_submission(aid,sid):raise BusinessRuleError('Every member must be actively enrolled with no team or existing submission.')
        tid=repo.create(aid,oid,name,members,ident(user.user_id));repo.audit(ident(user.user_id),'OFFICIAL_GROUP_CREATED',f'team={tid}; assignment={aid}')
        return {'team_id':tid,'created':True}

def group_detail(user,team_id,repo):
    team,a,members=team_context(user,team_id,repo);tid=ident(team_id)
    revision=repo.revision(tid);consents=repo.consents(tid)
    member_ids={dbid(m['student_id']) for m in members};ids={dbid(c['student_id']) for c in consents}
    if not ids<=member_ids or len(ids)!=len(consents) or (consents and not revision):raise BusinessRuleError('Group consent history invalid.')
    if revision and any(dbid(c['revision_id'])!=dbid(revision['revision_id']) for c in consents):raise BusinessRuleError('Group consent revision mismatch.')
    linked=[c for c in consents if c['submission_id'] is not None]
    if linked and (len(linked)!=len(members) or len(consents)!=len(members)):raise BusinessRuleError('Group finalization is inconsistent.')
    return {'team_id':tid,'assignment_id':dbid(team['assignment_id']),'team_name':team['team_name'],'members':[{'student_id':dbid(m['student_id']),'student_name':m['student_name'],'consented':dbid(m['student_id']) in ids} for m in members], 'revision':None if revision is None else {'revision_id':dbid(revision['revision_id']),'project_text':revision['project_text']},'my_consented':user.role=='STUDENT' and ident(user.student_id) in ids,'finalized':len(linked)==len(members),'official_submissions_created':len(linked)}

def propose(user,team_id,payload,repo):
    require_role(user,'STUDENT');team_id=ident(team_id);exact(payload,'project_text confirm')
    body=payload['project_text']
    if payload['confirm'] is not True or not isinstance(body,str) or not body.strip() or len(body.encode('utf8'))>16000:raise ValidationError('Confirm non-empty text of at most 16 KB. The submitted team version is immutable.')
    team,_,_=team_context(user,team_id,repo,True);aid=dbid(team['assignment_id'])
    with repo.transaction():
        repo.lock_assignment(aid);repo.serialize();repo.lock_team(team_id)
        team_context(user,team_id,repo,True)
        if repo.revision(team_id):raise BusinessRuleError('Group already has an immutable final proposal.')
        repo.insert_revision(team_id,ident(user.user_id),body);repo.audit(ident(user.user_id),'OFFICIAL_GROUP_PROPOSED',f'team={team_id}')
        return group_detail(user,team_id,repo)

def consent(user,team_id,payload,repo):
    require_role(user,'STUDENT');team_id=ident(team_id);exact(payload,'revision_id confirm');rid=ident(payload['revision_id'])
    if payload['confirm'] is not True:raise ValidationError('Explicit consent is required.')
    team,_,_=team_context(user,team_id,repo,True);aid=dbid(team['assignment_id']);sid=ident(user.student_id)
    with repo.transaction():
        repo.lock_assignment(aid);repo.serialize();repo.lock_team(team_id)
        team,_,members=team_context(user,team_id,repo,True);oid=dbid(team['offering_id'])
        current=group_detail(user,team_id,repo);revision=current['revision']
        if not revision or revision['revision_id']!=rid:raise BusinessRuleError('Group revision changed or is unavailable.')
        if current['my_consented']:return current  # idempotent repeat
        ids=sorted(dbid(m['student_id']) for m in members)
        if any(not repo.access(mid,oid,True) or repo.prior_submission(aid,mid) for mid in ids):raise BusinessRuleError('Every member must remain enrolled and without a prior individual submission.')
        repo.insert_consent(team_id,sid,rid,ident(user.user_id));repo.audit(ident(user.user_id),'OFFICIAL_GROUP_CONSENT',f'team={team_id}; revision={rid}')
        if len(repo.consents(team_id))==len(ids):
            for mid in ids:
                sub=repo.submit(aid,mid,revision['project_text']);repo.link(team_id,mid,sub)
            repo.audit(ident(user.user_id),'OFFICIAL_GROUP_FINALIZED',f'team={team_id}; count={len(ids)}')
        return group_detail(user,team_id,repo)
