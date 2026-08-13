"""
Auth URL patterns — all mounted under /api/auth/ in config/urls.py
"""
from django.urls import path
from .views import LoginView, MeView, RefreshView, RegisterView

app_name = "auth"

urlpatterns = [
    path("register/", RegisterView.as_view(), name="register"),
    path("login/", LoginView.as_view(), name="login"),
    path("refresh/", RefreshView.as_view(), name="token_refresh"),
    path("me/", MeView.as_view(), name="me"),
]
