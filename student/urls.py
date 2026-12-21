from django.urls import path
from . import views

app_name = "student"

urlpatterns = [
    path("", views.HomeView.as_view(), name="home"),
    path("credentials/", views.CredentialsView.as_view(), name="credentials"),
    path("api/lesson/", views.LessonAPI.as_view(), name="lesson-api"),
    path("api/payment/", views.PaymentAPI.as_view(), name="payment-api"),
    path("groups/", views.GroupsView.as_view(), name="groups"),
    path("groups/<int:group_id>/", views.group_detail, name="group-detail"),
    path("groups/<int:group_id>/attendance/", views.AttendanceSection.as_view(), name="group-attendance"),
    path("groups/<int:group_id>/grades/", views.GradesSection.as_view(), name="group-grades"),
    path("groups/<int:group_id>/rating/", views.RatingSection.as_view(), name="group-rating"),
    path("account/update/", views.CredentialsUpdateView.as_view(), name="account-update"),
]