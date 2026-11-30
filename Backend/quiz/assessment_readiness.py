"""Read-only assessment audit. Never returns question content or answer keys."""
from collections import defaultdict, Counter
from decimal import Decimal, InvalidOperation


def _marks(raw):
    value = Decimal(str(raw))
    if not value.is_finite() or value <= 0 or value > 1000 or value.as_tuple().exponent < -2:
        raise ValueError('invalid marks')
    return value


def evaluate(rows, *, official, attempts_started, draw_count=None, component_max=None):
    grouped=defaultdict(list)
    for row in rows:
        grouped[int(row['question_id'])].append(row)
    issues=[]; details=[]; scores=[]; seen_orders=set(); invalid_marks=False
    if not grouped: issues.append('Attach at least one question before opening the assessment.')
    for qid,group in grouped.items():
        q=group[0]; qtype=str(q['question_type']).upper(); findings=[]
        try:
            score=_marks(q.get('question_marks'))
            if any(_marks(r.get('question_marks'))!=score for r in group): raise ValueError()
            scores.append(score)
        except (InvalidOperation, ValueError, TypeError):
            score=None; invalid_marks=True
            findings.append('Invalid or inconsistent marks; use a positive finite value with at most two decimals.')
        order=q.get('question_order')
        if order is not None:
            try:
                n=int(order)
                if n<=0 or str(n)!=str(order): raise ValueError()
                if n in seen_orders: findings.append('Duplicate question order detected; resolve it before publication.')
                seen_orders.add(n)
            except (ValueError, TypeError, OverflowError): findings.append('Invalid question order.')
        if any(str(r.get('question_type','')).upper()!=qtype for r in group):
            findings.append('Inconsistent question type.')
        options={}
        for r in group:
            if r.get('option_id') is not None:
                oid=int(r['option_id'])
                if oid in options: findings.append('Duplicate option record.')
                options[oid]=r
        if qtype in ('MCQ_SINGLE','TRUE_FALSE','MCQ_MULTI'):
            flags=[str(r.get('is_correct')).upper() for r in options.values()]
            if any(f not in ('Y','N') for f in flags): findings.append('Invalid answer-key flag.')
            if qtype=='MCQ_SINGLE' and (len(options)<2 or flags.count('Y')!=1):
                findings.append('Single-choice question needs at least two options and exactly one correct answer.')
            if qtype=='TRUE_FALSE' and (len(options)!=2 or flags.count('Y')!=1):
                findings.append('True/False question needs two options and exactly one correct answer.')
            if qtype=='MCQ_MULTI' and (len(options)<2 or flags.count('Y')<1):
                findings.append('Multiple-choice question needs at least two options and at least one correct answer.')
        elif qtype=='ORDERING':
            try:
                orders=[int(r['option_order']) for r in options.values()]
                if len(orders)<2 or min(orders)<1 or len(set(orders))!=len(orders): raise ValueError()
            except (KeyError,TypeError,ValueError,OverflowError): findings.append('Ordering question needs at least two uniquely ordered options.')
        elif qtype=='MATCHING':
            sides=defaultdict(list)
            for r in options.values(): sides[str(r.get('match_side')).strip()].append(str(r.get('match_key') or '').strip())
            if (set(sides)!= {'L','R'} or not sides['L'] or '' in sides['L'] or '' in sides['R']
                or Counter(sides['L'])!=Counter(sides['R']) or len(set(sides['L']))!=len(sides['L'])):
                findings.append('Review matching keys: expected unique paired left and right options.')
        elif qtype not in ('NUMERICAL','SHORT_TEXT','FILL_BLANK','LONG_TEXT','CODING'):
            findings.append('Question type requires manual review.')
        if findings:
            issues.extend(f'Question #{qid}: {x}' for x in dict.fromkeys(findings))
        details.append({'question_id':qid,'question_type':qtype,'question_marks':str(score) if score is not None else None,'issues':list(dict.fromkeys(findings)),
                        'configuration_review_required':qtype in ('NUMERICAL','SHORT_TEXT','FILL_BLANK','LONG_TEXT','CODING')})
    counts=Counter(d['question_type'] for d in details)
    supported_mcq=set(counts)=={'MCQ_SINGLE'}
    equal=bool(scores) and not invalid_marks and len(set(scores))==1
    if attempts_started: issues.append('Attempts already started: pool membership and question scoring must not be changed.')
    if official and (not set(counts) <= {'MCQ_SINGLE','MCQ_MULTI','TRUE_FALSE'} or not equal):
        issues.append('For equivalent official forms, use validated questions with comparable marks and difficulty.')
    valid_draw=True
    if draw_count is None: draw=len(grouped)
    else:
        try:
            draw=int(draw_count)
            if isinstance(draw_count,bool) or Decimal(str(draw_count))!=draw or not 1<=draw<=min(500,len(grouped)): raise ValueError()
        except (InvalidOperation,ValueError,TypeError,OverflowError):
            valid_draw=False;draw=None;issues.append('Configured draw count is outside the available pool.')
    low=high=None
    if valid_draw and not invalid_marks and scores:
        ordered=sorted(scores);low=sum(ordered[:draw],Decimal('0'));high=sum(ordered[-draw:],Decimal('0'))
        if low!=high: issues.append('Possible drawn forms have different raw maximum marks; review scoring comparability.')
    maximum=None;comparison='NOT_APPLICABLE'
    if official and component_max is not None:
        try:
            maximum=Decimal(str(component_max))
            if not maximum.is_finite() or maximum<=0: raise ValueError()
            comparison='UNKNOWN' if low is None else 'MATCH' if low==high==maximum else 'DIFFERENT'
            if comparison=='DIFFERENT': issues.append('Raw form maximum differs from the official component maximum; review grading scaling and configuration.')
        except (InvalidOperation,ValueError,TypeError):
            maximum=None;comparison='UNKNOWN';issues.append('Official component maximum is invalid.')
    return {'question_count':len(grouped),'total_marks':None if invalid_marks else str(sum(scores,Decimal('0'))),
            'question_types':sorted(counts),'type_counts':dict(sorted(counts.items())),
            'all_single_answer_mcq':supported_mcq,'equal_question_marks':equal,'has_attempts':bool(attempts_started),
            'issues':issues,'question_findings':details,'form_question_count':draw,
            'form_min_marks':None if low is None else str(low),'form_max_marks':None if high is None else str(high),
            'component_max_marks':None if maximum is None else str(maximum),'component_comparison':comparison,
            'official_subset_selection_enabled':False,
            'note':'Advisory structure and raw-score audit only. Numerical rules, variants, reference solutions, manual grading, difficulty and actual attempt forms require separate review.'}
