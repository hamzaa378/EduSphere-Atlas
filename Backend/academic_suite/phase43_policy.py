"""Bounded academic operations. Pure functions, no grade publication or writes."""
from datetime import datetime, timedelta, date
from decimal import Decimal, ROUND_HALF_UP
import csv, io, re, math
from academics.registration_eligibility import ident, decimal_value, require_role
from core.exceptions import BusinessRuleError, ValidationError, NotFoundError, PermissionDeniedError

MAX_ROWS=2000
TIME=re.compile(r'(?:[01][0-9]|2[0-3]):[0-5][0-9]')

def staff(user, offering, owns):
    if not getattr(user,'is_authenticated',False):raise PermissionDeniedError('Authentication required.')
    if user.role=='ADMIN':return
    if user.role!='INSTRUCTOR' or not owns(ident(user.instructor_id),offering):raise PermissionDeniedError('Offering access denied.')

def time_pair(start,end):
    if not all(isinstance(x,str) and TIME.fullmatch(x) for x in (start,end)) or start>=end:return None
    return start,end

def overlaps(a,b):
    return bool(a and b and a[0]<b[1] and b[0]<a[1])

def exam_findings(rows):
    if len(rows)>MAX_ROWS:raise BusinessRuleError('Exam conflict inventory too large; use a smaller date range.')
    findings=[];seen=set()
    for r in rows:
        a,b=int(r['exam_id']),int(r['other_exam_id'])
        if a==b or (a,b) in seen:raise BusinessRuleError('Invalid exam conflict inventory.')
        seen.add((a,b)); s,i=int(r['shared_students']),int(r['shared_instructors'])
        if min(s,i)<0:raise BusinessRuleError('Invalid exam conflict count.')
        if not(s or i or r['same_offering']):continue
        left=time_pair(r['start_time'],r['end_time']);right=time_pair(r['other_start'],r['other_end'])
        if left and right and not overlaps(left,right):continue
        findings.append({'exam_id':a,'other_exam_id':b,'shared_students':s,'shared_instructors':i,'same_offering':bool(r['same_offering']), 'kind':'OVERLAP' if left and right else 'UNKNOWN_TIME'})
    return findings

def accommodation_preview(row,extra_minutes):
    if type(extra_minutes) is not int or not 0<=extra_minutes<=240:raise ValidationError('Extra time must be 0–240 minutes.')
    slot=time_pair(row['start_time'],row['end_time'])
    if not slot:raise BusinessRuleError('Exam needs a complete scheduled time.')
    try: start=datetime.fromisoformat(str(row['exam_date'])[:10]+'T'+slot[0]);end=datetime.fromisoformat(str(row['exam_date'])[:10]+'T'+slot[1])
    except ValueError:raise BusinessRuleError('Invalid exam date.') from None
    proposed=end+timedelta(minutes=extra_minutes)
    return {'exam_id':int(row['exam_id']),'start_local':start.isoformat(timespec='minutes'),'standard_end_local':end.isoformat(timespec='minutes'),'proposed_end_local':proposed.isoformat(timespec='minutes'),'extra_minutes':extra_minutes,'crosses_midnight':proposed.date()!=start.date(),'read_only':True,'note':'Scheduled exam planning only; does not change quiz timers or grant an accommodation.'}

def late_preview(row,payload):
    if not isinstance(payload,dict) or set(payload)!={'raw_marks','percent_per_day','maximum_percent','grace_minutes'}:raise ValidationError('Exact penalty fields required.')
    maximum=decimal_value(row['max_marks']);raw=decimal_value(payload['raw_marks'],maximum)
    rate=decimal_value(payload['percent_per_day'],100);cap=decimal_value(payload['maximum_percent'],100)
    grace=payload['grace_minutes']
    if type(grace) is not int or not 0<=grace<=10080:raise ValidationError('Grace minutes must be 0–10080.')
    if maximum<=0:raise BusinessRuleError('Invalid assessment maximum.')
    due,submitted=row['due_date'],row['submitted_at']
    if not isinstance(due,datetime) or not isinstance(submitted,datetime) or (due.tzinfo is None)!=(submitted.tzinfo is None):raise BusinessRuleError('Invalid timestamp basis.')
    seconds=max(0,(submitted-due-timedelta(minutes=grace)).total_seconds());days=math.ceil(seconds/86400) if seconds else 0
    # Deduct a percentage of earned marks, not assessment maximum; round once.
    percent=min(cap,rate*days); deduction=(raw*percent/100).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP)
    return {'submission_id':int(row['submission_id']),'late_days':days,'raw_marks':str(raw),'penalty_percent':str(percent),'deduction':str(deduction),'proposed_marks':str(raw-deduction),'read_only':True,'official_marks_updated':False}

def csv_cell(value):
    if value is None:return ''
    text=str(value)
    return "'"+text if text.lstrip().startswith(('=','+','-','@')) or text[:1] in ('\t','\r','\n') else text

GRADE_FIELDS=('enrollment_id','admission_no','course_code','section_code','grade_code','grade_point','published_at')
def registrar_csv(rows):
    if len(rows)>MAX_ROWS:raise BusinessRuleError('Export exceeds 2000 rows; export by offering instead.')
    stream=io.StringIO(newline='');writer=csv.writer(stream);writer.writerow(GRADE_FIELDS);seen=set()
    for r in rows:
        eid=int(r['enrollment_id'])
        if eid in seen or not r['grade_code'] or r['published_at'] is None:raise BusinessRuleError('Invalid published-grade inventory.')
        seen.add(eid);writer.writerow([csv_cell(r[k]) for k in GRADE_FIELDS])
    return stream.getvalue()

def closure_report(rows):
    if len(rows)>500:raise BusinessRuleError('Semester inventory exceeds 500 offerings.')
    result=[];seen=set()
    for row in rows:
        oid=int(row['offering_id']);counts={k:int(row[k]) for k in ('active_enrollments','unpublished_grades','pending_attempts','legacy_waitlisted')}
        counts['isolated_waitlisted']=int(row.get('isolated_waitlisted',0))
        if oid in seen or min(counts.values())<0:raise BusinessRuleError('Invalid closure inventory.')
        seen.add(oid); flags=[k.upper() for k,v in counts.items() if v];status=row['offering_status']
        if status in ('PLANNED','OPEN'):flags.append('OFFERING_NOT_CLOSED')
        result.append({'offering_id':oid,'offering_status':status,**counts,'flags':flags,'review_required':bool(flags)})
    return {'read_only':True,'offerings':result,'review_count':sum(x['review_required'] for x in result),'note':'Advisory only; no archival, completion, grade publication or waitlist migration.'}

LOCAL_TS=re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}')
def local_timestamp(value):
    if not isinstance(value,str) or not LOCAL_TS.fullmatch(value):raise ValidationError('Use database-local YYYY-MM-DDTHH:MM:SS.ffffff.')
    try:return datetime.fromisoformat(value)
    except ValueError:raise ValidationError('Invalid deadline timestamp.') from None

def extend_deadline(user,aid,payload,repo,owns):
    if not getattr(user,'is_authenticated',False) or getattr(user,'role',None) not in ('ADMIN','INSTRUCTOR'):raise PermissionDeniedError('Staff access required.')
    aid=ident(aid);actor=ident(user.user_id)
    if not isinstance(payload,dict) or set(payload)!={'expected_due_local','new_due_local','reason','confirm'} or payload['confirm'] is not True:raise ValidationError('Exact deadline fields and confirmation required.')
    old=local_timestamp(payload['expected_due_local']);new=local_timestamp(payload['new_due_local']);reason=payload['reason']
    if not isinstance(reason,str) or not 10<=len(reason.strip())<=200 or any(ord(x)<32 for x in reason):raise ValidationError('Provide a 10–200 character reason.')
    if new<=old:raise ValidationError('New deadline must be later.')
    with repo.transaction():
        row=repo.row(aid,lock=True)
        if not row:raise NotFoundError('Assignment not found.')
        staff(user,int(row['offering_id']),owns)
        if row['due_local']!=payload['expected_due_local']:raise BusinessRuleError('Deadline changed. Reload.')
        if row['offering_status']!='OPEN' or old<=local_timestamp(row['now_local']):raise BusinessRuleError('Only open assignments before the current deadline can be extended.')
        if new.date()>date.fromisoformat(row['term_end']):raise BusinessRuleError('Deadline must remain within the semester.')
        repo.update(aid,payload['expected_due_local'],payload['new_due_local'])
        repo.audit(actor,'MASTER_DATA_UPDATED',f'Assignment {aid} class deadline extended from {old.isoformat()} to {new.isoformat()}: {reason.strip()}')
    return {'assignment_id':aid,'due_local':payload['new_due_local'],'scope':'ENTIRE_OFFERING','official_marks_updated':False}

def legacy_waitlist_report(rows):
    if len(rows)>MAX_ROWS:raise BusinessRuleError('Legacy waitlist exceeds safe inventory size.')
    out=[];seen=set()
    for row in rows:
        eid=int(row['enrollment_id']);counts={k:int(row[k]) for k in ('mark_count','grade_count','attendance_count')}
        if eid in seen or min(counts.values())<0:raise BusinessRuleError('Invalid legacy waitlist inventory.')
        seen.add(eid);out.append({'enrollment_id':eid,'student_id':int(row['student_id']),'offering_id':int(row['offering_id']),**counts,'requires_academic_review':True})
    return {'read_only':True,'records':out,'note':'No legacy record is converted or deleted. Counts are not a complete dependency inventory.'}

def moderation_report(rows):
    if len(rows)>200:raise BusinessRuleError('Moderation inventory exceeds 200 components.')
    components=[];seen=set();total=Decimal('0')
    for row in rows:
        cid=int(row['component_id']);expected,recorded,invalid=(int(row[k]) for k in ('expected_count','recorded_count','invalid_count'))
        if cid in seen or not 0<=invalid<=recorded<=expected:raise BusinessRuleError('Inconsistent moderation inventory.')
        seen.add(cid);weight=decimal_value(row['weight_percentage'],100);total+=weight
        flags=[]
        if expected>recorded:flags.append('MISSING_MARKS')
        if invalid:flags.append('INVALID_MARKS')
        if not expected:flags.append('NO_LEARNERS')
        # No small-cohort min/max/mean (may reveal individual marks).
        stats={k:str(row[k]) if recorded>=5 and not invalid and row[k] is not None else None for k in ('min_mark','max_mark','mean_mark')}
        components.append({'component_id':cid,'component_type':row['component_type'],'component_name':row['component_name'],'expected_count':expected,'recorded_count':recorded,'missing_count':expected-recorded,'invalid_count':invalid,'weight_percentage':str(weight),**stats,'flags':flags})
    return {'components':components,'weight_total':str(total),'coverage':{'expected':sum(r['expected_count'] for r in components),'recorded':sum(r['recorded_count'] for r in components),'missing':sum(r['missing_count'] for r in components),'invalid':sum(r['invalid_count'] for r in components),'flagged_components':sum(bool(r['flags']) for r in components),'weight_mismatch':total!=100},'review_required':not components or total!=100 or any(r['flags'] for r in components),'read_only':True,'official_marks_updated':False,'note':'Moderation advisory; not authorization to publish grades.'}
