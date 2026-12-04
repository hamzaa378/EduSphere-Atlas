"""Fail closed for malformed, inactive or ambiguous academic principals."""
from accounts.oracle_identity import oracle_identity

ROLES = frozenset({'STUDENT', 'INSTRUCTOR', 'ADMIN'})


def valid_principal(user, allowed_roles=ROLES):
    if user is None or getattr(user, 'is_authenticated', False) is not True:
        return False
    role = getattr(user, 'role', None)
    if not isinstance(role, str) or role not in ROLES or role not in allowed_roles:
        return False
    if getattr(user, 'account_status', None) != 'ACTIVE':
        return False
    try:
        uid = oracle_identity(getattr(user, 'user_id', None))
        sid = oracle_identity(getattr(user, 'student_id', None))
        iid = oracle_identity(getattr(user, 'instructor_id', None))
    except ValueError:
        return False
    return uid is not None and (
        (role == 'STUDENT' and sid is not None and iid is None)
        or (role == 'INSTRUCTOR' and iid is not None and sid is None)
        or (role == 'ADMIN' and sid is None and iid is None)
    )
