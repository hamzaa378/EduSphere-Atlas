"""Explicit opt-in email notification queue; never required for in-app notices.

Separate delivery status from the source notification. The outbox supports
crash-safe reclaims with at-least-once semantics (duplicates possible if SMTP
accepts a message and the process dies before recording SENT).
"""
import os
from django.conf import settings
from django.core.mail import send_mail
from core.exceptions import ValidationError, BusinessRuleError
from database.query import fetch_one, fetch_all, execute
from database.connection import oracle_transaction
from database.schema import object_name as t


def get_preference(user):
    r=fetch_one(f'''SELECT EMAIL_ENABLED,UPDATED_AT FROM {t('EDU21_NOTICE_PREF')}
                    WHERE USER_ID=?''',(int(user.user_id),))
    return {'email_enabled':bool(r and r['email_enabled']=='Y'),
            'updated_at':r['updated_at'] if r else None}


def save_preference(user, enabled):
    if type(enabled) is not bool:
        raise ValidationError('email_enabled must be a boolean.')
    value='Y' if enabled else 'N'
    with oracle_transaction():
        execute(f'''MERGE INTO {t('EDU21_NOTICE_PREF')} p
           USING (SELECT ? AS USER_ID FROM dual) src ON (p.USER_ID=src.USER_ID)
           WHEN MATCHED THEN UPDATE SET p.EMAIL_ENABLED=?,p.UPDATED_AT=SYSTIMESTAMP
           WHEN NOT MATCHED THEN INSERT(USER_ID,EMAIL_ENABLED) VALUES(src.USER_ID,?)''',
           (int(user.user_id),value,value))
        if not enabled:
            # Cancel all nonterminal queued sends upon opt-out. A message
            # already handed to SMTP cannot be recalled.
            execute(f'''UPDATE {t('EDU21_EMAIL_DELIVERY')} SET DELIVERY_STATUS='FAILED',
             LAST_ERROR='User disabled email notifications', CLAIMED_UNTIL=NULL
             WHERE NOTIFICATION_ID IN (SELECT NOTIFICATION_ID FROM {t('EDU18_NOTIFICATION')}
                   WHERE USER_ID=?) AND DELIVERY_STATUS IN ('PENDING','RETRY')''',(int(user.user_id),))
    return {'email_enabled':enabled}


def queue_eligible_notifications():
    """Backfill notices created *after* opt-in, excluding opted-out/inactive accounts."""
    return execute(f'''INSERT INTO {t('EDU21_EMAIL_DELIVERY')}(NOTIFICATION_ID)
       SELECT n.NOTIFICATION_ID FROM {t('EDU18_NOTIFICATION')} n
       JOIN {t('EDU21_NOTICE_PREF')} p ON p.USER_ID=n.USER_ID
       JOIN {t('LMS_USER')} u ON u.USER_ID=n.USER_ID
       WHERE p.EMAIL_ENABLED='Y' AND u.ACCOUNT_STATUS='ACTIVE'
         AND n.CREATED_AT>=p.UPDATED_AT
         AND NOT EXISTS (SELECT 1 FROM {t('EDU21_EMAIL_DELIVERY')} d
             WHERE d.NOTIFICATION_ID=n.NOTIFICATION_ID)''')


def _queue_candidates(limit):
    return fetch_all(f'''SELECT NOTIFICATION_ID FROM {t('EDU21_EMAIL_DELIVERY')}
       WHERE ((DELIVERY_STATUS IN ('PENDING','RETRY') AND NEXT_ATTEMPT_AT<=SYSTIMESTAMP)
              OR (DELIVERY_STATUS='SENDING' AND CLAIMED_UNTIL<SYSTIMESTAMP))
         AND ATTEMPT_COUNT<5
       ORDER BY NEXT_ATTEMPT_AT,NOTIFICATION_ID FETCH FIRST {int(limit)} ROWS ONLY''')


def _claim(notification_id):
    with oracle_transaction():
        changed=execute(f'''UPDATE {t('EDU21_EMAIL_DELIVERY')}
          SET DELIVERY_STATUS='SENDING',ATTEMPT_COUNT=ATTEMPT_COUNT+1,
              LAST_ATTEMPT_AT=SYSTIMESTAMP,
              CLAIMED_UNTIL=SYSTIMESTAMP+INTERVAL '15' MINUTE
          WHERE NOTIFICATION_ID=? AND ATTEMPT_COUNT<5 AND
          ((DELIVERY_STATUS IN ('PENDING','RETRY') AND NEXT_ATTEMPT_AT<=SYSTIMESTAMP)
           OR (DELIVERY_STATUS='SENDING' AND CLAIMED_UNTIL<SYSTIMESTAMP))''',(int(notification_id),))
        if changed!=1:
            return None
        return fetch_one(f'''SELECT n.NOTIFICATION_ID,n.TITLE,n.BODY,u.EMAIL,p.EMAIL_ENABLED,
             u.ACCOUNT_STATUS FROM {t('EDU18_NOTIFICATION')} n
             JOIN {t('LMS_USER')} u ON u.USER_ID=n.USER_ID
             LEFT JOIN {t('EDU21_NOTICE_PREF')} p ON p.USER_ID=n.USER_ID
             WHERE n.NOTIFICATION_ID=?''',(int(notification_id),))


def deliver(limit=25):
    """Must be invoked by an explicitly configured/scheduled management command."""
    if type(limit) is not int or not 1<=limit<=50:
        raise ValidationError('Limit must be in range 1..50.')
    if os.getenv('EDUSPHERE_EMAIL_DELIVERY_ENABLED','').lower()!='true':
        raise BusinessRuleError('Email delivery is disabled. Set EDUSPHERE_EMAIL_DELIVERY_ENABLED=true after SMTP checks.')
    if not os.getenv('DEFAULT_FROM_EMAIL','').strip() or 'console.EmailBackend' in settings.EMAIL_BACKEND:
        raise BusinessRuleError('A real SMTP backend and DEFAULT_FROM_EMAIL are required.')
    queue_eligible_notifications()
    count={'sent':0,'retried':0,'skipped':0}
    for candidate in _queue_candidates(limit):
        nid=int(candidate['notification_id'])
        record=_claim(nid)
        if not record:
            continue
        if record['email_enabled']!='Y' or record['account_status']!='ACTIVE':
            execute(f'''UPDATE {t('EDU21_EMAIL_DELIVERY')} SET DELIVERY_STATUS='FAILED',
             CLAIMED_UNTIL=NULL,LAST_ERROR='No longer eligible'
             WHERE NOTIFICATION_ID=?''',(nid,))
            count['skipped']+=1
            continue
        try:
            successful=send_mail(
                subject=f"EduSphere: {str(record['title'])[:130]}",
                message=str(record['body'])+'\n\nSign in to EduSphere to view the notification.',
                from_email=os.environ['DEFAULT_FROM_EMAIL'],recipient_list=[str(record['email'])],
                fail_silently=False)
            if successful!=1:
                raise RuntimeError('Mail backend did not confirm sending.')
        except Exception:
            # Avoid disclosing email addresses, SMTP credentials or details to logs/DB.
            execute(f'''UPDATE {t('EDU21_EMAIL_DELIVERY')}
              SET DELIVERY_STATUS=CASE WHEN ATTEMPT_COUNT>=5 THEN 'FAILED' ELSE 'RETRY' END,
               NEXT_ATTEMPT_AT=SYSTIMESTAMP+NUMTODSINTERVAL(POWER(2,ATTEMPT_COUNT),'MINUTE'),
               CLAIMED_UNTIL=NULL,LAST_ERROR='SMTP delivery failed'
              WHERE NOTIFICATION_ID=?''',(nid,))
            count['retried']+=1
        else:
            execute(f'''UPDATE {t('EDU21_EMAIL_DELIVERY')}
              SET DELIVERY_STATUS='SENT',SENT_AT=SYSTIMESTAMP,
                  CLAIMED_UNTIL=NULL,LAST_ERROR=NULL WHERE NOTIFICATION_ID=?''',(nid,))
            count['sent']+=1
    return count
