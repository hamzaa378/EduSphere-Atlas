"""Operator-only enrollment/rotation. Never changes live config or database."""
import base64,json,os,time,hmac,stat
from pathlib import Path
from getpass import getpass
from django.core.management.base import BaseCommand,CommandError
from django.conf import settings
from accounts.repository import get_user_by_username
from accounts.shared_security import totp


class Command(BaseCommand):
    help='Prepare a private candidate MFA configuration after authenticating an operator-provisioned seed. Does not activate it.'
    def add_arguments(self,parser):
        parser.add_argument('username');parser.add_argument('--output',required=True)
        parser.add_argument('--confirm-identity-verified',action='store_true')
        parser.add_argument('--confirm-admin-recovery',action='store_true')
    def handle(self,*args,**options):
        if not options['confirm_identity_verified'] or not options['confirm_admin_recovery']:
            raise CommandError('Independent identity verification and administrator recovery approval required.')
        if not getattr(settings,'AUTH_REDIS_URL',''):
            raise CommandError('Configure shared replay protection first.')
        user=get_user_by_username(options['username'])
        if not user or user['role']!='ADMIN' or user['account_status']!='ACTIVE':raise CommandError('Active administrator required.')
        path=Path(options['output'])
        if not path.is_absolute() or not path.parent.is_dir() or path.exists() or path.is_symlink() or Path(__file__).resolve().parents[4] in path.resolve().parents:raise CommandError('Use a new absolute path in a private directory.')
        if os.name!='nt' and stat.S_IMODE(path.parent.stat().st_mode)&0o077:
            raise CommandError('Candidate directory must be private.')
        if input('Type PREPARE-MFA to create a replacement enrollment candidate: ')!='PREPARE-MFA':raise CommandError('Cancelled.')
        # Seed supplied from a trusted password manager/authenticator enrollment
        # workflow, avoiding terminal output, logs and shell history.
        seed=getpass('New unique base32 seed (at least 20 random bytes): ')
        try:
            import re
            if not re.fullmatch('[A-Z2-7]{32,128}',seed):raise ValueError()
            key=base64.b32decode(seed+'='*((-len(seed))%8))
            if len(key)<20:raise ValueError()
        except Exception:raise CommandError('Invalid seed.') from None
        code=getpass('Enter current code from the NEW authenticator: ')
        counter=int(time.time()//30)
        if not re.fullmatch('[0-9]{6}',code) or not any(hmac.compare_digest(totp(key,i),code) for i in (counter-1,counter,counter+1)):raise CommandError('Code confirmation failed.')
        configured=dict(settings.ADMIN_MFA_SECRETS);uid=str(int(user['user_id']))
        if seed in configured.values():raise CommandError('Use a new unique seed.')
        # Reject alternate base32 spellings of the same decoded key.
        if base64.b32encode(key).decode().rstrip('=')!=seed:raise CommandError('Use a canonical base32 seed.')
        for existing in configured.values():
            try:prior=base64.b32decode(existing+'='*((-len(existing))%8))
            except Exception:raise CommandError('Existing MFA configuration requires operator review.') from None
            if hmac.compare_digest(prior,key):raise CommandError('Use a new unique seed.')
        configured[uid]=seed
        # Recheck the account before preparing the offline candidate.
        from accounts.recovery_policy import snapshot,unchanged
        if not unchanged(snapshot(user),get_user_by_username(options['username'])):
            raise CommandError('Account changed; restart recovery.')
        fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600)
        with os.fdopen(fd,'w',encoding='utf-8') as stream:stream.write('ADMIN_MFA_SECRETS_JSON='+json.dumps(configured,separators=(',',':'))+'\n')
        self.stdout.write('Candidate prepared. Restrict file ACL, verify all administrator enrollments, back up securely and coordinate restart. No activation performed.')
