"""Student services: bounded published academic records and term-scoped registration holds."""
from decimal import Decimal, ROUND_HALF_UP
from academics.registration_eligibility import ident, require_role, decimal_value
from core.exceptions import BusinessRuleError, NotFoundError, ValidationError, PermissionDeniedError
from .phase45_policy import exact, text, rev
from .phase59_record import attempt_review
from accounts.oracle_identity import oracle_identity

MAX_RECORDS=1000
HOLD_CATEGORIES={'ACADEMIC','ADMINISTRATIVE','OTHER'}

def student_scope(user,sid=None):
    if sid is None:
        require_role(user,'STUDENT');return ident(user.student_id)
    require_role(user,'ADMIN');return ident(sid)

def academic_record(user,repo,sid=None):
    sid=student_scope(user,sid)
    profile=repo.profile(sid)
    if profile is None:raise NotFoundError('Student not found.')
    rows=repo.published(sid)
    if len(rows)>MAX_RECORDS:raise BusinessRuleError('Academic record exceeds report limit; contact registrar.')
    seen=set();courses=set();terms={};records=[];duplicates=set()
    for row in rows:
        try:eid,cid,term=(ident(oracle_identity(row[k])) for k in ('enrollment_id','course_id','semester_id'))
        except (ValueError,ValidationError):raise BusinessRuleError('Invalid published record identity.') from None
        if eid in seen:raise BusinessRuleError('Duplicate academic record returned.')
        seen.add(eid)
        if (term,cid) in courses:duplicates.add((term,cid))
        courses.add((term,cid))
        credits=decimal_value(row['credits']);gp=decimal_value(row['grade_point'],10)
        if not credits or row['enrollment_status'] not in ('ENROLLED','COMPLETED') or not row.get('published_at'):raise BusinessRuleError('Invalid published academic record.')
        item={k:row[k] for k in ('course_code','course_name','semester_name','academic_year','section_code','grade_code','published_at','enrollment_status')}
        item.update(enrollment_id=eid,course_id=cid,semester_id=term,credits=str(credits),grade_point=str(gp));records.append(item)
        bucket=terms.setdefault(term,{'semester_id':term,'semester_name':row['semester_name'],'academic_year':row['academic_year'],'published_credits':Decimal(0),'weighted_points':Decimal(0),'records':0})
        bucket['published_credits']+=credits;bucket['weighted_points']+=credits*gp;bucket['records']+=1
    summaries=[]
    for term,b in terms.items():
        conflict=any(t==term for t,c in duplicates)
        total=b.pop('weighted_points');credit=b['published_credits'];b['published_credits']=str(credit)
        b['illustrative_weighted_mean']=None if conflict else str((total/credit).quantize(Decimal('.01'),rounding=ROUND_HALF_UP))
        b['duplicate_course_review']=conflict;summaries.append(b)
    return {'student':{k:profile[k] for k in ('student_id','admission_no','student_name','program_name')},'records':records,'attempt_review':attempt_review(records),'semesters':summaries,'published_record_count':len(records),'same_term_duplicate_course_groups':len(duplicates),'official_transcript':False,'note':'Published grades only. Credits count graded attempts, not earned credits. Weighted means use current grade scale and do not implement repeat or graduation policy. Not an official transcript.'}

def hold_status(user,term,repo,sid=None):
    sid=student_scope(user,sid);term=ident(term)
    if not repo.exists(sid,term):raise NotFoundError('Student or semester not found.')
    return project_hold(repo.hold(sid,term),sid,term,admin=user.role=='ADMIN')

def project_hold(row,sid,term,admin=False):
    if row is None:return {'student_id':sid,'semester_id':term,'active':False,'revision':0,'category':None}
    if row['status'] not in ('ACTIVE','RELEASED') or row['category'] not in HOLD_CATEGORIES:raise BusinessRuleError('Invalid registration hold record.')
    revision=rev(int(row['revision']))
    if revision==0:raise BusinessRuleError('Invalid registration hold revision.')
    result={'student_id':sid,'semester_id':term,'active':row['status']=='ACTIVE','revision':revision,'category':row['category'] if row['status']=='ACTIVE' or admin else None}
    if admin:result['reason']=row['reason']
    return result

def change_hold(user,sid,term,payload,repo):
    require_role(user,'ADMIN');sid=ident(sid);term=ident(term);actor=ident(user.user_id)
    exact(payload,'active category reason expected_revision confirm')
    if payload['confirm'] is not True or type(payload['active']) is not bool:raise ValidationError('Explicit confirmation and hold state required.')
    expected=rev(payload['expected_revision']);reason=text(payload['reason'],200)
    if len(reason.encode('utf8'))>600:raise ValidationError('Reason too long.')
    category=payload['category']
    if not isinstance(category,str) or category not in HOLD_CATEGORIES:raise ValidationError('Invalid hold category.')
    with repo.transaction():
        if not repo.exists(sid,term,lock=True):raise NotFoundError('Student or semester not found.')
        current=project_hold(repo.hold(sid,term),sid,term,admin=True)
        if expected!=current['revision']:raise BusinessRuleError('Hold changed; reload.')
        if not payload['active'] and not current['active']:raise BusinessRuleError('No active hold to release.')
        if expected>=2147483646:raise BusinessRuleError('Revision limit reached.')
        repo.save(sid,term,payload['active'],category,reason,expected,actor)
        repo.audit(actor,'REGISTRATION_HOLD_CHANGED',f'student={sid}; semester={term}; active={payload["active"]}; category={category}; revision={expected+1}')
        new=project_hold(repo.hold(sid,term),sid,term,admin=True)
        if new['revision']!=expected+1 or new['active']!=payload['active'] or new['category']!=category or new['reason']!=reason:raise BusinessRuleError('Hold update could not be verified.')
        return new
