"""Instructor-only advisory readiness; not proof of functional correctness."""
from collections import defaultdict


def describe(config):
    cases=config['tests']; grouped=defaultdict(list)
    for index,case in enumerate(cases,1): grouped[case['input']].append((index,case))
    repeated=[]; conflicting=[]
    for rows in grouped.values():
        if len(rows)>1:
            ids=[i for i,_ in rows];repeated.append(ids)
            # Exact comparison, no alternatives: different canonical answers
            # for the same input are a clear authoring warning.
            if all(t.get('comparison','exact')=='exact' and not t.get('accepted_outputs') for _,t in rows) and len({t['expected_output'].replace('\r\n','\n').rstrip('\n') for _,t in rows})>1:
                conflicting.append(ids)
    total_weight=sum(t['weight'] for t in cases)
    public_weight=sum(t['weight'] for t in cases if not t.get('hidden',True))
    largest_weight=max((t['weight'] for t in cases),default=0)
    return {'public_weight':public_weight,'hidden_weight':total_weight-public_weight,
            'largest_case_weight':largest_weight,'distinct_input_count':len(grouped),
            'dominant_case':bool(total_weight and largest_weight*2>total_weight),
            'mode':config.get('assessment_mode','console'), 'case_count':len(cases),
            'public_cases':sum(not t.get('hidden',True) for t in cases), 'hidden_cases':sum(t.get('hidden',True) for t in cases),
            'total_weight':sum(t['weight'] for t in cases),'repeated_case_groups':repeated,
            'conflicting_exact_case_groups':conflicting,
            'reference_validation_required':True}
