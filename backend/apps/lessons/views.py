import mimetypes
import re

from django.conf import settings
from django.db import connection
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import cache_control
from django.views.decorators.csrf import ensure_csrf_cookie

from .importer import ensure_fresh
from .models import Lesson
from .site import dashboard_context, game_context, home_context, map_context

IMG_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*\.(jpe?g|png|webp|gif|svg)$", re.IGNORECASE)


def sync_config():
    return {"api": "/api/"}


@ensure_csrf_cookie
def home(request):
    ensure_fresh()
    return render(request, "home.html", {**home_context(), "sync_config": sync_config()})


@ensure_csrf_cookie
def lesson(request, lesson_id):
    ensure_fresh()
    obj = get_object_or_404(Lesson, id=lesson_id)
    return render(request, "game.html", {**game_context(obj), "sync_config": sync_config()})


@ensure_csrf_cookie
def word_map(request):
    ensure_fresh()
    return render(request, "map.html", {**map_context(), "sync_config": sync_config()})


@ensure_csrf_cookie
def dashboard(request):
    ensure_fresh()
    return render(request, "dashboard.html", {**dashboard_context(), "sync_config": sync_config()})


@cache_control(public=True, max_age=86400)
def lesson_image(request, lesson_id, name):
    """Ảnh của bài: data/images/<tên file bài>/<ảnh>. Trong bài ghi là img/<ảnh>, đường dẫn tương đối với trang bài."""
    obj = get_object_or_404(Lesson, id=lesson_id)
    if not IMG_NAME.match(name):
        raise Http404
    path = settings.DATA_DIR / "images" / obj.base / name
    if not path.is_file():
        raise Http404
    return FileResponse(path.open("rb"), content_type=mimetypes.guess_type(name)[0] or "application/octet-stream")


def healthz(request):
    """Cho health check của Render và workflow giữ database hoạt động: đọc một dòng từ database."""
    with connection.cursor() as cur:
        cur.execute("SELECT 1")
    return JsonResponse({"ok": True, "lessons": Lesson.objects.count()})
