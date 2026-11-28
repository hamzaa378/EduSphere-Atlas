"""Semester staff attendance triage, based on current roster and recorded evidence only."""
from collections import defaultdict
from decimal import Decimal
from academics.registration_eligibility import ident,require_role,decimal_value
from core.exceptions import BusinessRuleError,ValidationError
from .phase53_review import number,STATUSES
MAX_ROWS=5000

def triage(user,term,threshold,repo):
    require_role(user,'ADMIN');term=ident(term);threshold=decimal_value(threshold,100)
    if threshold<=0:raise ValidationError('Threshold must be positive.')
    rows=repo(term)
    if len(rows)>MAX_ROWS:raise BusinessRuleError('Semester roster exceeds 5000 records; use class review.')
    seen=set();grouped={};members=set()
    for r in rows:
        eid,oid,sid=map(number,(r['enrollment_id'],r['offering_id'],r['student_id']))
        if not eid or not oid or not sid or eid in seen or (oid,sid) in members or number(r['semester_id'])!=term:raise BusinessRuleError('Inconsistent attendance scope.')
        seen.add(eid);members.add((oid,sid));counts={k:number(r[k]) for k in ('expected','recorded',*STATUSES)}
        if counts['recorded']!=sum(counts[k] for k in STATUSES) or counts['expected']<counts['recorded']:raise BusinessRuleError('Inconsistent attendance counts.')
        label=(str(r['course_code']),str(r['section_code']))
        g=grouped.setdefault(oid,dict(offering_id=oid,course_code=label[0],section_code=label[1],roster=0,expected=0,recorded=0,missing=0,below_target=0,no_records=0,missing_entries=0,no_expected_sessions=0))
        if (g['course_code'],g['section_code'])!=label:raise BusinessRuleError('Inconsistent offering labels.')
        g['roster']+=1;g['expected']+=counts['expected'];g['recorded']+=counts['recorded'];missing=counts['expected']-counts['recorded'];g['missing']+=missing
        g['missing_entries']+=bool(missing);g['no_expected_sessions']+=not counts['expected'];g['no_records']+=bool(counts['expected'] and not counts['recorded'])
        # Compare unrounded counts; do not classify absent records as zero attendance.
        g['below_target']+=bool(counts['recorded'] and Decimal(100)*(counts['present']+counts['late'])<threshold*counts['recorded'])
    offerings=sorted(grouped.values(),key=lambda g:(-g['below_target'],-g['missing_entries'],g['offering_id']))
    return {'semester_id':term,'threshold_percent':str(threshold),'offerings':offerings,'enrollment_count':len(seen),'read_only':True,'note':'Current enrolled/completed roster, historical sessions before today and on/after enrollment. Present + Late / all recorded statuses including Excused. Counts are enrollment observations, not distinct students. Offerings without roster are omitted. Advisory only; no intervention record or attendance sanction created.'}
