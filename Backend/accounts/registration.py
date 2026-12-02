"""Student self-signup: inactive until administrator verifies identity."""
from django.contrib.auth.hashers import make_password
from accounts.authorization import require_role
from core.exceptions import ValidationError, BusinessRuleError, NotFoundError
from database.query import fetch_all, execute, fetch_one
from database.schema import object_name
from administration.services import _email, _required, _positive_int, _ensure_unique_identity
from administration.repository import get_program, create_student_account


def public_programs():
    return fetch_all(f"SELECT PROGRAM_ID, PROGRAM_NAME, PROGRAM_LEVEL FROM {object_name('PROGRAM')} ORDER BY PROGRAM_NAME")


def _signup_text(data, field, maximum, *, minimum=1, optional=False, trim=True):
    value = data.get(field)
    if value is None and optional:
        return None
    if not isinstance(value, str):
        raise ValidationError(f"{field} must be text.")
    if trim:
        value = value.strip()
    if not value and optional:
        return None
    if not minimum <= len(value) <= maximum:
        raise ValidationError(f"{field} must contain {minimum}–{maximum} characters.")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValidationError(f"{field} contains unsupported control characters.")
    return value


def register_student(data):
    if not isinstance(data, dict):
        raise ValidationError("Invalid signup payload.")
    username = _signup_text(data, 'username', 50, minimum=4)
    password = _signup_text(data, 'password', 128, minimum=10, trim=False)
    email = _email(_signup_text(data, 'email', 120))
    name = _signup_text(data, 'student_name', 120)
    admission = _signup_text(data, 'admission_no', 30)
    phone = _signup_text(data, 'phone', 20, optional=True)
    batch = _signup_text(data, 'batch', 20, optional=True)
    program_id = _positive_int(_required(data, 'program_id'), 'program_id')
    if not get_program(program_id):
        raise NotFoundError("Program not found.")
    _ensure_unique_identity(username, email, admission)
    record = {
        'username': username, 'email': email, 'student_name': name,
        'admission_no': admission, 'program_id': program_id,
        'phone': phone, 'batch': batch,
        'account_status': 'INACTIVE', 'student_status': 'INACTIVE',
    }
    create_student_account(None, make_password(password), record)
    return {'message': 'Registration received. An administrator must verify the student and activate the account before login.'}


def activate_student(student_id, actor_user_id, actor_role):
    require_role(actor_role, ['ADMIN'])
    sid = _positive_int(student_id, 'student_id')
    from database.connection import oracle_transaction
    from core.audit import log_activity
    # Both rows must be locked before inspecting their current state. This
    # serializes repeated approval requests and prevents approving suspended,
    # withdrawn or otherwise non-pending academic records.
    with oracle_transaction():
        record = fetch_one(
            f"SELECT s.USER_ID, s.STUDENT_STATUS, u.ACCOUNT_STATUS, u.ROLE FROM {object_name('STUDENT')} s "
            f"JOIN {object_name('LMS_USER')} u ON u.USER_ID=s.USER_ID WHERE s.STUDENT_ID=? "
            "FOR UPDATE OF s.STUDENT_STATUS, u.ACCOUNT_STATUS",
            (sid,),
        )
        if not record:
            raise NotFoundError('Student not found.')
        if (record['role'] != 'STUDENT' or record['account_status'] != 'INACTIVE'
                or record['student_status'] != 'INACTIVE'):
            raise BusinessRuleError('Only pending inactive student accounts can be activated.')
        if execute(f"UPDATE {object_name('STUDENT')} SET STUDENT_STATUS='ACTIVE' WHERE STUDENT_ID=? AND STUDENT_STATUS='INACTIVE'", (sid,)) != 1:
            raise BusinessRuleError('Student status changed. Reload before approving.')
        if execute(f"UPDATE {object_name('LMS_USER')} SET ACCOUNT_STATUS='ACTIVE' WHERE USER_ID=? AND ROLE='STUDENT' AND ACCOUNT_STATUS='INACTIVE'", (int(record['user_id']),)) != 1:
            raise BusinessRuleError('Account status changed. Reload before approving.')
        log_activity(actor_user_id, 'STUDENT_ACCOUNT_ACTIVATED', f'Student {sid} approved for access')
    return {'message': 'Student account activated after identity verification.'}
