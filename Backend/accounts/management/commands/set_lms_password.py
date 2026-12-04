"""Explicit operator-assisted reset; verify identity through institutional policy first."""
from django.contrib.auth.hashers import make_password, check_password
from django.contrib.auth.password_validation import CommonPasswordValidator, NumericPasswordValidator
from django.core.exceptions import ValidationError
from getpass import getpass
from django.core.management.base import BaseCommand, CommandError
from accounts.repository import get_user_by_username, set_password_hash
from accounts.recovery_policy import snapshot, validate_replacement
from accounts.auth_sessions import SessionRejected


class Command(BaseCommand):
    help = 'Reset a verified active account and revoke all sessions; operator access only.'

    def add_arguments(self, parser):
        parser.add_argument('username')
        parser.add_argument('--confirm-identity-verified', action='store_true')
        parser.add_argument('--confirm-admin-recovery', action='store_true')

    def handle(self,*args,**options):
        if not options['confirm_identity_verified']:
            raise CommandError('Independent institutional identity verification required.')
        user=get_user_by_username(options['username'])
        try: expected=snapshot(user)
        except ValueError: raise CommandError('Active supported account required.') from None
        if expected[1]=='ADMIN' and not options['confirm_admin_recovery']:
            raise CommandError('Administrator recovery requires separate approval; MFA remains enabled.')
        if input('Type RESET-AND-REVOKE to continue: ')!='RESET-AND-REVOKE':
            raise CommandError('Cancelled.')
        try:
            password=validate_replacement(getpass('New password (14–128 characters): '),getpass('Repeat password: '),user['username'])
            CommonPasswordValidator().validate(password)
            NumericPasswordValidator().validate(password)
            if check_password(password,expected[2]):raise ValueError()
        except (ValueError,ValidationError):raise CommandError('Choose a different, non-common password and confirm it.') from None
        try:set_password_hash(expected[0],make_password(password),expected=expected)
        except SessionRejected:raise CommandError('Account changed; restart recovery.') from None
        self.stdout.write(self.style.SUCCESS('Password updated and all sessions revoked. MFA configuration unchanged.'))
