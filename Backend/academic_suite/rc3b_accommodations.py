"""Prospective timing policy for a future Oracle accommodation migration.
Not called by live assessment delivery. Never changes an active attempt.
"""
from datetime import datetime,timedelta
from core.exceptions import ValidationError


def effective_window(open_at, close_at, duration_minutes, grant=None):
    if not isinstance(open_at,datetime) or not isinstance(close_at,datetime) or open_at.tzinfo is None or close_at.tzinfo is None or close_at<=open_at:
        raise ValidationError('Use ordered, timezone-aware assessment boundaries.')
    if duration_minutes is not None and (type(duration_minutes) is not int or not 1<=duration_minutes<=1440):raise ValidationError('Invalid duration.')
    if grant is None:return open_at,close_at,duration_minutes
    if not isinstance(grant,dict) or set(grant)!={'extra_minutes','extended_close'}:raise ValidationError('Invalid accommodation grant.')
    extra=grant['extra_minutes'];extended=grant['extended_close']
    if type(extra) is not int or not 0<=extra<=240 or (duration_minutes is None and extra):raise ValidationError('Invalid extra minutes.')
    if extended is not None and (not isinstance(extended,datetime) or extended.tzinfo is None or extended<close_at or extended>close_at+timedelta(days=14)):raise ValidationError('Invalid extended deadline.')
    duration=None if duration_minutes is None else duration_minutes+extra
    return open_at,extended or close_at,duration


def attempt_deadline(window,started_at):
    opened,closed,duration=window
    if not isinstance(started_at,datetime) or started_at.tzinfo is None or not opened<=started_at<=closed:raise ValidationError('Attempt starts outside the authorized window.')
    return min(closed,started_at+timedelta(minutes=duration)) if duration is not None else closed
