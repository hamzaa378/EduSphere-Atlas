"""Fail-closed validation for opt-in official MCQ subset forms.

This is NOT a psychometric equivalence guarantee. All students receive the
same marks and question type; question difficulty must be reviewed by staff.
Never return the key or a selected attempt form through this module.
"""
from decimal import Decimal, InvalidOperation
from .question_pool import validate_draw_count


def official_pool_report(rows, draw_count, component_max):
    """Read-only structural preview; never disclose options or answer keys."""
    count = validate_draw_count(draw_count)
    issues=[]
    grouped={}
    for row in rows:
        qid=int(row['question_id'])
        grouped.setdefault(qid,[]).append(row)
    if count is None:
        issues.append('Specify a question draw count to activate official subsets.')
    elif len(grouped)<count:
        issues.append('The pool contains fewer linked questions than the requested draw count.')
    if not grouped or len(grouped)>500:
        issues.append('Official pools require between 1 and 500 linked questions.')
    marks=set()
    for group in grouped.values():
        row=group[0]
        if any(str(r.get('question_type','')).upper()!='MCQ_SINGLE' for r in group):
            issues.append('Official subset forms currently support only single-answer MCQs.')
            break
        try:
            value=Decimal(str(row['question_marks']))
            if not value.is_finite() or value<=0 or value>1000 or value.as_tuple().exponent < -2:
                raise ValueError()
            marks.add(value)
        except (InvalidOperation, ValueError, TypeError):
            issues.append('Question marks must be positive finite values with at most two decimal places.')
            break
        options={int(r['option_id']):r for r in group if r.get('option_id') is not None}
        if len(options)<2 or sum(str(o.get('is_correct')).upper()=='Y' for o in options.values())!=1:
            issues.append('Every pooled question must have two or more options and exactly one valid answer.')
            break
    if len(marks)!=1 and grouped:
        issues.append('All pooled questions must have identical marks.')
    try:
        maximum=Decimal(str(component_max))
        if not maximum.is_finite() or maximum<=0 or maximum.as_tuple().exponent < -2:
            raise ValueError()
        if count is not None and len(marks)==1 and count*next(iter(marks)) != maximum:
            issues.append('Draw count multiplied by per-question marks must equal the official component maximum.')
    except (ValueError, InvalidOperation, TypeError):
        issues.append('Official component maximum marks are invalid.')
    return {
        'eligible':not issues,
        'pool_size':len(grouped),
        'draw_count':count,
        'component_max_marks':str(component_max),
        'issues':list(dict.fromkeys(issues)),
        'question_types':['MCQ_SINGLE'] if grouped and not any('single-answer' in x for x in issues) else [],
        'requires_manual_equivalence_review':True,
        'notes':'Structural safeguards only. Instructors must review question difficulty and accommodations before making an official quiz available.',
    }
