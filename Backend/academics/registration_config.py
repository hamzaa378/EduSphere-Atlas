"""Opt-in deployment configuration, immutable per process; no student input.
Default is advisory (empty rules). Per-term defaults with per-course requirements.
"""
import json
from .registration_eligibility import normalize_policy, ident
from core.exceptions import ValidationError


def parse_config(text):
    if not isinstance(text,str) or len(text)>65536:raise ValidationError('Registration configuration too large.')
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d:raise ValidationError('Duplicate registration configuration key.')
            d[k]=v
        return d
    try: raw=json.loads(text,object_pairs_hook=unique)
    except (ValueError, RecursionError):raise ValidationError('Invalid registration configuration JSON.') from None
    if not isinstance(raw,dict) or len(raw)>100:raise ValidationError('Invalid semester policies.')
    result={}
    for term, val in raw.items():
        if not term.isascii() or not term.isdecimal() or len(term)>10 or str(int(term))!=term:raise ValidationError('Invalid semester key.')
        ident(int(term))
        if not isinstance(val,dict) or set(val)-{'defaults','courses'}:raise ValidationError('Invalid semester configuration.')
        defaults=val.get('defaults',{})
        if not isinstance(defaults,dict) or set(defaults)-{'credit_limit','prevent_duplicate','prevent_clash'}:raise ValidationError('Invalid semester defaults.')
        courses=val.get('courses',{})
        if not isinstance(courses,dict) or len(courses)>500:raise ValidationError('Invalid course configuration.')
        result[term]={'defaults':normalize_policy(defaults),'courses':{}}
        for course, rules in courses.items():
            if not course.isascii() or not course.isdecimal() or len(course)>10 or str(int(course))!=course:raise ValidationError('Invalid course key.')
            ident(int(course))
            if not isinstance(rules,dict) or set(rules)-{'prerequisites','corequisites'}:raise ValidationError('Only course requirements are configurable per course.')
            p=normalize_policy({**defaults,**rules})
            if course in p['prerequisites'] or int(course) in p['corequisites']:raise ValidationError('Self requirement.')
            result[term]['courses'][course]=p
    return result


def policy_for(config,target):
    term=config.get(str(target['semester_id']),{})
    return term.get('courses',{}).get(str(target['course_id']),term.get('defaults',{}))
