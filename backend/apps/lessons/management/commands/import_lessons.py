import sys

from django.core.management.base import BaseCommand

from apps.lessons.importer import import_site
from apps.lessons.validation import load_site


class Command(BaseCommand):
    help = "Kiểm tra data/ rồi nạp bài học vào database. --check: chỉ kiểm tra, không ghi."

    def add_arguments(self, parser):
        parser.add_argument("--check", action="store_true", help="chỉ kiểm tra dữ liệu")
        parser.add_argument("--data", help="thư mục data khác (mặc định settings.DATA_DIR)")

    def handle(self, *args, **opts):
        rep = load_site(data_dir=opts["data"])[3] if opts["check"] else import_site(data_dir=opts["data"])
        for w in rep["warnings"]:
            self.stderr.write("Lưu ý: " + w)
        for e in rep["errors"]:
            self.stderr.write(self.style.ERROR("LỖI: " + e))
        if rep["errors"]:
            self.stderr.write(f"\nChưa nạp vì có {len(rep['errors'])} lỗi. Database giữ nguyên bản cũ.")
            sys.exit(1)
        self.stdout.write(self.style.SUCCESS("Đã nạp: " + rep["summary"] if "summary" in rep else "Dữ liệu hợp lệ."))
