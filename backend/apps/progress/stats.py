"""Tổng hợp dữ liệu thống kê học tập theo tuần, tháng và quý từ bảng StudyEvent, WordStat và LessonProgress."""
import calendar
from collections import defaultdict
from datetime import datetime, timedelta, timezone as dt_timezone

from django.utils import timezone

from .models import LessonProgress, StudyEvent, WordStat

MASTER_STREAK = 3
WEEKDAY_LABELS = ("T2", "T3", "T4", "T5", "T6", "T7", "CN")


def _ms(dt):
    return int(dt.timestamp() * 1000)


def _local_dt(ms, tz):
    return datetime.fromtimestamp(ms / 1000.0, tz=dt_timezone.utc).astimezone(tz)


def _shift_month(year, month, delta):
    total = year * 12 + (month - 1) + delta
    y, m0 = divmod(total, 12)
    return y, m0 + 1


def _shift_quarter(year, quarter_idx, delta):
    total = year * 4 + quarter_idx + delta
    y, q0 = divmod(total, 4)
    return y, q0


def _empty_bucket(key, label, full_label, start_ms, end_ms):
    return {
        "key": key,
        "label": label,
        "fullLabel": full_label,
        "startMs": start_ms,
        "endMs": end_ms,
        "writeRight": 0,
        "writeWrong": 0,
        "quizRight": 0,
        "quizWrong": 0,
        "bookRight": 0,
        "bookWrong": 0,
        "total": 0,
    }


def _bump_bucket(b, kind, ok):
    if kind == StudyEvent.KIND_WRITE:
        b["writeRight" if ok else "writeWrong"] += 1
    elif kind == StudyEvent.KIND_QUIZ:
        b["quizRight" if ok else "quizWrong"] += 1
    elif kind == StudyEvent.KIND_BOOK:
        b["bookRight" if ok else "bookWrong"] += 1
    b["total"] += 1


def _summarize_events(events, tz):
    write_right = write_wrong = quiz_right = quiz_wrong = book_right = book_wrong = 0
    review_total = 0
    active_dates = set()
    unique_words = set()
    unique_wrong_words = set()

    for ev in events:
        active_dates.add(_local_dt(ev.occurred_at, tz).date())
        if ev.kind == StudyEvent.KIND_WRITE:
            if ev.ok:
                write_right += 1
            else:
                write_wrong += 1
                if ev.word_key:
                    unique_wrong_words.add((ev.lesson_id, ev.word_key))
            if ev.word_key:
                unique_words.add((ev.lesson_id, ev.word_key))
            if ev.is_review:
                review_total += 1
        elif ev.kind == StudyEvent.KIND_QUIZ:
            if ev.ok:
                quiz_right += 1
            else:
                quiz_wrong += 1
        elif ev.kind == StudyEvent.KIND_BOOK:
            if ev.ok:
                book_right += 1
            else:
                book_wrong += 1

    right_total = write_right + quiz_right + book_right
    wrong_total = write_wrong + quiz_wrong + book_wrong
    total = right_total + wrong_total
    write_total = write_right + write_wrong
    quiz_total = quiz_right + quiz_wrong
    book_total = book_right + book_wrong

    return {
        "totalEvents": total,
        "rightTotal": right_total,
        "wrongTotal": wrong_total,
        "accuracy": round(right_total * 100 / total) if total else None,
        "writeTotal": write_total,
        "writeRight": write_right,
        "writeWrong": write_wrong,
        "writeAccuracy": round(write_right * 100 / write_total) if write_total else None,
        "quizTotal": quiz_total,
        "quizRight": quiz_right,
        "quizWrong": quiz_wrong,
        "bookTotal": book_total,
        "bookRight": book_right,
        "bookWrong": book_wrong,
        "reviewTotal": review_total,
        "activeDays": len(active_dates),
        "uniqueWords": len(unique_words),
        "uniqueWrongWords": len(unique_wrong_words),
    }


def _compute_period_window(period, offset, now_dt):
    day0 = now_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "month":
        y, m = _shift_month(day0.year, day0.month, offset)
        days = calendar.monthrange(y, m)[1]
        start_dt = day0.replace(year=y, month=m, day=1)
        end_dt = start_dt + timedelta(days=days)
        py, pm = _shift_month(y, m, -1)
        pdays = calendar.monthrange(py, pm)[1]
        prev_start = day0.replace(year=py, month=pm, day=1)
        prev_end = start_dt
        label = "Tháng này" if offset == 0 else "Tháng trước" if offset == -1 else f"Tháng {m:02d}/{y}"
        range_text = f"01/{m:02d} – {days:02d}/{m:02d}/{y}"
        prev_label = f"Tháng {pm:02d}/{py}"
        buckets = []
        for d in range(1, days + 1):
            b_start = start_dt + timedelta(days=d - 1)
            b_end = b_start + timedelta(days=1)
            buckets.append(
                _empty_bucket(
                    b_start.strftime("%Y-%m-%d"),
                    f"{d:02d}",
                    b_start.strftime("%d/%m/%Y"),
                    _ms(b_start),
                    _ms(b_end) - 1,
                )
            )
        return {
            "start_dt": start_dt,
            "end_dt": end_dt,
            "prev_start": prev_start,
            "prev_end": prev_end,
            "label": label,
            "range_text": range_text,
            "prev_label": prev_label,
            "total_days": days,
            "prev_days": pdays,
            "buckets": buckets,
            "mode": "day",
        }

    if period == "quarter":
        cur_q = (day0.month - 1) // 3
        y, q0 = _shift_quarter(day0.year, cur_q, offset)
        q_num = q0 + 1
        start_m = q0 * 3 + 1
        start_dt = day0.replace(year=y, month=start_m, day=1)
        ey, eq0 = _shift_quarter(y, q0, 1)
        end_dt = day0.replace(year=ey, month=eq0 * 3 + 1, day=1)
        py, pq0 = _shift_quarter(y, q0, -1)
        prev_start = day0.replace(year=py, month=pq0 * 3 + 1, day=1)
        prev_end = start_dt
        label = f"Quý {q_num}/{y}" + (" (Hiện tại)" if offset == 0 else "")
        range_text = f"Tháng {start_m} – {start_m + 2}/{y}"
        prev_label = f"Quý {pq0 + 1}/{py}"
        buckets = []
        for i in range(3):
            m = start_m + i
            mdays = calendar.monthrange(y, m)[1]
            b_start = day0.replace(year=y, month=m, day=1)
            b_end = b_start + timedelta(days=mdays)
            buckets.append(
                _empty_bucket(
                    f"{y}-{m:02d}",
                    f"Tháng {m}",
                    f"Tháng {m:02d}/{y}",
                    _ms(b_start),
                    _ms(b_end) - 1,
                )
            )
        total_days = (end_dt.date() - start_dt.date()).days
        prev_days = (prev_end.date() - prev_start.date()).days
        return {
            "start_dt": start_dt,
            "end_dt": end_dt,
            "prev_start": prev_start,
            "prev_end": prev_end,
            "label": label,
            "range_text": range_text,
            "prev_label": prev_label,
            "total_days": total_days,
            "prev_days": prev_days,
            "buckets": buckets,
            "mode": "month",
        }

    # Default: week (Thứ 2 -> Chủ nhật)
    monday = day0 - timedelta(days=day0.weekday())
    start_dt = monday + timedelta(weeks=offset)
    end_dt = start_dt + timedelta(days=7)
    prev_start = start_dt - timedelta(days=7)
    prev_end = start_dt
    last_day = end_dt - timedelta(days=1)
    label = "Tuần này" if offset == 0 else "Tuần trước" if offset == -1 else f"Tuần {start_dt.strftime('%d/%m')}"
    range_text = f"{start_dt.strftime('%d/%m')} – {last_day.strftime('%d/%m/%Y')}"
    prev_last = prev_end - timedelta(days=1)
    prev_label = f"{prev_start.strftime('%d/%m')} – {prev_last.strftime('%d/%m')}"
    buckets = []
    for i in range(7):
        b_start = start_dt + timedelta(days=i)
        b_end = b_start + timedelta(days=1)
        buckets.append(
            _empty_bucket(
                b_start.strftime("%Y-%m-%d"),
                WEEKDAY_LABELS[i],
                f"{WEEKDAY_LABELS[i]} · {b_start.strftime('%d/%m/%Y')}",
                _ms(b_start),
                _ms(b_end) - 1,
            )
        )
    return {
        "start_dt": start_dt,
        "end_dt": end_dt,
        "prev_start": prev_start,
        "prev_end": prev_end,
        "label": label,
        "range_text": range_text,
        "prev_label": prev_label,
        "total_days": 7,
        "prev_days": 7,
        "buckets": buckets,
        "mode": "day",
    }


def _build_weekly_subseries(start_dt, end_dt, events):
    weeks = []
    cur = start_dt
    idx = 1
    while cur < end_dt:
        nxt = min(end_dt, cur + timedelta(days=7))
        last = nxt - timedelta(days=1)
        weeks.append(
            _empty_bucket(
                f"W{idx}",
                f"T{idx}",
                f"Tuần {idx} ({cur.strftime('%d/%m')} – {last.strftime('%d/%m')})",
                _ms(cur),
                _ms(nxt) - 1,
            )
        )
        cur = nxt
        idx += 1

    for ev in events:
        t = ev.occurred_at
        for w in weeks:
            if w["startMs"] <= t <= w["endMs"]:
                _bump_bucket(w, ev.kind, ev.ok)
                break
    return weeks


def _build_daily_heatmap(start_dt, end_dt, events, tz):
    days = []
    by_date = defaultdict(lambda: {"total": 0, "right": 0, "wrong": 0})
    for ev in events:
        d_str = _local_dt(ev.occurred_at, tz).strftime("%Y-%m-%d")
        row = by_date[d_str]
        row["total"] += 1
        if ev.ok:
            row["right"] += 1
        else:
            row["wrong"] += 1

    cur = start_dt
    while cur < end_dt:
        d_str = cur.strftime("%Y-%m-%d")
        info = by_date.get(d_str, {"total": 0, "right": 0, "wrong": 0})
        days.append(
            {
                "date": d_str,
                "label": cur.strftime("%d/%m"),
                "weekday": cur.weekday(),
                "total": info["total"],
                "right": info["right"],
                "wrong": info["wrong"],
            }
        )
        cur += timedelta(days=1)
    return days


def _study_streak_days(user, now_dt, tz):
    # Đọc các mốc gần nhất trong 180 ngày để tính chuỗi ngày học liên tục.
    since_dt = now_dt.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=180)
    timestamps = StudyEvent.objects.filter(user=user, occurred_at__gte=_ms(since_dt)).values_list("occurred_at", flat=True)
    days = {_local_dt(ts, tz).date() for ts in timestamps}
    if not days:
        return 0
    today = now_dt.date()
    cursor = today if today in days else (today - timedelta(days=1))
    if cursor not in days:
        return 0
    streak = 0
    while cursor in days:
        streak += 1
        cursor -= timedelta(days=1)
    return streak


def _build_yearly_stats(user, now_dt, tz, selected_year=None):
    current_year = now_dt.year
    earliest_ts = (
        StudyEvent.objects.filter(user=user)
        .order_by("occurred_at")
        .values_list("occurred_at", flat=True)
        .first()
    )
    earliest_year = _local_dt(earliest_ts, tz).year if earliest_ts else current_year
    min_year = max(current_year - 9, min(earliest_year, current_year - 1))
    available_years = list(range(current_year, min_year - 1, -1))

    try:
        year = int(selected_year) if selected_year is not None else current_year
    except (TypeError, ValueError):
        year = current_year
    if year < min_year or year > current_year:
        year = current_year

    y_start = now_dt.replace(year=year, month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    y_end = now_dt.replace(year=year + 1, month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    year_events = list(
        StudyEvent.objects.filter(
            user=user,
            occurred_at__gte=_ms(y_start),
            occurred_at__lte=_ms(y_end) - 1,
        ).order_by("occurred_at", "id")
    )
    return {
        "year": year,
        "availableYears": available_years,
        "summary": _summarize_events(year_events, tz),
        "days": _build_daily_heatmap(y_start, y_end, year_events, tz),
    }


def build_dashboard_stats(user, period="week", offset=0, year=None):
    if period not in ("week", "month", "quarter"):
        period = "week"
    try:
        offset = max(-52, min(0, int(offset)))
    except (TypeError, ValueError):
        offset = 0

    tz = timezone.get_current_timezone()
    now_dt = timezone.localtime(timezone.now(), tz)
    win = _compute_period_window(period, offset, now_dt)
    start_ms = _ms(win["start_dt"])
    end_ms = _ms(win["end_dt"]) - 1
    prev_start_ms = _ms(win["prev_start"])
    prev_end_ms = _ms(win["prev_end"]) - 1

    rows = list(
        StudyEvent.objects.filter(
            user=user,
            occurred_at__gte=prev_start_ms,
            occurred_at__lte=end_ms,
        ).order_by("occurred_at", "id")
    )
    cur_events = [e for e in rows if start_ms <= e.occurred_at <= end_ms]
    prev_events = [e for e in rows if prev_start_ms <= e.occurred_at <= prev_end_ms]

    buckets = win["buckets"]
    if win["mode"] == "day":
        by_key = {b["key"]: b for b in buckets}
        for ev in cur_events:
            k = _local_dt(ev.occurred_at, tz).strftime("%Y-%m-%d")
            if k in by_key:
                _bump_bucket(by_key[k], ev.kind, ev.ok)
    else:
        by_key = {b["key"]: b for b in buckets}
        for ev in cur_events:
            k = _local_dt(ev.occurred_at, tz).strftime("%Y-%m")
            if k in by_key:
                _bump_bucket(by_key[k], ev.kind, ev.ok)

    summary = _summarize_events(cur_events, tz)
    prev_summary = _summarize_events(prev_events, tz)
    summary["periodDays"] = win["total_days"]
    summary["streakDays"] = _study_streak_days(user, now_dt, tz)

    # Trạng thái từ sai tích luỹ từ bảng WordStat
    word_stats = list(WordStat.objects.filter(user=user))
    ws_by_key = {(ws.lesson_id, ws.word_key): ws for ws in word_stats}
    need_review_rows = [ws for ws in word_stats if ws.wrong > 0 and ws.streak < MASTER_STREAK]
    mastered_rows = [ws for ws in word_stats if ws.wrong > 0 and ws.streak >= MASTER_STREAK]
    summary["needReviewCount"] = len(need_review_rows)
    summary["masteredCount"] = len(mastered_rows)
    summary["totalTrackedWrongWords"] = len(need_review_rows) + len(mastered_rows)

    # Top từ sai trong kỳ
    wrong_period_map = {}
    word_right_period = defaultdict(int)
    for ev in cur_events:
        if ev.kind == StudyEvent.KIND_WRITE and ev.word_key:
            key = (ev.lesson_id, ev.word_key)
            if ev.ok:
                word_right_period[key] += 1
            else:
                item = wrong_period_map.get(key)
                if item is None:
                    item = {
                        "lessonId": ev.lesson_id,
                        "wordKey": ev.word_key,
                        "w": ev.w or ev.word_key,
                        "wrongCount": 0,
                        "lastWrongAt": ev.occurred_at,
                    }
                    wrong_period_map[key] = item
                item["wrongCount"] += 1
                if ev.occurred_at > item["lastWrongAt"]:
                    item["lastWrongAt"] = ev.occurred_at
                    if ev.w:
                        item["w"] = ev.w

    top_wrong_period = []
    for key, item in wrong_period_map.items():
        ws = ws_by_key.get(key)
        item["rightCount"] = word_right_period.get(key, 0)
        item["currentStreak"] = ws.streak if ws else 0
        item["needReview"] = (ws.streak < MASTER_STREAK) if ws else True
        top_wrong_period.append(item)
    top_wrong_period.sort(key=lambda x: (-x["wrongCount"], -x["lastWrongAt"]))

    all_wrong_words = [
        {
            "lessonId": ws.lesson_id,
            "wordKey": ws.word_key,
            "w": ws.w,
            "wrongCount": ws.wrong,
            "rightCount": ws.right_count,
            "streak": ws.streak,
            "needReview": ws.streak < MASTER_STREAK,
            "lastAt": ws.last_at,
            "lastWrongAt": ws.last_wrong,
        }
        for ws in word_stats
        if ws.wrong > 0
    ]
    all_wrong_words.sort(key=lambda x: (0 if x["needReview"] else 1, -x["wrongCount"], -x["lastWrongAt"]))

    # Thống kê theo bài học
    lesson_period = defaultdict(
        lambda: {"writeRight": 0, "writeWrong": 0, "quizRight": 0, "quizWrong": 0, "bookRight": 0, "bookWrong": 0, "total": 0}
    )
    for ev in cur_events:
        _bump_bucket(lesson_period[ev.lesson_id], ev.kind, ev.ok)

    lesson_need = defaultdict(int)
    for ws in need_review_rows:
        lesson_need[ws.lesson_id] += 1

    lesson_progress = {
        lp.lesson_id: {
            "best": lp.best,
            "quizBest": lp.quiz_best,
            "bookDone": sum(1 for v in (lp.book or {}).get("res", {}).values() if v is True)
            if isinstance(lp.book, dict)
            else 0,
        }
        for lp in LessonProgress.objects.filter(user=user)
    }

    all_lids = sorted(set(lesson_period.keys()) | set(lesson_progress.keys()) | set(lesson_need.keys()))
    lesson_breakdown = [
        {
            "lessonId": lid,
            **lesson_period[lid],
            "needReview": lesson_need.get(lid, 0),
            **lesson_progress.get(lid, {"best": 0, "quizBest": 0, "bookDone": 0}),
        }
        for lid in all_lids
    ]

    recent_events = [
        {
            "id": ev.event_id,
            "lessonId": ev.lesson_id,
            "kind": ev.kind,
            "wordKey": ev.word_key,
            "w": ev.w,
            "ok": ev.ok,
            "isReview": ev.is_review,
            "at": ev.occurred_at,
        }
        for ev in reversed(cur_events[-30:])
    ]

    legacy_wrong_in_period = sum(
        1 for ws in word_stats if ws.wrong > 0 and start_ms <= ws.last_wrong <= end_ms
    )

    out = {
        "source": "database",
        "period": {
            "type": period,
            "offset": offset,
            "label": win["label"],
            "rangeText": win["range_text"],
            "prevLabel": win["prev_label"],
            "startMs": start_ms,
            "endMs": end_ms,
        },
        "summary": summary,
        "prevSummary": prev_summary,
        "series": buckets,
        "heatmap": _build_daily_heatmap(win["start_dt"], win["end_dt"], cur_events, tz),
        "topWrongWords": top_wrong_period[:50],
        "allWrongWords": all_wrong_words[:200],
        "lessonBreakdown": lesson_breakdown,
        "recentEvents": recent_events,
        "hasAnyEvents": StudyEvent.objects.filter(user=user).exists(),
        "legacyWrongInPeriod": legacy_wrong_in_period,
        "yearly": _build_yearly_stats(user, now_dt, tz, selected_year=year),
    }
    if period == "quarter":
        out["weeklySeries"] = _build_weekly_subseries(win["start_dt"], win["end_dt"], cur_events)
    return out
