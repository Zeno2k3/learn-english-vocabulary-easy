"""Nạp data/ vào database. Chỉ ghi khi toàn bộ dữ liệu hợp lệ; bài không đổi nội dung thì bỏ qua."""
import hashlib
import json
from pathlib import Path

from django.conf import settings
from django.db import transaction

from .layout import layout_topics
from .models import Lesson, Topic, Word
from .validation import load_site, word_key

CONTENT_KEYS_SKIP = ("base", "file")


def map_words(lessons):
    """Các từ trên bản đồ 3D: mỗi từ lấy bản ở bài xuất hiện đầu tiên."""
    seen, out = set(), []
    for l in lessons:
        for w in l["words"]:
            k = str(w["w"]).lower()
            if k in seen:
                continue
            seen.add(k)
            ex = str(w.get("ex") or "").replace("[[", "").replace("]]", "")
            out.append({"w": w["w"], "vi": w["vi"], "t": w["t"], "l": l["id"], "topic": w["topic"], "ex": ex})
    return out


def import_site(data_dir=None):
    lessons, topics, first_seen, rep = load_site(data_dir=data_dir)
    if rep["errors"]:
        return rep
    words = map_words(lessons)
    links = [pair for l in lessons for pair in l["links"]]
    pos = layout_topics(topics, words, links)

    with transaction.atomic():
        keep_topics = []
        for position, t in enumerate(topics):
            data = {k: v for k, v in t.items() if k not in ("c", "color")}
            if t["id"] in pos:
                data["c"] = pos[t["id"]]["c"]
                data["color"] = pos[t["id"]]["color"]
            Topic.objects.update_or_create(
                id=t["id"], defaults={"vi": t.get("vi", ""), "en": t.get("en", "") or "", "position": position, "data": data}
            )
            keep_topics.append(t["id"])
        Topic.objects.exclude(id__in=keep_topics).delete()

        changed = 0
        keep_lessons = []
        for l in lessons:
            content = {k: v for k, v in l.items() if k not in CONTENT_KEYS_SKIP}
            digest = hashlib.sha256(json.dumps(content, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
            keep_lessons.append(l["id"])
            cur = Lesson.objects.filter(id=l["id"]).first()
            if cur and cur.content_hash == digest and cur.base == l["base"]:
                continue
            lesson, _ = Lesson.objects.update_or_create(
                id=l["id"], defaults={"title": l["title"], "base": l["base"], "content": content, "content_hash": digest}
            )
            lesson.word_rows.all().delete()
            Word.objects.bulk_create([
                Word(lesson=lesson, word_key=word_key(w["w"], "x"), w=w["w"], vi=w["vi"], t=w["t"], topic=w["topic"],
                     ipa=w.get("ipa") or "", position=i, data=w)
                for i, w in enumerate(l["words"])
            ])
            changed += 1
        removed, _ = Lesson.objects.exclude(id__in=keep_lessons).delete()

    rep["summary"] = (
        f"{len(lessons)} bài (cập nhật {changed}), {len(words)} từ trên bản đồ 3D, {len(topics)} chủ đề"
    )
    rep["changed"] = changed
    return rep


# ---------- tự nạp lại khi chạy trên máy (DEBUG) ----------
_last_signature = None


def data_signature(data_dir=None):
    root = Path(data_dir or settings.DATA_DIR)
    parts = []
    for sub in ("lessons", "images"):
        d = root / sub
        if d.is_dir():
            for p in sorted(d.rglob("*")):
                if p.is_file():
                    st = p.stat()
                    parts.append(f"{p.relative_to(root)}:{st.st_mtime_ns}:{st.st_size}")
    t = root / "topics.json"
    if t.is_file():
        parts.append(f"topics:{t.stat().st_mtime_ns}")
    return hashlib.sha1("\n".join(parts).encode()).hexdigest()


def ensure_fresh():
    """Gọi ở đầu mỗi trang khi settings.AUTO_IMPORT bật: data/ đổi thì nạp lại (lỗi thì giữ bản cũ và in ra)."""
    global _last_signature
    if not settings.AUTO_IMPORT:
        return
    sig = data_signature()
    if sig == _last_signature:
        return
    rep = import_site()
    for e in rep["errors"]:
        print("LỖI: " + e)
    if not rep["errors"]:
        print("Đã nạp lại: " + rep["summary"])
    _last_signature = sig
