import json
import shutil
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import TestCase, override_settings

from apps.lessons.models import Lesson

from .jsonfmt import detect_style, format_json


class FormatTests(TestCase):
    def test_existing_files_round_trip_byte_for_byte(self):
        for p in sorted((settings.DATA_DIR / "lessons").glob("*.json")) + [settings.DATA_DIR / "topics.json"]:
            src = p.read_text(encoding="utf-8")
            s = detect_style(src)
            out = format_json(json.loads(src), s["indent"], s["width"]) + ("\n" if s["eol"] else "")
            self.assertEqual(out, src, p.name)


class EditorTests(TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copytree(settings.DATA_DIR, self.tmp / "data")
        self.override = override_settings(DATA_DIR=self.tmp / "data", EDITOR_ENABLED=True)
        self.override.enable()

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.tmp)

    def post(self, path, data, **kw):
        return self.client.post(path, json.dumps(data), content_type="application/json", HTTP_HOST="localhost:8000", **kw)

    def test_disabled_by_default_in_production(self):
        with override_settings(EDITOR_ENABLED=False):
            self.assertEqual(self.client.get("/editor/", HTTP_HOST="localhost").status_code, 404)

    def test_rejects_foreign_host_and_origin(self):
        with override_settings(ALLOWED_HOSTS=["*"]):
            r = self.client.get("/editor/api/overview", HTTP_HOST="evil.example")
            self.assertEqual(r.status_code, 403)
            self.assertEqual(r.json()["error"], "Host không hợp lệ")
        r = self.post("/editor/api/check", {"file": "02-x.json", "data": {}}, HTTP_ORIGIN="http://evil.example")
        self.assertEqual(r.status_code, 403)

    def test_open_edit_save_reimports(self):
        ov = self.client.get("/editor/api/overview", HTTP_HOST="localhost:8000").json()
        f = ov["lessons"][0]["file"]
        doc = self.client.get("/editor/api/lesson?file=" + f, HTTP_HOST="localhost:8000").json()
        doc["data"]["title"] = "Tên mới"
        r = self.post("/editor/api/lesson", {"file": f, "data": doc["data"], "mtime": doc["mtime"]})
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(r.json()["report"]["errors"], [])
        self.assertEqual(json.loads((self.tmp / "data" / "lessons" / f).read_text())["title"], "Tên mới")
        self.assertEqual(Lesson.objects.get(id=doc["data"]["id"]).title, "Tên mới")
        stale = self.post("/editor/api/lesson", {"file": f, "data": doc["data"], "mtime": doc["mtime"] - 10_000})
        self.assertEqual(stale.status_code, 409)

    def test_check_and_sample_and_image(self):
        r = self.post("/editor/api/check", {"file": "02-birth-marriage-death.json", "data": {"id": 3, "title": "x", "words": []}})
        self.assertIn('"words" phải có ít nhất một từ', r.json()["errors"])
        self.assertIn("lesson", self.client.get("/editor/api/sample", HTTP_HOST="localhost:8000").json())
        r = self.post("/editor/api/image", {"base": "02-birth-marriage-death", "name": "new.png", "data": "iVBORw0KGgo="})
        self.assertEqual(r.status_code, 200)
        self.assertTrue((self.tmp / "data" / "images" / "02-birth-marriage-death" / "new.png").is_file())
        self.assertEqual(self.post("/editor/api/image", {"base": "../x", "name": "a.png", "data": "AA=="}).status_code, 400)
