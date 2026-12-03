"""Server-side quiz result visibility rules shared by student read APIs.

No new schema objects. The SQL is composed only from trusted source literals.
Never use frontend hiding as authorization. Applied to existing enrollments.
"""
from database.schema import object_name


def quiz_marks_visible_sql(quiz_alias="q", enrollment_alias="e"):
    """Expose the exact synchronized best eligible mark only after release.

    Match the grading service's best-score / latest-attempt tie policy.
    An unreleased higher score must not leak through the component mark.
    """
    q,e=quiz_alias,enrollment_alias
    attempts=object_name('QUIZ_ATTEMPT');grading=object_name('QUIZ_GRADING')
    qgrades=object_name('QUIZ_QUESTION_GRADE');questions=object_name('QUESTION')
    marks=object_name('STUDENT_MARK')
    def eligible(a,g):
        return f"""{a}.QUIZ_ID={q}.QUIZ_ID AND {a}.STUDENT_ID={e}.STUDENT_ID AND {a}.SUBMITTED_AT IS NOT NULL
        AND {g}.GRADING_STATUS IN ('AUTO_GRADED','REVIEWED','RELEASED') AND ({g}.GRADING_STATUS<>'AUTO_GRADED' OR NOT EXISTS (
        SELECT 1 FROM {qgrades} qqg JOIN {questions} question ON question.QUESTION_ID=qqg.QUESTION_ID WHERE qqg.GRADING_ID={g}.GRADING_ID AND question.QUESTION_TYPE IN ('LONG_TEXT','CODING')))"""
    return f"""({q}.QUIZ_ID IS NOT NULL AND NVL({q}.ALLOW_MARK_VIEW,'N')='Y'
      AND (({q}.CLOSE_AT IS NOT NULL AND {q}.CLOSE_AT<=SYSTIMESTAMP) OR (SELECT COUNT(*) FROM {attempts} completed_attempt WHERE completed_attempt.QUIZ_ID={q}.QUIZ_ID AND completed_attempt.STUDENT_ID={e}.STUDENT_ID AND completed_attempt.SUBMITTED_AT IS NOT NULL)>={q}.MAX_ATTEMPTS)
      AND EXISTS (SELECT 1 FROM {attempts} qa JOIN {grading} g ON g.ATTEMPT_ID=qa.ATTEMPT_ID
        JOIN {marks} visible_mark ON visible_mark.ENROLLMENT_ID={e}.ENROLLMENT_ID AND visible_mark.COMPONENT_ID={q}.COMPONENT_ID AND visible_mark.MARKS_OBTAINED=g.FINAL_MARKS
        WHERE {eligible('qa','g')} AND g.GRADING_STATUS='RELEASED' AND g.RELEASED_AT<=SYSTIMESTAMP
        AND NOT EXISTS (SELECT 1 FROM {attempts} other_attempt JOIN {grading} other_grade ON other_grade.ATTEMPT_ID=other_attempt.ATTEMPT_ID
          WHERE {eligible('other_attempt','other_grade')} AND (other_grade.FINAL_MARKS>g.FINAL_MARKS OR (other_grade.FINAL_MARKS=g.FINAL_MARKS AND (other_attempt.ATTEMPT_NO>qa.ATTEMPT_NO OR (other_attempt.ATTEMPT_NO=qa.ATTEMPT_NO AND other_attempt.ATTEMPT_ID>qa.ATTEMPT_ID))))))
    )"""


def offering_has_hidden_quiz_sql(offering_alias='co', enrollment_alias='e'):
    """Correlated predicate used to redact derived course percentages."""
    q = 'q_visibility'
    allowed = quiz_marks_visible_sql(q, enrollment_alias)
    return f"""EXISTS (
        SELECT 1 FROM {object_name('GRADING_SCHEME')} gs_visibility
        JOIN {object_name('ASSESSMENT_COMPONENT')} ac_visibility ON ac_visibility.SCHEME_ID=gs_visibility.SCHEME_ID
        JOIN {object_name('QUIZ')} {q} ON {q}.COMPONENT_ID=ac_visibility.COMPONENT_ID
        WHERE gs_visibility.OFFERING_ID={offering_alias}.OFFERING_ID
          AND NOT {allowed}
    )"""
