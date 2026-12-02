from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("lessons/<int:lesson_id>/", views.lesson, name="lesson"),
    path("lessons/<int:lesson_id>/img/<str:name>", views.lesson_image, name="lesson-image"),
    path("map/", views.word_map, name="map"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("healthz/", views.healthz, name="healthz"),
]
