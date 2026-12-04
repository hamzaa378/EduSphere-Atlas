"""Advisory fixed-form item analysis using one released attempt per learner."""
from collections import defaultdict
from statistics import variance
from math import sqrt
from core.exceptions import BusinessRuleError, NotFoundError, PermissionDeniedError
from accounts.authorization import require_role
from assignments.repository import instructor_owns_offering
from database.query import fetch_all
from database.schema import object_name as t
from academic_suite.reconciliation import number
from .repository import get_quiz_context


def analyze(form,rows):
    if not 2<=len(form)<=100 or len(rows)>20000:raise BusinessRuleError('Item analysis requires 2–100 fixed questions and at most 20,000 grade cells.')
    try:
        ids=[int(r['question_id']) for r in form];maxima={int(r['question_id']):number(r['question_marks']) for r in form}
        if len(maxima)!=len(ids) or not all(maxima.values()):raise ValueError()
    except (ValueError,TypeError):raise BusinessRuleError('Invalid fixed question inventory.') from None
    groups=defaultdict(list)
    for row in rows:groups[int(row['student_id'])].append(row)
    if len(groups)>200:raise BusinessRuleError('Item analysis exceeds 200 learners.')
    matrix=[];excluded=0
    for group in groups.values():
        try:
            values={};meta=(group[0]['attempt_id'],group[0]['final_marks'],group[0]['max_marks'])
            for r in group:
                if (r['attempt_id'],r['final_marks'],r['max_marks'])!=meta:raise ValueError()
                qid=int(r['question_id'])
                if qid in values or qid not in maxima or number(r['item_max'])!=maxima[qid]:raise ValueError()
                values[qid]=number(r['marks_awarded'],maxima[qid])
            if set(values)!=set(ids) or sum(maxima.values())!=number(meta[2]) or sum(values.values())!=number(meta[1]):raise ValueError()
            matrix.append([float(values[i]/maxima[i]) for i in ids])
        except (TypeError,ValueError,KeyError):excluded+=1
    n=len(matrix);result={'complete_learners':n,'excluded_learners':excluded,'alpha':None,'items':[], 'minimum_learners':10,
        'note':'Latest released submitted attempt per currently eligible learner. Complete matching current fixed-form grades only. Equal-normalized-item scores; corrected item-rest Pearson correlation and alpha on normalized item scores. Advisory, not proof of question validity; negative estimates retained. Suppressed below ten complete learners.'}
    if n<10:return result
    columns=list(zip(*matrix));totals=[sum(r) for r in matrix];total_var=variance(totals)
    if total_var>0:result['alpha']=round(len(ids)/(len(ids)-1)*(1-sum(variance(c) for c in columns)/total_var),4)
    for i,col in enumerate(columns):
        rest=[sum(v for j,v in enumerate(row) if j!=i) for row in matrix];a=sum(col)/n;b=sum(rest)/n
        xx=sum((v-a)**2 for v in col);yy=sum((v-b)**2 for v in rest)
        corr=sum((x-a)*(y-b) for x,y in zip(col,rest))/sqrt(xx*yy) if xx>1e-15 and yy>1e-15 else None
        result['items'].append({'question_id':ids[i],'question_order':int(form[i]['question_order']),'mean_percent':round(100*a,2),'item_rest_correlation':round(max(-1,min(1,corr)),4) if corr is not None else None})
    return result


def report(user,quiz_id):
    require_role(user.role,['ADMIN','INSTRUCTOR']);q=get_quiz_context(quiz_id)
    if not q:raise NotFoundError('Quiz not found.')
    oid=int(q['offering_id'])
    if user.role=='INSTRUCTOR' and not instructor_owns_offering(user.instructor_id,oid):raise PermissionDeniedError('Assigned instructor required.')
    if q['question_draw_count'] is not None:raise BusinessRuleError('Item reliability is restricted to fixed-form quizzes.')
    def form():return fetch_all(f'''SELECT QUESTION_ID,QUESTION_ORDER,QUESTION_MARKS FROM {t('QUIZ_QUESTION')} WHERE QUIZ_ID=? ORDER BY QUESTION_ORDER,QUESTION_ID FETCH FIRST 101 ROWS ONLY''',(quiz_id,))
    before=form()
    if not 2<=len(before)<=100:raise BusinessRuleError('Select a fixed quiz with 2–100 questions.')
    rows=fetch_all(f'''WITH eligible AS (
        SELECT a.STUDENT_ID,a.ATTEMPT_ID,g.GRADING_ID,g.FINAL_MARKS,g.MAX_MARKS,
          ROW_NUMBER() OVER(PARTITION BY a.STUDENT_ID ORDER BY a.ATTEMPT_NO DESC,a.ATTEMPT_ID DESC) AS RN
        FROM {t('QUIZ_ATTEMPT')} a JOIN {t('QUIZ_GRADING')} g ON g.ATTEMPT_ID=a.ATTEMPT_ID
        WHERE a.QUIZ_ID=? AND a.SUBMITTED_AT IS NOT NULL AND g.GRADING_STATUS='RELEASED' AND g.RELEASED_AT<=SYSTIMESTAMP
        AND EXISTS (SELECT 1 FROM {t('ENROLLMENT')} e WHERE e.STUDENT_ID=a.STUDENT_ID AND e.OFFERING_ID=? AND e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED')))
        SELECT e.STUDENT_ID,e.ATTEMPT_ID,e.FINAL_MARKS,e.MAX_MARKS,i.QUESTION_ID,i.MARKS_AWARDED,i.MAX_MARKS AS ITEM_MAX
        FROM eligible e LEFT JOIN {t('QUIZ_QUESTION_GRADE')} i ON i.GRADING_ID=e.GRADING_ID
        WHERE e.RN=1 ORDER BY e.STUDENT_ID,i.QUESTION_ID FETCH FIRST 20001 ROWS ONLY''',(quiz_id,oid))
    if form()!=before or get_quiz_context(quiz_id)!=q:raise BusinessRuleError('Quiz configuration changed. Reload.')
    if user.role=='INSTRUCTOR' and not instructor_owns_offering(user.instructor_id,oid):raise PermissionDeniedError('Assigned instructor required.')
    return {'quiz_id':quiz_id,**analyze(before,rows)}
