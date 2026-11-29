"""Bật Row Level Security cho mọi bảng của Django khi database là Postgres (ví dụ Supabase Cloud).

Supabase mở schema public ra ngoài qua Data API (REST/GraphQL) cho ai có khoá anon, mà khoá đó từng nằm
trong mã trang web cũ. Bảng không bật RLS thì ai có khoá cũng đọc được auth_user (mã băm mật khẩu),
django_session (phiên đăng nhập) và tiến độ học. Bật RLS và không tạo policy nào thì Data API không đọc
hay ghi được gì. Django vẫn dùng bình thường vì nó kết nối bằng role sở hữu bảng (postgres), mà role sở
hữu bảng thì không bị RLS chặn.
"""
from django.db import connections


def enable_rls(using="default", **kwargs):
    connection = connections[using]
    if connection.vendor != "postgresql":
        return []
    tables = set(connection.introspection.django_table_names(only_existing=True, include_views=False))
    # Bảng ghi lịch sử migration không thuộc model nào nên phải thêm riêng.
    tables |= {"django_migrations"} & set(connection.introspection.table_names())
    tables = sorted(tables)
    with connection.cursor() as cursor:
        for table in tables:
            cursor.execute(f"ALTER TABLE {connection.ops.quote_name(table)} ENABLE ROW LEVEL SECURITY")
    return tables
