"""Gộp tiến độ gửi lên từ một thiết bị với bản trên máy chủ, để hai thiết bị ghi cùng lúc không đè mất dữ liệu.

Quy tắc giống mergeLesson() trong frontend/static/sync/sync.js:
- best, quiz_best: lấy số lớn hơn.
- book (bài tập sách): bản có book_at mới hơn thắng.
- wiped_at: mốc "xoá thống kê"; thống kê từ ghi trước mốc này bị bỏ.
- thống kê từ: số lần sai/đúng lấy lớn hơn, streak và chữ theo bản ghi mới hơn.
- session: từng phần (run, qrun, bex) bản có at mới hơn thắng.
Mọi mốc thời gian là mili giây và bị chặn ở thời điểm hiện tại của máy chủ, để đồng hồ thiết bị chạy nhanh không thắng mãi.
"""
import json
import time

from django.db import IntegrityError, transaction

from .models import LessonProgress, WordStat

SESSION_PARTS = ("run", "qrun", "bex")
MAX_SESSION_PART = 100_000  # ký tự JSON mỗi phần phiên
MAX_LESSONS = 500
MAX_STATS = 2000


def now_ms():
    return int(time.time() * 1000)


def to_int(v, cap=None):
    try:
        n = int(float(v))
    except (TypeError, ValueError, OverflowError):
        return 0
    n = max(0, n)
    return min(n, cap) if cap is not None else n


def clean_session_part(v, now):
    if not isinstance(v, dict) or isinstance(v.get("at"), bool) or not isinstance(v.get("at"), (int, float)):
        return None
    d = v.get("d")
    if len(json.dumps(d, ensure_ascii=False)) > MAX_SESSION_PART:
        return None
    return {"at": to_int(v["at"], now), "d": d}


def merge_session(cur, incoming, now):
    cur = cur if isinstance(cur, dict) else {}
    incoming = incoming if isinstance(incoming, dict) else {}
    out = {}
    for k in SESSION_PARTS:
        a = cur.get(k) if isinstance(cur.get(k), dict) and isinstance(cur[k].get("at"), (int, float)) else None
        b = clean_session_part(incoming.get(k), now)
        if b is not None and (a is None or b["at"] > a["at"]):
            out[k] = b
        elif a is not None:
            out[k] = a
    return out


def _progress_for_update(user, lesson_id):
    try:
        with transaction.atomic():
            return LessonProgress.objects.select_for_update().get_or_create(user=user, lesson_id=lesson_id)
    except IntegrityError:  # thiết bị khác vừa tạo cùng lúc
        return LessonProgress.objects.select_for_update().get(user=user, lesson_id=lesson_id), False


@transaction.atomic
def sync_lessons(user, items):
    """items: [{id, best, quizBest, book, bookAt, wipedAt, stats, session}] như sync.js gửi lên.
    Trả về toàn bộ tiến độ của tài khoản theo cùng dạng."""
    now = now_ms()
    for item in (items or [])[:MAX_LESSONS]:
        if not isinstance(item, dict):
            continue
        lid = to_int(item.get("id"))
        if lid < 1 or lid > 2_000_000_000:
            continue
        p, created = _progress_for_update(user, lid)
        book_at = to_int(item.get("bookAt"), now)
        book = item.get("book") if isinstance(item.get("book"), dict) else {}
        p.best = max(p.best, to_int(item.get("best"), 2_000_000_000))
        p.quiz_best = max(p.quiz_best, to_int(item.get("quizBest"), 2_000_000_000))
        if created or book_at > p.book_at:
            p.book = book
        p.book_at = max(p.book_at, book_at)
        p.wiped_at = max(p.wiped_at, to_int(item.get("wipedAt"), now))
        p.session = merge_session(p.session, item.get("session"), now)
        p.save()

        cut = p.wiped_at
        WordStat.objects.filter(user=user, lesson_id=lid, last_at__lte=cut).delete()
        stats = item.get("stats") if isinstance(item.get("stats"), dict) else {}
        existing = {s.word_key: s for s in WordStat.objects.select_for_update().filter(user=user, lesson_id=lid)}
        for key, s in list(stats.items())[:MAX_STATS]:
            if not isinstance(s, dict) or s.get("w") is None or not isinstance(key, str) or len(key) > 120:
                continue
            last = to_int(s.get("last"), now)
            if last <= cut:
                continue
            new = {
                "w": str(s["w"])[:200], "wrong": to_int(s.get("wrong"), 2_000_000_000),
                "right_count": to_int(s.get("right"), 2_000_000_000), "streak": to_int(s.get("streak"), 2_000_000_000),
                "last_at": last, "last_wrong": to_int(s.get("lastWrong"), now),
            }
            row = existing.get(key)
            if row is None:
                existing[key] = WordStat.objects.create(user=user, lesson_id=lid, word_key=key, **new)
                continue
            newer = new["last_at"] >= row.last_at
            if newer:
                row.w, row.streak = new["w"], new["streak"]
            row.wrong = max(row.wrong, new["wrong"])
            row.right_count = max(row.right_count, new["right_count"])
            row.last_at = max(row.last_at, new["last_at"])
            row.last_wrong = max(row.last_wrong, new["last_wrong"])
            row.save()
    return snapshot(user)


def snapshot(user):
    stats = {}
    for s in WordStat.objects.filter(user=user):
        stats.setdefault(s.lesson_id, {})[s.word_key] = {
            "w": s.w, "wrong": s.wrong, "right": s.right_count, "streak": s.streak, "last": s.last_at, "lastWrong": s.last_wrong,
        }
    return {"lessons": [{
        "id": p.lesson_id, "best": p.best, "quizBest": p.quiz_best, "book": p.book, "bookAt": p.book_at,
        "wipedAt": p.wiped_at, "session": p.session, "stats": stats.get(p.lesson_id, {}),
    } for p in LessonProgress.objects.filter(user=user)]}
