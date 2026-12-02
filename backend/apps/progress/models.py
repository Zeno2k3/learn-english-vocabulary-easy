"""Tiến độ học của từng tài khoản. Không khoá ngoại tới Lesson: tạm gỡ một bài khỏi git không làm mất tiến độ của bài đó."""
from django.conf import settings
from django.db import models


class LessonProgress(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="lesson_progress")
    lesson_id = models.PositiveIntegerField()
    best = models.PositiveIntegerField(default=0)
    quiz_best = models.PositiveIntegerField(default=0)
    book = models.JSONField(default=dict, blank=True)
    book_at = models.BigIntegerField(default=0)
    wiped_at = models.BigIntegerField(default=0)
    # Phiên đang làm dở: {"run": {at, d}, "qrun": {at, d}, "bex": {at, d}}, xem merge.merge_session.
    session = models.JSONField(default=dict, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "lesson_id"], name="progress_unique_lesson")]
        ordering = ["user_id", "lesson_id"]
        verbose_name = "tiến độ bài"
        verbose_name_plural = "tiến độ bài"

    def __str__(self):
        return f"{self.user} · bài {self.lesson_id}"


class WordStat(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="word_stats")
    lesson_id = models.PositiveIntegerField()
    word_key = models.CharField(max_length=120)
    w = models.CharField(max_length=200)
    wrong = models.PositiveIntegerField(default=0)
    right_count = models.PositiveIntegerField(default=0)
    streak = models.PositiveIntegerField(default=0)
    last_at = models.BigIntegerField(default=0)
    last_wrong = models.BigIntegerField(default=0)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "lesson_id", "word_key"], name="wordstat_unique")]
        ordering = ["user_id", "lesson_id", "word_key"]
        verbose_name = "thống kê từ"
        verbose_name_plural = "thống kê từ"

    def __str__(self):
        return f"{self.w} ({self.wrong} lần sai)"


class StudyEvent(models.Model):
    """Nhật ký từng sự kiện luyện tập để thống kê theo tuần, tháng và quý."""

    KIND_WRITE = "write"
    KIND_QUIZ = "quiz"
    KIND_BOOK = "book"
    KIND_CHOICES = [
        (KIND_WRITE, "Viết từ"),
        (KIND_QUIZ, "Trắc nghiệm"),
        (KIND_BOOK, "Bài tập sách"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="study_events")
    event_id = models.CharField(max_length=64)
    lesson_id = models.PositiveIntegerField()
    kind = models.CharField(max_length=16, choices=KIND_CHOICES)
    word_key = models.CharField(max_length=120, blank=True, default="")
    w = models.CharField(max_length=200, blank=True, default="")
    ok = models.BooleanField(default=True)
    is_review = models.BooleanField(default=False)
    occurred_at = models.BigIntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "event_id"], name="studyevent_unique_id"),
        ]
        indexes = [
            models.Index(fields=["user", "occurred_at"], name="studyevent_user_time"),
            models.Index(fields=["user", "lesson_id", "occurred_at"], name="studyevent_user_lesson_time"),
        ]
        ordering = ["-occurred_at", "-id"]
        verbose_name = "sự kiện học"
        verbose_name_plural = "sự kiện học"

    def __str__(self):
        state = "đúng" if self.ok else "sai"
        return f"{self.user} · bài {self.lesson_id} · {self.kind} ({state})"
