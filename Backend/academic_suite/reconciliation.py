"""Bounded, staff-only reconciliation of official marks, never automatic repair."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from collections import defaultdict
from core.exceptions import BusinessRuleError, NotFoundError
from database.query import fetch_all
from database.schema import object_name as t
from .services import _staff, valid
from .policy import identifier


def number(value, maximum=None):
    if value is None or isinstance(value, bool):
        raise ValueError('Missing or invalid numeric value')
    try:
        d = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError('Invalid number') from exc
    if not d.is_finite() or d < 0 or d > Decimal('999999.99') or (maximum is not None and d > maximum):
        raise ValueError('Invalid number')
    return d


def classify(row):
    """Review scores are evidence, not official marks. Do not silently equate them."""
    flags=[]
    try:
        maximum=number(row['max_marks']); weight=number(row['weight_percentage'],Decimal(100))
        if maximum == 0: raise ValueError('Zero maximum')
    except ValueError:
        return ['INVALID_COMPONENT'],None,None
    score=None
    if row['mark_id'] is None:
        flags.append('MISSING_MARK')
    else:
        try: score=number(row['marks_obtained'],maximum)
        except ValueError: flags.append('INVALID_MARK')
    kind=row['component_type']
    if kind=='ASSIGNMENT':
        if row['assignment_id'] is None: flags.append('ASSIGNMENT_MISSING')
        elif row['graded_submission_id'] is None: flags.append('NO_LINKED_SUBMISSION' if row['latest_submission_id'] is not None else 'NO_DIGITAL_SUBMISSION')
        elif row['linked_submission_id'] is None or row['linked_status'] not in ('SUBMITTED','LATE','GRADED','RETURNED'):
            flags.append('INVALID_SUBMISSION_LINK')
        else:
            if row['latest_submission_id'] != row['linked_submission_id']: flags.append('OLDER_SUBMISSION_SELECTED')
            for key in ('rubric_total','auto_marks'):
                if row[key] is not None:
                    try: v=number(row[key],maximum)
                    except ValueError: flags.append('INVALID_REVIEW_SCORE');continue
                    if score is not None and v != score: flags.append('REVIEW_SCORE_DIFFERS')
    elif kind=='QUIZ':
        if row['quiz_id'] is None: flags.append('QUIZ_MISSING')
        if row['pending_count']: flags.append('PROVISIONAL_QUIZ_ATTEMPT')
        if row['best_attempt_id'] is None: flags.append('NO_ELIGIBLE_QUIZ_GRADE')
        else:
            try:
                qmax=number(row['quiz_max']); best=number(row['quiz_marks'],qmax)
                if qmax!=maximum: flags.append('QUIZ_MAXIMUM_MISMATCH')
                if score is not None and best!=score: flags.append('QUIZ_MARK_MISMATCH')
            except ValueError: flags.append('INVALID_QUIZ_GRADE')
            if row['quiz_status']!='RELEASED' or not row['quiz_released']: flags.append('QUIZ_NOT_RELEASED')
            if not row['question_count'] or row['invalid_questions'] or row['question_total']!=row['quiz_marks'] or row['question_max']!=row['quiz_max']:
                flags.append('QUIZ_QUESTION_TOTAL_MISMATCH')
    return sorted(set(flags)),score,weight


# Differences between a deliberate manual mark and a provisional review score,
# or choosing a historical submitted version, require review but are not proof
# of a corrupt mark. Require a link when digital submission evidence exists;
# offline/non-submitter marks can still be deliberate official records.
ADVISORY={'OLDER_SUBMISSION_SELECTED','REVIEW_SCORE_DIFFERS','NO_DIGITAL_SUBMISSION'}


def summarize(rows, bands):
    groups=defaultdict(list)
    for row in rows: groups[row['enrollment_id']].append(row)
    results=[]
    # Validate the fixed grade scale once, not once per enrollment.
    invalid=False; intervals=[]; codes=set()
    for band in bands:
        try:
            low=number(band['min_percentage'],Decimal(100)); high=number(band['max_percentage'],Decimal(100)); number(band['grade_point'],Decimal(10))
            code=band['grade_code']
            if low>high or low!=low.quantize(Decimal('.01')) or high!=high.quantize(Decimal('.01')) or not code or code in codes: raise ValueError('Invalid range')
            codes.add(code);intervals.append((low,high,code))
        except ValueError: invalid=True
    expected=Decimal(0)
    for low,high,_code in sorted(intervals):
        if low!=expected: invalid=True
        expected=high+Decimal('.01')
    if expected!=Decimal('100.01'): invalid=True
    for eid, cells in groups.items():
        total=Decimal(0); weights=Decimal(0); blocking=set(); details=[]; seen=set()
        for row in cells:
            flags,score,weight=classify(row)
            cid=row['component_id']
            if cid in seen: flags.append('DUPLICATE_COMPONENT')
            seen.add(cid)
            if weight is None or weight>0: blocking.update(set(flags)-ADVISORY)
            if 'DUPLICATE_COMPONENT' in flags: blocking.add('DUPLICATE_COMPONENT')
            if weight is not None:
                weights+=weight
                if score is not None: total+=weight*score/number(row['max_marks'])
            if flags: details.append({'component_id':cid,'component_name':row['component_name'],'component_type':row['component_type'],'flags':flags})
        if weights!=100: blocking.add('INVALID_WEIGHT_TOTAL')
        if cells[0]['foreign_marks']: blocking.add('CROSS_OFFERING_MARK')
        percent=total.quantize(Decimal('.01'),rounding=ROUND_HALF_UP)
        matches=[code for low,high,code in intervals if low<=percent<=high]
        if invalid or len(matches)!=1: blocking.add('INVALID_OR_AMBIGUOUS_GRADE_BAND')
        if percent>100: blocking.add('INVALID_WEIGHTED_TOTAL')
        published=cells[0]['published_grade']
        if published is not None and (len(matches)!=1 or published!=matches[0]): blocking.add('PUBLISHED_GRADE_MISMATCH')
        results.append({'enrollment_id':int(eid),'student_id':int(cells[0]['student_id']), 'weighted_percent':str(percent) if not (blocking-{'PUBLISHED_GRADE_MISMATCH'}) else None,'proposed_grade':matches[0] if len(matches)==1 and not (blocking-{'PUBLISHED_GRADE_MISMATCH'}) else None,'configured_weight':str(weights),'published_grade':published,'blockers':sorted(blocking),'discrepancies':details,'ready':not blocking})
    return results


def collect(user,offering_id,after=None,enrollment_id=None,*,whole=False):
    """Private evidence collector. Whole-cohort mode never returns partial data."""
    oid=_staff(user,offering_id)
    cursor=valid(identifier,after,'after') if after is not None else 0
    eid=valid(identifier,enrollment_id,'enrollment_id') if enrollment_id is not None else None
    limit=200 if whole else 50
    if whole and (after is not None or enrollment_id is not None): raise ValueError("Whole-cohort collection cannot be paginated")
    # Scope the roster and assessments before joining student evidence. A page
    # contains at most 50 enrollments and 200 components; the sentinel is explicit.
    roster=fetch_all(f"""SELECT ENROLLMENT_ID FROM {t('ENROLLMENT')}
      WHERE OFFERING_ID=? AND ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED') AND ENROLLMENT_ID>?
      {'AND ENROLLMENT_ID=?' if eid is not None else ''} ORDER BY ENROLLMENT_ID FETCH FIRST {limit+1} ROWS ONLY""",(oid,cursor,*((eid,) if eid is not None else ())))
    if eid is not None and not roster: raise NotFoundError('Enrollment not found in selected offering.')
    if whole and len(roster)>limit: raise BusinessRuleError("Course quality report exceeds 200 enrollments; no partial attainment reported.")
    ids=[int(r['enrollment_id']) for r in roster[:limit]]
    if not ids: return {'offering_id':oid,'students':[],'next_after':None,'note':'Read-only evidence reconciliation.'},[]
    components=fetch_all(f"""SELECT c.COMPONENT_ID FROM {t('GRADING_SCHEME')} gs JOIN {t('ASSESSMENT_COMPONENT')} c ON c.SCHEME_ID=gs.SCHEME_ID WHERE gs.OFFERING_ID=? FETCH FIRST 201 ROWS ONLY""",(oid,))
    if not components or len(components)>200: raise BusinessRuleError('Missing or oversized grading scheme; reconciliation unavailable.')
    component_ids={int(c['component_id']) for c in components}
    if len(component_ids)!=len(components) or len(set(ids))!=len(ids) or len(ids)*len(components)>10000: raise BusinessRuleError('Duplicate or oversized reconciliation inventory.')
    placeholders=','.join('?' for _ in ids)
    rows=fetch_all(f"""WITH roster AS (SELECT e.ENROLLMENT_ID,e.STUDENT_ID,e.OFFERING_ID FROM {t('ENROLLMENT')} e WHERE e.OFFERING_ID=? AND e.ENROLLMENT_STATUS IN ('ENROLLED','COMPLETED') AND e.ENROLLMENT_ID IN ({placeholders})),
      components AS (SELECT c.* FROM {t('ASSESSMENT_COMPONENT')} c JOIN {t('GRADING_SCHEME')} gs ON gs.SCHEME_ID=c.SCHEME_ID WHERE gs.OFFERING_ID=?),
      foreign_marks AS (SELECT fm.ENROLLMENT_ID,COUNT(*) AS N FROM {t('STUDENT_MARK')} fm JOIN roster rr ON rr.ENROLLMENT_ID=fm.ENROLLMENT_ID WHERE NOT EXISTS (SELECT 1 FROM components fc WHERE fc.COMPONENT_ID=fm.COMPONENT_ID) GROUP BY fm.ENROLLMENT_ID),
      attempts AS (SELECT r.ENROLLMENT_ID,q.COMPONENT_ID,qa.ATTEMPT_ID,qa.ATTEMPT_NO,qa.SUBMITTED_AT,g.GRADING_ID,g.FINAL_MARKS,g.MAX_MARKS,g.GRADING_STATUS,g.RELEASED_AT,
        CASE WHEN qa.SUBMITTED_AT IS NULL OR g.GRADING_ID IS NULL OR (g.GRADING_STATUS='AUTO_GRADED' AND EXISTS (SELECT 1 FROM {t('QUIZ_QUESTION_GRADE')} qg JOIN {t('QUESTION')} qn ON qn.QUESTION_ID=qg.QUESTION_ID WHERE qg.GRADING_ID=g.GRADING_ID AND qn.QUESTION_TYPE IN ('LONG_TEXT','CODING'))) THEN 1 ELSE 0 END AS PENDING
        FROM roster r CROSS JOIN components c JOIN {t('QUIZ')} q ON q.COMPONENT_ID=c.COMPONENT_ID JOIN {t('QUIZ_ATTEMPT')} qa ON qa.QUIZ_ID=q.QUIZ_ID AND qa.STUDENT_ID=r.STUDENT_ID LEFT JOIN {t('QUIZ_GRADING')} g ON g.ATTEMPT_ID=qa.ATTEMPT_ID),
      best AS (SELECT a.*,ROW_NUMBER() OVER (PARTITION BY ENROLLMENT_ID,COMPONENT_ID ORDER BY FINAL_MARKS DESC,ATTEMPT_NO DESC,ATTEMPT_ID DESC) AS RN FROM attempts a WHERE PENDING=0 AND GRADING_STATUS IN ('AUTO_GRADED','REVIEWED','RELEASED')),
      pending AS (SELECT ENROLLMENT_ID,COMPONENT_ID,SUM(PENDING) AS N FROM attempts GROUP BY ENROLLMENT_ID,COMPONENT_ID),
      question_totals AS (SELECT g.GRADING_ID,COUNT(*) AS N,SUM(g.MARKS_AWARDED) AS AWARDED,SUM(g.MAX_MARKS) AS MAXIMUM,SUM(CASE WHEN g.MARKS_AWARDED IS NULL OR g.MAX_MARKS IS NULL OR g.MAX_MARKS<=0 OR g.MARKS_AWARDED<0 OR g.MARKS_AWARDED>g.MAX_MARKS THEN 1 ELSE 0 END) AS INVALID FROM {t('QUIZ_QUESTION_GRADE')} g WHERE EXISTS (SELECT 1 FROM best b WHERE b.RN=1 AND b.GRADING_ID=g.GRADING_ID) GROUP BY g.GRADING_ID),
      latest AS (SELECT r.ENROLLMENT_ID,a.COMPONENT_ID,s.SUBMISSION_ID,ROW_NUMBER() OVER (PARTITION BY r.ENROLLMENT_ID,a.COMPONENT_ID ORDER BY s.SUBMISSION_VERSION DESC,s.SUBMISSION_ID DESC) AS RN FROM roster r CROSS JOIN components c JOIN {t('ASSIGNMENT')} a ON a.COMPONENT_ID=c.COMPONENT_ID JOIN {t('ASSIGNMENT_SUBMISSION')} s ON s.ASSIGNMENT_ID=a.ASSIGNMENT_ID AND s.STUDENT_ID=r.STUDENT_ID WHERE s.SUBMISSION_STATUS IN ('SUBMITTED','LATE','GRADED','RETURNED'))
      SELECT r.ENROLLMENT_ID,r.STUDENT_ID,c.COMPONENT_ID,c.COMPONENT_NAME,c.COMPONENT_TYPE,c.MAX_MARKS,c.WEIGHT_PERCENTAGE,m.MARK_ID,m.MARKS_OBTAINED,m.GRADED_SUBMISSION_ID,a.ASSIGNMENT_ID,s.SUBMISSION_ID AS LINKED_SUBMISSION_ID,s.SUBMISSION_STATUS AS LINKED_STATUS,s.RUBRIC_TOTAL,s.AUTO_MARKS,l.SUBMISSION_ID AS LATEST_SUBMISSION_ID,q.QUIZ_ID,b.ATTEMPT_ID AS BEST_ATTEMPT_ID,b.FINAL_MARKS AS QUIZ_MARKS,b.MAX_MARKS AS QUIZ_MAX,b.GRADING_STATUS AS QUIZ_STATUS,CASE WHEN b.RELEASED_AT<=SYSTIMESTAMP THEN 1 ELSE 0 END AS QUIZ_RELEASED,NVL(qt.N,0) AS QUESTION_COUNT,qt.AWARDED AS QUESTION_TOTAL,qt.MAXIMUM AS QUESTION_MAX,NVL(qt.INVALID,0) AS INVALID_QUESTIONS,NVL(p.N,0) AS PENDING_COUNT,cg.GRADE_CODE AS PUBLISHED_GRADE,
      NVL(fm.N,0) AS FOREIGN_MARKS
      FROM roster r CROSS JOIN components c LEFT JOIN foreign_marks fm ON fm.ENROLLMENT_ID=r.ENROLLMENT_ID LEFT JOIN {t('STUDENT_MARK')} m ON m.ENROLLMENT_ID=r.ENROLLMENT_ID AND m.COMPONENT_ID=c.COMPONENT_ID
      LEFT JOIN {t('ASSIGNMENT')} a ON a.COMPONENT_ID=c.COMPONENT_ID LEFT JOIN {t('ASSIGNMENT_SUBMISSION')} s ON s.SUBMISSION_ID=m.GRADED_SUBMISSION_ID AND s.ASSIGNMENT_ID=a.ASSIGNMENT_ID AND s.STUDENT_ID=r.STUDENT_ID
      LEFT JOIN latest l ON l.ENROLLMENT_ID=r.ENROLLMENT_ID AND l.COMPONENT_ID=c.COMPONENT_ID AND l.RN=1 LEFT JOIN {t('QUIZ')} q ON q.COMPONENT_ID=c.COMPONENT_ID LEFT JOIN best b ON b.ENROLLMENT_ID=r.ENROLLMENT_ID AND b.COMPONENT_ID=c.COMPONENT_ID AND b.RN=1 LEFT JOIN question_totals qt ON qt.GRADING_ID=b.GRADING_ID LEFT JOIN pending p ON p.ENROLLMENT_ID=r.ENROLLMENT_ID AND p.COMPONENT_ID=c.COMPONENT_ID LEFT JOIN {t('COURSE_GRADE')} cg ON cg.ENROLLMENT_ID=r.ENROLLMENT_ID ORDER BY r.ENROLLMENT_ID,c.COMPONENT_ID FETCH FIRST 10001 ROWS ONLY""",(oid,*ids,oid))
    if len(rows)!=len(ids)*len(components) or len(rows)>10000: raise BusinessRuleError('Incomplete or ambiguous reconciliation snapshot. Reload.')
    actual={(int(r['enrollment_id']),int(r['component_id'])) for r in rows}
    if len(actual)!=len(rows) or actual!={(i,c) for i in ids for c in component_ids}: raise BusinessRuleError('Roster or component inventory changed during reconciliation. Reload.')
    bands=fetch_all(f"SELECT GRADE_CODE,MIN_PERCENTAGE,MAX_PERCENTAGE,GRADE_POINT FROM {t('GRADE_SCALE')} FETCH FIRST 201 ROWS ONLY",())
    if not bands or len(bands)>200: raise BusinessRuleError('Grade scale unavailable or oversized.')
    students=summarize(rows,bands)
    if {s['enrollment_id'] for s in students}!=set(ids): raise BusinessRuleError('Roster changed during reconciliation. Reload.')
    return {'offering_id':oid,'students':students,'next_after':ids[-1] if len(roster)>limit else None,'note':'Read-only reconciliation. Review scores may differ from deliberate official marks. No automatic correction.'},rows

def reconcile(user,offering_id,after=None,enrollment_id=None):
    return collect(user,offering_id,after,enrollment_id)[0]
