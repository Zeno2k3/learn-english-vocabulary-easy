from django.apps import AppConfig
from django.db.models.signals import post_migrate


def _enable_rls_after_migrate(sender, using="default", **kwargs):
    from .rls import enable_rls

    enable_rls(using)


class ProgressConfig(AppConfig):
    name = "apps.progress"
    label = "progress"
    verbose_name = "Tiến độ học"

    def ready(self):
        # Chạy sau mỗi lần migrate (kể cả lúc container khởi động). Django gửi post_migrate một lần
        # cho mỗi app sau khi đã chạy xong mọi migration, nên chỉ nghe tín hiệu của app này.
        post_migrate.connect(_enable_rls_after_migrate, sender=self, dispatch_uid="spellquest-enable-rls")
