"""Trình chỉnh sửa dữ liệu bài học (trước đây là editor/server.mjs). Chỉ chạy trên máy: SPELLQUEST_EDITOR=1 (mặc định bật khi DJANGO_DEBUG=1).

Đọc và ghi trực tiếp data/lessons/*.json, data/topics.json và ảnh trong data/images/.
Lưu xong mà dữ liệu hợp lệ thì nạp lại vào database, nên trang web trên máy thấy ngay.
"""
import base64
import binascii
import json
import mimetypes
import re
from functools import wraps

from django.conf import settings
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt

from apps.lessons.importer import import_site
from apps.lessons.validation import FILE_RE, load_site

from .jsonfmt import detect_style, format_json

IMG_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*\.(jpe?g|png|webp|gif)$", re.IGNORECASE)
BASE_RE = re.compile(r"^\d+-[a-z0-9-]+$")
LOCAL_HOST = re.compile(r"^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$")
MAX_BODY = 25_000_000
_styles = {}


class Fail(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code = code


def lessons_dir():
    return settings.DATA_DIR / "lessons"


def images_dir():
    return settings.DATA_DIR / "images"


def topics_path():
    return settings.DATA_DIR / "topics.json"


def mtime_ms(path):
    return path.stat().st_mtime_ns / 1e6


def read_json(path):
    src = path.read_text(encoding="utf-8")
    _styles[path] = detect_style(src)
    return json.loads(src), mtime_ms(path)


def write_json(path, data):
    s = _styles.get(path) or {"indent": 2, "width": 100, "eol": True}
    path.write_text(format_json(data, s["indent"], s["width"]) + ("\n" if s["eol"] else ""), encoding="utf-8")
    _styles[path] = s
    return mtime_ms(path)


def lesson_files():
    d = lessons_dir()
    return sorted(p.name for p in d.iterdir() if FILE_RE.match(p.name)) if d.is_dir() else []


def base_of(f):
    return f[: -len(".json")]


def list_images(base):
    d = images_dir() / base
    return sorted(p.name for p in d.iterdir() if IMG_RE.match(p.name)) if d.is_dir() else []


def is_obj(v):
    return isinstance(v, dict)


def editor_only(view):
    """Chỉ nhận yêu cầu tới localhost và từ chính trang này: chặn trang web khác gửi lệnh ghi file vào máy."""

    @wraps(view)
    def inner(request, *args, **kwargs):
        if not settings.EDITOR_ENABLED:
            raise Http404
        try:
            host = request.META.get("HTTP_HOST", "")
            if not LOCAL_HOST.match(host):
                raise Fail(403, "Host không hợp lệ")
            if request.method == "POST":
                origin = request.META.get("HTTP_ORIGIN")
                if origin and origin != "http://" + host:
                    raise Fail(403, "Origin không hợp lệ")
                if not request.META.get("CONTENT_TYPE", "").startswith("application/json"):
                    raise Fail(415, "Cần Content-Type application/json")
            return view(request, *args, **kwargs)
        except Fail as e:
            return JsonResponse({"error": str(e)}, status=e.code)

    return csrf_exempt(inner)


def body(request):
    raw = request.read(MAX_BODY + 1)
    if len(raw) > MAX_BODY:
        raise Fail(413, "Dữ liệu quá lớn")
    try:
        return json.loads(raw.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        raise Fail(400, "JSON gửi lên không hợp lệ")


def send(obj, status=200):
    res = JsonResponse(obj, status=status, json_dumps_params={"ensure_ascii": False})
    res["Cache-Control"] = "no-store"
    return res


def check(draft, file=None):
    """Chỉ giữ lỗi và lưu ý thuộc về file đang sửa."""
    rep = load_site(draft)[3]
    if not file:
        return {"errors": rep["errors"], "warnings": rep["warnings"]}
    pre = file + ": "
    pick = lambda a: [m[len(pre):] for m in a if m.startswith(pre)]
    return {"errors": pick(rep["errors"]), "warnings": pick(rep["warnings"]), "others": len([m for m in rep["errors"] if not m.startswith(pre)])}


def refresh_site(report):
    """Dữ liệu hợp lệ thì nạp ngay vào database cho trang web trên máy."""
    if not report["errors"] and not report.get("others"):
        import_site()


def overview():
    lessons, usage, words = [], {}, []
    for f in lesson_files():
        try:
            l = json.loads((lessons_dir() / f).read_text(encoding="utf-8"))
            lst = l.get("words") if isinstance(l.get("words"), list) else []
            for w in lst:
                if is_obj(w) and w.get("topic"):
                    usage[w["topic"]] = usage.get(w["topic"], 0) + 1
                if is_obj(w) and isinstance(w.get("w"), str) and w["w"]:
                    words.append({"w": w["w"], "l": l.get("id"), "file": f})
            lessons.append({
                "file": f, "id": l.get("id"), "title": l.get("title"), "words": len(lst),
                "quiz": len(l.get("quiz") or []), "exercises": len(l.get("exercises") or []),
                "topics": [t.get("id") for t in (l.get("topics") or []) if is_obj(t)],
            })
        except (ValueError, OSError, AttributeError) as e:
            lessons.append({"file": f, "broken": str(e)})
    try:
        topics = json.loads(topics_path().read_text(encoding="utf-8"))
    except (ValueError, OSError):
        topics = []
    return {"lessons": lessons, "topics": topics, "usage": usage, "words": words}


def sample():
    """Bài mẫu đầy đủ, chỉ để xem trong editor: ghép từ các bài đã có một từ dùng câu gợi ý, một từ dùng ảnh,
    một câu trắc nghiệm, mỗi dạng bài tập một bài (chọn bản ngắn nhất), một quy tắc dò lỗi và vài liên kết."""
    pick, ex = {}, {}
    files = lesson_files()
    real = [f for f in files if not f.endswith("-test.json")]

    def take(key, file, item):
        if key not in pick and item:
            pick[key] = {"file": file, "item": item}

    for f in real or files:
        try:
            d = json.loads((lessons_dir() / f).read_text(encoding="utf-8"))
        except (ValueError, OSError):
            continue
        for e in d.get("exercises") if isinstance(d.get("exercises"), list) else []:
            if not is_obj(e) or not e.get("type"):
                continue
            n = len(json.dumps(e, ensure_ascii=False, separators=(",", ":")))
            if e["type"] not in ex or n < ex[e["type"]]["len"]:
                ex[e["type"]] = {"file": f, "len": n, "item": e}
        words = [w for w in (d.get("words") if isinstance(d.get("words"), list) else []) if is_obj(w)]
        take("word", f, next((w for w in words if w.get("w") and w.get("ipa") and w.get("q") and w.get("def") and w.get("ex")), None)
             or next((w for w in words if w.get("w") and w.get("ipa") and w.get("q") and w.get("ex")), None))
        take("imgWord", f, next((w for w in words if w.get("w") and w.get("img") and w.get("ex")), None))
        take("quiz", f, next((q for q in (d.get("quiz") if isinstance(d.get("quiz"), list) else []) if is_obj(q) and q.get("q") and q.get("why")), None))
        take("lint", f, next((r for r in (d.get("lint") if isinstance(d.get("lint"), list) else []) if is_obj(r) and r.get("pattern")), None))
        links = d.get("links")
        take("links", f, links[:2] if isinstance(links, list) and len(links) >= 2 else None)
    order = [t for t in ("type", "fill", "sentence", "choose", "cross", "free", "gaps") if t in ex]
    lesson = {
        "$schema": "../lesson.schema.json", "id": 99, "title": "Bài mẫu",
        "topics": [{"id": "hobbies", "vi": "Sở thích", "en": "Hobbies"}],
        "words": [pick[k]["item"] for k in ("word", "imgWord") if k in pick],
        "quiz": [pick["quiz"]["item"]] if "quiz" in pick else [],
        "exercises": [ex[t]["item"] for t in order],
        "lint": [pick["lint"]["item"]] if "lint" in pick else [],
        "links": pick["links"]["item"] if "links" in pick else [],
    }

    def src(items):
        return list(dict.fromkeys(p["file"] for p in items if p))

    sources = {
        "words": src([pick.get("word"), pick.get("imgWord")]), "quiz": src([pick.get("quiz")]),
        "exercises": src([ex[t] for t in order]), "lint": src([pick.get("lint")]), "links": src([pick.get("links")]),
    }
    img_base = base_of(pick["imgWord"]["file"]) if "imgWord" in pick else ""
    used = [re.sub(r"^img/", "", str(pick["imgWord"]["item"]["img"]))] if "imgWord" in pick else []
    return {"lesson": lesson, "sources": sources, "base": img_base,
            "images": [f for f in list_images(img_base) if f in used] if img_base else []}


@editor_only
def index(request):
    return render(request, "editor/index.html")


@editor_only
def image(request, base, name):
    if not BASE_RE.match(base) or not IMG_RE.match(name):
        raise Fail(404, "Không thấy")
    path = images_dir() / base / name
    if not path.is_file():
        raise Fail(404, "Không thấy")
    res = FileResponse(path.open("rb"), content_type=mimetypes.guess_type(name)[0] or "application/octet-stream")
    res["Cache-Control"] = "no-store"
    return res


@editor_only
def api_overview(request):
    return send(overview())


@editor_only
def api_sample(request):
    return send(sample())


@editor_only
def api_template(request):
    return send(json.loads((lessons_dir() / "_template.json").read_text(encoding="utf-8")))


@editor_only
def api_lesson(request):
    if request.method == "GET":
        file = request.GET.get("file", "")
        path = lessons_dir() / file
        if not FILE_RE.match(file) or not path.is_file():
            raise Fail(404, "Không thấy file " + file)
        data, mtime = read_json(path)
        return send({"file": file, "data": data, "mtime": mtime, "images": list_images(base_of(file))})
    if request.method != "POST":
        raise Fail(404, "Không có đường dẫn này")
    b = body(request)
    file, data = b.get("file") or "", b.get("data")
    if not FILE_RE.match(file):
        raise Fail(400, "Tên file phải có dạng 06-ten-bai.json (chữ thường, không dấu)")
    if not is_obj(data):
        raise Fail(400, "Nội dung bài phải là một object")
    path = lessons_dir() / file
    if b.get("create"):
        if path.exists():
            raise Fail(409, "File " + file + " đã có, chọn tên khác")
        lid = int(FILE_RE.match(file).group(1))
        dup = next((f for f in lesson_files() if int(FILE_RE.match(f).group(1)) == lid), None)
        if dup:
            raise Fail(409, "Số bài " + str(lid) + " đã dùng cho " + dup)
        _styles[path] = {"indent": 2, "width": 100, "eol": True}
    else:
        if not path.is_file():
            raise Fail(404, "Không thấy file " + file)
        mtime = b.get("mtime")
        if not b.get("force") and mtime and abs(mtime_ms(path) - float(mtime)) > 1:
            raise Fail(409, "File đã bị sửa ở nơi khác sau khi bạn mở. Tải lại hoặc lưu đè.")
        if path not in _styles:
            _styles[path] = detect_style(path.read_text(encoding="utf-8"))
    new_mtime = write_json(path, data)
    report = check({}, file)
    refresh_site(report)
    return send({"ok": True, "mtime": new_mtime, "report": report})


@editor_only
def api_topics(request):
    path = topics_path()
    if request.method == "GET":
        data, mtime = read_json(path)
        return send({"data": data, "mtime": mtime})
    if request.method != "POST":
        raise Fail(404, "Không có đường dẫn này")
    b = body(request)
    if not isinstance(b.get("data"), list):
        raise Fail(400, "topics.json phải là một mảng")
    if not b.get("force") and b.get("mtime") and abs(mtime_ms(path) - float(b["mtime"])) > 1:
        raise Fail(409, "topics.json đã bị sửa ở nơi khác sau khi bạn mở. Tải lại hoặc lưu đè.")
    if path not in _styles:
        _styles[path] = detect_style(path.read_text(encoding="utf-8"))
    mtime = write_json(path, b["data"])
    report = check({})
    refresh_site(report)
    return send({"ok": True, "mtime": mtime, "report": report})


@editor_only
def api_check(request):
    if request.method != "POST":
        raise Fail(404, "Không có đường dẫn này")
    b = body(request)
    if b.get("topics") is not None:
        if not isinstance(b["topics"], list):
            raise Fail(400, "topics phải là mảng")
        return send(check({"topics": b["topics"]}))
    if not FILE_RE.match(b.get("file") or ""):
        raise Fail(400, "Tên file phải có dạng 06-ten-bai.json")
    return send(check({"lessons": {b["file"]: b.get("data")}}, b["file"]))


@editor_only
def api_image(request):
    if request.method != "POST":
        raise Fail(404, "Không có đường dẫn này")
    b = body(request)
    base, name = b.get("base") or "", b.get("name") or ""
    if not BASE_RE.match(base):
        raise Fail(400, "Tên bài không hợp lệ")
    if not IMG_RE.match(name):
        raise Fail(400, "Tên ảnh chỉ dùng chữ thường không dấu, số, dấu gạch, đuôi .jpg .png .webp .gif")
    folder = images_dir() / base
    path = folder / name
    if path.exists() and not b.get("overwrite"):
        raise Fail(409, "Ảnh " + name + " đã có")
    try:
        buf = base64.b64decode(str(b.get("data") or ""), validate=False)
    except (binascii.Error, ValueError):
        buf = b""
    if not buf:
        raise Fail(400, "Ảnh rỗng")
    folder.mkdir(parents=True, exist_ok=True)
    path.write_bytes(buf)
    return send({"ok": True, "img": "img/" + name, "images": list_images(base)})
