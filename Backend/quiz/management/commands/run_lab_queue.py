"""Process a bounded batch of practice jobs using the existing Docker judge."""
from django.core.management.base import BaseCommand, CommandError
from django.conf import settings
from quiz import lab_queue
from quiz.coding_judge import select_scratch_runtime
import shutil


class Command(BaseCommand):
    help='Process up to N queued practice jobs; no academic writes.'

    def add_arguments(self, parser):
        parser.add_argument('--max-jobs', type=int, default=1)
        parser.add_argument('--confirm-practice-worker', action='store_true')

    def handle(self,*args,**options):
        limit=options['max_jobs']
        if not options['confirm_practice_worker'] or not 1<=limit<=20:
            raise CommandError('Explicit worker confirmation and 1–20 jobs required.')
        if not lab_queue.enabled() or not getattr(settings,'QUIZ_JUDGE_ENABLED',False) or not shutil.which('docker'):
            raise CommandError('Practice queue or Docker judge is disabled or unavailable.')
        try:
            select_scratch_runtime('python',settings,'standard')
            count=0
            while count<limit and lab_queue.work_one():count+=1
        except Exception:
            raise CommandError('Practice worker failed; inspect private operator diagnostics.') from None
        self.stdout.write(f'Practice jobs processed: {count}; no official marks modified.')
