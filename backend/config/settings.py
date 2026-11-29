"""Cấu hình Django cho Spell Quest.

Thư mục:
  backend/   mã Django (file này)
  frontend/  templates/ và static/ (giao diện)
  data/      bài học JSON, ảnh, chủ đề: nguồn gốc của nội dung, nạp vào database bằng manage.py import_lessons

Mọi giá trị riêng của từng máy đặt bằng biến môi trường (xem .env.example ở thư mục gốc).
"""
import os
import sys
from pathlib import Path
from urllib.parse import quote

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BASE_DIR.parent
FRONTEND_DIR = ROOT_DIR / "frontend"


def _load_env_file():
    """Đọc .env.local hoặc .env ở thư mục gốc khi chạy trên máy. Biến đã đặt sẵn thì giữ nguyên."""
    for name in (".env.local", ".env"):
        path = ROOT_DIR / name
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))
        break


_load_env_file()


def env_bool(name, default=False):
    v = os.environ.get(name)
    return default if v is None else v.strip().lower() in ("1", "true", "yes", "on")


def env_list(name, default=()):
    v = os.environ.get(name)
    return [x.strip() for x in v.split(",") if x.strip()] if v else list(default)


TESTING = len(sys.argv) > 1 and sys.argv[1] == "test"
DEBUG = env_bool("DJANGO_DEBUG", False)

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG or TESTING:
        SECRET_KEY = "dev-only-insecure-key"
    else:
        raise ImproperlyConfigured("Cần đặt DJANGO_SECRET_KEY (hoặc DJANGO_DEBUG=1 khi chạy trên máy).")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1", "[::1]"] if DEBUG or TESTING else [])
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

# Render tự đặt RENDER=true và RENDER_EXTERNAL_HOSTNAME (tên miền *.onrender.com) trong container, nên tên miền đó
# được thêm tự động; tên miền riêng thì ghi thêm vào DJANGO_ALLOWED_HOSTS và DJANGO_CSRF_TRUSTED_ORIGINS.
ON_RENDER = env_bool("RENDER", False)
if ON_RENDER:
    # Health check của Render gọi thẳng vào container với Host là localhost:<PORT>.
    ALLOWED_HOSTS += ["localhost", "127.0.0.1"]
    render_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "").strip()
    if render_host:
        ALLOWED_HOSTS.append(render_host)
        CSRF_TRUSTED_ORIGINS.append(f"https://{render_host}")

DATA_DIR = Path(os.environ.get("SPELLQUEST_DATA_DIR", ROOT_DIR / "data"))
# Trình chỉnh sửa ghi thẳng vào data/: chỉ bật trên máy cá nhân.
EDITOR_ENABLED = env_bool("SPELLQUEST_EDITOR", DEBUG)
# Khi DEBUG: sửa file trong data/ thì trang web tự nạp lại nội dung, không cần chạy import_lessons.
AUTO_IMPORT = env_bool("SPELLQUEST_AUTO_IMPORT", DEBUG)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "apps.lessons",
    "apps.progress",
    "apps.editor",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [FRONTEND_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# Database
# - Bản deploy (DJANGO_DEBUG tắt): DATABASE_URL là database thật (Supabase Cloud). Bài học chỉ được nạp vào đây
#   khi container khởi động (start.sh chạy import_lessons), tức là sau khi push và deploy.
# - Chạy trên máy (DJANGO_DEBUG=1): mọi thứ ghi vào SQLite ở backend/db.sqlite3 (bài học, trình chỉnh sửa, phiên
#   đăng nhập, tiến độ). DATABASE_URL lúc này chỉ dùng để ĐỌC tài khoản Supabase Auth khi đăng nhập, trong giao
#   dịch read-only, nên không gì trên máy sửa được database thật.
# - Chạy test: luôn dùng SQLite tạm.
SQLITE_URL = "sqlite:///" + str(BASE_DIR / "db.sqlite3")
REMOTE_DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()


def _database_config(url):
    kwargs = {"conn_max_age": int(os.environ.get("DATABASE_CONN_MAX_AGE", "60")), "conn_health_checks": True}
    try:
        db = dj_database_url.parse(url, **kwargs)
    except dj_database_url.ParseError:
        # Mật khẩu chép từ Supabase có ký tự như @ / # ? mà chưa mã hoá URL: tách theo dấu @ cuối cùng rồi mã hoá.
        scheme, sep, rest = url.partition("://")
        userinfo, at, hostpart = rest.rpartition("@")
        user, colon, password = userinfo.partition(":")
        if not (sep and at and colon):
            raise
        db = dj_database_url.parse(f"{scheme}://{user}:{quote(password, safe='')}@{hostpart}", **kwargs)
    if db["ENGINE"].endswith("postgresql"):
        # ?pgbouncer=true là tham số của Prisma, psycopg không hiểu: bỏ đi và coi như đang qua transaction pooler.
        pgbouncer = str(db.get("OPTIONS", {}).pop("pgbouncer", "")).lower() in ("1", "true", "yes", "on")
        if db.get("HOST") not in ("", "localhost", "127.0.0.1", "::1", None):
            # Supabase Cloud chỉ nhận kết nối mã hoá. Ghi ?sslmode=... trong DATABASE_URL thì giá trị đó được giữ.
            db.setdefault("OPTIONS", {}).setdefault("sslmode", "require")
        # Transaction pooler của Supabase (cổng 6543) không hỗ trợ server-side cursor.
        if env_bool("DATABASE_POOLER_TRANSACTION", pgbouncer or str(db.get("PORT")) == "6543"):
            db["DISABLE_SERVER_SIDE_CURSORS"] = True
    return db


if TESTING:
    DATABASES = {"default": dj_database_url.parse(SQLITE_URL)}
elif DEBUG:
    DATABASES = {"default": _database_config(SQLITE_URL)}
    if REMOTE_DATABASE_URL:
        DATABASES["supabase"] = _database_config(REMOTE_DATABASE_URL)
else:
    DATABASES = {"default": _database_config(REMOTE_DATABASE_URL or SQLITE_URL)}
# Nơi đọc bảng auth.users khi đăng nhập (apps/progress/auth.py).
AUTH_DATABASE = "supabase" if "supabase" in DATABASES else "default"
# Không model, migrate hay lệnh nào của Django được ghi vào alias "supabase".
DATABASE_ROUTERS = ["apps.progress.routers.LocalOnlyRouter"]

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Người học đăng nhập bằng tài khoản Supabase Auth, không có đăng ký (apps/progress/auth.py).
# Tài khoản createsuperuser chỉ dùng để vào /admin/.
AUTHENTICATION_BACKENDS = [
    "apps.progress.auth.SupabaseAuthBackend",
    "apps.progress.auth.StaffModelBackend",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "vi"
TIME_ZONE = "Asia/Ho_Chi_Minh"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [FRONTEND_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        if DEBUG or TESTING
        else "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}

# Đăng nhập một lần dùng lâu trên iPad và máy tính.
SESSION_COOKIE_AGE = 60 * 60 * 24 * 180
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"

# Chạy sau proxy của Render: tin header X-Forwarded-* do proxy đặt để biết https và tên miền thật.
if env_bool("DJANGO_BEHIND_PROXY", not DEBUG):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    USE_X_FORWARDED_HOST = True
if not DEBUG and not TESTING:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.environ.get("DJANGO_LOG_LEVEL", "INFO")},
}
