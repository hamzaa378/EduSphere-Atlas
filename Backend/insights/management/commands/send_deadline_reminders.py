"""Run daily via Windows Task Scheduler, not from a browser request.

By default only prints counts. Real delivery requires --send plus configured SMTP.
A single scheduler instance should run per database to avoid duplicate emails.
"""
from types import SimpleNamespace
from django.conf import settings
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError
from database.query import fetch_all, execute
from database.schema import object_name
from database.connection import close_thread_connection
from insights.services import schedule
from insights.reminders import due_in_next_day, format_digest


class Command(BaseCommand):
    help='Dry-run or deliver explicitly opted-in student deadline email digests.'

    def add_arguments(self, parser):
        parser.add_argument('--send', action='store_true', help='Actually send mail; default dry run')
        parser.add_argument('--limit', type=int, default=100)
        parser.add_argument('--student-id', type=int, default=None)

    def handle(self, *args, **options):
        if not 1 <= options['limit'] <= 500:
            raise CommandError('The limit must be between 1 and 500.')
        if options['student_id'] is not None and options['student_id'] <= 0:
            raise CommandError('Invalid student ID.')
        if options['send'] and (settings.EMAIL_BACKEND=='django.core.mail.backends.console.EmailBackend'
                                or not settings.DEFAULT_FROM_EMAIL):
            raise CommandError('Configure SMTP and DEFAULT_FROM_EMAIL before --send.')
        sql=(f'SELECT s.STUDENT_ID, u.USER_ID, u.EMAIL FROM {object_name("LMS_USER")} u '
             f'JOIN {object_name("STUDENT")} s ON s.USER_ID=u.USER_ID '
             "WHERE u.ROLE='STUDENT' AND u.ACCOUNT_STATUS='ACTIVE' "
             "AND u.REMINDER_EMAIL_OPT_IN='Y' "
             'AND (u.REMINDER_LAST_SENT_AT IS NULL OR '
             'TRUNC(u.REMINDER_LAST_SENT_AT)<TRUNC(LOCALTIMESTAMP))')
        params=[]
        if options['student_id'] is not None:
            sql+=' AND s.STUDENT_ID=?'
            params.append(options['student_id'])
        sql+=' ORDER BY u.USER_ID FETCH FIRST ? ROWS ONLY'
        params.append(options['limit'])
        eligible=processed=sent=failed=0
        try:
            for row in fetch_all(sql,tuple(params)):
                eligible+=1
                principal=SimpleNamespace(role='STUDENT',student_id=int(row['student_id']))
                try:
                    due=due_in_next_day(schedule(principal)['events'])
                    if not due:continue
                    processed+=1
                    if not options['send']:continue
                    send_mail('EduSphere: deadlines in the next 24 hours',
                              format_digest(due),settings.DEFAULT_FROM_EMAIL,
                              [str(row['email'])],fail_silently=False)
                    changed=execute(f'UPDATE {object_name("LMS_USER")} '
                                    'SET REMINDER_LAST_SENT_AT=LOCALTIMESTAMP '
                                    "WHERE USER_ID=? AND REMINDER_EMAIL_OPT_IN='Y' "
                                    'AND (REMINDER_LAST_SENT_AT IS NULL OR '
                                    'TRUNC(REMINDER_LAST_SENT_AT)<TRUNC(LOCALTIMESTAMP))',
                                    (int(row['user_id']),))
                    if changed==1:sent+=1
                    else:self.stderr.write('Delivery processed but reminder audit timestamp was not updated.')
                except Exception as exc:
                    failed+=1
                    self.stderr.write('Reminder failed for an account; see private server logs for diagnostics.')
        finally:
            close_thread_connection()
        self.stdout.write(f'Eligible accounts: {eligible}; due digests: {processed}; '
                          f'emails sent: {sent}; failures: {failed}; dry-run: {not options["send"]}')
        if failed:
            raise CommandError(f'{failed} reminders failed; inspect server logs.')
