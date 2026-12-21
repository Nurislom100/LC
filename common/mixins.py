from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.shortcuts import redirect, get_object_or_404
from django.urls import reverse_lazy

ROLE_HOME = {
    'manager': "manager:home",
    'accountant': "accountant:home",
    'teacher': "teacher:home",
    'reception': "reception:home",
    'student': "student:home",
}


class RoleRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    allowed_roles = []

    def test_func(self):
        return self.request.user.role in self.allowed_roles

    def handle_no_permission(self):
        user = self.request.user
        if not user.is_authenticated:
            return super().handle_no_permission()

        home = ROLE_HOME.get(user.role)
        if home:
            return redirect(reverse_lazy(home))
        return redirect(reverse_lazy("sign-out"))


class StudentRequiredMixin(RoleRequiredMixin):
    """O'quvchi paneli view'lari uchun: faqat student roli va faqat o'z ma'lumotlari"""
    allowed_roles = ['student']

    def get_profiles(self):
        """Shu akkauntga bog'langan faol Student qatorlari (har biri bitta guruh)"""
        from .models import Student
        return (
            Student.objects
            .filter(user=self.request.user, status="Active")
            .select_related("group", "group__course", "group__teacher")
        )

    def get_profile_or_404(self, group_id):
        """Guruh shu o'quvchiniki ekanini tekshiradi, boshqa guruh ID si berilsa 404"""
        return get_object_or_404(self.get_profiles(), group_id=group_id)