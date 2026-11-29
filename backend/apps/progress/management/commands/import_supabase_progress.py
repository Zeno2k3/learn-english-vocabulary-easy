"""Chuyển tiến độ học cũ (public.lesson_progress, public.word_stats) sang bảng của Django, đọc thẳng trong cùng database.

Không tạo tài khoản đăng nhập: người học vẫn dùng tài khoản Supabase Auth. Lệnh chỉ tạo dòng auth_user
nối với tài khoản đó (không mật khẩu) để gắn tiến độ, giống lần đăng nhập đầu.
Chạy lại nhiều lần vẫn an toàn: gộp như khi đồng bộ, không nhân đôi. Không sửa hay xoá gì trong các bảng cũ.
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from apps.progress.auth import find_account_by_id, learner_for
from apps.progress.merge import sync_lessons


def fetch(sql):
    with connection.cursor() as cursor:
        cursor.execute(sql)
        names = [c.name for c in cursor.description]
        return [dict(zip(names, row)) for row in cursor.fetchall()]


def table_exists(schema, table):
    with connection.cursor() as cursor:
        cursor.execute("select to_regclass(%s) is not null", [f"{schema}.{table}"])
        return cursor.fetchone()[0]


class Command(BaseCommand):
    help = "Chuyển tiến độ học cũ trên Supabase sang Django (tài khoản vẫn là của Supabase Auth)."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="chỉ xem trước, không ghi")

    def handle(self, *args, dry_run=False, **opts):
        if connection.vendor != "postgresql" or not table_exists("auth", "users"):
            raise CommandError(
                "Cần chạy trên database Supabase thật (DJANGO_DEBUG=0 và DATABASE_URL trỏ tới Supabase). "
                "Khi DJANGO_DEBUG=1, Django chỉ ghi vào SQLite trên máy."
            )
        progress = fetch("select * from public.lesson_progress") if table_exists("public", "lesson_progress") else []
        stats = fetch("select * from public.word_stats") if table_exists("public", "word_stats") else []

        per_user = {}
        for p in progress:
            per_user.setdefault(str(p["user_id"]), {})[p["lesson_id"]] = {
                "id": p["lesson_id"], "best": p.get("best") or 0, "quizBest": p.get("quiz_best") or 0,
                "book": p.get("book") or {}, "bookAt": p.get("book_at") or 0, "wipedAt": p.get("wiped_at") or 0,
                "session": p.get("session") or {}, "stats": {},
            }
        for s in stats:
            item = per_user.setdefault(str(s["user_id"]), {}).setdefault(s["lesson_id"], {"id": s["lesson_id"], "stats": {}})
            item["stats"][s["word_key"]] = {
                "w": s["w"], "wrong": s.get("wrong") or 0, "right": s.get("right_count") or 0, "streak": s.get("streak") or 0,
                "last": s.get("last_at") or 0, "lastWrong": s.get("last_wrong") or 0,
            }

        with transaction.atomic():
            for uid, lessons in per_user.items():
                account = find_account_by_id(uid)
                if account is None:
                    self.stderr.write(f"Bỏ qua {uid}: tài khoản không còn trong Supabase Auth (hoặc bị khoá).")
                    continue
                self.stdout.write(f"{account['email']}: {len(lessons)} bài có tiến độ")
                if not dry_run:
                    sync_lessons(learner_for(account), list(lessons.values()))
        self.stdout.write(self.style.SUCCESS("Chạy thử xong, chưa ghi gì." if dry_run else "Xong."))
