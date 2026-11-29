"""Đăng nhập bằng tài khoản Supabase Auth (bảng auth.users trong cùng database).

Không có đăng ký: tài khoản chỉ được thêm, xoá, đổi mật khẩu trong Supabase Dashboard (Authentication → Users).
Django không lưu mật khẩu người học. Bảng auth_user chỉ giữ một dòng nối với tài khoản Supabase
(username = id của auth.users, mật khẩu để trống) để gắn phiên đăng nhập và tiến độ học.
"""
import bcrypt
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import BaseBackend, ModelBackend
from django.conf import settings
from django.db import DatabaseError, connections, transaction

# Mã băm giả: email không tồn tại vẫn tốn thời gian kiểm tra như email có thật.
_DUMMY_HASH = bcrypt.hashpw(b"spellquest", bcrypt.gensalt(10)).decode()

_ACCOUNT_SQL = """
    select id, email, encrypted_password from auth.users
    where {where} and deleted_at is null and email_confirmed_at is not null
      and (banned_until is null or banned_until < now())
    limit 1
"""


def _find(where, value):
    alias = settings.AUTH_DATABASE
    if connections[alias].vendor != "postgresql":
        return None
    try:
        # Chỉ đọc: chạy trên máy thì đây là database thật, không được ghi gì.
        with transaction.atomic(using=alias), connections[alias].cursor() as cursor:
            cursor.execute("SET TRANSACTION READ ONLY")
            cursor.execute(_ACCOUNT_SQL.format(where=where), [value])
            row = cursor.fetchone()
    except DatabaseError:  # database không phải Supabase (không có schema auth)
        return None
    if not row:
        return None
    return {"id": str(row[0]), "email": (row[1] or "").lower(), "password": row[2] or ""}


def find_account(email):
    """Tài khoản Supabase còn dùng được theo email, hoặc None."""
    return _find("lower(email) = lower(%s)", email)


def find_account_by_id(account_id):
    return _find("id::text = %s", str(account_id))


def check_password(password, hashed):
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except ValueError:  # mã băm hỏng, hoặc mật khẩu dài hơn 72 byte
        return False


def learner_for(account):
    """Dòng auth_user nối với tài khoản Supabase; tạo nếu chưa có. Không bao giờ lưu mật khẩu."""
    User = get_user_model()
    user = User.objects.filter(username=account["id"]).first()
    if user is None:
        # Dòng tạo trước đây theo email (bản chuyển tài khoản cũ): nối lại vào id Supabase.
        user = User.objects.filter(email__iexact=account["email"], is_staff=False).first() or User()
    changed = user.pk is None or user.username != account["id"] or user.email != account["email"] or user.has_usable_password()
    if changed:
        user.username, user.email = account["id"], account["email"]
        user.set_unusable_password()
        user.save()
    return user


class SupabaseAuthBackend(BaseBackend):
    """Người học đăng nhập bằng email và mật khẩu của Supabase Auth."""

    def authenticate(self, request, email=None, password=None, **kwargs):
        if not email or password is None:
            return None
        account = find_account(email.strip())
        if account is None:
            check_password(password, _DUMMY_HASH)
            return None
        if not check_password(password, account["password"]):
            return None
        user = learner_for(account)
        return user if user.is_active else None

    def get_user(self, user_id):
        User = get_user_model()
        user = User.objects.filter(pk=user_id, is_active=True).first()
        # Tài khoản bị xoá hoặc khoá trong Supabase thì phiên đăng nhập cũ cũng hết hiệu lực.
        if user is None or find_account_by_id(user.username) is None:
            return None
        return user


class StaffModelBackend(ModelBackend):
    """Chỉ cho tài khoản quản trị (createsuperuser) vào /admin/. Người học không đăng nhập bằng cách này."""

    def user_can_authenticate(self, user):
        return super().user_can_authenticate(user) and user.is_staff
