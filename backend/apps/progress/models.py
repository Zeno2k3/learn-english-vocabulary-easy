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
