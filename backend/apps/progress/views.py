"""API cho frontend/static/sync/sync.js. Đăng nhập bằng session cookie của Django, mọi POST cần CSRF token."""
import json

from django.contrib.auth import authenticate, login, logout
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from .merge import sync_lessons
from .stats import build_dashboard_stats


def _json(request):
    try:
        return json.loads(request.body or b"{}")
    except ValueError:
        return None


def _error(status, msg):
    return JsonResponse({"error": msg}, status=status)


@require_POST
def login_view(request):
    body = _json(request)
    if not isinstance(body, dict):
        return _error(400, "Dữ liệu gửi lên không hợp lệ.")
    email, password = str(body.get("email") or "").strip(), str(body.get("password") or "")
    # Kiểm tra thẳng trong Supabase Auth (apps/progress/auth.py). Không có đăng ký.
    user = authenticate(request, email=email, password=password) if email else None
    if user is None:
        return _error(400, "Sai email hoặc mật khẩu.")
    login(request, user)
    return JsonResponse({"email": user.email})


@require_POST
def logout_view(request):
    logout(request)
    return JsonResponse({"ok": True})


def me(request):
    if not request.user.is_authenticated:
        return _error(401, "Chưa đăng nhập.")
    return JsonResponse({"email": request.user.email})


@require_POST
def sync_view(request):
    if not request.user.is_authenticated:
        return _error(401, "Chưa đăng nhập.")
    body = _json(request)
    payload = body.get("payload") if isinstance(body, dict) else None
    if not isinstance(payload, dict) or not isinstance(payload.get("lessons", []), list):
        return _error(400, "Dữ liệu gửi lên không hợp lệ.")
    events = payload.get("events")
    if events is not None and not isinstance(events, list):
        return _error(400, "Dữ liệu sự kiện không hợp lệ.")
    return JsonResponse(sync_lessons(request.user, payload.get("lessons", []), events=events))


@require_GET
def stats_view(request):
    if not request.user.is_authenticated:
        return _error(401, "Chưa đăng nhập.")
    period = (request.GET.get("period") or "week").strip().lower()
    offset = request.GET.get("offset", "0")
    year = request.GET.get("year")
    return JsonResponse(build_dashboard_stats(request.user, period=period, offset=offset, year=year))
