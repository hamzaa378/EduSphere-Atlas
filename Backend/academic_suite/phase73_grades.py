"""Registrar workflows. Oracle guards are authoritative after Migration33."""
from academics.registration_eligibility import ident,require_role,decimal_value
from core.exceptions import BusinessRuleError,NotFoundError,ValidationError
from .phase45_policy import exact,confirm,text
from .phase68_extensions import dbid


def reason_value(value):
    value=text(value,200)
    if len(value)<10 or len(value.encode('utf8'))>600:raise ValidationError('Reason must be 10-200 characters and at most 600 bytes.')
    return value


def lock_info(user,term,repo):
    require_role(user,'ADMIN');term=ident(term)
    row=repo.term(term)
    if row is None:raise NotFoundError('Semester not found.')
    rev=row['revision'];revision=0 if rev is None else dbid(rev)
    state=row['lock_state'] or 'UNLOCKED'
    if state not in ('LOCKED','UNLOCKED') or (revision==0 and state!='UNLOCKED'):raise BusinessRuleError('Invalid semester lock state.')
    def count(v):
        if v==0 and type(v) is not bool:return 0
        return dbid(v)
    return {'semester_id':term,'revision':revision,'lock_state':state,'reason':row['reason'],'changed_at':row['changed_at'],'actor_id':dbid(row['actor_id']) if row['actor_id'] is not None else None,'open_offerings':count(row['open_offerings']),'unpublished_enrollments':count(row['unpublished_enrollments']),'pending_waitlists':count(row['pending_waitlists'])}


def change_lock(user,term,payload,repo):
    require_role(user,'ADMIN');term=ident(term);exact(payload,'expected_revision confirm lock_state reason');revision=confirm(payload);reason=reason_value(payload['reason']);state=payload['lock_state']
    if state not in ('LOCKED','UNLOCKED') or revision>=10000:raise ValidationError('Invalid lock state or revision.')
    with repo.transaction():
        current=lock_info(user,term,repo)
        if current['revision']!=revision or current['lock_state']==state:raise BusinessRuleError('Lock state changed or requested state is unchanged. Reload.')
        if state=='LOCKED' and (current['open_offerings'] or current['unpublished_enrollments'] or current['pending_waitlists']):raise BusinessRuleError('Close offerings and publish all active enrollment grades before locking.')
        repo.change_lock(term,revision,state,ident(user.user_id),reason)
        updated=lock_info(user,term,repo)
        if updated['revision']!=revision+1 or updated['lock_state']!=state:raise BusinessRuleError('Lock operation not confirmed.')
        return updated


def publication_preview(user,enrollment,repo):
    require_role(user,'ADMIN');enrollment=ident(enrollment);r=repo.publication(enrollment)
    if r is None:raise NotFoundError('Enrollment not found.')
    pct=decimal_value(r['calculated_percent'],100)
    band_count=0 if r['band_count']==0 and type(r['band_count']) is not bool else dbid(r['band_count']);grade=r['proposed_grade']
    flags=[]
    if r['published_grade'] is not None:flags.append('ALREADY_PUBLISHED')
    if r['lock_state']=='LOCKED':flags.append('SEMESTER_LOCKED')
    if r['offering_status'] not in ('CLOSED','COMPLETED'):flags.append('OFFERING_NOT_CLOSED')
    if r['enrollment_status'] not in ('ENROLLED','COMPLETED'):flags.append('INELIGIBLE_ENROLLMENT')
    if decimal_value(r['total_weight'],10000)!=100:flags.append('INVALID_WEIGHT')
    if r['missing_marks']!=0 or type(r['missing_marks']) is bool:flags.append('MISSING_WEIGHTED_MARKS')
    if band_count!=1 or not grade:flags.append('AMBIGUOUS_OR_MISSING_GRADE_BAND')
    # The current database procedure checks the weighted total and grade band.
    # The application additionally checks the underlying assessment evidence.
    if r['enrollment_status'] in ('ENROLLED','COMPLETED'):
        evidence=repo.reconciliation(user,dbid(r['offering_id']),enrollment)
        flags.extend(evidence['blockers'])
        if evidence['ready'] and (decimal_value(evidence['weighted_percent'],100)!=pct or evidence['proposed_grade']!=grade):
            flags.append('WEIGHTED_TOTAL_MISMATCH')
    return {'enrollment_id':enrollment,'semester_id':dbid(r['semester_id']),'offering_id':dbid(r['offering_id']),'course_code':r['course_code'],'student_id':dbid(r['student_id']),'calculated_percent':str(pct),'proposed_grade':grade if band_count==1 else None,'published_grade':r['published_grade'],'initial_approval':r['approved_grade'],'approved_at':r['approved_at'],'flags':flags,'eligible':not flags}


def approve(user,enrollment,payload,repo):
    require_role(user,'ADMIN');enrollment=ident(enrollment);exact(payload,'confirm expected_percent expected_grade reason');reason=reason_value(payload['reason'])
    if payload['confirm'] is not True:raise ValidationError('Explicit approval required.')
    percent=decimal_value(payload['expected_percent'],100);grade=text(payload['expected_grade'],5)
    with repo.transaction():
        if not repo.lock_enrollment(enrollment):raise NotFoundError('Enrollment not found.')
        preview=publication_preview(user,enrollment,repo)
        if not preview['eligible']:raise BusinessRuleError('Enrollment is not eligible for initial grade publication.')
        if decimal_value(preview['calculated_percent'],100)!=percent or preview['proposed_grade']!=grade:raise BusinessRuleError('Approval preview changed. Reload.')
        repo.approve(enrollment,percent,grade,ident(user.user_id),reason)
        result=publication_preview(user,enrollment,repo)
        if result['published_grade']!=grade or result['initial_approval']!=grade or set(result['flags'])-{'ALREADY_PUBLISHED'}:raise BusinessRuleError('Approval result not confirmed.')
        return result
