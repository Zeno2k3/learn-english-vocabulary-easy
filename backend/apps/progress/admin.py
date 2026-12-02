from django.contrib import admin

from .models import LessonProgress, StudyEvent, WordStat


@admin.register(LessonProgress)
class LessonProgressAdmin(admin.ModelAdmin):
    list_display = ("user", "lesson_id", "best", "quiz_best", "updated_at")
    list_filter = ("lesson_id",)
    search_fields = ("user__email", "user__username")


@admin.register(WordStat)
class WordStatAdmin(admin.ModelAdmin):
    list_display = ("user", "lesson_id", "w", "wrong", "right_count", "streak")
    list_filter = ("lesson_id",)
    search_fields = ("w", "user__email")


@admin.register(StudyEvent)
class StudyEventAdmin(admin.ModelAdmin):
    list_display = ("user", "lesson_id", "kind", "w", "ok", "is_review", "occurred_at")
    list_filter = ("kind", "ok", "is_review", "lesson_id")
    search_fields = ("w", "word_key", "user__email", "event_id")
