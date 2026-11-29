"""Ghi JSON giống cách các file đang viết (mảng ngắn chỉ gồm chữ/số nằm trên một dòng), để lưu từ trình chỉnh sửa không làm xáo trộn cả file trên git."""
import json


def _len16(s):
    """Độ dài theo đơn vị UTF-16, giống String.length của JavaScript (bản Node trước đây)."""
    return len(s.encode("utf-16-le")) // 2


def _dump(v):
    return json.dumps(v, ensure_ascii=False)


def format_json(value, indent, width):
    if not width:
        return json.dumps(value, ensure_ascii=False, indent=indent)
    pad = " " * indent

    def prim(v):
        return not isinstance(v, (dict, list))

    def go(v, cur, key_len):
        if prim(v):
            return _dump(v)
        inner = cur + pad
        if isinstance(v, list):
            if not v:
                return "[]"
            if all(prim(x) for x in v):
                one = "[" + ", ".join(_dump(x) for x in v) + "]"
                if _len16(cur) + key_len + _len16(one) <= width:
                    return one
            return "[\n" + ",\n".join(inner + go(x, inner, 0) for x in v) + "\n" + cur + "]"
        if not v:
            return "{}"
        parts = []
        for k, x in v.items():
            kk = _dump(k) + ": "
            parts.append(inner + kk + go(x, inner, _len16(kk)))
        return "{\n" + ",\n".join(parts) + "\n" + cur + "}"

    return go(value, "", 0)


def detect_style(src):
    """Đoán kiểu định dạng của file đang có."""
    import re

    m = re.search(r"\n( +)\S", src)
    indent = len(m.group(1)) if m else 2
    eol = src.endswith("\n")
    try:
        v = json.loads(src)
        for width in (0, 80, 100, 120, 160):
            if format_json(v, indent, width) + ("\n" if eol else "") == src:
                return {"indent": indent, "width": width, "eol": eol}
    except ValueError:
        pass
    return {"indent": indent, "width": 100, "eol": True}
