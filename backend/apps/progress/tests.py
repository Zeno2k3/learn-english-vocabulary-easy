import json

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from .merge import now_ms, sync_lessons
from .models import LessonProgress, WordStat


def item(**kw):
    base = {"id": 2, "best": 0, "quizBest": 0, "book": {}, "bookAt": 0, "wipedAt": 0, "stats": {}, "session": {}}
    base.update(kw)
    return base


class MergeTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("a@example.com", "a@example.com", "password-123")

    def test_scores_take_max_and_book_newer_wins(self):
        sync_lessons(self.user, [item(best=300, quizBest=5, book={"ans": {"a": "x"}, "res": {}}, bookAt=100)])
        out = sync_lessons(self.user, [item(best=150, quizBest=9, book={"ans": {"a": "old"}, "res": {}}, bookAt=50)])
        l = out["lessons"][0]
        self.assertEqual((l["best"], l["quizBest"]), (300, 9))
        self.assertEqual(l["book"]["ans"]["a"], "x")
        out = sync_lessons(self.user, [item(book={"ans": {"a": "new"}, "res": {}}, bookAt=200)])
        self.assertEqual(out["lessons"][0]["book"]["ans"]["a"], "new")

    def test_word_stats_merge_and_wipe(self):
        sync_lessons(self.user, [item(stats={"bride": {"w": "bride", "wrong": 3, "right": 1, "streak": 1, "last": 100, "lastWrong": 90}})])
        out = sync_lessons(self.user, [item(stats={"bride": {"w": "Bride", "wrong": 2, "right": 4, "streak": 0, "last": 200, "lastWrong": 200}})])
        s = out["lessons"][0]["stats"]["bride"]
        self.assertEqual((s["w"], s["wrong"], s["right"], s["streak"], s["last"], s["lastWrong"]), ("Bride", 3, 4, 0, 200, 200))
        out = sync_lessons(self.user, [item(wipedAt=250)])
        self.assertEqual(out["lessons"][0]["stats"], {})
        out = sync_lessons(self.user, [item(stats={"bride": {"w": "bride", "wrong": 1, "last": 240}})])
        self.assertEqual(out["lessons"][0]["stats"], {}, "bản ghi trước mốc xoá không được quay lại")

    def test_session_parts_newer_wins_and_future_is_capped(self):
        sync_lessons(self.user, [item(session={"run": {"at": 100, "d": {"i": 1}}, "qrun": {"at": 500, "d": {"pos": 3}}})])
        out = sync_lessons(self.user, [item(session={"run": {"at": 200, "d": {"i": 2}}, "qrun": {"at": 400, "d": {"pos": 1}}, "junk": {"at": 9}})])
        sess = out["lessons"][0]["session"]
        self.assertEqual(sess["run"]["d"], {"i": 2})
        self.assertEqual(sess["qrun"]["d"], {"pos": 3})
        self.assertNotIn("junk", sess)
        future = now_ms() + 10 ** 9
        out = sync_lessons(self.user, [item(session={"bex": {"at": future, "d": 1}})])
        self.assertLessEqual(out["lessons"][0]["session"]["bex"]["at"], now_ms())

    def test_bad_input_is_ignored(self):
        out = sync_lessons(self.user, [None, {"id": "abc"}, {"id": -1}, item(id=3, best="x", stats={"k": "bad"}, session="bad")])
        self.assertEqual([l["id"] for l in out["lessons"]], [3])
        self.assertEqual(WordStat.objects.count(), 0)


class ApiTests(TestCase):
    """Đăng nhập bằng tài khoản Supabase Auth. Test chạy trên SQLite nên giả lập bảng auth.users."""

    ACCOUNT_ID = "fe4a336e-0000-4000-8000-000000000001"

    def setUp(self):
        import bcrypt
        from unittest import mock

        self.accounts = {
            self.ACCOUNT_ID: {
                "id": self.ACCOUNT_ID,
                "email": "learner@example.com",
                "password": bcrypt.hashpw(b"password-123", bcrypt.gensalt(4, prefix=b"2a")).decode(),
            }
        }
        by_email = lambda email: next((a for a in self.accounts.values() if a["email"] == email.lower()), None)
        for name, fn in (("find_account", by_email), ("find_account_by_id", lambda i: self.accounts.get(str(i)))):
            patcher = mock.patch(f"apps.progress.auth.{name}", side_effect=fn)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.c = Client(enforce_csrf_checks=True)
        self.c.get("/")  # đặt cookie csrftoken như trình duyệt
        self.token = self.c.cookies["csrftoken"].value

    def post(self, path, data, **kw):
        return self.c.post(path, json.dumps(data), content_type="application/json", HTTP_X_CSRFTOKEN=self.token, **kw)

    def login(self, email="Learner@Example.com", password="password-123"):
        r = self.post("/api/auth/login", {"email": email, "password": password})
        if r.status_code == 200:
            self.token = self.c.cookies["csrftoken"].value  # Django đổi token khi đăng nhập
        return r

    def test_sync_requires_login(self):
        self.assertEqual(self.post("/api/sync", {"payload": {"lessons": []}}).status_code, 401)

    def test_login_with_supabase_account_then_sync(self):
        self.assertEqual(self.login(password="wrong").status_code, 400)
        self.assertEqual(self.login(password="x" * 100).status_code, 400)
        self.assertEqual(self.login(email="nobody@example.com").status_code, 400)
        r = self.login()
        self.assertEqual((r.status_code, r.json()), (200, {"email": "learner@example.com"}))
        user = get_user_model().objects.get()
        self.assertEqual(user.username, self.ACCOUNT_ID)
        self.assertFalse(user.has_usable_password(), "Django không được lưu mật khẩu người học")
        r = self.post("/api/sync", {"payload": {"lessons": [item(best=450)]}})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["lessons"][0]["best"], 450)
        self.assertEqual(LessonProgress.objects.get().best, 450)
        self.post("/api/auth/logout", {})
        self.assertEqual(self.post("/api/sync", {"payload": {"lessons": []}}).status_code, 401)

    def test_old_row_keyed_by_email_is_relinked_and_password_dropped(self):
        old = get_user_model().objects.create_user("learner@example.com", "learner@example.com", "old-copied-pass")
        self.assertEqual(self.login().status_code, 200)
        old.refresh_from_db()
        self.assertEqual(get_user_model().objects.count(), 1)
        self.assertEqual(old.username, self.ACCOUNT_ID)
        self.assertFalse(old.has_usable_password())

    def test_account_removed_in_supabase_ends_session(self):
        self.login()
        self.assertEqual(self.c.get("/api/auth/me").status_code, 200)
        del self.accounts[self.ACCOUNT_ID]
        self.assertEqual(self.c.get("/api/auth/me").status_code, 401)

    def test_django_password_cannot_log_in_learner(self):
        get_user_model().objects.create_user("other", "other@example.com", "password-123")
        self.assertEqual(self.login(email="other@example.com").status_code, 400)

    def test_csrf_enforced(self):
        r = self.c.post("/api/auth/login", json.dumps({"email": "x", "password": "y"}), content_type="application/json")
        self.assertEqual(r.status_code, 403)


class RouterTests(TestCase):
    def test_only_default_is_migrated_or_written(self):
        from .models import WordStat
        from .routers import LocalOnlyRouter

        r = LocalOnlyRouter()
        self.assertTrue(r.allow_migrate("default", "progress"))
        self.assertFalse(r.allow_migrate("supabase", "progress"))
        self.assertEqual(r.db_for_write(WordStat), "default")


class RlsTests(TestCase):
    def test_sqlite_is_left_alone(self):
        from .rls import enable_rls

        self.assertEqual(enable_rls(), [])

    def test_postgres_enables_rls_on_every_django_table(self):
        from unittest import mock

        from django.db import connection

        from .rls import enable_rls

        executed = []
        fake_cursor = mock.MagicMock()
        fake_cursor.__enter__.return_value.execute.side_effect = executed.append
        with mock.patch.object(connection, "vendor", "postgresql"), mock.patch.object(
            connection.introspection, "django_table_names", return_value=["progress_wordstat", "auth_user"]
        ), mock.patch.object(
            connection.introspection, "table_names", return_value=["auth_user", "django_migrations", "words"]
        ), mock.patch.object(connection, "cursor", return_value=fake_cursor):
            tables = enable_rls()
        self.assertEqual(tables, ["auth_user", "django_migrations", "progress_wordstat"])
        self.assertEqual(
            executed,
            [
                'ALTER TABLE "auth_user" ENABLE ROW LEVEL SECURITY',
                'ALTER TABLE "django_migrations" ENABLE ROW LEVEL SECURITY',
                'ALTER TABLE "progress_wordstat" ENABLE ROW LEVEL SECURITY',
            ],
        )
