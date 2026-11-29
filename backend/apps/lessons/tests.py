import json
import shutil
import tempfile
from pathlib import Path

from django.conf import settings
from django.test import TestCase, override_settings

from .importer import import_site
from .models import Lesson, Topic, Word
from .validation import load_site


class ImportAndPagesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        rep = import_site()
        assert not rep["errors"], rep["errors"]

    def test_real_data_is_valid_and_imported(self):
        self.assertEqual(Lesson.objects.count(), len([p for p in (settings.DATA_DIR / "lessons").glob("[0-9]*.json")]))
        self.assertTrue(Word.objects.exists())
        self.assertTrue(all("c" in t.data for t in Topic.objects.all() if Word.objects.filter(topic=t.id).exists()))

    def test_reimport_without_change_writes_nothing(self):
        self.assertEqual(import_site()["changed"], 0)

    def test_pages_render_with_embedded_data(self):
        lesson = Lesson.objects.first()
        for url, script_id in (("/", "lessonIndex"), (f"/lessons/{lesson.id}/", "lesson-data"), ("/map/", "map-data")):
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            html = r.content.decode()
            self.assertIn(f'id="{script_id}"', html)
            self.assertIn('id="sq-sync-config"', html)
            self.assertIn("csrftoken", r.cookies)
        data = self.client.get(f"/lessons/{lesson.id}/").context["data"]
        self.assertEqual(data["id"], lesson.id)
        self.assertNotIn("topic", data["words"][0])
        self.assertEqual(self.client.get("/lessons/9999/").status_code, 404)

    def test_lesson_image_served_and_traversal_blocked(self):
        with_img = next(l for l in Lesson.objects.all() if any(w.get("img") for w in l.words))
        name = next(w["img"] for w in with_img.words if w.get("img")).split("/", 1)[1]
        r = self.client.get(f"/lessons/{with_img.id}/img/{name}")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.client.get(f"/lessons/{with_img.id}/img/..%2F..%2Ftopics.json").status_code, 404)

    def test_healthz(self):
        self.assertEqual(self.client.get("/healthz/").json()["ok"], True)


class InvalidDataTests(TestCase):
    def test_errors_block_import_and_keep_old_content(self):
        import_site()
        before = Lesson.objects.count()
        tmp = Path(tempfile.mkdtemp())
        try:
            shutil.copytree(settings.DATA_DIR, tmp / "data")
            (tmp / "data" / "lessons" / "77-broken.json").write_text(json.dumps({"id": 78, "title": "", "words": []}))
            rep = import_site(data_dir=tmp / "data")
            self.assertTrue(any(e.startswith("77-broken.json: ") for e in rep["errors"]))
            self.assertEqual(Lesson.objects.count(), before)
            errs = load_site(data_dir=tmp / "data")[3]["errors"]
            self.assertIn('77-broken.json: "id" là 78 nhưng tên file bắt đầu bằng 77', errs)
        finally:
            shutil.rmtree(tmp)
