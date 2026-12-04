"""Operator-only durable aggregate review lifecycle; no account data stored."""
import json,time
from django.core.management.base import BaseCommand,CommandError
from core.local_state import configured,connection
from core.rc3g3_incidents import refresh,summary,transition

class Command(BaseCommand):
    def add_arguments(self,p):
        p.add_argument('action',choices=('refresh','list','acknowledge','close'))
        p.add_argument('--case-id');p.add_argument('--confirm-review-write',action='store_true')
    def handle(self,*args,**o):
        if not configured():raise CommandError('Private operational state is disabled.')
        action=o['action'];now=int(time.time())
        if action!='list' and not o['confirm_review_write']:raise CommandError('Explicit confirmation required.')
        try:
            with connection() as db:
                db.execute('BEGIN IMMEDIATE')
                if action=='refresh':refresh(db,now)
                elif action!='list':transition(db,o['case_id'],action,now)
                elif not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='security_review'").fetchone():raise ValueError()
                result=summary(db)
        except Exception:raise CommandError('Review store unavailable or invalid transition.') from None
        self.stdout.write(json.dumps(result,indent=2))
