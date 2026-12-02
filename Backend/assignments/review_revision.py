"""Assignment review snapshot contract, independent of API serialization."""
import hashlib
import hmac
import json
import re
from core.exceptions import GradingConflictError, NotFoundError

_FIELDS = ('assignment_id', 'submission_id', 'student_id', 'submission_version',
           'submission_status', 'feedback', 'practice_marks', 'rubric_total',
           'rubric_scores', 'auto_marks', 'judge_status', 'component_id',
           'practice_max_marks', 'official_max_marks', 'review_rubric')


def review_revision(row):
    snapshot = {key: row.get(key) for key in _FIELDS}
    encoded = json.dumps(snapshot, sort_keys=True, ensure_ascii=False,
                         separators=(',', ':'), default=str, allow_nan=False).encode('utf-8')
    return hashlib.sha256(b'atlas-assignment-review-v1\0' + encoded).hexdigest()


def review_projection(row):
    return {**{k: v for k, v in row.items() if k != 'review_rubric'},
            'review_revision': review_revision(row)}


def require_review_revisions(rows, expected):
    """Check all requested revisions before the first grading write."""
    by_id = {int(row['submission_id']): row for row in rows}
    for sid, token in expected.items():
        if sid not in by_id:
            raise NotFoundError('Submission does not belong to this assignment.')
        if (not isinstance(token, str) or not re.fullmatch(r'[0-9a-f]{64}', token)
                or not hmac.compare_digest(token, review_revision(by_id[sid]))):
            raise GradingConflictError(f'Submission {sid} changed or has no valid review revision. Reload the latest review before saving.')


def resulting_revisions(rows, ids):
    result = {str(int(row['submission_id'])): review_revision(row) for row in rows}
    if set(result) != {str(sid) for sid in ids}:
        raise NotFoundError('Review snapshot could not be refreshed; changes rolled back.')
    return result
