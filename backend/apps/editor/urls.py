from django.urls import path

from . import views

urlpatterns = [
    path("", views.index, name="editor"),
    path("images/<str:base>/<str:name>", views.image, name="editor-image"),
    path("api/overview", views.api_overview),
    path("api/lesson", views.api_lesson),
    path("api/topics", views.api_topics),
    path("api/sample", views.api_sample),
    path("api/template", views.api_template),
    path("api/check", views.api_check),
    path("api/image", views.api_image),
]
