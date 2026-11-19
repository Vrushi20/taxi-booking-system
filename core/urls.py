from django.urls import path
from . import views

app_name = "core"

urlpatterns = [
    path("", views.AdminLoginView.as_view(), name="admin_login"),
    path("register/", views.admin_register, name="admin_register"),
    path("forgot-password/", views.forgot_password, name="forgot_password"),
    path("reset-password/", views.reset_password, name="reset_password"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("dashboard/profile-image/", views.update_profile_image, name="update_profile_image"),
    path("drivers/", views.drivers, name="drivers"),
    path("drivers/<int:pk>/", views.driver_detail, name="driver_detail"),
    path("drivers/<int:pk>/delete/", views.driver_delete, name="driver_delete"),
    path("users/", views.users, name="users"),
    path("users/add/", views.user_create, name="user_create"),
    path("users/<int:pk>/", views.user_detail, name="user_detail"),
    path("users/<int:pk>/edit/", views.user_edit, name="user_edit"),
    path("users/<int:pk>/delete/", views.user_delete, name="user_delete"),
    path("bookings/", views.bookings, name="bookings"),
    path("logout/", views.admin_logout, name="logout"),
]
