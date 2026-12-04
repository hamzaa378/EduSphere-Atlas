"""Operator-assisted recovery policy; no public recovery token or identity lookup."""
import hmac
from .oracle_identity import oracle_identity


def snapshot(user):
    if not user or user.get('account_status') != 'ACTIVE' or user.get('role') not in ('STUDENT','INSTRUCTOR','ADMIN'):
        raise ValueError('Active supported account required.')
    uid=oracle_identity(user.get('user_id'))
    digest=user.get('password_hash')
    if uid is None or not isinstance(digest,str) or not digest:
        raise ValueError('Invalid account record.')
    return uid,user['role'],digest


def unchanged(expected,current):
    try:
        a,b,c=snapshot(current)
        return (a,b)==expected[:2] and hmac.compare_digest(c.encode(),expected[2].encode())
    except (ValueError,TypeError,KeyError,IndexError):return False


def validate_replacement(password,confirmation,username):
    if (type(password) is not str or type(confirmation) is not str or not 14<=len(password)<=128
        or not password.strip() or password.casefold()==str(username).casefold() or not hmac.compare_digest(password.encode(),confirmation.encode())):
        raise ValueError('Invalid password or confirmation.')
    return password
