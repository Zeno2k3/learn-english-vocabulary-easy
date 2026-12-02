"""Dữ liệu cho các trang (trang chủ, trò chơi, bản đồ) lấy từ database."""
from django.urls import reverse

from .importer import map_words
from .models import Lesson, Topic
from .validation import word_key


def lesson_dicts():
    return [{"id": l.id, "title": l.title, **{k: l.part(k) for k in ("words", "quiz", "exercises", "lint", "links")}}
            for l in Lesson.objects.all()]


def home_context():
    lessons = list(Lesson.objects.all())
    cards = [{
        "id": l.id, "title": l.title, "words": len(l.words), "quiz": len(l.quiz), "exercises": len(l.exercises),
        "url": reverse("lesson", args=[l.id]),
    } for l in lessons]
    index = [{"id": l.id, "title": l.title, "words": [[w.get("w"), w.get("vi")] for w in l.words]} for l in lessons]
    unique = {str(w.get("w", "")).lower() for l in lessons for w in l.words if w.get("w")}
    return {"cards": cards, "index": index, "lesson_count": len(lessons), "word_count": len(unique)}


def game_context(lesson):
    words = [{k: v for k, v in w.items() if k != "topic"} for w in lesson.words]
    data = {"id": lesson.id, "title": lesson.title, "words": words, "quiz": lesson.quiz,
            "exercises": lesson.exercises, "lint": lesson.part("lint")}
    return {
        "lesson": lesson, "data": data,
        "cue": "Nhìn hình" if any(w.get("img") for w in lesson.words) else "Đọc câu gợi ý",
    }


def map_context():
    lessons = lesson_dicts()
    topics = [t.data for t in Topic.objects.all()]
    return {"data": {
        "lessons": [{"id": l["id"], "name": l["title"], "game": reverse("lesson", args=[l["id"]])} for l in lessons],
        "topics": topics,
        "words": map_words(lessons),
        "links": [pair for l in lessons for pair in l["links"]],
    }}


def dashboard_context():
    lessons = list(Lesson.objects.all())
    topics = {t.id: t.vi for t in Topic.objects.all()}
    lesson_rows = []
    for l in lessons:
        word_map = {}
        for w in l.words:
            wk = word_key(w.get("w", ""), "x")
            word_map[wk] = {
                "w": w.get("w", ""),
                "vi": w.get("vi", ""),
                "ipa": w.get("ipa", ""),
                "topic": w.get("topic", ""),
            }
        lesson_rows.append({
            "id": l.id,
            "title": l.title,
            "words": len(l.words),
            "quiz": len(l.quiz),
            "exercises": len(l.exercises),
            "url": reverse("lesson", args=[l.id]),
            "wordMap": word_map,
        })
    unique = {str(w.get("w", "")).lower() for l in lessons for w in l.words if w.get("w")}
    return {
        "data": {
            "lessons": lesson_rows,
            "topics": topics,
            "lessonCount": len(lessons),
            "wordCount": len(unique),
        }
    }
