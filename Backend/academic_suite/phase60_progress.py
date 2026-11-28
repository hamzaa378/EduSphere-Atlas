"""Explicit, read-only academic policy scenario; never a graduation decision."""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from academics.registration_eligibility import decimal_value,ident
from core.exceptions import ValidationError
from .phase45_policy import exact


def policy_preview(record, payload, *, required_ids=None):
    exact(payload, 'repeat_policy pass_point target_credits required_courses')
    mode=payload['repeat_policy']
    if mode not in ('REVIEW','HIGHEST_GRADE'):raise ValidationError('Choose a supported repeat policy.')
    threshold=decimal_value(payload['pass_point'],10)
    target=decimal_value(payload['target_credits'],1000)
    if not threshold or not target:raise ValidationError('Positive grade threshold and credit target required.')
    codes=payload['required_courses']
    if not isinstance(codes,list) or len(codes)>100:raise ValidationError('At most 100 required course codes.')
    if any(not isinstance(c,str) or not c.strip() or len(c)>64 or any(ord(x)<32 for x in c) for c in codes):raise ValidationError('Invalid required course code.')
    codes=[c.strip().upper() for c in codes]
    if required_ids is None and len(set(codes))!=len(codes):raise ValidationError('Duplicate required course code.')
    if required_ids is not None:
        # Saved curricula are keyed by immutable course identity, not mutable codes.
        if not isinstance(required_ids,list) or len(required_ids)!=len(codes):raise ValidationError('Invalid required course identity mapping.')
        required_ids=[ident(cid) for cid in required_ids]
        if len(set(required_ids))!=len(required_ids):raise ValidationError('Duplicate required course identity.')
    groups=defaultdict(list);code_ids=defaultdict(set)
    for r in record['records']:
        groups[r['course_id']].append(r);code_ids[r['course_code'].strip().upper()].add(r['course_id'])
    blocked=[];chosen=[]
    for cid,rows in groups.items():
        completed=[r for r in rows if r['enrollment_status']=='COMPLETED']
        if len({r['semester_id'] for r in rows})!=len(rows):blocked.append({'course_id':cid,'course_code':rows[0]['course_code'],'reason':'SAME_TERM_DUPLICATE'});continue
        if len({Decimal(r['credits']) for r in rows})!=1:blocked.append({'course_id':cid,'course_code':rows[0]['course_code'],'reason':'CREDIT_MISMATCH'});continue
        if len(completed)>1 and mode=='REVIEW':blocked.append({'course_id':cid,'course_code':rows[0]['course_code'],'reason':'REPEAT_REVIEW'});continue
        if completed:chosen.append(max(completed,key=lambda r:(Decimal(r['grade_point']),-r['enrollment_id'])))
    for code in codes:
        if required_ids is None and len(code_ids[code])>1:blocked.append({'course_code':code,'reason':'AMBIGUOUS_COURSE_CODE'})
    base={'read_only':True,'official':False,'repeat_policy':mode,'pass_point':str(threshold),'target_credits':str(target),'blocked_courses':blocked,'excluded_noncompleted_records':sum(r['enrollment_status']!='COMPLETED' for r in record['records']),'note':'Scenario only, using published completed enrollments and current grade scale and course credits. Not an official GPA, earned-credit award, degree audit or graduation decision. Required courses and targets are supplied by the user, not an institutional curriculum.'}
    if blocked:return {**base,'status':'REVIEW_REQUIRED','selected_attempts':[],'weighted_mean':None,'qualifying_credits':None,'credit_gap':None,'required_courses':[],'scenario_targets_met':None,'selected_term_contributions':[]}
    credits=sum((Decimal(r['credits']) for r in chosen),Decimal(0));points=sum((Decimal(r['credits'])*Decimal(r['grade_point']) for r in chosen),Decimal(0))
    eligible=[r for r in chosen if Decimal(r['grade_point'])>=threshold]
    qualifying=sum((Decimal(r['credits']) for r in eligible),Decimal(0));passed={r['course_code'].strip().upper() for r in eligible}
    if required_ids is None:
        checklist=[{'course_code':c,'qualifying_published_completion':c in passed} for c in codes]
    else:
        eligible_ids={r['course_id'] for r in eligible}
        checklist=[{'course_id':cid,'course_code':c,'qualifying_published_completion':cid in eligible_ids} for cid,c in zip(required_ids,codes)]
    # Report semester contributions after global repeat selection; NOT historical SGPA.
    terms=defaultdict(list)
    for r in chosen:terms[r['semester_id']].append(r)
    contributions=[]
    for term,rows in sorted(terms.items()):
        c=sum((Decimal(r['credits']) for r in rows),Decimal(0))
        p=sum((Decimal(r['credits'])*Decimal(r['grade_point']) for r in rows),Decimal(0))
        q=sum((Decimal(r['credits']) for r in rows if Decimal(r['grade_point'])>=threshold),Decimal(0))
        contributions.append({'semester_id':term,'selected_courses':len(rows),'selected_credits':str(c),'qualifying_credits':str(q),'weighted_mean':str((p/c).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)) if c else None})
    return {**base,'status':'SCENARIO','selected_attempts':[{k:r[k] for k in ('enrollment_id','course_id','course_code','semester_id','grade_code','grade_point','credits')} for r in chosen],'weighted_mean':str((points/credits).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)) if credits else None,'qualifying_credits':str(qualifying),'credit_gap':str(max(Decimal(0),target-qualifying)),'required_courses':checklist,'selected_term_contributions':contributions,'scenario_targets_met':qualifying>=target and all(r['qualifying_published_completion'] for r in checklist)}
