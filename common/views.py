from django.shortcuts import render , redirect
from django.views.generic import View
from django.views.generic import ListView
from django.contrib.auth import authenticate, login, logout
from django.http import HttpResponseRedirect
from django.urls import reverse_lazy
from django.core.exceptions import PermissionDenied
from common import models
from common import mixins
from .models import *
from django.views.generic import TemplateView
from helpers.views import CreateView, UpdateView, DeleteView
from django.contrib.auth.mixins import LoginRequiredMixin
from common.mixins import RoleRequiredMixin
from django.core.paginator import Paginator


class HomeView(RoleRequiredMixin,View):
    def get(self, request):
        return render(request, "base/index.html")


class LoginView(View):
    def get(self, request):
        if request.user.is_authenticated:
            return self.redirect_by_role(request.user)
        return render(request, "base/user/login.html")

    def post(self, request):
        username = request.POST.get("username")
        password = request.POST.get("password")
        user = authenticate(username=username, password=password)
        if user:
            login(request, user)
            return self.redirect_by_role(user)
        return render(request, "base/user/login.html", {"error": True})

    def redirect_by_role(self, user):
        if user.role == 'manager':
            return HttpResponseRedirect(reverse_lazy("manager:home"))
        if user.role == 'accountant':
            return HttpResponseRedirect(reverse_lazy("accountant:home"))
        elif user.role == 'teacher':
            return HttpResponseRedirect(reverse_lazy("teacher:home"))
        elif user.role == 'reception':
            return HttpResponseRedirect(reverse_lazy("reception:home"))
        return HttpResponseRedirect("/")

class LogoutView(View, LoginRequiredMixin):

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