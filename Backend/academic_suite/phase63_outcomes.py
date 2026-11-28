"""Program-wide, common-threshold observation report; no official outcome certification."""
import json
from decimal import Decimal
from academics.registration_eligibility import ident,decimal_value,require_role
from core.exceptions import BusinessRuleError,ValidationError,NotFoundError
from .phase45_policy import program_plan,offering_plan
from .phase57_research import integer
MAX_ROWS=2000
MAX_OFFERINGS=100

def program_report(user,pid,term,payload,inventory):
    require_role(user,'ADMIN');pid,term=ident(pid),ident(term)
    if not isinstance(payload,dict) or set(payload)!={'threshold_percent'}:raise ValidationError('Provide threshold_percent only.')
    threshold=decimal_value(payload['threshold_percent'],100)
    if not threshold:raise ValidationError('Threshold must be positive.')
    rows=inventory(pid,term,threshold)
    if not rows:raise NotFoundError('Program not found.')
    if len(rows)>MAX_ROWS:raise BusinessRuleError('Program inventory exceeds 2000 rows.')
    program_json=rows[0]['program_json'];revision=rows[0]['program_revision']
    if (program_json is None)!=(revision is None):raise BusinessRuleError('Invalid program plan metadata.')
    try:program=program_plan(json.loads(program_json)) if program_json is not None else None
    except (ValueError,TypeError,ValidationError):raise BusinessRuleError('Invalid saved program plan. Review current plan.') from None
    revision=integer(revision,1) if revision is not None else 0
    groups={};component_ids=set()
    for r in rows:
        if integer(r['program_id'],1)!=pid or r['program_json']!=program_json or (r['program_revision'] or 0)!=revision:raise BusinessRuleError('Inconsistent program scope.')
        if r['offering_id'] is None:
            if len(rows)!=1:raise BusinessRuleError('Inconsistent empty offering inventory.')
            continue
        oid=integer(r['offering_id'],1)
        if integer(r['semester_id'],1)!=term:raise BusinessRuleError('Incorrect semester scope.')
        meta=(r['course_json'],r['course_revision'],r['linked_program_id'],r['linked_program_revision'])
        g=groups.setdefault(oid,{'meta':meta,'components':{},'empty':False,'label':str(r['course_code'])[:32],'section':str(r['section_code'])[:32]})
        if g['meta']!=meta:raise BusinessRuleError('Inconsistent offering plan metadata.')
        if r['component_id'] is None:
            if g['components'] or g['empty']:raise BusinessRuleError('Invalid empty component row.')
            g['empty']=True
            continue
        cid=integer(r['component_id'],1)
        if cid in component_ids or g['empty']:raise BusinessRuleError('Duplicate component inventory.')
        component_ids.add(cid)
        n,v,a=(integer(r[k]) for k in ('expected_count','valid_count','achieved_count'))
        if not 0<=a<=v<=n:raise BusinessRuleError('Invalid attainment aggregate.')
        g['components'][cid]=(n,v,a)
    if len(groups)>MAX_OFFERINGS:raise BusinessRuleError('Program inventory exceeds 100 offerings.')
    plo={p['code']: {'description':p['description'],'offerings':set(),'components':set()} for p in (program or {}).get('outcomes',[])}
    values={};offerings=[]
    for oid,g in groups.items():
        body,crev,linked,prev=g['meta'];status='CURRENT'
        if program is None:status='NO_PROGRAM_PLAN'
        elif body is None:status='NO_COURSE_PLAN'
        elif linked!=pid or prev!=revision:status='STALE_PLAN'
        else:
            try:
                integer(crev,1)
                cp=offering_plan(json.loads(body),program,g['components'])
            except (ValidationError,BusinessRuleError,ValueError,TypeError):status='INVALID_MAPPING'
        if status=='CURRENT':
            for clo in cp['outcomes']:
                for code in clo['plo_codes']:
                    plo[code]['offerings'].add(oid)
                    plo[code]['components'].update(clo['component_ids'])
            values.update(g['components'])
        offerings.append({'offering_id':oid,'course_code':g['label'],'section_code':g['section'],'status':status})
    outcomes=[]
    for code,g in plo.items():
        cells=[values[c] for c in g['components']];n,v,a=(sum(c[k] for c in cells) for k in range(3))
        suppressed=bool(cells) and any(c[0]<5 or c[1]<5 for c in cells)
        def pct(x,y):return str((Decimal(100)*x/y).quantize(Decimal('0.01'))) if y and not suppressed else None
        outcomes.append({'code':code,'description':g['description'],'mapped_offerings':len(g['offerings']),'mapped_components':len(cells),'expected_observations':n,'valid_observations':None if suppressed else v,'attained_observations':None if suppressed else a,'attainment_percent':pct(a,v),'coverage_percent':pct(v,n),'suppressed':suppressed})
    return {'program_id':pid,'semester_id':term,'program_revision':revision,'threshold_percent':str(threshold),'offerings':offerings,'current_offerings':sum(o['status']=='CURRENT' for o in offerings),'outcomes':outcomes,'read_only':True,'note':'Current mappings only, common hypothetical threshold (not each saved course threshold). Each component counted once per PLO, may contribute to multiple PLOs. Enrollment-assessment observations, not unique students; includes recorded unpublished marks. Missing or stale mappings excluded; small cohorts suppressed. Not accreditation evidence or historical snapshot.'}
