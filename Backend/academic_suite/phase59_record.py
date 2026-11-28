"""Read-only published-attempt review. Never selects a winning attempt or certifies GPA."""
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP


def attempt_review(records):
    groups=defaultdict(list)
    credits=Decimal(0); points=Decimal(0)
    for r in records:
        groups[r['course_id']].append(r)
        c=Decimal(r['credits']);credits+=c;points+=c*Decimal(r['grade_point'])
    repeats=[]
    for cid,rows in groups.items():
        if len(rows)<2:continue
        terms={r['semester_id'] for r in rows}
        repeats.append({'course_id':cid,'course_code':rows[0]['course_code'],
                        'attempt_count':len(rows),'semester_count':len(terms),
                        'same_term_conflict':len(terms)<len(rows),
                        'attempts':[{k:r[k] for k in ('enrollment_id','semester_id','semester_name','academic_year','grade_code','grade_point','credits','section_code')} for r in rows]})
    return {'distinct_published_courses':len(groups),'graded_attempt_credits':str(credits),
            'repeat_course_groups':repeats,'weighted_attempt_mean':None if repeats or not credits else str((points/credits).quantize(Decimal('.01'),rounding=ROUND_HALF_UP)),
            'note':'All published attempts are retained. Cross-term repeats and same-term duplicates require review; no repeat replacement, earned-credit calculation or official GPA is applied.'}
