"""Tự tính vị trí 3D và màu của các chủ đề trên bản đồ, chạy mỗi lần nạp bài (trước đây là scripts/layout.mjs).

Mỗi chủ đề là một quả cầu chứa các từ của nó (bán kính lớn dần theo số từ). Mô phỏng lực đơn giản:
- các quả cầu đẩy nhau, không bao giờ chồng lên nhau (chừa thêm chỗ cho nhãn tên),
- chủ đề cùng bài học, hoặc có từ được nối với nhau (links), kéo lại gần nhau,
- một lực nhẹ kéo tất cả về tâm để bản đồ gọn.
Màu: mỗi chủ đề một màu riêng, chia đều vòng màu; chủ đề nằm càng gần nhau thì màu càng khác nhau.
Không dùng số ngẫu nhiên: cùng dữ liệu thì luôn ra cùng một vị trí.
"""
import math

GAP = 0.28  # khoảng hở tối thiểu giữa hai quả cầu, đủ cho nhãn tên nằm phía trên


def topic_radius(n):
    """Bán kính quả cầu chủ đề; frontend/static/map/map.js dùng đúng công thức này để rải từ."""
    return 0.1 + 0.055 * math.sqrt(n)


def fnv_hash(s):
    """Giống hash() trong map.js (FNV-1a 32 bit, theo đơn vị UTF-16 đầu tiên của mỗi ký tự)."""
    h = 2166136261
    for ch in str(s):
        c = ord(ch)
        if c > 0xFFFF:
            c = 0xD800 + ((c - 0x10000) >> 10)
        h ^= c
        h = (h * 16777619) & 0xFFFFFFFF
    return h / 4294967295


def layout_topics(topics, words, links=()):
    """topics: [{id}], words: [{topic, l (số bài), w}], links: [[từ, từ]].
    Trả về dict id -> {"c": [x, y, z], "R": bán kính, "color": "#rrggbb"} cho các chủ đề có ít nhất một từ."""
    by_id = {}
    for order, t in enumerate(topics):
        by_id[t["id"]] = {"id": t["id"], "order": order, "n": 0, "lessons": set(), "first": math.inf}
    for w in words:
        t = by_id.get(w.get("topic"))
        if not t:
            continue
        t["n"] += 1
        t["lessons"].add(w["l"])
        t["first"] = min(t["first"], w["l"])
    nodes = sorted((t for t in by_id.values() if t["n"] > 0), key=lambda t: (t["first"], t["order"]))
    n_nodes = len(nodes)
    out = {}
    if not n_nodes:
        return out
    for i, t in enumerate(nodes):
        t["i"] = i
        t["R"] = topic_radius(t["n"])

    # Độ gắn kết giữa hai chủ đề.
    wt = [[0.0] * n_nodes for _ in range(n_nodes)]

    def add(a, b, v):
        if a != b:
            wt[a][b] += v
            wt[b][a] += v

    for a in range(n_nodes):
        for b in range(a + 1, n_nodes):
            for l in nodes[a]["lessons"]:
                if l in nodes[b]["lessons"]:
                    add(a, b, 1)
    topic_of_word = {str(w["w"]).lower(): by_id.get(w.get("topic")) for w in words}
    for x, y in links:
        a, b = topic_of_word.get(str(x).lower()), topic_of_word.get(str(y).lower())
        if a and b and a["n"] and b["n"]:
            add(a["i"], b["i"], 0.35)

    # Vị trí ban đầu: mỗi bài một vùng trên mặt cầu (xếp kiểu hoa hướng dương), chủ đề của bài quây quanh vùng đó.
    lesson_ids = list(dict.fromkeys(t["first"] for t in nodes))
    spread = 0.55 * math.cbrt(n_nodes)
    anchor = {}
    m = len(lesson_ids)
    for k, l in enumerate(lesson_ids):
        y = 0 if m == 1 else 1 - 2 * (k + 0.5) / m
        r = math.sqrt(1 - y * y)
        th = k * 2.39996
        anchor[l] = [math.cos(th) * r * spread, y * spread, math.sin(th) * r * spread]
    P = []
    for t in nodes:
        a = anchor[t["first"]]
        u = fnv_hash(t["id"]) * 6.283
        v = fnv_hash(t["id"] + "v") * 2 - 1
        r = 0.25
        P.append([a[0] + math.cos(u) * r, a[1] + v * r, a[2] + math.sin(u) * r])

    def min_d(a, b):
        return nodes[a]["R"] + nodes[b]["R"] + GAP

    iters = 500
    for it in range(iters):
        cool = 1 - it / iters
        step = 0.06 * cool + 0.004
        F = [[0.0, 0.0, 0.0] for _ in range(n_nodes)]
        for a in range(n_nodes):
            for b in range(a + 1, n_nodes):
                dx, dy, dz = P[b][0] - P[a][0], P[b][1] - P[a][1], P[b][2] - P[a][2]
                d = math.hypot(dx, dy, dz)
                if d < 1e-6:
                    dx, dy, dz = fnv_hash(f"{a}:{b}") - 0.5, 0.1, 0.1
                    d = math.hypot(dx, dy, dz)
                ux, uy, uz = dx / d, dy / d, dz / d
                md = min_d(a, b)
                f = -0.02 * (md * md) / (d * d)  # đẩy nhẹ ở xa để rải đều
                if d < md * 1.35:
                    f -= 0.6 * (md * 1.35 - d)  # đẩy mạnh khi sắp chạm nhau
                if wt[a][b]:
                    f += 0.08 * min(wt[a][b], 2) * (d - md * 1.1)  # kéo các chủ đề liên quan
                F[a][0] += f * ux; F[a][1] += f * uy; F[a][2] += f * uz
                F[b][0] -= f * ux; F[b][1] -= f * uy; F[b][2] -= f * uz
        for a in range(n_nodes):
            g = 0.03
            F[a][0] -= g * P[a][0]; F[a][1] -= g * P[a][1] * 1.4; F[a][2] -= g * P[a][2]
            length = math.hypot(*F[a])
            k = step / length if length > step else 1
            for i in range(3):
                P[a][i] += F[a][i] * k

    # Chốt lại: tách hẳn mọi cặp còn chồng nhau.
    for _ in range(300):
        moved = False
        for a in range(n_nodes):
            for b in range(a + 1, n_nodes):
                d = [P[b][i] - P[a][i] for i in range(3)]
                length = math.hypot(*d) or 1e-6
                md = min_d(a, b)
                if length >= md:
                    continue
                push = (md - length) / 2 + 1e-4
                for i in range(3):
                    P[a][i] -= d[i] / length * push
                    P[b][i] += d[i] / length * push
                moved = True
        if not moved:
            break

    cen = [sum(p[i] for p in P) / n_nodes for i in range(3)]
    colors = assign_colors(P)
    for i, t in enumerate(nodes):
        out[t["id"]] = {"c": [round(P[i][k] - cen[k], 3) for k in range(3)], "R": t["R"], "color": colors[i]}
    return out


# ---------- Màu ----------

def oklch_to_rgb(L, C, h_deg):
    """OKLCH -> sRGB. OKLCH chia độ sáng đều theo mắt người nên các màu cùng L trông đậm nhạt như nhau."""
    h = h_deg * math.pi / 180
    a, b = C * math.cos(h), C * math.sin(h)
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.291485548 * b) ** 3
    lin = [
        4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
        -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
        -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s,
    ]
    return [12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055 for v in lin]


def oklch_hex(L, C, h):
    """Giảm độ rực đến khi màu nằm trong dải sRGB, tránh màu bị cắt lệch."""
    rgb = oklch_to_rgb(L, C, h)
    while any(v < 0 or v > 1 for v in rgb) and C > 0.02:
        C -= 0.005
        rgb = oklch_to_rgb(L, C, h)
    hexs = "#" + "".join(format(round(min(1, max(0, v)) * 255), "02x") for v in rgb)
    return {"hex": hexs, "lab": [L, C * math.cos(h * math.pi / 180), C * math.sin(h * math.pi / 180)]}


def assign_colors(P):
    """Tạo N màu chia đều vòng màu (xen kẽ 3 mức sáng khi nhiều chủ đề), rồi phát cho từng chủ đề:
    chọn màu khác nhất so với các chủ đề đã có màu ở gần nó."""
    n = len(P)
    levels = [0.62] if n <= 10 else [0.58, 0.7] if n <= 20 else [0.56, 0.68, 0.78]
    pool = [oklch_hex(levels[i % len(levels)], 0.16, (25 + i * 360 / n) % 360) for i in range(n)]
    used = [False] * n
    color = [None] * n
    for i in range(n):
        best, best_score = -1, -math.inf
        for k in range(n):
            if used[k]:
                continue
            score = math.inf
            for j in range(i):
                dE = math.hypot(*[pool[k]["lab"][x] - color[j]["lab"][x] for x in range(3)])
                dP = math.hypot(P[i][0] - P[j][0], P[i][1] - P[j][1], P[i][2] - P[j][2])
                score = min(score, dE * (1 + dP * dP))
            if score > best_score:
                best_score, best = score, k
        used[best] = True
        color[i] = pool[best]
    return [c["hex"] for c in color]
