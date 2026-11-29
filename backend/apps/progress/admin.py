from django.contrib import admin

from .models import LessonProgress, WordStat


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
