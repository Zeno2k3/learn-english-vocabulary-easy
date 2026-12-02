from django.urls import path

from . import views

urlpatterns = [
    path("auth/login", views.login_view, name="api-login"),
    path("auth/logout", views.logout_view, name="api-logout"),
    path("auth/me", views.me, name="api-me"),
    path("sync", views.sync_view, name="api-sync"),
    path("stats", views.stats_view, name="api-stats"),
]
