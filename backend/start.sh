#!/bin/sh
# Lệnh khởi động container: cập nhật bảng, nạp bài học đúng bản trong ảnh, rồi chạy gunicorn.
set -e
cd "$(dirname "$0")"
if [ -z "$DATABASE_URL" ]; then
  echo "CẢNH BÁO: chưa đặt DATABASE_URL, đang dùng SQLite trong container. Container khởi động lại là mất tiến độ học." >&2
fi
python manage.py migrate --noinput
python manage.py import_lessons
exec gunicorn config.wsgi \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers "${WEB_CONCURRENCY:-2}" \
  --timeout 30 \
  --access-logfile -
