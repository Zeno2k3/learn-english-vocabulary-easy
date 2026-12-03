import json

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from .merge import now_ms, sync_lessons
from .models import LessonProgress, StudyEvent, WordStat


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

    def test_study_events_sync_dedup_and_validation(self):
        now = now_ms()
        future = now + 10 ** 9
        events = [
            {"id": "ev-1", "lessonId": 1, "kind": "write", "wordKey": "aunt", "w": "aunt", "ok": False, "isReview": False, "at": now - 5000},
            {"id": "ev-2", "lessonId": 1, "kind": "quiz", "wordKey": "q-0", "w": "brother", "ok": True, "at": future},
            {"id": "", "lessonId": 1, "kind": "write", "ok": True, "at": now},
            {"id": "ev-bad-kind", "lessonId": 1, "kind": "unknown", "ok": True, "at": now},
            {"id": "ev-bad-lid", "lessonId": 0, "kind": "book", "ok": True, "at": now},
        ]
        out = sync_lessons(self.user, [], events=events)
        self.assertEqual(out["ackedEvents"], ["ev-1", "ev-2"])
        self.assertEqual(StudyEvent.objects.filter(user=self.user).count(), 2)
        ev2 = StudyEvent.objects.get(user=self.user, event_id="ev-2")
        self.assertLessEqual(ev2.occurred_at, now_ms())

        # Gửi trùng ev-1 phải bỏ qua bản trùng nhưng vẫn trả ackedEvents
        out2 = sync_lessons(self.user, [], events=[events[0]])
        self.assertEqual(out2["ackedEvents"], ["ev-1"])
        self.assertEqual(StudyEvent.objects.filter(user=self.user).count(), 2)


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


class StatsApiTests(ApiTests):
    def test_stats_requires_login(self):
        self.assertEqual(self.c.get("/api/stats").status_code, 401)

    def test_stats_week_month_quarter_aggregation(self):
        self.login()
        now = now_ms()
        res = self.post(
            "/api/sync",
            {
                "payload": {
                    "lessons": [
                        item(
                            id=1,
                            best=300,
                            quizBest=4,
                            stats={
                                "aunt": {"w": "aunt", "wrong": 2, "right": 1, "streak": 0, "last": now, "lastWrong": now - 1000},
                                "uncle": {"w": "uncle", "wrong": 1, "right": 3, "streak": 3, "last": now, "lastWrong": now - 2000},
                            },
                        )
                    ],
                    "events": [
                        {"id": "s1", "lessonId": 1, "kind": "write", "wordKey": "aunt", "w": "aunt", "ok": False, "at": now - 1000},
                        {"id": "s2", "lessonId": 1, "kind": "write", "wordKey": "aunt", "w": "aunt", "ok": False, "at": now - 800},
                        {"id": "s3", "lessonId": 1, "kind": "write", "wordKey": "uncle", "w": "uncle", "ok": True, "at": now - 500},
                        {"id": "s4", "lessonId": 1, "kind": "quiz", "wordKey": "q-0", "w": "cousin", "ok": True, "at": now - 300},
                        {"id": "s5", "lessonId": 1, "kind": "book", "wordKey": "b-0_0", "w": "niece", "ok": True, "at": now - 100},
                    ],
                }
            },
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["ackedEvents"], ["s1", "s2", "s3", "s4", "s5"])

        w_resp = self.c.get("/api/stats?period=week&offset=0")
        self.assertEqual(w_resp.status_code, 200)
        w = w_resp.json()
        self.assertEqual(w["source"], "database")
        self.assertEqual(len(w["series"]), 7)
        self.assertEqual(w["summary"]["totalEvents"], 5)
        self.assertEqual(w["summary"]["writeWrong"], 2)
        self.assertEqual(w["summary"]["writeRight"], 1)
        self.assertEqual(w["summary"]["quizRight"], 1)
        self.assertEqual(w["summary"]["bookRight"], 1)
        self.assertEqual(w["summary"]["accuracy"], 60)
        self.assertEqual(w["summary"]["needReviewCount"], 1)
        self.assertEqual(w["summary"]["masteredCount"], 1)
        self.assertGreaterEqual(w["summary"]["streakDays"], 1)
        self.assertEqual(w["topWrongWords"][0]["wordKey"], "aunt")
        self.assertEqual(w["topWrongWords"][0]["wrongCount"], 2)
        self.assertEqual(len(w["recentEvents"]), 5)

        m_resp = self.c.get("/api/stats?period=month&offset=0")
        self.assertEqual(m_resp.status_code, 200)
        m = m_resp.json()
        self.assertIn(len(m["series"]), (28, 29, 30, 31))
        self.assertEqual(m["summary"]["totalEvents"], 5)

        q_resp = self.c.get("/api/stats?period=quarter&offset=0")
        self.assertEqual(q_resp.status_code, 200)
        q = q_resp.json()
        self.assertEqual(len(q["series"]), 3)
        self.assertGreaterEqual(len(q["weeklySeries"]), 12)
        self.assertEqual(q["summary"]["totalEvents"], 5)

        prev_q = self.c.get("/api/stats?period=quarter&offset=-1")
        self.assertEqual(prev_q.status_code, 200)
        self.assertEqual(prev_q.json()["summary"]["totalEvents"], 0)

        self.assertIn("yearly", w)
        self.assertIn(len(w["yearly"]["days"]), (365, 366))
        self.assertEqual(w["yearly"]["summary"]["totalEvents"], 5)
        self.assertIn(w["yearly"]["year"], w["yearly"]["availableYears"])

        prev_y_num = w["yearly"]["year"] - 1
        prev_y = self.c.get(f"/api/stats?period=week&offset=0&year={prev_y_num}")
        self.assertEqual(prev_y.status_code, 200)
        self.assertEqual(prev_y.json()["yearly"]["year"], prev_y_num)
        self.assertEqual(prev_y.json()["yearly"]["summary"]["totalEvents"], 0)
