from django.core.management.base import BaseCommand
from common.models import Student
from common.services import create_student_account, find_existing_user, login_is_taken
from helpers.credentials import normalize_login

class Command(BaseCommand):
    help = "Akkaunti yo'q o'quvchilarga login/parol yaratadi (ism-familiya)"

    def handle(self, *args, **options):
        created = linked = 0
        for s in Student.objects.all().order_by("id"):
            base = normalize_login(s.full_name)
            if not base:
                continue
            
            login, n = base, 1
            while login_is_taken(login):
                n += 1
                login = f"{base}{n}"
            
            try:
                create_student_account(s, username=login, raw_password=s.full_name)
                created += 1
            except Exception:
                linked += 1

        self.stdout.write(f"Yangi akkaunt: {created}, mavjudiga bog'landi: {linked}")