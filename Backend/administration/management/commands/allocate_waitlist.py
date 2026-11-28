"""Opt-in operator command, suitable for a controlled scheduler; no automatic task installed."""
from types import SimpleNamespace
from django.core.management.base import BaseCommand,CommandError
from academics.registration_extension_repository import OracleRegistrationExtension,require_enabled
from academics.registration_repository import configured_policy
from administration.phase43_queue import allocate
from database.query import fetch_one
from database.schema import object_name as t
from core.exceptions import LMSException

class Command(BaseCommand):
    help='Inspect or allocate one offering queue. Requires an active admin actor and explicit --apply.'
    def add_arguments(self,parser):
        parser.add_argument('--offering',type=int,required=True)
        parser.add_argument('--admin-user',type=int,required=True)
        parser.add_argument('--maximum',type=int,default=5)
        parser.add_argument('--apply',action='store_true')
    def handle(self,*args,**opts):
        try:
            require_enabled();actor=opts['admin_user'];oid=opts['offering'];limit=opts['maximum']
            if not 0<actor<=2147483647 or not 0<oid<=2147483647 or not 1<=limit<=20:raise CommandError('Invalid identifier or maximum.')
            if not fetch_one(f'''SELECT u.USER_ID FROM {t('LMS_USER')} u JOIN {t('ADMIN')} a ON a.USER_ID=u.USER_ID WHERE u.USER_ID=? AND u.ROLE='ADMIN' AND u.ACCOUNT_STATUS='ACTIVE' ''',(actor,)):raise CommandError('Active administrator required.')
            repo=OracleRegistrationExtension();target=repo.target(oid)
            if target is None:raise CommandError('Offering not found.')
            rows=repo.queue(oid)
            self.stdout.write(f'Queue size: {len(rows)}; available seats: {max(0,int(target["capacity"])-int(target["occupied"]))}')
            if not opts['apply'] or not rows:return
            user=SimpleNamespace(is_authenticated=True,role='ADMIN',user_id=actor)
            result=allocate(user,oid,{'expected_head_ticket':int(rows[0]['ticket_id']),'maximum':limit,'confirm':True},repo,configured_policy)
            self.stdout.write(f'Promoted: {result["promoted_count"]}; waiting: {result["waiting_count"]}; blocked head: {result["blocked_head"]}')
        except LMSException as exc:raise CommandError(str(exc)) from None
