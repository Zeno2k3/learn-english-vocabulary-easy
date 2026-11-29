from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Spell Quest"
admin.site.site_title = "Spell Quest"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("apps.progress.urls")),
    path("editor/", include("apps.editor.urls")),
    path("", include("apps.lessons.urls")),
]
