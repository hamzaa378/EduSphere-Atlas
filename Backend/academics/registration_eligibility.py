"""Phase 40 registration eligibility. Pure policy evaluation, no database I/O.
Policies are supplied by institutional configuration, not by student requests.
"""
from decimal import Decimal, InvalidOperation
import re
from core.exceptions import BusinessRuleError, ValidationError, PermissionDeniedError, NotFoundError

MAX_ROSTER = 200
MAX_REQUIREMENTS = 30
DAYS = {'MONDAY','TUESDAY','WEDNESDAY','THURSDAY','FRIDAY','SATURDAY','SUNDAY'}


def ident(value):
    if type(value) is not int or not 0 < value <= 2147483647:
        raise ValidationError('Positive integer identifier required.')
    return value


def decimal_value(value, upper=10000):
    try:
        if isinstance(value, bool): raise ValueError()
        d = Decimal(str(value))
        if not d.is_finite() or not 0 <= d <= upper or d != d.quantize(Decimal('0.01')):
            raise ValueError()
        return d
    except (InvalidOperation, ValueError, TypeError):
        raise ValidationError('Invalid credit or grade-point value.') from None


def normalize_policy(raw):
    if not isinstance(raw, dict) or set(raw) - {'credit_limit','prevent_duplicate','prevent_clash','prerequisites','corequisites'}:
        raise ValidationError('Invalid registration policy fields.')
    p = {'credit_limit':None,'prevent_duplicate':False,'prevent_clash':False,'prerequisites':{},'corequisites':[]}
    for key in ('prevent_duplicate','prevent_clash'):
        if key in raw:
            if type(raw[key]) is not bool: raise ValidationError('Policy flags must be boolean.')
            p[key] = raw[key]
    if raw.get('credit_limit') is not None:
        limit = decimal_value(raw['credit_limit'], 200)
        if limit <= 0: raise ValidationError('Credit limit must be positive.')
        p['credit_limit'] = str(limit)
    req = raw.get('prerequisites',{})
    co = raw.get('corequisites',[])
    if not isinstance(req,dict) or len(req)>MAX_REQUIREMENTS or not isinstance(co,list) or len(co)>MAX_REQUIREMENTS:
        raise ValidationError('Invalid or excessive course requirements.')
    for key, value in req.items():
        if not isinstance(key,str) or not re.fullmatch(r'[1-9][0-9]{0,9}',key): raise ValidationError('Invalid prerequisite course identifier.')
        ident(int(key)); grade=decimal_value(value,10)
        if grade <= 0: raise ValidationError('Prerequisite grade threshold must be positive.')
        p['prerequisites'][key]=str(grade)
    p['corequisites']=sorted(ident(x) for x in co)
    if len(set(co))!=len(co): raise ValidationError('Duplicate co-requisite.')
    return p


def interval(row):
    day,start,end=(row.get(k) for k in ('slot_day','start_time','end_time'))
    if day not in DAYS or not all(isinstance(x,str) and re.fullmatch(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]',x) for x in (start,end)) or start>=end:
        return None
    return day,start,end


def evaluate(target, history, policy):
    """Only ENROLLED and COMPLETED in target term consume credits; only published,
    earlier-term COMPLETED grades qualify as prerequisites. No guessed passing grade.
    Co-requisite must already be active in target term
    (passing earlier is not assumed: use prerequisite instead if institution wants it).
    """
    if len(history)>MAX_ROSTER: raise BusinessRuleError('Registration history exceeds safe evaluation limit.')
    hold=policy.get("_registration_hold",False) if isinstance(policy,dict) else False
    if type(hold) is not bool:raise ValidationError("Invalid internal hold state.")
    p=normalize_policy({k:v for k,v in policy.items() if k!="_registration_hold"} if isinstance(policy,dict) else policy)
    oid,course,term=(int(target[k]) for k in ('offering_id','course_id','semester_id'))
    if str(course) in p['prerequisites'] or course in p['corequisites']:
        raise ValidationError('Course cannot require itself.')
    seen=set(); active=[]; prior={}; current=Decimal('0'); existing=None
    for r in history:
        rid=int(r['offering_id']); status=r['enrollment_status']; cid=int(r['course_id'])
        if rid in seen: raise BusinessRuleError('Inconsistent enrollment history.')
        seen.add(rid)
        if rid==oid: existing=status
        if int(r['semester_id'])==term and status in ('ENROLLED','COMPLETED'):
            current+=decimal_value(r['credits']); active.append(r)
        if status=='COMPLETED' and r.get('prior_term') in (1,True) and r.get('grade_point') is not None:
            gp=decimal_value(r['grade_point'],10); prior[cid]=max(prior.get(cid,Decimal('0')),gp)
    projected=current+(Decimal('0') if existing in ('ENROLLED','COMPLETED') else decimal_value(target['credits']))
    duplicate=sorted(int(r['offering_id']) for r in active if int(r['course_id'])==course and int(r['offering_id'])!=oid)
    clashes=[]; unknown=[]; slot=interval(target)
    for r in active:
        if int(r['offering_id'])==oid or r['enrollment_status']!='ENROLLED' or r.get('offering_status') in ('CANCELLED','COMPLETED'):continue
        other=interval(r)
        if not slot or not other: unknown.append(int(r['offering_id']))
        elif slot[0]==other[0] and slot[1]<other[2] and other[1]<slot[2]: clashes.append(int(r['offering_id']))
    missing_pre=sorted(int(k) for k,v in p['prerequisites'].items() if prior.get(int(k),Decimal('-1'))<Decimal(v))
    concurrent={int(r['course_id']) for r in active if r['enrollment_status']=='ENROLLED' and r.get('offering_status') not in ('CANCELLED','COMPLETED')}
    missing_co=sorted(set(p['corequisites'])-concurrent)
    blockers=["REGISTRATION_HOLD"] if hold else []
    if p['prevent_duplicate'] and duplicate: blockers.append('DUPLICATE_COURSE')
    if p['prevent_clash'] and clashes: blockers.append('TIMETABLE_CLASH')
    if p['prevent_clash'] and unknown: blockers.append('TIMETABLE_UNVERIFIABLE')
    if p['credit_limit'] is not None and projected>Decimal(p['credit_limit']): blockers.append('CREDIT_LIMIT')
    if missing_pre: blockers.append('PREREQUISITES_MISSING')
    if missing_co: blockers.append('COREQUISITES_MISSING')
    return {'offering_id':oid,'semester_id':term,'course_id':course,'existing_status':existing,
            'current_credits':str(current),'projected_credits':str(projected),'duplicate_offerings':duplicate,
            'clashing_offerings':sorted(clashes),'unknown_schedule_offerings':sorted(unknown),
            'missing_prerequisite_ids':missing_pre,'missing_corequisite_ids':missing_co,
            'policy_blockers':blockers,'policy':p}


def require_role(user, role):
    if getattr(user,'role',None)!=role or not getattr(user,'is_authenticated',False):
        raise PermissionDeniedError('Registration access denied.')


def preview(user, oid, repo, policy_for, *, admin_student_id=None):
    if admin_student_id is None:
        require_role(user,'STUDENT'); sid=ident(user.student_id)
    else:
        require_role(user,'ADMIN'); sid=ident(admin_student_id)
    oid=ident(oid)
    target=repo.target(oid)
    if target is None: raise NotFoundError('Offering not found.')
    student=repo.student(sid)
    if student is None: raise NotFoundError('Student not found.')
    result=evaluate(target,repo.history(sid,target),policy_for(target))
    general=[]
    if student['student_status']!='ACTIVE' or student['account_status']!='ACTIVE' or student['role']!='STUDENT':general.append('INACTIVE_OR_INELIGIBLE')
    if target['offering_status']!='OPEN':general.append('OFFERING_NOT_OPEN')
    if target['window_status'] not in ('OPEN','UNRESTRICTED'):general.append('REGISTRATION_WINDOW_CLOSED')
    if int(target['occupied'])>=int(target['capacity']):general.append('INSUFFICIENT_CAPACITY')
    if result['existing_status'] is not None:general.append('EXISTING_ENROLLMENT')
    result['blockers']=general+result['policy_blockers'];result['eligible_preview']=not result['blockers'];result['read_only']=True
    return result
