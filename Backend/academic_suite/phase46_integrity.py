"""Admin-only duplicate-registration review; records decisions, never changes enrollment or grades."""
import hashlib
import json
from academics.registration_eligibility import ident, require_role
from core.exceptions import BusinessRuleError, ValidationError, NotFoundError
from .phase45_policy import exact, text

MAX_ROWS = 500
DEPENDENCIES = ('marks','grades','attendance','submissions','quiz_attempts')


def summarize(rows, term):
    term = ident(term)
    if len(rows)>MAX_ROWS:
        raise BusinessRuleError('Duplicate inventory exceeds 500 rows; use a narrower investigation.')
    groups = {}; seen=set()
    for r in rows:
        sid,cid,eid,oid=(ident(int(r[k])) for k in ('student_id','course_id','enrollment_id','offering_id'))
        if eid in seen or int(r['semester_id'])!=term or r['enrollment_status']!='ENROLLED':
            raise BusinessRuleError('Inconsistent duplicate inventory.')
        seen.add(eid)
        counts={k:int(r[k]) for k in DEPENDENCIES}
        if any(v<0 for v in counts.values()):raise BusinessRuleError('Invalid dependency count.')
        groups.setdefault((sid,cid),[]).append({'enrollment_id':eid,'offering_id':oid,'section_code':str(r['section_code']), 'course_code':str(r['course_code']), 'offering_status':str(r['offering_status']), **counts,'has_reported_activity':any(counts.values())})
    result=[]
    for (sid,cid), members in sorted(groups.items()):
        if len(members)<2 or len({r['offering_id'] for r in members})!=len(members):
            raise BusinessRuleError('Incomplete duplicate registration group.')
        members.sort(key=lambda x:x['enrollment_id'])
        snapshot={'student_id':sid,'semester_id':term,'course_id':cid,'members':members}
        digest=hashlib.sha256(json.dumps(snapshot,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        result.append({**snapshot,'snapshot_sha256':digest,'historical_activity_present':any(r['has_reported_activity'] for r in members)})
    return result


def report(user,term,repo):
    require_role(user,'ADMIN');term=ident(term)
    return {'semester_id':term,'groups':summarize(repo.rows(term),term),'read_only':True,'note':'Counts are advisory, not an exhaustive dependency graph. No automatic enrollment repair.'}


def record_review(user,term,payload,repo):
    require_role(user,'ADMIN');term=ident(term)
    exact(payload,'student_id course_id preferred_enrollment_id snapshot_sha256 reason confirm')
    if payload['confirm'] is not True:raise ValidationError('Explicit confirmation required.')
    sid,cid,eid=(ident(payload[k]) for k in ('student_id','course_id','preferred_enrollment_id'))
    reason=text(payload['reason'],240)
    if len(reason.encode('utf-8'))>600:raise ValidationError('Review reason is too long in bytes.')
    digest=payload['snapshot_sha256']
    if not isinstance(digest,str) or len(digest)!=64 or any(c not in '0123456789abcdef' for c in digest):raise ValidationError('Invalid review snapshot.')
    with repo.transaction():
        # Serialize review submissions for the same student. This is an advisory
        # audit event, not a permission to alter or transfer academic records.
        repo.lock_student(sid)
        groups=summarize(repo.rows(term,sid,cid),term)
        group=next((g for g in groups if (g['student_id'],g['course_id'])==(sid,cid)),None)
        if not group:raise NotFoundError('Active duplicate group no longer exists.')
        if group['snapshot_sha256']!=digest:raise BusinessRuleError('Duplicate inventory changed. Reload the review.')
        if eid not in {r['enrollment_id'] for r in group['members']}:raise ValidationError('Select a member of this group.')
        repo.audit(ident(user.user_id),'DUPLICATE_REGISTRATION_REVIEW',f'term={term}; student={sid}; course={cid}; preferred={eid}; snapshot={digest}; reason={reason}')
    return {'review_recorded':True,'preferred_enrollment_id':eid,'snapshot_sha256':digest,'enrollment_changed':False,'note':'Review documented; no enrollment or academic record was modified. Conflict remains until formally resolved.'}
