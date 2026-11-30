"""Kiểm tra data/lessons/*.json và data/topics.json (trước đây là scripts/build.mjs).

load_site() trả về (lessons, topics, first_seen, rep); rep = {"errors": [...], "warnings": [...]}.
Câu báo lỗi giữ đúng như bản cũ để trình chỉnh sửa và GitHub Actions hiển thị giống trước.
"""
import copy
import json
import math
import re
from pathlib import Path

from django.conf import settings

FILE_RE = re.compile(r"^(\d+)-[a-z0-9-]+\.json$")
WORD_RE = re.compile(r"^[A-Za-z' -]+$")
IMG_RE = re.compile(r"^img/([^/]+)$")
EX_REQUIRED = {
    "type": ["items"], "choose": ["items", "choices"], "gaps": ["items"], "cross": ["items", "rows", "cols"],
    "fill": ["parts"], "sentence": ["items"], "free": [],
}
# Cờ của biểu thức JavaScript (dùng ở trình duyệt) đổi sang cờ Python để kiểm tra cú pháp.
# Các trường câu gợi ý dạng chữ; trò chơi bốc ngẫu nhiên một dạng mỗi lần (ex có ___ cũng là một dạng: ngữ cảnh).
CUE_FIELDS = ("def", "sit", "vdef", "q")
NEW_CUES = ("def", "sit", "vdef")
JS_FLAGS = {"i": re.IGNORECASE, "m": re.MULTILINE, "s": re.DOTALL, "u": 0, "g": 0, "y": 0, "d": 0}


def text(v):
    return isinstance(v, str) and v.strip() != ""


def is_int(v):
    return not isinstance(v, bool) and (isinstance(v, int) or (isinstance(v, float) and v.is_integer()))


def js_str(v):
    """Giống String(v) của JavaScript cho các giá trị hay gặp, để câu báo lỗi giống bản cũ."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        if math.isnan(v):
            return "NaN"
        if v.is_integer():
            return str(int(v))
    if isinstance(v, (list, dict)):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def word_key(w, fallback=""):
    k = re.sub(r"^-+|-+$", "", re.sub(r"[^a-z0-9]+", "-", js_str(w).lower()))
    return k or fallback


def obj(v):
    return v if isinstance(v, dict) else {}


def arr(v):
    return v if isinstance(v, list) else []


def collect_images(node, out):
    if isinstance(node, list):
        for x in node:
            collect_images(x, out)
    elif isinstance(node, dict):
        for k, v in node.items():
            if k == "img" and isinstance(v, str):
                out.append(v)
            else:
                collect_images(v, out)
    return out


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else math.nan


def check_crossword(ex, err):
    grid = {}
    rows, cols = _num(ex.get("rows")), _num(ex.get("cols"))
    for it in arr(ex.get("items")):
        it = obj(it)
        word = js_str(it.get("a") or "").lower()
        for i, ch in enumerate(word):
            r = _num(it.get("r")) + (i if it.get("dir") == "d" else 0)
            c = _num(it.get("c")) + (i if it.get("dir") == "a" else 0)
            cell = (js_str(r), js_str(c))
            if r >= rows or c >= cols:
                err("bài " + js_str(ex.get("id")) + ': từ "' + word + '" vượt ra ngoài ô chữ')
            if cell in grid and grid[cell] != ch:
                err("bài " + js_str(ex.get("id")) + ': từ "' + word + '" giao sai chữ tại hàng ' + js_str(r) + ", cột " + js_str(c))
            grid[cell] = ch


def check_lesson(l, name, base, rep, data_dir):
    def err(m):
        rep["errors"].append(name + ": " + m)

    prefix = int(FILE_RE.match(name).group(1))
    lid = l.get("id")
    if not is_int(lid) or lid < 1:
        err('"id" phải là số nguyên dương')
    elif int(lid) != prefix:
        err('"id" là ' + js_str(lid) + " nhưng tên file bắt đầu bằng " + str(prefix))
    if not text(l.get("title")):
        err('thiếu "title"')
    for k in ("topics", "quiz", "exercises", "lint", "links"):
        if k in l and not isinstance(l[k], list):
            err('"' + k + '" phải là mảng')
    words = l.get("words")
    if not isinstance(words, list) or not words:
        err('"words" phải có ít nhất một từ')
        return

    seen = set()
    for i, w in enumerate(words):
        w = obj(w)
        at = "từ #" + str(i + 1) + (" (" + w["w"] + ")" if text(w.get("w")) else "")
        for k in ("w", "vi", "t", "topic"):
            if not text(w.get(k)):
                err(at + ': thiếu "' + k + '"')
        if not any(text(w.get(c)) for c in CUE_FIELDS) and not text(w.get("img")):
            err(at + ': cần ít nhất một câu gợi ý ("def", "sit", "vdef" hoặc "q") hoặc ảnh "img"')
        if not text(w.get("w")):
            continue
        if not WORD_RE.match(w["w"]):
            err(at + ": đáp án chỉ được chứa chữ cái, dấu cách, dấu gạch nối, dấu nháy đơn")
        k = word_key(w["w"])
        if k in seen:
            err(at + ": từ bị lặp trong bài")
        seen.add(k)
        if not text(w.get("ipa")):
            rep["warnings"].append(name + ": " + at + ' chưa có phiên âm "ipa"')
        if not text(w.get("ex")):
            rep["warnings"].append(name + ": " + at + ' chưa có câu ví dụ "ex"')
        missing = [c for c in NEW_CUES if not text(w.get(c))]
        if missing:
            rep["warnings"].append(name + ": " + at + " chưa có câu gợi ý " + ", ".join('"' + c + '"' for c in missing))
        leak = re.compile(r"(?<![A-Za-z])" + re.escape(w["w"]) + r"(?![A-Za-z])", re.IGNORECASE)
        for c in CUE_FIELDS:
            if text(w.get(c)) and leak.search(w[c]):
                rep["warnings"].append(name + ": " + at + ' câu gợi ý "' + c + '" chứa luôn đáp án')

    for i, q in enumerate(arr(l.get("quiz"))):
        q = obj(q)
        for k in ("q", "why", "rule"):
            if not text(q.get(k)):
                err("câu trắc nghiệm #" + str(i + 1) + ': thiếu "' + k + '"')
        if not isinstance(q.get("o"), list) or len(q["o"]) < 2:
            err("câu trắc nghiệm #" + str(i + 1) + ': "o" cần ít nhất 2 đáp án, đáp án đúng đặt đầu tiên')

    for i, ex in enumerate(arr(l.get("exercises"))):
        ex = obj(ex)
        at = "bài tập #" + str(i + 1) + (" (" + js_str(ex["id"]) + ")" if ex.get("id") else "")
        if not text(ex.get("id")):
            err(at + ': thiếu "id"')
        if ex.get("type") not in EX_REQUIRED:
            err(at + ': "type" không hợp lệ, chọn một trong: ' + ", ".join(EX_REQUIRED))
            continue
        missing = [k for k in EX_REQUIRED[ex["type"]] if k not in ex]
        for k in missing:
            err(at + ': thiếu "' + k + '"')
        if ex["type"] == "cross" and not missing:
            check_crossword(ex, err)

    for i, r in enumerate(arr(l.get("lint"))):
        r = obj(r)
        if not text(r.get("message")):
            err("lint #" + str(i + 1) + ': thiếu "message"')
        flags, bad = 0, ""
        for f in js_str(r.get("flags") or ""):
            if f not in JS_FLAGS:
                bad = "cờ không hợp lệ " + f
            else:
                flags |= JS_FLAGS[f]
        try:
            if bad:
                raise re.error(bad)
            re.compile(js_str(r.get("pattern")), flags)
        except re.error as e:
            err("lint #" + str(i + 1) + ": biểu thức sai (" + str(e) + ")")

    for img in dict.fromkeys(collect_images([l.get("words"), l.get("exercises")], [])):
        m = IMG_RE.match(img)
        if not m:
            err('ảnh "' + img + '" phải có dạng img/ten-anh.jpg')
        elif not (data_dir / "images" / base / m.group(1)).is_file():
            err("không thấy ảnh data/images/" + base + "/" + m.group(1))


def load_site(draft=None, data_dir=None):
    """draft (không bắt buộc): {"lessons": {"06-ten-bai.json": {...}}, "topics": [...]} để kiểm tra bản nháp chưa lưu."""
    draft = draft or {}
    data_dir = Path(data_dir or settings.DATA_DIR)
    rep = {"errors": [], "warnings": []}
    lesson_dir = data_dir / "lessons"
    drafts = draft.get("lessons") or {}
    names = sorted(set([p.name for p in lesson_dir.iterdir()] if lesson_dir.is_dir() else []) | set(drafts))
    lessons = []
    for name in names:
        if not name.endswith(".json") or name.startswith("_"):
            continue
        if not FILE_RE.match(name):
            rep["errors"].append(name + ": tên file phải có dạng 06-ten-bai.json (chữ thường, không dấu)")
            continue
        try:
            lesson = drafts[name] if name in drafts else json.loads((lesson_dir / name).read_text(encoding="utf-8"))
        except (ValueError, OSError) as e:
            rep["errors"].append(name + ": JSON sai cú pháp (" + str(e) + ")")
            continue
        if not isinstance(lesson, dict):
            rep["errors"].append(name + ": nội dung phải là một object JSON")
            continue
        base = name[: -len(".json")]
        check_lesson(lesson, name, base, rep, data_dir)
        lessons.append({
            **lesson, "base": base, "file": name,
            "words": arr(lesson.get("words")), "topics": arr(lesson.get("topics")), "quiz": arr(lesson.get("quiz")),
            "exercises": arr(lesson.get("exercises")), "lint": arr(lesson.get("lint")), "links": arr(lesson.get("links")),
        })
    lessons.sort(key=lambda l: l["id"] if is_int(l.get("id")) else math.inf)
    for i in range(1, len(lessons)):
        if lessons[i].get("id") == lessons[i - 1].get("id"):
            rep["errors"].append(lessons[i]["file"] + ": trùng id " + js_str(lessons[i]["id"]) + " với " + lessons[i - 1]["file"])

    if draft.get("topics") is not None:
        topics = copy.deepcopy(draft["topics"])
    else:
        try:
            topics = json.loads((data_dir / "topics.json").read_text(encoding="utf-8"))
        except (ValueError, OSError) as e:
            rep["errors"].append("topics.json: không đọc được (" + str(e) + ")")
            topics = []
    topics = [t for t in arr(topics)]
    topic_ids = {obj(t).get("id") for t in topics}
    for l in lessons:
        for t in l["topics"]:
            t = obj(t)
            if not text(t.get("id")) or not text(t.get("vi")):
                rep["errors"].append(l["file"] + ': chủ đề mới cần "id" và "vi"')
                continue
            if t["id"] in topic_ids:
                rep["errors"].append(l["file"] + ': chủ đề "' + t["id"] + '" đã tồn tại, chỉ cần dùng lại id này')
                continue
            topic_ids.add(t["id"])
            topics.append(t)

    first_seen = {}
    for l in lessons:
        for w in l["words"]:
            w = obj(w)
            if not text(w.get("w")):
                continue
            if w.get("topic") not in topic_ids:
                rep["errors"].append(l["file"] + ': từ "' + w["w"] + '" dùng chủ đề "' + js_str(w.get("topic")) + '" chưa có. Khai báo trong "topics" của bài')
            k = w["w"].lower()
            if k in first_seen:
                rep["warnings"].append(l["file"] + ': từ "' + w["w"] + '" đã có ở bài ' + js_str(first_seen[k]) + ", bản đồ 3D giữ bản của bài đó")
            else:
                first_seen[k] = l.get("id")
    for l in lessons:
        for pair in l["links"]:
            if not isinstance(pair, list) or len(pair) != 2:
                rep["errors"].append(l["file"] + ': mỗi liên kết phải là cặp ["từ 1", "từ 2"]')
                continue
            for w in pair:
                if js_str(w).lower() not in first_seen:
                    rep["errors"].append(l["file"] + ': liên kết tới từ "' + js_str(w) + '" chưa có trong bài nào')
    return lessons, topics, first_seen, rep
