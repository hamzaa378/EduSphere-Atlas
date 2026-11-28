"""Atomic same-semester registration, including mutually dependent co-requisites."""
import hashlib,hmac,json,re,time
from .registration_eligibility import ident,require_role,evaluate
from core.exceptions import ValidationError,BusinessRuleError,NotFoundError
MAX_BUNDLE=8

def bundle_plan(sid,ids,repo,policy):
    student=repo.student(sid)
    if not student or student['student_status']!='ACTIVE' or student['account_status']!='ACTIVE' or student['role']!='STUDENT':raise BusinessRuleError('Student not eligible.')
    targets=[repo.target(oid) for oid in ids]
    if any(t is None for t in targets):raise NotFoundError('Offering unavailable.')
    if len({int(t['semester_id']) for t in targets})!=1:raise ValidationError('Bundle must be in one semester.')
    if len({int(t['course_id']) for t in targets})!=len(targets):raise ValidationError('One section per course in a bundle.')
    history=repo.history(sid,targets[0]); items=[]
    known={int(r['offering_id']) for r in history}
    for t in targets:
        oid=int(t['offering_id']); blockers=[]
        if oid in known:blockers.append('EXISTING_ENROLLMENT')
        if t['offering_status']!='OPEN':blockers.append('OFFERING_NOT_OPEN')
        if t['window_status'] not in ('OPEN','UNRESTRICTED'):blockers.append('REGISTRATION_WINDOW_CLOSED')
        if int(t['occupied'])>=int(t['capacity']):blockers.append('INSUFFICIENT_CAPACITY')
        if repo.queue_priority(oid):blockers.append('WAITLIST_PRIORITY')
        # Simulate other new courses only; never overwrite actual enrollment history.
        projected=history+[{**other,'enrollment_status':'ENROLLED'} for other in targets if int(other['offering_id'])!=oid and int(other['offering_id']) not in known]
        result=evaluate(t,projected,policy(t,sid));blockers+=result['policy_blockers']
        items.append({'offering_id':oid,'occupied':int(t['occupied']),'capacity':int(t['capacity']),'registration':result,'blockers':blockers})
    return {'semester_id':int(targets[0]['semester_id']),'offerings':items,'can_commit':all(not i['blockers'] for i in items)}

def sign(secret,actor,stamp,plan):
    return hmac.new(secret.encode(),json.dumps(['edu41-bundle',actor,stamp,plan],sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest()

def bundle(user,data,repo,policy,secret,*,commit=False,now=None):
    require_role(user,'STUDENT');sid=ident(user.student_id);actor=ident(user.user_id)
    keys={'offering_ids'}|({'confirm','preview_token'} if commit else set())
    if not isinstance(data,dict) or set(data)!=keys:raise ValidationError('Exact bundle fields required.')
    ids=data['offering_ids']
    if not isinstance(ids,list) or not 2<=len(ids)<=MAX_BUNDLE:raise ValidationError('Select 2–8 courses.')
    ids=sorted(ident(i) for i in ids)
    if len(set(ids))!=len(ids):raise ValidationError('Duplicate offering selection.')
    now=int(time.time() if now is None else now)
    if not commit:
        p=bundle_plan(sid,ids,repo,policy);return {**p,'read_only':True,'preview_token':str(now)+'.'+sign(secret,actor,now,p) if p['can_commit'] else None}
    if data['confirm'] is not True or not isinstance(data['preview_token'],str) or len(data['preview_token'])>100:raise ValidationError('Explicit confirmation and preview required.')
    try:
        stamp,digest=data['preview_token'].split('.');stamp=int(stamp)
        if not 0<=now-stamp<=600 or not re.fullmatch('[a-f0-9]{64}',digest):raise ValueError()
    except (TypeError,ValueError):raise ValidationError('Invalid or expired bundle preview.') from None
    with repo.transaction():
        repo.lock_bundle(ids)
        p=bundle_plan(sid,ids,repo,policy)
        if not p['can_commit'] or not hmac.compare_digest(digest,sign(secret,actor,stamp,p)):raise BusinessRuleError('Bundle changed; preview again.')
        for oid in ids:
            repo.enroll(sid,oid);repo.audit(actor,'ENROLLMENT_CREATED',f'Bundle enrolled student {sid} in offering {oid}')
    return {'semester_id':p['semester_id'],'offering_ids':ids,'enrolled_count':len(ids),'read_only':False}
