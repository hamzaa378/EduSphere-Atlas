"""Opaque optimistic-concurrency fingerprint for an authorized grading snapshot.

Not an authorization credential. Compute on raw repository rows under the same
existing enrollment lock used by grading writers, never on rounded API values.
"""
import hashlib
import hmac
import json
import re

from core.exceptions import GradingConflictError


def grading_revision(grading, question_grades):
    payload = {
        'grading': grading,
        'questions': sorted(question_grades, key=lambda row: int(row['question_id'])),
    }
    encoded = json.dumps(payload, sort_keys=True, ensure_ascii=False,
                         separators=(',', ':'), default=str, allow_nan=False).encode('utf-8')
    return hashlib.sha256(b'atlas-quiz-review-v1\0' + encoded).hexdigest()


def require_grading_revision(expected, grading, question_grades):
    if not isinstance(expected, str) or not re.fullmatch(r'[0-9a-f]{64}', expected):
        raise GradingConflictError('Reload the grading record before saving or releasing marks.')
    if not hmac.compare_digest(expected, grading_revision(grading, question_grades)):
        raise GradingConflictError('This grading record changed since you opened it. Review the latest marks before saving or releasing.')


def validate_release_snapshot(grading, question_grades):
    """Fail closed on corrupt marks without silently correcting academic data.

    Practice totals may legitimately differ from question sums; official totals
    must reconcile. This is not a reconciliation of the whole gradebook.
    """
    from decimal import Decimal, InvalidOperation
    from core.exceptions import BusinessRuleError

    def amount(raw):
        try:
            value = Decimal(str(raw))
        except (InvalidOperation, ValueError, TypeError):
            raise BusinessRuleError('Grading marks are incomplete or invalid. Review the record before release.') from None
        if not value.is_finite() or value < 0:
            raise BusinessRuleError('Grading marks are incomplete or invalid. Review the record before release.')
        return value

    final = amount(grading.get('final_marks'))
    maximum = amount(grading.get('max_marks'))
    if final > maximum or not question_grades:
        raise BusinessRuleError('Grading marks exceed the maximum or question grades are missing. Review the record before release.')
    total = Decimal('0')
    ids = set()
    for row in question_grades:
        qid = int(row['question_id'])
        marks, cap = amount(row.get('marks_awarded')), amount(row.get('max_marks'))
        if qid in ids or marks > cap:
            raise BusinessRuleError('Question grading records are inconsistent. Review the record before release.')
        ids.add(qid)
        total += marks
    if total > maximum or (grading.get('component_id') is not None and total != final):
        raise BusinessRuleError('Question marks do not reconcile with the official total or quiz maximum. Review the record before release.')
