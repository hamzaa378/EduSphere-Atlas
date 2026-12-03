"""Oracle-backed JWT sessions: rotate refresh tokens, revoke stolen tokens.

Security contract:
- A session stores a digest of the CURRENT refresh token, never a JWT.
- One Oracle row lock serializes refresh races across worker processes.
- Replayed/old refresh tokens revoke that session and cannot issue new tokens.
- New access tokens carry sid; authentication checks that sid for revocation.
- Token rotation and DB state transition are one transaction.

This module requires Migration 22 before Phase 27 is started. Fail closed when
EDU27_AUTH_SESSION is absent. Do not fall back to the legacy stateless flow.
"""
from __future__ import annotations

import hashlib
import hmac
from uuid import UUID, uuid4

from django.conf import settings

from database.connection import execute, fetch_one, oracle_transaction
from database.schema import object_name

from .tokens import create_access_token, create_refresh_token
from .shared_security import mfa_claim_valid
from core.security_events import security_event


class SessionRejected(Exception):
    """Generic rejection: do not disclose whether a token was stolen."""


def _digest(raw: str) -> str:
    return hashlib.sha256(raw.encode('utf-8')).hexdigest().upper()


def _sid(value) -> str:
    try:
        return str(UUID(str(value))) if str(UUID(str(value))) == str(value) else ''
    except (ValueError, TypeError, AttributeError):
        return ''


def _generation(value) -> int:
    if type(value) is not int or value < 0 or value > 1000000:
        raise SessionRejected('Invalid session generation.')
    return value


def _sessions_table():
    return object_name('EDU27_AUTH_SESSION')


def lock_account(user_id):
    """Shared account lock: acquire before any session locks or password write."""
    return fetch_one(f"SELECT USER_ID, ROLE, ACCOUNT_STATUS, PASSWORD_HASH FROM {object_name('LMS_USER')} WHERE USER_ID=? FOR UPDATE", (int(user_id),))


def start_session(user, *, mfa=None):
    """Revalidate verified credentials under the shared account lock."""
    sid = str(uuid4())
    with oracle_transaction():
        current=lock_account(user['user_id'])
        if (not current or current['account_status']!='ACTIVE' or current['role']!=user['role']
                or current['password_hash']!=user['password_hash'] or not mfa_claim_valid(current,{'mfa':mfa})):
            raise SessionRejected('Account changed. Sign in again.')
        refresh = create_refresh_token(current, sid=sid, generation=0, mfa=mfa)
        execute(
            f"""INSERT INTO {_sessions_table()}
                (SESSION_ID, USER_ID, REFRESH_HASH, GENERATION, EXPIRES_AT)
                VALUES (?, ?, ?, 0, SYSTIMESTAMP + NUMTODSINTERVAL(?, 'DAY'))""",
            (sid, int(current['user_id']), _digest(refresh), min(settings.JWT_REFRESH_DAYS,absolute_days(current['role']))),
        )
        access=create_access_token(current,sid=sid,mfa=mfa)
    return {'access':access,'refresh':refresh}


def absolute_days(role):
    return getattr(settings, 'JWT_ADMIN_SESSION_DAYS', 1) if role == 'ADMIN' else getattr(settings, 'JWT_ABSOLUTE_SESSION_DAYS', 30)


def session_is_active(user_id: int, sid: str) -> bool:
    """Every authenticated access request checks revocation; role is read from DB."""
    normalized = _sid(sid)
    if not normalized:
        return False
    row = fetch_one(
        f"""SELECT SESSION_ID FROM {_sessions_table()} ses
            WHERE SESSION_ID=? AND USER_ID=? AND REVOKED_AT IS NULL
              AND EXPIRES_AT > SYSTIMESTAMP
              AND CREATED_AT > SYSTIMESTAMP - NUMTODSINTERVAL(CASE WHEN EXISTS
                (SELECT 1 FROM {object_name('LMS_USER')} u WHERE u.USER_ID=ses.USER_ID AND u.ROLE='ADMIN') THEN {absolute_days('ADMIN')} ELSE {absolute_days('STUDENT')} END, 'DAY')""",
        (normalized, int(user_id)),
    )
    return row is not None


def rotate_session(user, raw_refresh: str, claims):
    """Atomic single-use refresh. Replays invalidate the whole session.

    It is vital not to raise an exception inside the transaction after setting
    REVOKED_AT: that would roll back the replay revocation itself.
    """
    sid = _sid(claims.get('sid'))
    if not sid or str(user['user_id']) != str(claims.get('sub')):
        raise SessionRejected('Invalid refresh token.')
    generation = _generation(claims.get('gen'))
    rejected = False
    new_refresh = None
    with oracle_transaction():
        current=lock_account(user['user_id'])
        if (not current or current['account_status']!='ACTIVE' or current['role']!=user['role']
                or not mfa_claim_valid(current,claims)):
            raise SessionRejected('Invalid or expired refresh token.')
        row = fetch_one(
            f"""SELECT USER_ID, REFRESH_HASH, GENERATION
                FROM {_sessions_table()}
                WHERE SESSION_ID=? AND USER_ID=? AND REVOKED_AT IS NULL
                  AND EXPIRES_AT > SYSTIMESTAMP AND CREATED_AT > SYSTIMESTAMP - NUMTODSINTERVAL({absolute_days(current["role"])}, 'DAY') FOR UPDATE""",
            (sid, int(user['user_id'])),
        )
        if row is None:
            rejected = True
        elif (int(row['generation']) != generation or generation >= 1000000 or
              not hmac.compare_digest(str(row['refresh_hash']), _digest(raw_refresh))):
            execute(
                f"""UPDATE {_sessions_table()} SET REVOKED_AT=SYSTIMESTAMP
                    WHERE SESSION_ID=? AND USER_ID=? AND REVOKED_AT IS NULL""",
                (sid, int(user['user_id'])),
            )
            rejected = True
        else:
            next_generation = generation + 1
            new_refresh = create_refresh_token(current, sid=sid, generation=next_generation, mfa=claims.get('mfa'))
            execute(
                f"""UPDATE {_sessions_table()}
                    SET REFRESH_HASH=?, GENERATION=?,
                        EXPIRES_AT=LEAST(SYSTIMESTAMP + NUMTODSINTERVAL(?, 'DAY'),CREATED_AT+NUMTODSINTERVAL({absolute_days(current['role'])}, 'DAY')),
                        LAST_ROTATED_AT=SYSTIMESTAMP
                    WHERE SESSION_ID=? AND USER_ID=?""",
                (_digest(new_refresh), next_generation, settings.JWT_REFRESH_DAYS,
                 sid, int(user['user_id'])),
            )
    if rejected or not new_refresh:
        raise SessionRejected('Invalid or expired refresh token.')
    return {'access': create_access_token(current, sid=sid, mfa=claims.get('mfa')), 'refresh': new_refresh}


def revoke_session(user_id: int, sid: str):
    normalized = _sid(sid)
    if not normalized:
        raise SessionRejected('Invalid session.')
    execute(
        f"""UPDATE {_sessions_table()} SET REVOKED_AT=SYSTIMESTAMP
            WHERE SESSION_ID=? AND USER_ID=? AND REVOKED_AT IS NULL""",
        (normalized, int(user_id)),
    )


def revoke_all_sessions(user_id: int):
    with oracle_transaction():
        if not lock_account(user_id):raise SessionRejected('Account unavailable.')
        _revoke_all_locked(user_id)
    security_event('session_revoked')


def _revoke_all_locked(user_id):
    execute(
        f"""UPDATE {_sessions_table()} SET REVOKED_AT=SYSTIMESTAMP
            WHERE USER_ID=? AND REVOKED_AT IS NULL""",
        (int(user_id),),
    )


def list_sessions(user_id, current_sid):
    from database.connection import fetch_all
    rows=fetch_all(f"""SELECT SESSION_ID, CREATED_AT, LAST_ROTATED_AT, LEAST(EXPIRES_AT,CREATED_AT+NUMTODSINTERVAL(CASE WHEN EXISTS (SELECT 1 FROM {object_name('LMS_USER')} u WHERE u.USER_ID=ses.USER_ID AND u.ROLE='ADMIN') THEN {absolute_days('ADMIN')} ELSE {absolute_days('STUDENT')} END,'DAY')) AS EXPIRES_AT
        FROM {_sessions_table()} ses WHERE USER_ID=? AND REVOKED_AT IS NULL
        AND EXPIRES_AT>SYSTIMESTAMP AND CREATED_AT>SYSTIMESTAMP-NUMTODSINTERVAL(CASE WHEN EXISTS (SELECT 1 FROM {object_name('LMS_USER')} u WHERE u.USER_ID=ses.USER_ID AND u.ROLE='ADMIN') THEN {absolute_days('ADMIN')} ELSE {absolute_days('STUDENT')} END, 'DAY') ORDER BY CREATED_AT DESC FETCH FIRST 101 ROWS ONLY""",(int(user_id),))
    return {'items':[{'session_id':r['session_id'],'created_at':r['created_at'],
        'last_rotated_at':r['last_rotated_at'],'expires_at':r['expires_at'],
        'current':r['session_id']==current_sid} for r in rows[:100]],'truncated':len(rows)>100}


def session_is_recent(user_id, sid, minutes):
    normalized=_sid(sid)
    if not normalized or type(minutes) is not int or not 1<=minutes<=1440:return False
    return fetch_one(f'''SELECT SESSION_ID FROM {_sessions_table()} WHERE SESSION_ID=? AND USER_ID=?
       AND REVOKED_AT IS NULL AND EXPIRES_AT>SYSTIMESTAMP
       AND CREATED_AT>SYSTIMESTAMP-NUMTODSINTERVAL(?, 'MINUTE')''',(normalized,int(user_id),minutes)) is not None
