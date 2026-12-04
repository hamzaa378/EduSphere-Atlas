import json
from django.core.management.base import BaseCommand,CommandError
from quiz.lab_queue import maintenance,enabled

class Command(BaseCommand):
    def add_arguments(self,p):p.add_argument('--confirm-queue-maintenance',action='store_true')
    def handle(self,*args,**o):
        if not o['confirm_queue_maintenance'] or not enabled():raise CommandError('Enabled practice queue and explicit confirmation required.')
        try:result=maintenance()
        except Exception:raise CommandError('Practice maintenance failed.') from None
        self.stdout.write(json.dumps(result,indent=2))
