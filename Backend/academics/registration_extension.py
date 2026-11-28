"""Phase 41 optional persistent policy and isolated waitlist services.
The queue is never an ENROLLMENT row. Promotion uses the original procedure.
"""
import json
from .registration_config import parse_config, policy_for
from .registration_eligibility import ident, require_role, evaluate, decimal_value
from core.exceptions import BusinessRuleError, ValidationError, NotFoundError
from administration.registration_window import revision

MAX_QUEUE=500

def canonical(term,raw):
    if not isinstance(raw,dict) or set(raw)-{'defaults','courses','program_credit_limits'}:raise ValidationError('Invalid persistent policy.')
    base={k:v for k,v in raw.items() if k!='program_credit_limits'}
    try:text=json.dumps(base,separators=(',',':'),sort_keys=True,allow_nan=False)
    except (TypeError,ValueError):raise ValidationError('Invalid policy JSON.') from None
    parsed=parse_config('{"'+str(term)+'":'+text+'}')
    limits=raw.get('program_credit_limits',{})
    if not isinstance(limits,dict) or len(limits)>100:raise ValidationError('Invalid program credit limits.')
    clean={}
    for key,value in limits.items():
        if not isinstance(key,str) or not key.isascii() or not key.isdecimal() or len(key)>10 or str(int(key))!=key:raise ValidationError('Invalid program identifier.')
        ident(int(key));v=decimal_value(value,200)
        if v<=0:raise ValidationError('Credit limit must be positive.')
        clean[key]=str(v)
    # Store original sparse policy, not normalized merged representation.
    text=json.dumps({**base,'program_credit_limits':clean},separators=(',',':'),sort_keys=True,allow_nan=False)
    if len(text.encode('utf8'))>4000:raise ValidationError('Policy exceeds 4000-byte storage limit.')
    return text,parsed,clean

def persistent_policy(term,text,target,program_id=None):
    try:raw=json.loads(text)
    except (TypeError,ValueError):raise BusinessRuleError('Stored registration policy is invalid.') from None
    _,parsed,limits=canonical(term,raw)
    p=dict(policy_for(parsed,target))
    if str(program_id) in limits:p['credit_limit']=limits[str(program_id)]
    return p

def policy_admin(user,term,repo,payload=None):
    require_role(user,'ADMIN');actor=ident(user.user_id);term=ident(term)
    def project(row):
        if row is None:raise NotFoundError('Semester not found.')
        text=row['policy_json']; rev=revision(int(row['revision']))
        if text is not None:canonical(term,json.loads(text))
        return {'semester_id':term,'revision':rev,'policy':json.loads(text) if text is not None else None,'source':'DATABASE' if text is not None else 'DEPLOYMENT_DEFAULT'}
    if payload is None:return project(repo.policy_row(term,lock=False))
    if not isinstance(payload,dict) or set(payload)!={'policy','expected_revision','confirm'} or payload['confirm'] is not True:raise ValidationError('Exact policy fields and confirmation required.')
    expected=revision(payload['expected_revision']);raw=payload['policy'];text=None
    if raw is not None:text,_,_=canonical(term,raw)
    with repo.transaction():
        old=project(repo.policy_row(term,lock=True))
        if old['revision']!=expected:raise BusinessRuleError('Policy changed; reload.')
        if raw is not None:repo.validate_references(raw)
        if old['policy']==(json.loads(text) if text is not None else None):return {**old,'changed':False}
        if expected>=9999999999:raise BusinessRuleError('Revision limit reached.')
        repo.set_policy(term,text,expected);repo.audit(actor,'MASTER_DATA_UPDATED',f'Semester {term} registration rules revision {expected+1}')
        new=project(repo.policy_row(term,lock=False))
        if new['revision']!=expected+1 or new['policy']!=(json.loads(text) if text is not None else None):raise BusinessRuleError('Policy write could not be verified.')
        return {**new,'changed':True}

def check_student(repo,sid,target,policy):
    row=repo.student(sid)
    if row is None or row['student_status']!='ACTIVE' or row['account_status']!='ACTIVE' or row['role']!='STUDENT':raise BusinessRuleError('Student is not eligible.')
    if target['offering_status']!='OPEN' or target['window_status'] not in ('OPEN','UNRESTRICTED'):raise BusinessRuleError('Offering or registration window is closed.')
    result=evaluate(target,repo.history(sid,target),policy(target,sid))
    if result['existing_status'] is not None:raise BusinessRuleError('Existing enrollment record prevents queue entry or promotion.')
    if result['policy_blockers']:raise BusinessRuleError('Registration policy: '+', '.join(result['policy_blockers']))
    return result

def queue_state(repo,oid,sid=None):
    rows=repo.queue(oid)
    if len(rows)>MAX_QUEUE:raise BusinessRuleError('Queue exceeds safe limit.')
    result={'offering_id':oid,'waiting_count':len(rows)}
    if sid is not None:result['position']=next((i+1 for i,r in enumerate(rows) if int(r['student_id'])==sid),None)
    return result

def student_queue(user,oid,repo,policy,action='read'):
    require_role(user,'STUDENT');sid=ident(user.student_id);actor=ident(user.user_id);oid=ident(oid)
    if action=='read':
        if repo.target(oid) is None:raise NotFoundError('Offering not found.')
        return queue_state(repo,oid,sid)
    if action not in ('join','cancel'):raise ValidationError('Invalid queue action.')
    with repo.transaction():
        target=repo.target(oid,lock=True)
        if target is None:raise NotFoundError('Offering not found.')
        state=queue_state(repo,oid,sid)
        if action=='cancel':
            if state['position'] is None:return {**state,'changed':False}
            repo.remove(oid,sid);repo.audit(actor,'WAITLIST_CANCELLED',f'Waitlist cancelled for offering {oid}')
        else:
            check_student(repo,sid,target,policy)
            if state['position'] is not None:return {**state,'changed':False}
            if not state['waiting_count'] and int(target['occupied'])<int(target['capacity']):raise BusinessRuleError('Seat available; enroll directly.')
            if state['waiting_count']>=MAX_QUEUE:raise BusinessRuleError('Queue is full.')
            repo.join(oid,sid);repo.audit(actor,'WAITLIST_JOINED',f'Waitlist joined for offering {oid}; not enrolled')
        return {**queue_state(repo,oid,sid),'changed':True}

def admin_queue(user,oid,repo,payload=None,policy=None):
    require_role(user,'ADMIN');actor=ident(user.user_id);oid=ident(oid)
    if payload is None:
        target=repo.target(oid)
        if target is None:raise NotFoundError('Offering not found.')
        rows=repo.queue(oid)
        if len(rows)>MAX_QUEUE:raise BusinessRuleError('Queue exceeds safe limit.')
        capacity=int(target['capacity']);occupied=int(target['occupied'])
        available=max(0,capacity-occupied)
        state='EMPTY' if not rows else 'CLOSED' if target['offering_status']!='OPEN' or target['window_status'] not in ('OPEN','UNRESTRICTED') else 'FULL' if not available else 'REVIEW_REQUIRED'
        if state=='REVIEW_REQUIRED' and policy is not None:
            try:check_student(repo,int(rows[0]['student_id']),target,policy)
            except BusinessRuleError:state='HEAD_BLOCKED'
            else:state='HEAD_ELIGIBLE_PREVIEW'
        return {'offering_id':oid,'semester_id':int(target['semester_id']),'capacity':capacity,'occupied':occupied,'available':available,'window_status':target['window_status'],'offering_status':target['offering_status'],'allocation_preview':state,'queue':[{'student_id':int(r['student_id']),'position':i+1,'ticket_id':int(r['ticket_id'])} for i,r in enumerate(rows)]}
    if not isinstance(payload,dict) or set(payload)!={'ticket_id','confirm'} or payload['confirm'] is not True:raise ValidationError('Confirm the current head ticket.')
    ticket=ident(payload['ticket_id'])
    with repo.transaction():
        target=repo.target(oid,lock=True)
        if target is None:raise NotFoundError('Offering not found.')
        rows=repo.queue(oid)
        if len(rows)>MAX_QUEUE:raise BusinessRuleError('Queue exceeds safe limit.')
        if not rows or int(rows[0]['ticket_id'])!=ticket:raise BusinessRuleError('Queue head changed; reload.')
        if int(target['occupied'])>=int(target['capacity']):raise BusinessRuleError('No seat available.')
        sid=int(rows[0]['student_id']);check_student(repo,sid,target,policy)
        repo.enroll(sid,oid);repo.remove(oid,sid);repo.audit(actor,'ENROLLMENT_CREATED',f'Waitlist promotion student {sid}, offering {oid}, ticket {ticket}')
        return {'offering_id':oid,'student_id':sid,'promoted':True,'waiting_count':len(rows)-1}

def admin_remove(user,oid,repo,payload):
    require_role(user,'ADMIN');actor=ident(user.user_id);oid=ident(oid)
    if not isinstance(payload,dict) or set(payload)!={'ticket_id','reason','confirm'} or payload['confirm'] is not True:raise ValidationError('Ticket, reason and confirmation required.')
    ticket=ident(payload['ticket_id']);reason=payload['reason']
    if not isinstance(reason,str) or not 10<=len(reason.strip())<=200 or any(ord(c)<32 for c in reason):raise ValidationError('Provide a 10–200 character reason.')
    with repo.transaction():
        if repo.target(oid,lock=True) is None:raise NotFoundError('Offering not found.')
        rows=repo.queue(oid)
        if len(rows)>MAX_QUEUE:raise BusinessRuleError('Queue exceeds safe limit.')
        row=next((r for r in rows if int(r['ticket_id'])==ticket),None)
        if row is None:raise BusinessRuleError('Ticket changed; reload.')
        sid=int(row['student_id']);repo.remove(oid,sid);repo.audit(actor,'WAITLIST_REMOVED',f'Administrator removed waitlist ticket {ticket}, student {sid}, offering {oid}: {reason.strip()}')
        return {'offering_id':oid,'ticket_id':ticket,'removed':True}
