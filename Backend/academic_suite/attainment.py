"""Read-only assessment attainment planning; no official grades are changed."""
from decimal import Decimal
from academics.registration_eligibility import ident, decimal_value
from core.exceptions import ValidationError, BusinessRuleError
from .phase43_policy import staff


def attainment(user, offering, payload, owns, inventory):
    offering=ident(offering)
    staff(user, offering, owns)
    if not isinstance(payload,dict) or set(payload)!={'threshold_percent','outcomes'}:
        raise ValidationError('Provide threshold_percent and outcomes.')
    threshold=decimal_value(payload['threshold_percent'],100)
    if threshold<=0:raise ValidationError('Threshold must be positive.')
    outcomes=payload['outcomes']
    if not isinstance(outcomes,list) or not 1<=len(outcomes)<=30:raise ValidationError('Map 1–30 outcomes.')
    parsed=[];seen=set()
    for item in outcomes:
        if not isinstance(item,dict) or set(item)!={'code','component_ids'}:raise ValidationError('Each outcome needs code and component_ids.')
        code=item['code'];ids=item['component_ids']
        if not isinstance(code,str) or not 1<=len(code.strip())<=40 or any(ord(x)<32 for x in code):raise ValidationError('Invalid outcome code.')
        code=code.strip()
        if code.casefold() in seen or not isinstance(ids,list) or not 1<=len(ids)<=30:raise ValidationError('Duplicate outcome or invalid mapping.')
        seen.add(code.casefold());ids=[ident(x) for x in ids]
        if len(set(ids))!=len(ids):raise ValidationError('Duplicate component mapping.')
        parsed.append((code,ids))
    rows=inventory(offering,threshold)
    if len(rows)>200:raise BusinessRuleError('Too many assessment components.')
    byid={}
    for r in rows:
        cid=ident(int(r['component_id']));n,valid,achieved=(int(r[k]) for k in ('expected_count','valid_count','achieved_count'))
        if cid in byid or not 0<=achieved<=valid<=n:raise BusinessRuleError('Inconsistent attainment inventory.')
        byid[cid]=(n,valid,achieved)
    result=[]
    for code,ids in parsed:
        if any(i not in byid for i in ids):raise ValidationError('Component is not in this offering.')
        n,valid,achieved=(sum(byid[i][k] for i in ids) for k in range(3))
        # Suppress any mapping that includes a small cohort. Counts are assessment observations, not unique students.
        suppressed=any(byid[i][0]<5 or byid[i][1]<5 for i in ids)
        result.append({'code':code,'component_ids':ids,'expected_observations':n,'valid_observations':None if suppressed else valid,
            'attained_observations':None if suppressed else achieved,
            'attainment_percent':None if suppressed or not valid else str((Decimal(100)*achieved/valid).quantize(Decimal('0.01'))),
            'coverage_percent':None if suppressed or not n else str((Decimal(100)*valid/n).quantize(Decimal('0.01'))),
            'suppressed':suppressed})
    return {'offering_id':offering,'threshold_percent':str(threshold),'outcomes':result,'read_only':True,'mapping_saved':False,
            'note':'Assessment-observation attainment among valid recorded marks, not unique-student CLO attainment. Missing/invalid marks excluded from attainment, included in coverage. Recorded marks may be unpublished. Small cohorts suppressed. Not accreditation certification.'}
