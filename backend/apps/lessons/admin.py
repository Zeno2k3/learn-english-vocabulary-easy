from django.contrib import admin

from .models import Lesson, Topic, Word


class ReadOnlyFromGit(admin.ModelAdmin):
    """Nội dung bài lấy từ data/ trong git: sửa file JSON (hoặc trình chỉnh sửa /editor/) rồi import_lessons, không sửa ở đây."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Lesson)
class LessonAdmin(ReadOnlyFromGit):
    list_display = ("id", "title", "base", "published_at")


@admin.register(Topic)
class TopicAdmin(ReadOnlyFromGit):
    list_display = ("id", "vi", "en", "position")


@admin.register(Word)
class WordAdmin(ReadOnlyFromGit):
    list_display = ("w", "vi", "t", "topic", "lesson")
    list_filter = ("lesson", "topic")
    search_fields = ("w", "vi")
