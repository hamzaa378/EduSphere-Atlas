"""Advisory component linkage inventory. Never changes grade or exam state."""
from decimal import Decimal, InvalidOperation
from academics.registration_eligibility import ident
from core.exceptions import BusinessRuleError
from .phase43_policy import staff, time_pair

MAX_COMPONENTS=200
KINDS=('ASSIGNMENT','QUIZ','EXAM','OTHER')

def governance(user, offering, owns, inventory):
    oid=ident(offering)
    staff(user,oid,owns)
    rows=inventory(oid)
    if len(rows)>MAX_COMPONENTS:raise BusinessRuleError('Assessment inventory exceeds 200 components.')
    seen=set();out=[];total=Decimal(0)
    for r in rows:
        try:
            cid=ident(int(r['component_id']));kind=r['component_type'];weight=Decimal(str(r['weight_percentage']));maximum=Decimal(str(r['max_marks']))
            counts={k:int(r[k.lower()+'_count']) for k in KINDS[:3]}
            if cid in seen or int(r['offering_id'])!=oid or kind not in KINDS or not weight.is_finite() or not maximum.is_finite() or not 0<=weight<=100 or maximum<=0 or any(n<0 for n in counts.values()):raise ValueError()
        except (ValueError,TypeError,KeyError,InvalidOperation):raise BusinessRuleError('Inconsistent assessment linkage inventory.') from None
        seen.add(cid);total+=weight;flags=[]
        if kind!='OTHER' and counts[kind]!=1:flags.append('MISSING_ACTIVITY' if counts[kind]==0 else 'MULTIPLE_ACTIVITIES')
        if any(v for k,v in counts.items() if k!=kind):flags.append('WRONG_ACTIVITY_TYPE')
        if kind=='QUIZ' and counts['QUIZ']==1:
            if int(r['question_count'])==0:flags.append('EMPTY_QUIZ')
            if int(r['question_count'])<0:raise BusinessRuleError('Invalid question count.')
            if not r['quiz_open_at'] or not r['quiz_close_at']:flags.append('QUIZ_WINDOW_INCOMPLETE')
            elif r['quiz_open_at']>=r['quiz_close_at']:flags.append('QUIZ_WINDOW_INVALID')
        if kind=='ASSIGNMENT' and counts['ASSIGNMENT']==1 and not r['assignment_due']:flags.append('ASSIGNMENT_DEADLINE_MISSING')
        if kind=='EXAM' and counts['EXAM']==1 and (not r['exam_date'] or not time_pair(r['exam_start'],r['exam_end'])):flags.append('EXAM_SLOT_INCOMPLETE')
        out.append({'component_id':cid,'component_type':kind,'component_name':str(r['component_name'])[:200],'weight_percentage':str(weight),'max_marks':str(maximum),'linked_activity_counts':counts,'findings':flags})
    flags=[]
    if not rows:flags.append('NO_COMPONENTS')
    elif total!=100:flags.append('WEIGHT_NOT_100')
    return {'offering_id':oid,'weight_total':str(total),'findings':flags,'components':out,'flagged_components':sum(bool(r['findings']) for r in out),'read_only':True,'note':'Configuration and scheduling review only. No grade locking, publication, fairness certification or accommodation is applied.'}
