"""Short-lived JWTs bound to an Oracle-backed revocable browser session."""
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4
import re

import jwt
from django.conf import settings


def _now():
    return datetime.now(timezone.utc)


def create_access_token(user, *, sid: str, mfa=None):
    now = _now()
    payload = {
        'sub': str(int(user['user_id'])),
        'sid': sid,
        'type': 'access',
        'iat': now,
        'exp': now + timedelta(minutes=settings.JWT_ACCESS_MINUTES),
        'jti': str(uuid4()),
    }
    # Role and email must be loaded freshly from LMS_USER at authorization.
    if mfa is not None:payload['mfa']=mfa
    return jwt.encode(payload, settings.JWT_SECRET, algorithm='HS256')


def create_refresh_token(user, *, sid: str, generation: int, mfa=None):
    now = _now()
    payload = {
        'sub': str(int(user['user_id'])),
        'sid': sid,
        'gen': generation,
        'type': 'refresh',
        'iat': now,
        'exp': now + timedelta(days=settings.JWT_REFRESH_DAYS),
        'jti': str(uuid4()),
    }
    if mfa is not None:payload['mfa']=mfa
    return jwt.encode(payload, settings.JWT_SECRET, algorithm='HS256')


def decode_token(token: str, expected_type: str):
    payload = jwt.decode(
        token, settings.JWT_SECRET, algorithms=['HS256'],
        options={'require': ['exp', 'iat', 'sub', 'jti', 'sid', 'type']},
    )
    if payload.get('type') != expected_type:
        raise jwt.InvalidTokenError('Incorrect token type.')
    subject = payload.get('sub')
    if (not isinstance(subject, str) or not re.fullmatch(r'[1-9][0-9]{0,9}', subject)
            or int(subject) > 2147483647):
        raise jwt.InvalidTokenError('Invalid token subject.')
    sid = payload.get('sid')
    try:
        if not isinstance(sid, str) or str(UUID(sid)) != sid:
            raise ValueError('Noncanonical session identifier.')
    except (ValueError, TypeError, AttributeError):
        raise jwt.InvalidTokenError('Invalid session identifier.') from None
    if expected_type == 'refresh':
        generation = payload.get('gen')
        if type(generation) is not int or not 0 <= generation <= 1000000:
            raise jwt.InvalidTokenError('Invalid refresh generation.')
    return payload
