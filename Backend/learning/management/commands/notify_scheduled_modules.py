"""Send deduplicated *in-app* notifications for newly visible learning modules.

Run from a single scheduled operator instance (e.g. Windows Task Scheduler hourly).
Does NOT email, push, regrade, publish modules, or create attempts.
"""
from django.core.management.base import BaseCommand
from database.query import execute
from database.connection import oracle_transaction
from database.schema import object_name as table


class Command(BaseCommand):
    help = 'Send private inbox notices for already-published, currently visible course modules.'

    def handle(self, *args, **options):
        with oracle_transaction():
            count = execute(f'''INSERT INTO {table('EDU18_NOTIFICATION')}
                (USER_ID,OFFERING_ID,NOTICE_TYPE,TITLE,BODY,RESOURCE_PATH,DEDUPE_KEY)
                SELECT u.USER_ID,m.OFFERING_ID,'MODULE',m.TITLE,
                       'A new learning module is available.',
                       '/offerings/'||TO_CHAR(m.OFFERING_ID)||'?tab=path',
                       'MODULE:'||TO_CHAR(m.MODULE_ID)
                FROM {table('EDU18_MODULE')} m
                JOIN {table('ENROLLMENT')} e ON e.OFFERING_ID=m.OFFERING_ID
                JOIN {table('STUDENT')} s ON s.STUDENT_ID=e.STUDENT_ID
                JOIN {table('LMS_USER')} u ON u.USER_ID=s.USER_ID
                WHERE m.STATUS='PUBLISHED' AND (m.PUBLISH_AT IS NULL OR m.PUBLISH_AT<=LOCALTIMESTAMP)
                  AND e.ENROLLMENT_STATUS='ENROLLED'
                  AND u.ROLE='STUDENT' AND u.ACCOUNT_STATUS='ACTIVE'
                  AND NOT EXISTS (SELECT 1 FROM {table('EDU18_NOTIFICATION')} n
                      WHERE n.USER_ID=u.USER_ID
                        AND n.DEDUPE_KEY='MODULE:'||TO_CHAR(m.MODULE_ID))''')
        self.stdout.write(self.style.SUCCESS(f'In-app notices inserted: {count}. Existing notices left unchanged.'))
