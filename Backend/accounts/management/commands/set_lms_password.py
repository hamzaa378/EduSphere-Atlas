from django.contrib.auth.hashers import make_password
from getpass import getpass
from django.core.management.base import BaseCommand, CommandError

from accounts.repository import get_user_by_username, set_password_hash


class Command(BaseCommand):
    help = "Set a Django-compatible password hash in Oracle LMS_USER."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, **options):
        user = get_user_by_username(options["username"])
        if not user:
            raise CommandError("LMS_USER was not found.")

        password = getpass("New LMS password (10–128 characters): ")
        if not 10 <= len(password) <= 128 or password != getpass("Repeat password: "):
            raise CommandError("Invalid password length or confirmation mismatch.")
        password_hash = make_password(password)
        set_password_hash(int(user["user_id"]), password_hash)

        self.stdout.write(
            self.style.SUCCESS(
                f"Password updated and all sessions revoked for {user['username']}."
            )
        )
