"""Nội dung bài học. Nguồn gốc là data/ trong git; bảng này chỉ là bản nạp vào bằng manage.py import_lessons."""
from django.db import models


class Topic(models.Model):
    id = models.CharField(primary_key=True, max_length=64)
    vi = models.CharField(max_length=200)
    en = models.CharField(max_length=200, blank=True)
    position = models.PositiveIntegerField(default=0)
    # Toàn bộ object chủ đề, kèm vị trí 3D "c" và màu "color" do layout.py tính khi nạp.
    data = models.JSONField(default=dict)

    class Meta:
        ordering = ["position"]
        verbose_name = "chủ đề"
        verbose_name_plural = "chủ đề"

    def __str__(self):
        return f"{self.id} · {self.vi}"


class Lesson(models.Model):
    id = models.PositiveIntegerField(primary_key=True)
    title = models.CharField(max_length=200)
    base = models.CharField(max_length=120, help_text="Tên file không có .json, cũng là tên thư mục ảnh trong data/images/")
    content = models.JSONField(default=dict)
    content_hash = models.CharField(max_length=64)
    published_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["id"]
        verbose_name = "bài học"
        verbose_name_plural = "bài học"

    def __str__(self):
        return f"Bài {self.id} · {self.title}"

    def part(self, key):
        v = self.content.get(key)
        return v if isinstance(v, list) else []

    @property
    def words(self):
        return self.part("words")

    @property
    def quiz(self):
        return self.part("quiz")

    @property
    def exercises(self):
        return self.part("exercises")


class Word(models.Model):
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="word_rows")
    word_key = models.CharField(max_length=120)
    w = models.CharField(max_length=200)
    vi = models.CharField(max_length=300)
    t = models.CharField(max_length=100)
    topic = models.CharField(max_length=64, db_index=True)
    ipa = models.CharField(max_length=200, blank=True)
    position = models.PositiveIntegerField(default=0)
    data = models.JSONField(default=dict)

    class Meta:
        ordering = ["lesson_id", "position"]
        constraints = [models.UniqueConstraint(fields=["lesson", "word_key"], name="word_unique_in_lesson")]
        verbose_name = "từ"
        verbose_name_plural = "từ"

    def __str__(self):
        return self.w
