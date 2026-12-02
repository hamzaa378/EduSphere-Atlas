"""Phase 2: instructor grading workflow, rubric and atomic bulk feedback.

All writes are course-scoped. No method here writes STUDENT_MARK or releases
quiz answers. Database permissions are still required for the new columns.
"""
import csv
import io
import json
from decimal import Decimal, InvalidOperation

from core.exceptions import ValidationError, PermissionDeniedError, NotFoundError
from database.connection import oracle_transaction
from database.query import execute, fetch_one
from database.schema import object_name
from .repository import (get_assignment, get_component, instructor_owns_offering,
                         student_has_assignment_offering, assignment_has_submissions,
                         get_assignment_submissions, record_submission_feedback)
from core.validators import validate_positive_integer
from .review_revision import review_revision, require_review_revisions, resulting_revisions
from .rubrics import normalize_rubric, read_rubric, grade_rubric, points


def _owned(assignment_id, instructor_id):
    assignment = get_assignment(assignment_id)
    if not assignment:
        raise NotFoundError('Assignment not found.')
    if not instructor_owns_offering(instructor_id, assignment['offering_id']):
        raise PermissionDeniedError('Instructor does not own this course.')
    return assignment


def _feedback(value):
    if not isinstance(value, str) or len(value) > 1000:
        raise ValidationError('Feedback must be text of at most 1000 characters.')
    return value


def _marks(value, maximum):
    if value in ('', None):
        return None
    number = points(value, 'Practice points')
    if number > points(maximum, 'Practice maximum', zero=False):
        raise ValidationError('Practice points exceed the assignment maximum.')
    return float(number)


def _safe_csv_cell(value):
    """Prevent spreadsheet formula execution when exported rows are opened."""
    s = '' if value is None else str(value)
    if s.lstrip().startswith(('=', '+', '-', '@')) or s.startswith(('\t','\r','\n')):
        return "'" + s
    return s


class AssignmentWorkflow:
    @staticmethod
    def rubric(assignment_id, role, student_id=None, instructor_id=None):
        assignment = get_assignment(assignment_id)
        if not assignment:
            raise NotFoundError('Assignment not found.')
        if role == 'INSTRUCTOR':
            if not instructor_owns_offering(instructor_id, assignment['offering_id']):
                raise PermissionDeniedError('Not your course.')
        elif role == 'STUDENT':
            if not student_has_assignment_offering(student_id, assignment['offering_id']):
                raise PermissionDeniedError('Not enrolled in this course.')
        else:
            raise PermissionDeniedError('Role not permitted.')
        row = fetch_one(
            f"SELECT DBMS_LOB.SUBSTR(RUBRIC_CONFIG,4000,1) AS RUBRIC_CONFIG "
            f"FROM {object_name('ASSIGNMENT')} WHERE ASSIGNMENT_ID=?", (assignment_id,))
        return {'rubric': read_rubric(row['rubric_config']) if row else None}

    @staticmethod
    def save_rubric(assignment_id, instructor_id, config):
        assignment = _owned(assignment_id, instructor_id)
        required = (assignment['practice_max_marks'] if assignment['component_id'] is None
                    else get_component(assignment['component_id'])['max_marks'])
        normalized = normalize_rubric(config, required_total=required)
        with oracle_transaction():
            # Lock assignment to serialize the rubric edit with submission version creation.
            locked = fetch_one(
                f"SELECT ASSIGNMENT_ID FROM {object_name('ASSIGNMENT')} "
                f"WHERE ASSIGNMENT_ID=? FOR UPDATE", (assignment_id,))
            if not locked:
                raise NotFoundError('Assignment not found.')
            assignment = _owned(assignment_id, instructor_id)
            required = (assignment['practice_max_marks'] if assignment['component_id'] is None
                        else assignment.get('official_max_marks'))
            normalized = normalize_rubric(config, required_total=points(required, 'Assignment maximum', zero=False))
            if assignment_has_submissions(assignment_id):
                raise ValidationError('Rubric cannot be changed after submissions begin.')
            if execute(f"UPDATE {object_name('ASSIGNMENT')} SET RUBRIC_CONFIG=? "
                       f"WHERE ASSIGNMENT_ID=?", (json.dumps(normalized), assignment_id)) != 1:
                raise NotFoundError('Assignment not found.')
        return {'rubric': normalized, 'message': 'Rubric saved before submissions.'}

    @staticmethod
    def grade(assignment_id, submission_id, instructor_id, scores, feedback, expected_revision=None):
        assignment = _owned(assignment_id, instructor_id)
        feedback = _feedback(feedback)
        with oracle_transaction():
            locked = fetch_one(
                f"SELECT ASSIGNMENT_ID FROM {object_name('ASSIGNMENT')} "
                f"WHERE ASSIGNMENT_ID=? FOR UPDATE", (assignment_id,))
            if not locked:
                raise NotFoundError('Assignment not found.')
            assignment = _owned(assignment_id, instructor_id)
            rubric_row = fetch_one(
                f"SELECT DBMS_LOB.SUBSTR(RUBRIC_CONFIG,4000,1) AS RUBRIC_CONFIG "
                f"FROM {object_name('ASSIGNMENT')} WHERE ASSIGNMENT_ID=?", (assignment_id,))
            rubric = read_rubric(rubric_row['rubric_config'] if rubric_row else None)
            if not rubric:
                raise ValidationError('Configure a rubric before grading.')
            maximum = assignment['practice_max_marks'] if assignment['component_id'] is None else assignment.get('official_max_marks')
            rubric = normalize_rubric({'criteria': rubric['criteria']}, required_total=points(maximum, 'Assignment maximum', zero=False))
            normalized, total = grade_rubric(rubric, scores)
            row = fetch_one(
                f"SELECT SUBMISSION_ID FROM {object_name('ASSIGNMENT_SUBMISSION')} "
                f"WHERE ASSIGNMENT_ID=? AND SUBMISSION_ID=? FOR UPDATE",
                (assignment_id, submission_id))
            if not row:
                raise NotFoundError('Submission does not belong to the assignment.')
            require_review_revisions(get_assignment_submissions(assignment_id, [int(submission_id)]),
                                     {int(submission_id): expected_revision})
            if assignment['component_id'] is None:
                count = execute(
                    f"UPDATE {object_name('ASSIGNMENT_SUBMISSION')} "
                    f"SET RUBRIC_SCORES=?, RUBRIC_TOTAL=?, FEEDBACK=?, PRACTICE_MARKS=? "
                    f"WHERE ASSIGNMENT_ID=? AND SUBMISSION_ID=?",
                    (json.dumps(normalized), total, feedback, total, assignment_id, submission_id))
            else:
                count = execute(
                    f"UPDATE {object_name('ASSIGNMENT_SUBMISSION')} "
                    f"SET RUBRIC_SCORES=?, RUBRIC_TOTAL=?, FEEDBACK=? "
                    f"WHERE ASSIGNMENT_ID=? AND SUBMISSION_ID=?",
                    (json.dumps(normalized), total, feedback, assignment_id, submission_id))
            if count != 1:
                raise NotFoundError('Submission not found.')
            revisions = resulting_revisions(get_assignment_submissions(assignment_id, [int(submission_id)]), [int(submission_id)])
        return {'rubric_total': total, 'rubric_scores': normalized, 'official_marks_updated': False,
                'review_revision': revisions[str(int(submission_id))]}

    @staticmethod
    def review_csv(assignment_id, instructor_id):
        _owned(assignment_id, instructor_id)
        records = get_assignment_submissions(assignment_id)
        buffer = io.StringIO(newline='')
        writer = csv.writer(buffer)
        fields = ('submission_id','student_id','submission_version','submitted_at','practice_marks','feedback','rubric_total','review_revision')
        writer.writerow(fields)
        for row in records:
            export = {**row, 'review_revision': review_revision(row)}
            if row.get('component_id') is not None or row.get('review_rubric'):
                export['practice_marks'] = None  # feedback-only CSV for official or rubric assignments
            writer.writerow([_safe_csv_cell(export.get(field)) for field in fields])
        return buffer.getvalue()

    @staticmethod
    def bulk_feedback(assignment_id, instructor_id, rows):
        assignment = _owned(assignment_id, instructor_id)
        if not isinstance(rows, list) or not 1 <= len(rows) <= 100:
            raise ValidationError('Submit between 1 and 100 feedback rows.')
        valid = []
        seen = set()
        for item in rows:
            if not isinstance(item, dict) or set(item) - {'submission_id','feedback','practice_marks','review_revision'}:
                raise ValidationError('Unsupported bulk feedback fields.')
            sid = item.get('submission_id')
            validate_positive_integer(sid, 'Submission ID')
            if int(sid) in seen:
                raise ValidationError('Submission IDs must be unique positive integers.')
            seen.add(int(sid))
            feedback = _feedback(item.get('feedback'))
            provided = 'practice_marks' in item
            if provided and assignment['component_id'] is not None:
                raise ValidationError('Official assessment marks cannot be changed by bulk feedback.')
            marks = _marks(item.get('practice_marks'), assignment['practice_max_marks']) if provided else None
            valid.append((int(sid), feedback, provided, marks, item.get('review_revision')))
        with oracle_transaction():
            locked_assignment = fetch_one(
                f"SELECT ASSIGNMENT_ID FROM {object_name('ASSIGNMENT')} "
                f"WHERE ASSIGNMENT_ID=? FOR UPDATE", (assignment_id,))
            if not locked_assignment:
                raise NotFoundError('Assignment not found.')
            assignment = _owned(assignment_id, instructor_id)
            rubric_row = fetch_one(
                f"SELECT DBMS_LOB.SUBSTR(RUBRIC_CONFIG,4000,1) AS RUBRIC_CONFIG "
                f"FROM {object_name('ASSIGNMENT')} WHERE ASSIGNMENT_ID=?", (assignment_id,))
            if read_rubric(rubric_row.get('rubric_config') if rubric_row else None) and any(item[2] for item in valid):
                raise ValidationError('Assignments with a rubric require criterion-level scoring. Bulk update feedback only.')
            # Revalidate the maximum and scope under the assignment lock.
            for sid, feedback, provided, marks, revision in valid:
                if provided:
                    if assignment['component_id'] is not None:
                        raise ValidationError('Official assessment marks cannot be changed by bulk feedback.')
                    _marks(marks, assignment['practice_max_marks'])
            ids = [item[0] for item in valid]
            require_review_revisions(get_assignment_submissions(assignment_id, ids),
                                     {item[0]: item[4] for item in valid})
            for sid, feedback, provided, marks, revision in valid:
                if record_submission_feedback(assignment_id, sid, feedback, marks, provided) != 1:
                    raise ValidationError(f'Submission {sid} does not belong to this assignment; no changes saved.')
            revisions = resulting_revisions(get_assignment_submissions(assignment_id, ids), ids)
        return {'updated': len(valid), 'official_marks_updated': False, 'review_revisions': revisions}

    @staticmethod
    def import_csv(assignment_id, instructor_id, csv_text):
        if not isinstance(csv_text, str) or '\x00' in csv_text:
            raise ValidationError('CSV must be UTF-8 text under 64 KiB.')
        try:
            size = len(csv_text.encode('utf-8'))
        except UnicodeError as exc:
            raise ValidationError('CSV contains invalid Unicode.') from exc
        if size > 65536:
            raise ValidationError('CSV must be UTF-8 text under 64 KiB.')
        try:
            reader = csv.DictReader(io.StringIO(csv_text.removeprefix('\ufeff'), newline=''), strict=True)
            fields = reader.fieldnames or []
            if len(fields) != len(set(fields)) or not {'submission_id','feedback','review_revision'} <= set(fields) or set(fields) - {'submission_id','student_id','submission_version','submitted_at','practice_marks','feedback','rubric_total','review_revision'}:
                raise ValidationError('CSV requires submission_id,feedback,review_revision and optional practice_marks columns. Export a fresh review CSV.')
            rows = []
            for item in reader:
                if None in item or any(value is None for value in item.values()):
                    raise ValidationError('CSV row has missing or extra columns.')
                parsed = {'submission_id': item['submission_id'], 'feedback': item['feedback']}
                if 'review_revision' in item:
                    parsed['review_revision'] = item['review_revision']
                if 'practice_marks' in item and item['practice_marks'] not in (None,''):
                    parsed['practice_marks'] = item['practice_marks']
                rows.append(parsed)
                if len(rows) > 100:
                    raise ValidationError('Import is limited to 100 rows.')
        except csv.Error as exc:
            raise ValidationError('Malformed CSV.') from exc
        return AssignmentWorkflow.bulk_feedback(assignment_id, instructor_id, rows)
