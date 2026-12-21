from django.db.models import Avg, Count
from django.http import JsonResponse
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView
from django.shortcuts import redirect
from django.contrib.auth.decorators import login_required
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.contrib.auth import update_session_auth_hash
from common import models
from common.models import Informations
from common.mixins import StudentRequiredMixin
from common.models import Attendance, BaseUser, Grade, Student
from helpers.credentials import normalize_login
from .utils import (MONTHS, WEEKDAYS_SHORT, best_lesson, days_label, lesson_dates,
                    lesson_state, money, parse_year_month, payment_info)

from django.http import JsonResponse
from helpers.credentials import normalize_login, encrypt_password


def active_profiles(view):
    """Shu akkauntning faol guruhlardagi Student qatorlari"""
    return view.get_profiles().filter(group__status="Active")


# ---------------- Dashboard ----------------
class HomeView(StudentRequiredMixin, TemplateView):
    template_name = "student/home.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        profiles = list(active_profiles(self))
        groups = [p.group for p in profiles]
        today = timezone.localdate()
        first_year = min([p.date_joined.year for p in profiles if p.date_joined] + [today.year])
        ctx.update(
            person=profiles[0] if profiles else Student.objects.filter(user=self.request.user).first(),
            groups=groups,
            group_titles=", ".join(g.title for g in groups),
            lesson=best_lesson(groups),
            years=list(range(first_year, today.year + 1)),
            months=list(enumerate(MONTHS, 1)),
            year=today.year,
            month=today.month,
            center_info=Informations.objects.first(),
        )
        return ctx


class LessonAPI(StudentRequiredMixin, View):
    def get(self, request):
        groups = [p.group for p in active_profiles(self)]
        if not groups:
            return JsonResponse({"state": "empty"})
        group = next((g for g in groups if str(g.id) == request.GET.get("group")), None)
        return JsonResponse(lesson_state(group) if group else best_lesson(groups))


class PaymentAPI(StudentRequiredMixin, View):
    def get(self, request):
        profile = next((p for p in active_profiles(self) if str(p.group_id) == request.GET.get("group")), None)
        if not profile:
            return JsonResponse({"error": "Guruh topilmadi"}, status=404)
        year, month = parse_year_month(request)
        return JsonResponse(payment_info(profile, profile.group, year, month))


# ---------------- Guruhlarim ----------------
class GroupsView(StudentRequiredMixin, TemplateView):
    template_name = "student/groups.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["cards"] = [{
            "group": p.group,
            "course": p.group.course.title if p.group.course else "-",
            "teacher": p.group.teacher.full_name if p.group.teacher else "-",
            "days": days_label(p.group),
            "time": f"{p.group.start_time:%H:%M} - {p.group.end_time:%H:%M}",
            "price": money(p.group.price),
        } for p in active_profiles(self)]
        return ctx


def group_detail(request, group_id):
    return redirect("student:group-attendance", group_id=group_id)


class GroupSectionView(StudentRequiredMixin, TemplateView):
    template_name = "student/group.html"
    section = None

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        profile = self.get_profile_or_404(kwargs["group_id"])   # boshqa guruh ID si berilsa 404
        group = profile.group
        year, month = parse_year_month(self.request)
        ctx.update(
            section=self.section, group=group, profile=profile, year=year, month=month,
            years=list(range(group.date_started.year, timezone.localdate().year + 1)),
            months=list(enumerate(MONTHS, 1)),
        )
        self.fill(ctx, profile, group, year, month)
        return ctx

    def attendance_map(self, profile, group, year, month):
        return dict(Attendance.objects.filter(
            student=profile, group=group, date_time__year=year, date_time__month=month
        ).values_list("date_time", "is_present"))


class AttendanceSection(GroupSectionView):
    section = "attendance"

    def fill(self, ctx, profile, group, year, month):
        amap = self.attendance_map(profile, group, year, month)
        cols, present, absent = [], 0, 0
        for d in lesson_dates(group, year, month):
            val = amap.get(d)
            present += val is True
            absent += val is False
            cols.append({"day": d.day, "wd": WEEKDAYS_SHORT[d.weekday()],
                         "mark": "present" if val is True else "absent" if val is False else "none"})
        marked = present + absent
        ctx.update(columns=cols, present=present, absent=absent,
                   percent=round(present * 100 / marked) if marked else None)


class GradesSection(GroupSectionView):
    section = "grades"

    def fill(self, ctx, profile, group, year, month):
        amap = self.attendance_map(profile, group, year, month)
        qs = Grade.objects.filter(student=profile, group=group, date_time__year=year, date_time__month=month)
        gmap = dict(qs.values_list("date_time", "grade"))
        cols = []
        for d in lesson_dates(group, year, month):
            if amap.get(d) is False:           # kelmagan: CRMda baho qo'yib bo'lmaydi
                mark, value = "absent", None
            elif d in gmap:
                mark, value = "grade", gmap[d]
            else:
                mark, value = "none", None
            cols.append({"day": d.day, "wd": WEEKDAYS_SHORT[d.weekday()], "mark": mark, "value": value})
        avg = qs.aggregate(a=Avg("grade"))["a"]
        ctx.update(columns=cols, average=round(avg, 1) if avg is not None else None)


class RatingSection(GroupSectionView):
    section = "rating"

    def fill(self, ctx, profile, group, year, month):
        stats = {r["student"]: r for r in Grade.objects
                 .filter(group=group, date_time__year=year, date_time__month=month)
                 .values("student").annotate(avg=Avg("grade"), n=Count("id"))}
        rows = []
        for s in Student.objects.filter(group=group):       # CRMdagi reyting bilan bir xil to'plam
            st = stats.get(s.id)
            rows.append({"name": s.full_name, "avg": round(st["avg"], 1) if st else 0,
                         "n": st["n"] if st else 0, "me": s.id == profile.id})
        rows.sort(key=lambda r: (r["avg"], r["n"]), reverse=True)
        for i, r in enumerate(rows, 1):
            r["rank"] = i
        ctx["rows"] = rows


# ---------------- Login/parol (oldingi xabardagi view) ----------------
@method_decorator(never_cache, name="dispatch")
class CredentialsView(StudentRequiredMixin, View):

    def get(self, request):
        user = request.user
        return JsonResponse({"login": user.username, "password": user.get_plain_password()})

    def post(self, request):
        user = request.user
        new_login = normalize_login(request.POST.get("login"))
        new_password = normalize_login(request.POST.get("password"))

        if not new_login:
            return JsonResponse({"error": "Login bo'sh bo'lmasligi kerak."}, status=400)
        if len(new_password) < 4:
            return JsonResponse({"error": "Parol kamida 4 ta belgidan iborat bo'lsin."}, status=400)
        if BaseUser.objects.filter(username=new_login).exclude(pk=user.pk).exists():
            return JsonResponse({"error": "Bu login avval ishlatilgan, oxiriga raqam qo'ying."}, status=409)

        password_changed = new_password != normalize_login(user.get_plain_password())
        if new_login == user.username and not password_changed:
            return JsonResponse({"login": user.username, "password": user.get_plain_password(),
                                 "message": "O'zgarish yo'q."})
        if password_changed:
            names = {normalize_login(n) for n in models.Student.objects.filter(user=user).values_list("full_name", flat=True)}
            if new_password in names:
                return JsonResponse({"error": "Parol ism-familiyangizdan farq qilishi kerak."}, status=400)

        user.credentials_updated = True
        user.set_credentials(new_login, new_password)
        update_session_auth_hash(request, user)
        return JsonResponse({"ok": True, "login": login})

class CredentialsUpdateView(View):
    def post(self, request):
        user = request.user
        if not user.is_authenticated or user.role != "student":
            return JsonResponse({"ok": False, "error": "Ruxsat yo'q."}, status=403)

        login = normalize_login(request.POST.get("login"))
        password = normalize_login(request.POST.get("password"))

        if len(login) < 3:
            return JsonResponse({"ok": False, "error": "Login kamida 3 ta belgidan iborat bo'lsin."})
        if len(password) < 4:
            return JsonResponse({"ok": False, "error": "Parol kamida 4 ta belgidan iborat bo'lsin."})
        if BaseUser.objects.filter(username=login).exclude(pk=user.pk).exists():
            return JsonResponse({"ok": False, "error": "Bu login band. Boshqasini tanlang."})

        user.username = login
        user.set_password(password)
        user.plain_password_enc = encrypt_password(password)
        user.must_change_credentials = False
        user.save()
        update_session_auth_hash(request, user)  # parol o'zgargach tizimdan chiqib ketmasligi uchun
        return JsonResponse({"ok": True, "login": login})