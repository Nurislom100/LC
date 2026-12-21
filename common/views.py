from django.shortcuts import render, redirect
from django.views.generic import View, ListView, TemplateView
from django.contrib.auth import authenticate, login, logout
from django.http import HttpResponseRedirect
from django.urls import reverse_lazy
from django.core.exceptions import PermissionDenied
from common import models
from common import mixins
from .models import *
from helpers.views import CreateView, UpdateView, DeleteView
from django.contrib.auth.mixins import LoginRequiredMixin
from common.mixins import RoleRequiredMixin
from django.core.paginator import Paginator
from helpers.credentials import normalize_login


class HomeView(RoleRequiredMixin, View):
    def get(self, request):
        return render(request, "base/index.html")


class LoginView(View):
    template_name = "base/user/login.html"

    def get(self, request):
        if request.user.is_authenticated:
            return self.redirect_by_role(request.user)
        return render(request, self.template_name)

    def post(self, request):
        raw_username = request.POST.get("username", "")
        password = request.POST.get("password", "")

        # 1) Oddiy rollar (manager, teacher, reception, accountant): avvalgidek
        user = authenticate(username=raw_username.strip(), password=password)

        # 2) O'quvchi: login va parol katta-kichik harf, bo'sh joy va
        #    apostrof turiga bog'liq emas
        if user is None and raw_username.strip():
            student_user = BaseUser.objects.filter(
                username=normalize_login(raw_username), role="student"
            ).first()
            if student_user:
                user = authenticate(
                    username=student_user.username,
                    password=normalize_login(password),
                )

        if user:
            login(request, user)
            return self.redirect_by_role(user)
        return render(request, self.template_name, {"error": True})

    def redirect_by_role(self, user):
        if user.role == 'manager':
            return HttpResponseRedirect(reverse_lazy("manager:home"))
        elif user.role == 'accountant':
            return HttpResponseRedirect(reverse_lazy("accountant:home"))
        elif user.role == 'teacher':
            return HttpResponseRedirect(reverse_lazy("teacher:home"))
        elif user.role == 'reception':
            return HttpResponseRedirect(reverse_lazy("reception:home"))
        elif user.role == 'student':
            return HttpResponseRedirect(reverse_lazy("student:home"))
        return HttpResponseRedirect("/")


class LogoutView(View):
    def get(self, request):
        logout(request)
        return HttpResponseRedirect(reverse_lazy("sign-in"))



def custom_404(request, exception):
    return render(request, 'pages/404.html', status=404)




class BaseCVListView(mixins.RoleRequiredMixin, TemplateView):
    template_name = "cv/cv_list.html"
    aside_template = None
    header_template = None
    paginate_by = 8  # 2 qator × 4 ta

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)

        cvs = (
            TeacherCV.objects
            .select_related("teacher", "teacher__course")
            .filter(teacher__status="Active")
            .order_by("-updated_at")
        )

        # Course filter
        selected_course = self.request.GET.get("course", "")
        if selected_course.isdigit():
            cvs = cvs.filter(teacher__course_id=int(selected_course))
        else:
            selected_course = ""

        # Pagination
        paginator = Paginator(cvs, self.paginate_by)
        page_obj = paginator.get_page(self.request.GET.get("page"))

        context["cvs"] = page_obj                       # sahifadagi 8 ta CV
        context["page_obj"] = page_obj
        context["paginator"] = paginator
        context["is_paginated"] = page_obj.has_other_pages()
        context["total_count"] = paginator.count        # umumiy son
        context["courses"] = Course.objects.all()
        context["selected_course"] = selected_course
        context["aside_template"] = self.aside_template
        context["header_template"] = self.header_template
        return context