"""Conservative early-term section transfer, with signed, actor-bound preview."""
import hashlib,hmac,json,re,time
from academics.registration_eligibility import ident,require_role,evaluate,interval,MAX_ROSTER
from academic_suite.phase45_policy import text
from core.exceptions import ValidationError,BusinessRuleError,NotFoundError


def plan(sid,source,destination,repo,policy):
    old,new=repo.target(source),repo.target(destination)
    if old is None or new is None:raise NotFoundError('Offering not found.')
    if (old['course_id'],old['semester_id'])!=(new['course_id'],new['semester_id']):
        raise ValidationError('Select two sections of the same course and semester.')
    student=repo.student(sid)
    if not student:raise NotFoundError('Student not found.')
    history=repo.history(sid,new)
    if len(history)>MAX_ROSTER:raise BusinessRuleError("Registration history exceeds safe transfer limit.")
    original=[r for r in history if int(r['offering_id'])==source]
    blockers=[]
    if len(original)!=1 or original[0]['enrollment_status']!='ENROLLED':blockers.append('SOURCE_NOT_ACTIVE')
    if any(int(r['offering_id'])==destination for r in history):blockers.append('DESTINATION_HISTORY_EXISTS')
    if student['student_status']!='ACTIVE' or student['account_status']!='ACTIVE' or student['role']!='STUDENT':blockers.append('INACTIVE_STUDENT')
    if old['offering_status']!='OPEN' or new['offering_status']!='OPEN':blockers.append('OFFERING_NOT_OPEN')
    if new['window_status'] not in ('OPEN','UNRESTRICTED'):blockers.append('REGISTRATION_WINDOW_CLOSED')
    if int(new['capacity'])<=int(new['occupied']):blockers.append('DESTINATION_FULL')
    if repo.queue_priority(destination):blockers.append('WAITLIST_PRIORITY')
    # This deliberately excludes transfers after the semester has begun or after
    # teaching/assessment structures exist at the source. No activity is moved.
    early=repo.early_unused(sid,source,int(old['semester_id']))
    if not early:blockers.append('SOURCE_NOT_EARLY_UNUSED')
    projected=[r for r in history if int(r['offering_id'])!=source]
    config=policy(new,sid)
    result=evaluate(new,projected,{**config,'prevent_duplicate':True,'prevent_clash':True})
    blockers+=result['policy_blockers']
    if not interval(new):blockers.append('DESTINATION_SLOT_UNKNOWN')
    return {'student_id':sid,'source_offering_id':source,'destination_offering_id':destination,'semester_id':int(old['semester_id']),'course_id':int(old['course_id']),'destination_capacity':int(new['capacity']),'destination_occupied':int(new['occupied']),'destination_slot':interval(new),'registration':result,'blockers':sorted(set(blockers)),'can_commit':not blockers,'write_enabled':bool(repo.write_enabled())}


def signature(secret,actor,stamp,p,reason):
    return hmac.new(secret.encode(),json.dumps(['edu65-transfer',actor,stamp,p,reason],sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest()


def transfer(user,payload,repo,policy,secret,*,commit=False,now=None):
    require_role(user,'ADMIN');actor=ident(user.user_id)
    keys={'student_id','source_offering_id','destination_offering_id','reason'}|({'confirm','preview_token'} if commit else set())
    if not isinstance(payload,dict) or set(payload)!=keys:raise ValidationError('Invalid transfer fields.')
    sid,source,destination=(ident(payload[k]) for k in ('student_id','source_offering_id','destination_offering_id'))
    if source==destination:raise ValidationError('Choose different sections.')
    reason=text(payload['reason'],160)
    if len(reason)<10 or len(reason.encode('utf8'))>320:raise ValidationError('Provide a reason of at least 10 characters and at most 320 bytes.')
    now=int(time.time() if now is None else now)
    if not commit:
        p=plan(sid,source,destination,repo,policy)
        return {**p,'read_only':True,'preview_token':f'{now}.{signature(secret,actor,now,p,reason)}' if p['can_commit'] and p['write_enabled'] else None}
    if not repo.write_enabled():raise BusinessRuleError('Transfer writes are disabled pending native acceptance.')
    token=payload['preview_token']
    if payload['confirm'] is not True or not isinstance(token,str) or not re.fullmatch(r'[0-9]{1,12}\.[a-f0-9]{64}',token):raise ValidationError('Explicit confirmation and preview required.')
    stamp,digest=token.split('.');stamp=int(stamp)
    if not 0<=now-stamp<=600:raise ValidationError('Transfer preview expired.')
    with repo.transaction():
        repo.lock_bundle(sorted((source,destination)))
        p=plan(sid,source,destination,repo,policy)
        if not p['can_commit'] or not p['write_enabled'] or not hmac.compare_digest(digest,signature(secret,actor,stamp,p,reason)):raise BusinessRuleError('Transfer changed; generate a new preview.')
        repo.drop(sid,source)
        repo.enroll(sid,destination)
        repo.audit(actor,'SECTION_TRANSFER',f'student={sid}; source={source}; destination={destination}; reason={reason}')
    return {'transferred':True,'student_id':sid,'source_offering_id':source,'destination_offering_id':destination,'read_only':False}
