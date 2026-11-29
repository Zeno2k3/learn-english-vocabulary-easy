# Ảnh Docker chạy Django (gunicorn + whitenoise). Render build từ file này (xem render.yaml).
# Render tự đặt biến PORT (mặc định 10000); start.sh chạy migrate, import_lessons rồi gunicorn trên cổng đó.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PORT=8000

WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

COPY backend backend
COPY frontend frontend
COPY data data
RUN DJANGO_SECRET_KEY=collectstatic-only python backend/manage.py collectstatic --noinput -v0 \
 && useradd --create-home --uid 1000 app && chown -R app /app
USER app

EXPOSE 8000
CMD ["sh", "backend/start.sh"]
