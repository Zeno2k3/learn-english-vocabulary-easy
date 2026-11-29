class LocalOnlyRouter:
    """Mọi model đọc/ghi ở database "default". Alias "supabase" (chỉ có khi chạy trên máy) không bao giờ bị migrate."""

    def db_for_read(self, model, **hints):
        return "default"

    def db_for_write(self, model, **hints):
        return "default"

    def allow_migrate(self, db, app_label, **hints):
        return db == "default"
