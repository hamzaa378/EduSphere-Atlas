"""Explicitly opted-in, server-side deadline reminders.

Operator schedules the management command with a *single* instance. No user
provided text enters an SMTP header. This digest is not an assessment-grade
or answer-key feature. A dedicated outbox is required for exactly-once scale.
"""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from django.conf import settings
from core.exceptions import PermissionDeniedError, BusinessRuleError
from database.query import fetch_one, execute
from database.schema import object_name
from database.connection import atomic_oracle


def preference(user):
    if user.role != 'STUDENT':
        raise PermissionDeniedError('Only students may configure their own deadline email reminders.')
    row=fetch_one(f'SELECT REMINDER_EMAIL_OPT_IN FROM {object_name("LMS_USER")} '
                  'WHERE USER_ID=? AND ROLE=\'STUDENT\' AND ACCOUNT_STATUS=\'ACTIVE\'',
                  (int(user.user_id),))
    if row is None:
        raise PermissionDeniedError('Student account is unavailable.')
    return {'email_opt_in':row['reminder_email_opt_in']=='Y',
            'delivery':'Email digest; requires the server administrator to enable SMTP and a daily scheduled job.'}


@atomic_oracle
def set_preference(user, enabled):
    if user.role != 'STUDENT':
        raise PermissionDeniedError('Only students may change deadline reminders.')
    if type(enabled) is not bool:
        raise BusinessRuleError('email_opt_in must be a boolean.')
    changed=execute(f'UPDATE {object_name("LMS_USER")} SET REMINDER_EMAIL_OPT_IN=? '
                    "WHERE USER_ID=? AND ROLE='STUDENT' AND ACCOUNT_STATUS='ACTIVE'",
                    ('Y' if enabled else 'N',int(user.user_id)))
    if changed!=1:
        raise PermissionDeniedError('Student account is unavailable.')
    return {'email_opt_in':enabled}


def due_in_next_day(events, *, now=None):
    """Only real deadlines within 24 hours; not quiz opening times."""
    zone=ZoneInfo(settings.TIME_ZONE)
    now=now or datetime.now(zone)
    valid=[]
    for event in events:
        if event.get('kind') not in ('ASSIGNMENT','QUIZ_CLOSE','EXAM'):
            continue
        text=event.get('at')
        if not isinstance(text,str) or not text:
            continue
        try:
            when=datetime.fromisoformat(text)
            if when.tzinfo is None:
                when=when.replace(tzinfo=zone)
        except (ValueError,TypeError,OverflowError):
            continue
        if now <= when <= now + timedelta(hours=24):
            valid.append({
                'at':when.astimezone(zone).strftime('%d %b %Y %I:%M %p %Z'),
                'kind':event['kind'],
                'course':str(event.get('course_code') or '')[:24].replace('\n',' '),
                'title':str(event.get('title') or 'Course activity')[:120].replace('\n',' '),
            })
    return valid[:40]


def format_digest(due):
    lines=['EduSphere: upcoming course deadlines (next 24 hours)','']
    for item in due:
        lines.append(f"{item['course']} | {item['title']} | {item['kind']} | {item['at']}")
    lines += ['', 'This message contains no quiz answers or marks.',
              'To stop these emails, switch off deadline reminders in My learning.']
    return '\n'.join(lines)
