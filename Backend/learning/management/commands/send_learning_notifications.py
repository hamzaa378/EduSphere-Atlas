"""Operator-scheduled command, off unless email opt-in and SMTP are configured."""
from django.core.management.base import BaseCommand,CommandError
from learning.delivery import deliver

class Command(BaseCommand):
    help='Deliver explicitly opted-in learning emails with a persisted retry queue.'
    def add_arguments(self, parser):
        parser.add_argument('--limit',type=int,default=25)
        parser.add_argument('--dry-run',action='store_true')
    def handle(self,*args,**opts):
        if not 1<=opts['limit']<=50:
            raise CommandError('Limit must be 1..50.')
        if opts['dry_run']:
            self.stdout.write('DRY RUN: no records queued or emails sent. Enable only after SMTP test.');return
        try:
            result=deliver(limit=opts['limit'])
        except Exception as error:
            # Avoid leaking credentials in exception strings from some SMTP clients.
            raise CommandError('Notification delivery stopped. Inspect secure server logs and configuration.') from error
        self.stdout.write(f"Email delivery: sent={result['sent']} retried={result['retried']} skipped={result['skipped']}")
