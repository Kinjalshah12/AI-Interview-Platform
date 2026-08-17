"""
Root URL configuration.
All app routes are namespaced under /api/
"""
from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("apps.users.urls", namespace="auth")),
    path("api/interviews/", include("apps.interviews.urls", namespace="interviews")),
]
