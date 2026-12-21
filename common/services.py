from django.db import transaction
from helpers.credentials import normalize_login
from .models import BaseUser, Student


class LoginTaken(Exception):
    pass


def login_is_taken(username, exclude_user_id=None):
    qs = BaseUser.objects.filter(username=normalize_login(username))
    if exclude_user_id:
        qs = qs.exclude(pk=exclude_user_id)
    return qs.exists()


def find_existing_user(full_name, phone, student_pk=None):
    # 'user__isnull=False' sharti olib tashlandi, chunki Student modelida user maydoni yo'q
    qs = Student.objects.filter(
        full_name__iexact=full_name.strip(), phone=phone
    )
    if student_pk:
        qs = qs.exclude(pk=student_pk)
    return qs.first()


@transaction.atomic
def create_student_account(student, username=None, raw_password=None):
    """
    Student qatoriga akkaunt biriktiradi.
    Qaytaradi: (user, created)
    """
    if student.user_id:
        return student.user, False

    existing = find_existing_user(student.full_name, student.phone, student.pk)
    if existing:                       # xuddi shu o'quvchi, yangi guruh
        student.user = existing
        student.save(update_fields=["user"])
        return existing, False

    username = normalize_login(username or student.full_name)
    raw_password = raw_password or student.full_name
    if login_is_taken(username):
        raise LoginTaken(username)

    user = BaseUser(role="student", is_active=True)
    user.set_credentials(username, raw_password)
    student.user = user
    student.save(update_fields=["user"])
    return user, True