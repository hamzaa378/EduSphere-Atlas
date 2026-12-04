"""
EduSphere LMS

Assignment Repository Layer

Commit 6

Handles:
- Assignment queries
- Assignment creation
- Submission handling
"""

from database.query import (
    fetch_one,
    fetch_all,
    execute,
)

from database.schema import object_name



# -------------------------------------------------
# Component / Ownership Helpers
# -------------------------------------------------

def get_component(component_id):

    return fetch_one(
        f"""
        SELECT
            ac.COMPONENT_ID,
            ac.COMPONENT_TYPE,
            ac.COMPONENT_NAME,
            ac.MAX_MARKS,
            gs.OFFERING_ID

        FROM {object_name("ASSESSMENT_COMPONENT")} ac

        JOIN {object_name("GRADING_SCHEME")} gs
          ON gs.SCHEME_ID = ac.SCHEME_ID

        WHERE ac.COMPONENT_ID = ?
        """,
        (
            component_id,
        )
    )



def get_component_offering(component_id):

    row = fetch_one(
        f"""
        SELECT
            gs.OFFERING_ID

        FROM {object_name("ASSESSMENT_COMPONENT")} ac

        JOIN {object_name("GRADING_SCHEME")} gs
          ON gs.SCHEME_ID = ac.SCHEME_ID

        WHERE ac.COMPONENT_ID = ?
        """,
        (
            component_id,
        )
    )

    return row["offering_id"] if row else None



# -------------------------------------------------
# Assignment CRUD
# -------------------------------------------------

def create_assignment(
    component_id,
    title,
    description,
    due_date,
    allow_resubmission,
    offering_id=None,
    practice_max_marks=None,
    submission_mode="ANY",
    coding_config=None,
    web_project_mode="N",
):

    execute(
        f"""
        INSERT INTO {object_name("ASSIGNMENT")}
        (
            COMPONENT_ID,
            OFFERING_ID,
            ASSIGNMENT_TITLE,
            ASSIGNMENT_DESCRIPTION,
            DUE_DATE,
            ALLOW_RESUBMISSION,
            PRACTICE_MAX_MARKS, SUBMISSION_MODE, CODING_CONFIG, WEB_PROJECT_MODE
        )

        VALUES
        (
            ?,
            ?,
            ?,
            ?,
            ?,
            ?,
            ?, ?, ?, ?
        )
        """,
        (
            component_id,
            offering_id,
            title,
            description,
            due_date,
            allow_resubmission,
            practice_max_marks, submission_mode, coding_config, web_project_mode,
        )
    )



def get_assignments(component_id=None, offering_id=None):
    if offering_id is not None:
        condition = 'COALESCE(gs.OFFERING_ID,a.OFFERING_ID)=?'
        value = int(offering_id)
    else:
        condition = 'a.COMPONENT_ID=?'
        value = int(component_id)
    return fetch_all(
        f"""
        SELECT a.ASSIGNMENT_ID, a.COMPONENT_ID, a.ASSIGNMENT_TITLE,
               a.ASSIGNMENT_DESCRIPTION, a.DUE_DATE, a.ALLOW_RESUBMISSION,
               a.PRACTICE_MAX_MARKS, ac.MAX_MARKS AS OFFICIAL_MAX_MARKS, a.SUBMISSION_MODE, a.WEB_PROJECT_MODE,
               CASE WHEN a.RUBRIC_CONFIG IS NULL THEN 'N' ELSE 'Y' END AS HAS_RUBRIC,
               CASE WHEN a.CODING_CONFIG IS NULL THEN 'N' ELSE 'Y' END AS HAS_CODING_CONFIG, ac.COMPONENT_NAME,
               COALESCE(gs.OFFERING_ID,a.OFFERING_ID) AS OFFERING_ID,
               CASE WHEN a.COMPONENT_ID IS NULL THEN 'Y' ELSE 'N' END AS IS_PRACTICE
        FROM {object_name('ASSIGNMENT')} a
        LEFT JOIN {object_name('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=a.COMPONENT_ID
        LEFT JOIN {object_name('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
        WHERE {condition} ORDER BY a.ASSIGNMENT_ID
        """, (value,),
    )


def get_assignment(assignment_id):
    return fetch_one(
        f"""
        SELECT a.ASSIGNMENT_ID, a.COMPONENT_ID, a.ASSIGNMENT_TITLE,
               a.ASSIGNMENT_DESCRIPTION, a.DUE_DATE, a.ALLOW_RESUBMISSION,
               a.PRACTICE_MAX_MARKS, ac.MAX_MARKS AS OFFICIAL_MAX_MARKS, a.SUBMISSION_MODE, a.WEB_PROJECT_MODE,
               CASE WHEN a.RUBRIC_CONFIG IS NULL THEN 'N' ELSE 'Y' END AS HAS_RUBRIC,
               CASE WHEN a.CODING_CONFIG IS NULL THEN 'N' ELSE 'Y' END AS HAS_CODING_CONFIG,
               COALESCE(gs.OFFERING_ID,a.OFFERING_ID) AS OFFERING_ID,
               CASE WHEN a.COMPONENT_ID IS NULL THEN 'Y' ELSE 'N' END AS IS_PRACTICE
        FROM {object_name('ASSIGNMENT')} a
        LEFT JOIN {object_name('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=a.COMPONENT_ID
        LEFT JOIN {object_name('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
        WHERE a.ASSIGNMENT_ID=?
        """, (assignment_id,),
    )


def student_has_assignment_offering(student_id, offering_id):
    return bool(fetch_one(
        f"""SELECT 1 AS OK FROM {object_name('ENROLLMENT')}
        WHERE STUDENT_ID=? AND OFFERING_ID=?
          AND ENROLLMENT_STATUS='ENROLLED'""",
        (student_id, offering_id),
    ))


def get_idempotent_submission(assignment_id, student_id, request_key):
    """Requires installed Migration 24; only called for explicit retry tokens."""
    return fetch_one(
        f"SELECT PAYLOAD_DIGEST,SUBMISSION_VERSION FROM {object_name('EDU36_SUBMISSION_REQUEST')} "
        "WHERE ASSIGNMENT_ID=? AND STUDENT_ID=? AND REQUEST_KEY=?",
        (assignment_id,student_id,request_key),
    )


def insert_idempotent_submission(assignment_id, student_id, request_key, digest, version):
    return execute(
        f"INSERT INTO {object_name('EDU36_SUBMISSION_REQUEST')} "
        "(ASSIGNMENT_ID,STUDENT_ID,REQUEST_KEY,PAYLOAD_DIGEST,SUBMISSION_VERSION) VALUES (?,?,?,?,?)",
        (assignment_id,student_id,request_key,digest,version),
    )


def get_latest_submission_version(
    assignment_id,
    student_id,
):

    row = fetch_one(
        f"""
        SELECT
            MAX(SUBMISSION_VERSION)
            AS VERSION

        FROM {object_name("ASSIGNMENT_SUBMISSION")}

        WHERE ASSIGNMENT_ID = ?

        AND STUDENT_ID = ?

        """,
        (
            assignment_id,
            student_id,
        )
    )


    if not row or row["version"] is None:
        return 0


    return row["version"]



def lock_assignment_for_submission(assignment_id):
    """Serialize version allocation in an outer oracle_transaction()."""
    return fetch_one(
        f"SELECT ASSIGNMENT_ID FROM {object_name('ASSIGNMENT')} "
        "WHERE ASSIGNMENT_ID=? FOR UPDATE",
        (assignment_id,),
    )


def get_coding_config(assignment_id):
    return fetch_one(
        f"SELECT CODING_CONFIG, SUBMISSION_MODE FROM {object_name('ASSIGNMENT')} "
        "WHERE ASSIGNMENT_ID=?", (assignment_id,),
    )


def assignment_has_submissions(assignment_id):
    return bool(fetch_one(
        f"SELECT 1 AS HAS_SUB FROM {object_name('ASSIGNMENT_SUBMISSION')} "
        "WHERE ASSIGNMENT_ID=? AND ROWNUM=1", (assignment_id,),
    ))


def update_coding_config(assignment_id, config):
    return execute(
        f"UPDATE {object_name('ASSIGNMENT')} SET CODING_CONFIG=? "
        "WHERE ASSIGNMENT_ID=? AND SUBMISSION_MODE='CODE_ONLY'",
        (config, assignment_id),
    )


def create_submission(assignment_id, student_id, version, submission,
                      auto_marks=None, auto_feedback=None, judge_status=None, is_practice=False):
    return execute(
        f"""INSERT INTO {object_name('ASSIGNMENT_SUBMISSION')}
            (ASSIGNMENT_ID, STUDENT_ID, SUBMISSION_VERSION,
             SUBMISSION_KIND, SUBMISSION_TEXT, SOURCE_LANGUAGE,
             SUBMISSION_FILE, SUBMISSION_FILE_NAME, SUBMISSION_MIME,
             PRACTICE_MARKS, AUTO_MARKS, AUTO_FEEDBACK, JUDGE_STATUS)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (assignment_id, student_id, version, submission['kind'],
         submission['content'], submission['language'],
         submission['file_bytes'], submission['file_name'], submission['file_mime'],
         auto_marks if is_practice else None, auto_marks, auto_feedback, judge_status),
    )


def get_submission_content(assignment_id, submission_id, *, student_id=None, instructor_id=None):
    """Read content only while the caller has current enrollment or teaching scope.

    Both membership and object predicates are part of the content SELECT; an
    earlier service-layer permission decision alone is insufficient. No unscoped
    repository invocation is supported.
    """
    from accounts.oracle_identity import oracle_identity
    if (student_id is None) == (instructor_id is None):
        raise ValueError('Exactly one academic identity is required.')
    if student_id is not None:
        sid = oracle_identity(student_id)
        scope = f"""AND s.STUDENT_ID=? AND EXISTS (
            SELECT 1 FROM {object_name('ENROLLMENT')} e
            WHERE e.STUDENT_ID=s.STUDENT_ID AND e.OFFERING_ID=COALESCE(gs.OFFERING_ID,a.OFFERING_ID)
              AND e.ENROLLMENT_STATUS='ENROLLED')"""
        params = (assignment_id, submission_id, sid)
    else:
        iid = oracle_identity(instructor_id)
        scope = f"""AND EXISTS (SELECT 1 FROM {object_name('OFFERING_INSTRUCTOR')} oi
            WHERE oi.OFFERING_ID=COALESCE(gs.OFFERING_ID,a.OFFERING_ID) AND oi.INSTRUCTOR_ID=?)"""
        params = (assignment_id, submission_id, iid)
    return fetch_one(
        f"""SELECT s.SUBMISSION_ID, s.STUDENT_ID, s.SUBMISSION_KIND, s.SUBMISSION_TEXT,
               s.SOURCE_LANGUAGE, s.SUBMISSION_FILE, s.SUBMISSION_FILE_NAME, s.SUBMISSION_MIME
            FROM {object_name('ASSIGNMENT_SUBMISSION')} s
            JOIN {object_name('ASSIGNMENT')} a ON a.ASSIGNMENT_ID=s.ASSIGNMENT_ID
            LEFT JOIN {object_name('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=a.COMPONENT_ID
            LEFT JOIN {object_name('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
            WHERE s.ASSIGNMENT_ID=? AND s.SUBMISSION_ID=? {scope}""",
        params,
    )


def offering_assignment_analytics(offering_id):
    """Aggregate per-assignment stats; never reveal student identities."""
    return fetch_all(
        f"""SELECT a.ASSIGNMENT_ID, a.ASSIGNMENT_TITLE,
                   CASE WHEN a.COMPONENT_ID IS NULL THEN 'Y' ELSE 'N' END AS IS_PRACTICE,
                   COUNT(s.SUBMISSION_ID) AS SUBMISSION_VERSIONS,
                   COUNT(DISTINCT s.STUDENT_ID) AS STUDENTS_SUBMITTED,
                   COUNT(CASE WHEN s.SUBMISSION_KIND='CODE' THEN 1 END) AS CODE_VERSIONS,
                   COUNT(CASE WHEN s.JUDGE_STATUS='GRADED' THEN 1 END) AS AUTO_GRADED,
                   ROUND(AVG(s.AUTO_MARKS),2) AS AVG_AUTO_MARKS
            FROM {object_name('ASSIGNMENT')} a
            LEFT JOIN {object_name('ASSESSMENT_COMPONENT')} ac ON ac.COMPONENT_ID=a.COMPONENT_ID
            LEFT JOIN {object_name('GRADING_SCHEME')} gs ON gs.SCHEME_ID=ac.SCHEME_ID
            LEFT JOIN {object_name('ASSIGNMENT_SUBMISSION')} s ON s.ASSIGNMENT_ID=a.ASSIGNMENT_ID
            WHERE COALESCE(gs.OFFERING_ID,a.OFFERING_ID)=?
            GROUP BY a.ASSIGNMENT_ID,a.ASSIGNMENT_TITLE,a.COMPONENT_ID
            ORDER BY a.ASSIGNMENT_ID""",
        (offering_id,),
    )


def get_student_submissions(assignment_id, student_id):
    """Return only this student's submission history.

    For official assignments, AUTO_MARKS and RUBRIC_TOTAL/RUBRIC_SCORES are
    preliminary grading artifacts, NOT an authorized published grade. Only
    the separately scoped marks/grade endpoints may release official marks.
    Practice assignments retain their own local results and rubric feedback.
    """
    return fetch_all(
        f"""
        SELECT s.SUBMISSION_ID, s.ASSIGNMENT_ID, s.STUDENT_ID,
               s.SUBMISSION_VERSION, s.SUBMITTED_AT, s.FILE_URL,
               s.SUBMISSION_KIND, s.SOURCE_LANGUAGE, s.SUBMISSION_FILE_NAME,
               DBMS_LOB.SUBSTR(s.SUBMISSION_TEXT, 4000, 1) AS SUBMISSION_PREVIEW,
               CASE WHEN a.COMPONENT_ID IS NULL THEN s.AUTO_MARKS END AS AUTO_MARKS,
               CASE WHEN a.COMPONENT_ID IS NULL THEN s.AUTO_FEEDBACK END AS AUTO_FEEDBACK,
               CASE WHEN a.COMPONENT_ID IS NULL THEN s.JUDGE_STATUS END AS JUDGE_STATUS,
               s.SUBMISSION_STATUS, s.FEEDBACK,
               CASE WHEN a.COMPONENT_ID IS NULL THEN s.PRACTICE_MARKS END AS PRACTICE_MARKS,
               CASE WHEN a.COMPONENT_ID IS NULL THEN s.RUBRIC_TOTAL END AS RUBRIC_TOTAL,
               CASE WHEN a.COMPONENT_ID IS NULL THEN DBMS_LOB.SUBSTR(s.RUBRIC_SCORES,4000,1) END AS RUBRIC_SCORES,
               a.PRACTICE_MAX_MARKS
        FROM {object_name('ASSIGNMENT_SUBMISSION')} s
        JOIN {object_name('ASSIGNMENT')} a ON a.ASSIGNMENT_ID=s.ASSIGNMENT_ID
        WHERE s.ASSIGNMENT_ID=? AND s.STUDENT_ID=?
        ORDER BY s.SUBMISSION_VERSION DESC
        """,
        (assignment_id, student_id),
    )


def instructor_owns_offering(
    instructor_id,
    offering_id
):

    row = fetch_one(
        f"""
        SELECT
            OFFERING_INSTRUCTOR_ID

        FROM {object_name("OFFERING_INSTRUCTOR")}

        WHERE OFFERING_ID = ?

        AND INSTRUCTOR_ID = ?

        """,
        (
            offering_id,
            instructor_id,
        )
    )

    return row is not None

def assignment_exists_for_component(component_id):

    row = fetch_one(
        f"""
        SELECT
            ASSIGNMENT_ID
        FROM {object_name("ASSIGNMENT")}
        WHERE COMPONENT_ID = ?
        """,
        (component_id,)
    )

    return row is not None    

def get_assignment_submissions(assignment_id, submission_ids=None):
    """Instructor-only projection; use identical raw values for revisions.

    Scoped snapshot reads exclude source previews and never read file contents.
    The caller holds the assignment lock for grading writes.
    """
    ids = tuple(submission_ids) if submission_ids is not None else None
    if ids is not None and not 1 <= len(ids) <= 100:
        raise ValueError('Expected 1–100 submission identifiers.')
    scope = ' AND s.SUBMISSION_ID IN (' + ','.join('?' for _ in ids) + ')' if ids is not None else ''
    preview = '' if ids is not None else 'DBMS_LOB.SUBSTR(s.SUBMISSION_TEXT,4000,1) AS SUBMISSION_PREVIEW,'
    return fetch_all(
        f"""
        SELECT s.SUBMISSION_ID, s.ASSIGNMENT_ID, s.STUDENT_ID,
            s.SUBMISSION_VERSION, s.SUBMITTED_AT, s.FILE_URL,
            s.SUBMISSION_KIND, s.SOURCE_LANGUAGE, s.SUBMISSION_FILE_NAME,
            {preview}
            s.AUTO_MARKS, s.AUTO_FEEDBACK, s.JUDGE_STATUS,
            s.SUBMISSION_STATUS, s.FEEDBACK, s.PRACTICE_MARKS, s.RUBRIC_TOTAL,
            DBMS_LOB.SUBSTR(s.RUBRIC_SCORES,4000,1) AS RUBRIC_SCORES,
            a.PRACTICE_MAX_MARKS, a.COMPONENT_ID, ac.MAX_MARKS AS OFFICIAL_MAX_MARKS,
            DBMS_LOB.SUBSTR(a.RUBRIC_CONFIG,4000,1) AS REVIEW_RUBRIC
        FROM {object_name("ASSIGNMENT_SUBMISSION")} s
        JOIN {object_name("ASSIGNMENT")} a ON a.ASSIGNMENT_ID=s.ASSIGNMENT_ID
        LEFT JOIN {object_name("ASSESSMENT_COMPONENT")} ac ON ac.COMPONENT_ID=a.COMPONENT_ID
        WHERE s.ASSIGNMENT_ID=?{scope}
        ORDER BY s.STUDENT_ID, s.SUBMISSION_VERSION DESC
        """, (assignment_id, *(ids or ()))
    )

def record_submission_feedback(assignment_id, submission_id, feedback, practice_marks=None, set_marks=False):
    """Course-local feedback/score only; never writes STUDENT_MARK."""
    if set_marks:
        return execute(
            f"""UPDATE {object_name('ASSIGNMENT_SUBMISSION')}
            SET FEEDBACK=?, PRACTICE_MARKS=?
            WHERE SUBMISSION_ID=? AND ASSIGNMENT_ID=?
              AND EXISTS (SELECT 1 FROM {object_name('ASSIGNMENT')} a
                          WHERE a.ASSIGNMENT_ID=? AND a.COMPONENT_ID IS NULL
                            AND a.RUBRIC_CONFIG IS NULL)""",
            (feedback, practice_marks, submission_id, assignment_id, assignment_id),
        )
    return execute(
        f"""UPDATE {object_name('ASSIGNMENT_SUBMISSION')}
        SET FEEDBACK=? WHERE SUBMISSION_ID=? AND ASSIGNMENT_ID=?""",
        (feedback, submission_id, assignment_id),
    )


def get_comparison_versions(assignment_id, first, second, student_id=None):
    """Two rows maximum by submission PK; no BLOB, feedback or marks selected.
    Anchor both versions to the same student within the assignment in SQL.
    """
    table = object_name('ASSIGNMENT_SUBMISSION')
    scope = 'AND s.STUDENT_ID=?' if student_id is not None else ''
    return fetch_all(f"""
        SELECT s.SUBMISSION_ID, s.ASSIGNMENT_ID, s.STUDENT_ID,
               s.SUBMISSION_VERSION, s.SUBMITTED_AT, s.SUBMISSION_KIND,
               s.SOURCE_LANGUAGE, s.SUBMISSION_FILE_NAME, s.SUBMISSION_TEXT
        FROM {table} s
        JOIN {table} anchor ON anchor.SUBMISSION_ID=? AND anchor.ASSIGNMENT_ID=s.ASSIGNMENT_ID
          AND anchor.STUDENT_ID=s.STUDENT_ID
        WHERE s.ASSIGNMENT_ID=? AND s.SUBMISSION_ID IN (?,?) {scope}
        ORDER BY s.SUBMISSION_VERSION
        """, (first, assignment_id, first, second) + ((student_id,) if student_id is not None else ()))
