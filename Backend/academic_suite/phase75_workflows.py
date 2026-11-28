"""Persistent final-pass workflows. All writes are scoped and revision checked."""
import hashlib,json,re
from academics.registration_eligibility import ident,require_role
from core.exceptions import BusinessRuleError,NotFoundError,ValidationError,PermissionDeniedError
from .phase45_policy import exact,confirm
from .phase73_grades import reason_value,lock_info
from .phase68_extensions import dbid
from .phase67_evidence import context,history
from .phase63_outcomes import program_report
from attendance.phase53_review import number

MAX_PDF=2*1024*1024
MAX_SNAPSHOT=200000

def canonical(value):
    raw=json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(',',':'),allow_nan=False)
    if len(raw)>MAX_SNAPSHOT:raise BusinessRuleError('Snapshot exceeds storage limit.')
    return raw,hashlib.sha256(raw.encode('ascii')).hexdigest()

def snapshot_history(user,pid,term,repo):
    require_role(user,'ADMIN');pid,term=map(ident,(pid,term))
    if not repo.program_exists(pid) or not repo.term_exists(term):raise NotFoundError('Program or semester not found.')
    rows=repo.snapshots(pid,term)
    if len(rows)>100:raise BusinessRuleError('Snapshot inventory exceeds limit.')
    items=[]
    for i,r in enumerate(rows,1):
        if dbid(r['revision'])!=i:raise BusinessRuleError('Snapshot revision sequence is inconsistent.')
        items.append({'revision':i,'sha256':r['snapshot_sha256'],'reason':r['reason'],'created_at':r['created_at'],'program_revision':dbid(r['program_revision']),'lock_revision':dbid(r['lock_revision'])})
    return {'items':items,'revision':len(items)}

def read_snapshot(user,pid,term,rev,repo):
    require_role(user,'ADMIN');pid,term,rev=map(ident,(pid,term,rev))
    r=repo.snapshot(pid,term,rev)
    if not r:raise NotFoundError('Snapshot not found.')
    raw=r['snapshot_json']
    if not isinstance(raw,str) or len(raw)>MAX_SNAPSHOT or hashlib.sha256(raw.encode('utf8')).hexdigest()!=r['snapshot_sha256']:raise BusinessRuleError('Snapshot integrity mismatch.')
    try:
        data=json.loads(raw)
        if data['report']['program_id']!=pid or data['report']['semester_id']!=term:raise ValueError('Scope mismatch')
    except (ValueError,TypeError,KeyError):raise BusinessRuleError('Snapshot format or scope mismatch.') from None
    return {'revision':rev,'sha256':r['snapshot_sha256'],'snapshot':data}

def capture(user,pid,term,payload,repo):
    require_role(user,'ADMIN');pid,term=map(ident,(pid,term));exact(payload,'confirm expected_revision threshold_percent reason');rev=confirm(payload);why=reason_value(payload['reason'])
    with repo.transaction():
        repo.serialize()
        if not repo.lock_program(pid):raise NotFoundError('Program not found.')
        prior=snapshot_history(user,pid,term,repo)
        if rev!=prior['revision'] or rev>=100:raise BusinessRuleError('Snapshot history changed or limit reached.')
        lock=repo.lock_state(user,term)
        if lock['lock_state']!='LOCKED':raise BusinessRuleError('Lock the semester before capturing historical attainment.')
        report=program_report(user,pid,term,{'threshold_percent':payload['threshold_percent']},repo.program_rows)
        if not report['program_revision'] or not report['offerings'] or report['current_offerings']!=len(report['offerings']):raise BusinessRuleError('Complete all current outcome mappings before capture.')
        data={'format':'EDUSPHERE_ATTAINMENT_SNAPSHOT_V1','report':report,'lock_revision':lock['revision'],'note':'Historical observation report; not accreditation certification. Small cohorts remain suppressed.'}
        raw,digest=canonical(data)
        repo.insert_snapshot(pid,term,rev+1,report['program_revision'],lock['revision'],raw,digest,ident(user.user_id),why)
        repo.audit(ident(user.user_id),'OUTCOME_SNAPSHOT_CAPTURED',f'program={pid}; semester={term}; revision={rev+1}')
        return read_snapshot(user,pid,term,rev+1,repo)

CASE_STATES=('OPEN','FOLLOW_UP','RESOLVED')
CASE_TRANSITIONS={None:{'OPEN'},'OPEN':{'FOLLOW_UP','RESOLVED'},'FOLLOW_UP':{'FOLLOW_UP','RESOLVED'},'RESOLVED':{'OPEN'}}
def case_history(user,eid,repo):
    require_role(user,'ADMIN');eid=ident(eid);r=repo.enrollment(eid)
    if not r:raise NotFoundError('Enrollment not found.')
    rows=repo.case_rows(eid)
    if len(rows)>100:raise BusinessRuleError('Intervention history exceeds limit.')
    items=[];previous=None
    for i,row in enumerate(rows,1):
        status=row['case_state']
        if dbid(row['revision'])!=i or status not in CASE_TRANSITIONS.get(previous,set()):raise BusinessRuleError('Invalid intervention history.')
        items.append({'revision':i,'case_state':status,'note':row['note'],'created_at':row['created_at'],'actor_id':dbid(row['actor_id'])});previous=status
    return {'enrollment_id':eid,'offering_id':dbid(r['offering_id']),'student_id':dbid(r['student_id']),'enrollment_status':r['enrollment_status'],'items':items,'revision':len(items),'case_state':previous}

def change_case(user,eid,payload,repo):
    require_role(user,'ADMIN');eid=ident(eid);exact(payload,'confirm expected_revision case_state note');rev=confirm(payload);note=reason_value(payload['note']);status=payload['case_state']
    if status not in CASE_STATES:raise ValidationError('Invalid intervention state.')
    with repo.transaction():
        if not repo.enrollment(eid,True):raise NotFoundError('Enrollment not found.')
        old=case_history(user,eid,repo)
        if rev!=old['revision'] or rev>=100 or status not in CASE_TRANSITIONS[old['case_state']]:raise BusinessRuleError('Case changed or transition is not permitted.')
        if status=='OPEN' and old['enrollment_status'] not in ('ENROLLED','COMPLETED'):raise BusinessRuleError('Only current or completed enrollments can open a case.')
        repo.insert_case(eid,rev+1,status,note,ident(user.user_id))
        repo.audit(ident(user.user_id),'ATTENDANCE_INTERVENTION_RECORDED',f'enrollment={eid}; revision={rev+1}; state={status}')
        return case_history(user,eid,repo)

def pdf_bytes(value):
    if not isinstance(value,(bytes,bytearray,memoryview)):raise ValidationError('PDF bytes required.')
    body=bytes(value)
    if not 8<=len(body)<=MAX_PDF or not body.startswith(b'%PDF-') or b'%%EOF' not in body[-2048:]:raise ValidationError('Only PDF files up to 2 MiB with a PDF signature are supported.')
    return body

def attachment_meta(user,sid,term,num,ver,repo):
    sid,term,num,ver=map(ident,(sid,term,num,ver))
    with repo.transaction():
        p,m=context(user,sid,term,num,repo,True)
        rows=history(repo,sid,term,num)
        if ver>len(rows):raise NotFoundError('Evidence version not found.')
        r=repo.attachment(sid,term,num,ver)
        return {'project_revision':number(p['revision']),'attachment':None if not r else {'size_bytes':number(r['size_bytes']),'sha256':r['file_sha256'],'created_at':r['created_at']},'upload_allowed':user.role=='STUDENT' and p['status']=='ACTIVE' and m['status']!='ACCEPTED' and ver==len(rows) and rows[-1]['status']=='SUBMITTED' and r is None}

def upload_attachment(user,sid,term,num,ver,expected,body,repo):
    require_role(user,'STUDENT');sid,term,num,ver=map(ident,(sid,term,num,ver));expected=ident(expected);body=pdf_bytes(body);digest=hashlib.sha256(body).hexdigest()
    with repo.transaction():
        p,m=context(user,sid,term,num,repo,True)
        rows=history(repo,sid,term,num)
        if p['status']!='ACTIVE' or m['status']=='ACCEPTED' or number(p['revision'])!=expected or not rows or ver!=len(rows) or rows[-1]['status']!='SUBMITTED':raise BusinessRuleError('Evidence is no longer open for attachment. Reload.')
        if repo.attachment(sid,term,num,ver):raise BusinessRuleError('An immutable PDF is already attached to this evidence version.')
        repo.insert_attachment(sid,term,num,ver,body,digest,ident(user.user_id))
        stored=repo.attachment(sid,term,num,ver,True)
        if not stored or number(stored['size_bytes'])!=len(body) or stored['file_sha256']!=digest or pdf_bytes(stored['file_data'])!=body:
            raise BusinessRuleError('Attachment storage verification failed.')
        repo.bump(sid,term,expected)
        repo.audit(ident(user.user_id),'RESEARCH_EVIDENCE_PDF_ATTACHED',f'student={sid}; semester={term}; milestone={num}; version={ver}')
        return {'version_no':ver,'size_bytes':len(body),'sha256':digest,'project_revision':expected+1}

def download_attachment(user,sid,term,num,ver,repo):
    sid,term,num,ver=map(ident,(sid,term,num,ver))
    with repo.transaction():
        context(user,sid,term,num,repo,True)
        r=repo.attachment(sid,term,num,ver,True)
        if not r:raise NotFoundError('Attachment not found.')
        body=pdf_bytes(r['file_data'])
        if len(body)!=number(r['size_bytes']) or hashlib.sha256(body).hexdigest()!=r['file_sha256']:raise BusinessRuleError('Attachment integrity check failed.')
        return body
