"""Read-only academic quality evidence; never used as an official grade writer."""
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
from core.exceptions import BusinessRuleError
from academics.registration_eligibility import ident, decimal_value
from .phase43_policy import staff
from .phase45_policy import plan, offering_plan, program_plan
from .reconciliation import collect, classify, ADVISORY, number

MIN_COHORT=5


def pct(n,d):
    return str((Decimal(100)*n/d).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)) if d else None


def quality(summary,rows,mapping):
    """Distinct learners, equal-weight component percentage mean per outcome.

    Eligible observations require an existing published grade and no reconciliation
    blockers. Missing/unusable mapped evidence excludes the learner from that outcome.
    No imputation, no automatic grade correction, no cross-outcome pooling.
    """
    students=summary['students']; roster={s['enrollment_id']:s for s in students}
    if len(roster)!=len(students) or len({s['student_id'] for s in students})!=len(students):
        raise BusinessRuleError('Duplicate learner enrollment; resolve roster before reporting.')
    cells=defaultdict(dict); categories={}; blockers=Counter(); distributions=Counter(); eligible=set(); unpublished=0; blocked=0
    for s in students:
        blockers.update(set(s['blockers']))
        if not s['ready']:blocked+=1
        elif s['published_grade'] is None:unpublished+=1
        else:
            eligible.add(s['enrollment_id']);distributions[s['published_grade']]+=1
    for row in rows:
        eid,cid=int(row['enrollment_id']),int(row['component_id'])
        if eid not in roster or cid in cells[eid]:raise BusinessRuleError('Ambiguous assessment inventory.')
        flags,score,weight=classify(row)
        category=str(row['component_type'])
        meta=(category,row['component_name'],row['max_marks'],row['weight_percentage'])
        c=categories.setdefault(cid,{'meta':meta,'missing':0,'review':0,'valid':0,'advisory':0})
        if c['meta']!=meta:raise BusinessRuleError('Assessment configuration changed.')
        if 'MISSING_MARK' in flags:c['missing']+=1
        if set(flags)-ADVISORY:c['review']+=1
        if set(flags)&ADVISORY:c['advisory']+=1
        usable=not (set(flags)-ADVISORY) and score is not None and weight is not None and weight>0
        cells[eid][cid]=score/number(row['max_marks']) if usable else None
        if usable and eid in eligible:c['valid']+=1
    outcomes=[];threshold=decimal_value(mapping['threshold_percent'],100)
    if not threshold:raise BusinessRuleError('Invalid saved attainment threshold.')
    for outcome in mapping['outcomes']:
        ids=outcome['component_ids']
        if students and not set(ids)<=set(categories):raise BusinessRuleError('Mapped assessment inventory changed. Reload.')
        values=[]
        for eid in eligible:
            evidence=[cells[eid].get(cid) for cid in ids]
            if all(x is not None for x in evidence):values.append(sum(evidence,Decimal(0))/len(ids))
        assessed=len(values); achieved=sum(x*100>=threshold for x in values)
        # No tiny outcome cells or grade buckets, even in a larger roster.
        show=assessed>=MIN_COHORT
        outcomes.append({'code':outcome['code'],'description':outcome['description'],'component_ids':ids,'plo_codes':outcome['plo_codes'],
            'expected_learners':len(students),'assessed_learners':assessed if show else None,'attained_learners':achieved if show else None,
            'attainment_percent':pct(achieved,assessed) if show else None,'coverage_percent':pct(assessed,len(students)) if show else None,'suppressed':not show})
    categories_out=[]
    for kind in sorted({c['meta'][0] for c in categories.values()}):
        items=[c for c in categories.values() if c['meta'][0]==kind]
        categories_out.append({'component_type':kind,'components':len(items),'expected_cells':len(items)*len(students),'missing_cells':sum(c['missing'] for c in items),'review_cells':sum(c['review'] for c in items),'advisory_cells':sum(c['advisory'] for c in items),'published_valid_cells':sum(c['valid'] for c in items)})
    display_distribution=len(eligible)>=MIN_COHORT and all(n>=MIN_COHORT for n in distributions.values())
    return {'offering_id':summary['offering_id'],'threshold_percent':str(threshold),'expected_learners':len(students),'published_reconciled_learners':len(eligible),'ready_unpublished_learners':unpublished,'blocked_learners':blocked,
        'blocker_counts':dict(sorted(blockers.items())), 'categories':categories_out,'grade_distribution':[{'grade_code':g,'learners':n} for g,n in sorted(distributions.items())] if display_distribution else None,
        'outcomes':outcomes,'read_only':True,'note':'Current published course-grade rows with passing reconciliation; equal mean of positive-weight mapped component percentages per distinct learner. Missing, invalid and zero-weight evidence excluded, never imputed. Coverage denominator is all eligible roster records. Current plans/marks, not a frozen historical snapshot or accreditation certification. Grade distribution suppressed if any bucket has fewer than five learners.'}


def report(user,oid,repo,owns,collector=collect):
    oid=ident(oid);staff(user,oid,owns)
    before=plan(user,'offering',oid,repo,owns)
    if not before['plan'] or before['stale']:raise BusinessRuleError('Save or refresh course outcome mapping first.')
    mapping=offering_plan(before['plan'],program_plan({'outcomes':before['program_outcomes']}),before['component_ids'])
    summary,rows=collector(user,oid,whole=True)
    after=plan(user,'offering',oid,repo,owns)
    if after!=before:raise BusinessRuleError('Outcome plan or component inventory changed; reload.')
    staff(user,oid,owns)
    result=quality(summary,rows,mapping)
    result.update(plan_revision=before['revision'],program_revision=before['program_revision'])
    return result
