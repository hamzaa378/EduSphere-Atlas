"""Bounded, aggregate-only semester portfolio. Counts are enrollment records, not people."""
from decimal import Decimal, InvalidOperation
from core.exceptions import PermissionDeniedError, BusinessRuleError
from .bulk_enrollment import positive_id

MAX_OFFERINGS=500
COUNTS=('capacity','enrolled','completed','published','legacy_waitlisted')
STATES={'PLANNED','OPEN','CLOSED','COMPLETED','CANCELLED'}
EXTENSIONS={'registration':('queue_tickets',),'academic':('saved_course_plans','current_course_plans','active_projects','completed_projects','past_due_milestones'),'holds':('active_holds',)}


def count(value):
    try:
        if isinstance(value,bool) or value is None: raise ValueError()
        n=Decimal(str(value))
        if not n.is_finite() or n<0 or n!=n.to_integral_value() or n>10**12: raise ValueError()
        return int(n)
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise BusinessRuleError('Invalid institutional aggregate.') from exc


def summary(rows):
    result={k:sum(r[k] for r in rows) for k in ('enrolled','completed','published','legacy_waitlisted')}
    result['offering_count']=len(rows)
    result['open_offerings']=sum(r['status']=='OPEN' for r in rows)
    result['open_capacity']=sum(r['capacity'] for r in rows if r['status']=='OPEN')
    result['open_occupied']=sum(r['enrolled']+r['completed'] for r in rows if r['status']=='OPEN')
    result['open_over_capacity']=sum(r['enrolled']+r['completed']>r['capacity'] for r in rows if r['status']=='OPEN')
    result['eligible_grade_records']=result['enrolled']+result['completed']
    result['unpublished_records']=result['eligible_grade_records']-result['published']
    result['publication_pct']=round(100*result['published']/result['eligible_grade_records'],2) if result['eligible_grade_records'] else None
    return result


def project(term, rows, extensions):
    if len(rows)>MAX_OFFERINGS: raise BusinessRuleError('Semester portfolio exceeds the safe offering limit.')
    clean=[]; seen=set(); labels={}; dept_labels={}
    for row in rows:
        oid,pid,did=(count(row.get(k)) for k in ('offering_id','program_id','department_id'))
        if min(oid,pid,did)<1 or oid in seen or row.get('status') not in STATES:
            raise BusinessRuleError('Inconsistent offering inventory.')
        seen.add(oid)
        r={k:count(row.get(k)) for k in COUNTS}
        if r['capacity']<1 or r['published']>r['enrolled']+r['completed']:
            raise BusinessRuleError('Inconsistent academic aggregate.')
        pn,dn=str(row.get('program_name') or ''),str(row.get('department_name') or '')
        if not pn or not dn or len(pn)>120 or len(dn)>100 or (pid in labels and labels[pid]!=(did,pn)) or (did in dept_labels and dept_labels[did]!=dn):
            raise BusinessRuleError('Inconsistent institutional grouping.')
        labels[pid]=(did,pn);dept_labels[did]=dn
        clean.append(dict(r,program_id=pid,department_id=did,status=row['status']))
    departments=[dict(department_id=d,department_name=n,**summary([r for r in clean if r['department_id']==d])) for d,n in sorted(dept_labels.items())]
    programs=[dict(program_id=p,department_id=d,department_name=dept_labels[d],program_name=n,**summary([r for r in clean if r['program_id']==p])) for p,(d,n) in sorted(labels.items())]
    extra={}
    for key,fields in EXTENSIONS.items():
        values=extensions.get(key)
        if values is None: extra[key]={'status':'DISABLED','counts':None};continue
        if set(values)!=set(fields):raise BusinessRuleError('Incomplete extension aggregate.')
        vals={f:count(values[f]) for f in fields}
        if key=='academic' and not vals['current_course_plans']<=vals['saved_course_plans']<=len(clean):raise BusinessRuleError('Inconsistent plan coverage.')
        extra[key]={'status':'AVAILABLE','counts':vals}
    return {'semester_id':term,'read_only':True,'totals':summary(clean),'departments':departments,'programs':programs,'extensions':extra,
            'limitations':'Course-owning department and program; enrollment records are not distinct students. Published grade coverage counts grades visible as of the database clock, not pass rates or completion deadlines. Open capacity uses enrolled plus completed records. Extension indicators are semester-wide and may reflect separate SELECT snapshots.'}


def portfolio(user,term,repository):
    if getattr(user,'role',None)!='ADMIN' or not getattr(user,'is_authenticated',False):raise PermissionDeniedError('Administrator permission required.')
    term=positive_id(term)
    rows,extensions=repository(term)
    return project(term,rows,extensions)
