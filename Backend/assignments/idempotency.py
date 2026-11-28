"""Stable retry protocol for official and practice assignment submissions.

Only the final, validated submission is digested; the key never contains source
content. All persistent receipts are created in the same Oracle transaction as
the submission row. Replays are checked again after the assignment row lock.
"""
import hashlib
import json
import re
from core.exceptions import ValidationError, BusinessRuleError

KEY_PATTERN = re.compile(r'[A-Za-z0-9_-]{16,96}\Z')

def validate_key(value):
    if value in (None, ''):
        return None  # Older clients retain the existing versioned submission path.
    if not isinstance(value,str) or not KEY_PATTERN.fullmatch(value):
        raise ValidationError('Invalid submission request key. Use a unique 16–96 character token.')
    return value

def payload_digest(submission):
    """Hash content and immutable metadata; never return data or the digest to users."""
    raw = submission.get('file_bytes')
    meta = {k: submission.get(k) for k in ('kind','content','language','file_name','file_mime')}
    meta['file_sha256'] = hashlib.sha256(raw).hexdigest() if raw is not None else None
    value = json.dumps(meta, ensure_ascii=False, sort_keys=True, separators=(',',':'))
    return hashlib.sha256(value.encode('utf-8')).hexdigest()

def replay_result(record, digest):
    if str(record['payload_digest']).lower() != digest:
        raise BusinessRuleError('This request key was already used for different content. Review the submission receipt before retrying.')
    return {'message':'This submission was already stored. No duplicate version created.',
            'submission_version':int(record['submission_version']),
            'replayed':True,'server_acknowledged':True,
            'auto_marks':None,'auto_feedback':None,'official_marks_updated':False}
