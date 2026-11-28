"""Aggregate enrolled-student weekly slot conflicts; no student IDs in response."""
from collections import defaultdict, Counter
from itertools import combinations
from academics.registration_eligibility import ident, require_role, interval
from core.exceptions import ValidationError, BusinessRuleError, NotFoundError
from academic_suite.phase45_policy import exact

MAX_ROWS=10000
MAX_PAIRS=150000
MAX_OFFERINGS=1500
MAX_FINDINGS=5000


def preview(user, term, payload, repository):
    require_role(user,'ADMIN');term=ident(term)
    exact(payload,'proposal')
    proposed=payload['proposal']
    if proposed is not None:
        exact(proposed,'offering_id slot_day start_time end_time')
        oid=ident(proposed['offering_id'])
        if any(not isinstance(proposed[k],str) for k in ('slot_day','start_time','end_time')) or not interval(proposed):raise ValidationError('Choose a valid weekly slot.')
    rows=repository(term)
    if len(rows)>MAX_ROWS:raise BusinessRuleError('Semester enrollment inventory exceeds safe preview limit.')
    slots={};labels={};members=defaultdict(set);seen=set();empty=set()
    for r in rows:
        o=ident(int(r['offering_id']))
        if int(r['semester_id'])!=term or r['offering_status'] not in ('OPEN','PLANNED'):raise BusinessRuleError('Unexpected timetable scope.')
        slot=interval(r);label=(r['course_code'],r['section_code'])
        if o in slots and (slots[o]!=slot or labels[o]!=label):raise BusinessRuleError('Inconsistent offering metadata.')
        slots[o]=slot;labels[o]=label
        if r['student_id'] is None:
            if o in empty or o in members:raise BusinessRuleError('Inconsistent empty enrollment projection.')
            empty.add(o);continue
        sid=ident(int(r['student_id']))
        if o in empty or (sid,o) in seen:raise BusinessRuleError('Duplicate or inconsistent enrollment projection.')
        seen.add((sid,o));members[o].add(sid)
    if len(slots)>MAX_OFFERINGS:raise BusinessRuleError('Offering inventory exceeds safe preview limit.')
    by_student=defaultdict(list)
    for o,students in members.items():
        for sid in students:by_student[sid].append(o)
    work=sum(len(v)*(len(v)-1)//2 for v in by_student.values())
    if work>MAX_PAIRS:raise BusinessRuleError('Shared-student comparisons exceed safe preview limit.')
    def assess(schedules):
        pairs=Counter();affected=set();unknown_students=set();unknown=[]
        for o,slot in schedules.items():
            if slot is None:
                unknown_students.update(members[o]);unknown.append(dict(offering_id=o,course_code=labels[o][0],section_code=labels[o][1],enrolled_students=len(members[o])))
        for sid,offers in by_student.items():
            for a,b in combinations(sorted(offers),2):
                x,y=schedules[a],schedules[b]
                if x and y and x[0]==y[0] and x[1]<y[2] and y[1]<x[2]:
                    pairs[a,b]+=1;affected.add(sid)
                    if len(pairs)>MAX_FINDINGS:raise BusinessRuleError('Conflict report exceeds safe findings limit; narrower scheduling analysis required.')
        return {'conflicting_pairs':[{'first_offering_id':a,'second_offering_id':b,'first_course_code':labels[a][0],'first_section':labels[a][1],'second_course_code':labels[b][0],'second_section':labels[b][1],'affected_students':n} for (a,b),n in sorted(pairs.items())], 'conflicting_pair_count':len(pairs),'distinct_affected_students':len(affected),'unknown_slot_offerings':sorted(unknown,key=lambda r:r['offering_id']),'students_with_unknown_slots':len(unknown_students)}
    result={'semester_id':term,'read_only':True,'offering_count':len(slots),'enrolled_student_count':len(by_student),'enrollment_count':len(seen),'current':assess(slots),'proposed':None,'limitations':'OPEN/PLANNED offerings and ENROLLED students only. One stored weekly slot per offering. Missing slots are unresolved, not conflict-free. No room, multi-slot, exam, travel or prospective enrollment analysis. No schedules changed.'}
    if proposed is not None:
        if oid not in slots:raise NotFoundError('Offering unavailable in selected semester.')
        result['proposed']=assess({**slots,oid:interval(proposed)})
        result['proposal']=dict(proposed)
    return result
