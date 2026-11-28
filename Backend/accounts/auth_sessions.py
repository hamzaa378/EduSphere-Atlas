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


def start_session(user):
    """Create persistent session before returning either token to client."""
    sid = str(uuid4())
    refresh = create_refresh_token(user, sid=sid, generation=0)
    with oracle_transaction():
        execute(
            f"""INSERT INTO {_sessions_table()}
                (SESSION_ID, USER_ID, REFRESH_HASH, GENERATION, EXPIRES_AT)
                VALUES (?, ?, ?, 0, SYSTIMESTAMP + NUMTODSINTERVAL(?, 'DAY'))""",
            (sid, int(user['user_id']), _digest(refresh), settings.JWT_REFRESH_DAYS),
        )
    return {
        'access': create_access_token(user, sid=sid),
        'refresh': refresh,
    }


def session_is_active(user_id: int, sid: str) -> bool:
    """Every authenticated access request checks revocation; role is read from DB."""
    normalized = _sid(sid)
    if not normalized:
        return False
    row = fetch_one(
        f"""SELECT SESSION_ID FROM {_sessions_table()}
            WHERE SESSION_ID=? AND USER_ID=? AND REVOKED_AT IS NULL
              AND EXPIRES_AT > SYSTIMESTAMP""",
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
        row = fetch_one(
            f"""SELECT USER_ID, REFRESH_HASH, GENERATION
                FROM {_sessions_table()}
                WHERE SESSION_ID=? AND USER_ID=? AND REVOKED_AT IS NULL
                  AND EXPIRES_AT > SYSTIMESTAMP FOR UPDATE""",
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
            new_refresh = create_refresh_token(user, sid=sid, generation=next_generation)
            execute(
                f"""UPDATE {_sessions_table()}
                    SET REFRESH_HASH=?, GENERATION=?,
                        EXPIRES_AT=SYSTIMESTAMP + NUMTODSINTERVAL(?, 'DAY'),
                        LAST_ROTATED_AT=SYSTIMESTAMP
                    WHERE SESSION_ID=? AND USER_ID=?""",
                (_digest(new_refresh), next_generation, settings.JWT_REFRESH_DAYS,
                 sid, int(user['user_id'])),
            )
    if rejected or not new_refresh:
        raise SessionRejected('Invalid or expired refresh token.')
    return {'access': create_access_token(user, sid=sid), 'refresh': new_refresh}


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
    execute(
        f"""UPDATE {_sessions_table()} SET REVOKED_AT=SYSTIMESTAMP
            WHERE USER_ID=? AND REVOKED_AT IS NULL""",
        (int(user_id),),
    )
