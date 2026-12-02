/* Đồng bộ tiến độ qua API Django (backend/apps/progress). localStorage vẫn là nơi giao diện đọc, nên web chạy được cả khi mất mạng.
   Đăng nhập bằng session cookie của Django; mọi POST gửi kèm CSRF token đọc từ cookie csrftoken. */
(() => {
  let CFG = null;
  try { CFG = JSON.parse(document.getElementById("sq-sync-config").textContent); } catch (e) {}
  const enabled = !!(CFG && CFG.api);
  /* "spellquest-auth" chỉ nhớ email đã đăng nhập để hiện giao diện khi mất mạng; quyền thật nằm ở cookie phiên. */
  const SESSION = "spellquest-auth", DIRTY = "spellquest-sync-dirty";
  const EVENTS_LOG = "spellquest-events-log", EVENTS_OUTBOX = "spellquest-events-outbox";
  const MAX_LOG_EVENTS = 5000, MAX_SYNC_EVENTS = 500;
  try { localStorage.removeItem("spellquest-sync-session"); } catch (e) {} /* phiên Supabase cũ, không dùng nữa */
  const k = (name, id) => "spellquest-" + name + "-b" + id;
  const metaKey = id => "spellquest-syncmeta-b" + id;
  const int = v => Math.max(0, Math.floor(Number(v)) || 0);
  const read = (key, fallback) => { try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch (e) { return fallback; } };
  const write = (key, v) => { try { localStorage.setItem(key, JSON.stringify(v)); } catch (e) {} };
  const token36 = () => Date.now().toString(36) + Math.random().toString(36).slice(2);
  const canon = v => Array.isArray(v) ? "[" + v.map(canon).join(",") + "]"
    : v && typeof v === "object" ? "{" + Object.keys(v).sort().map(x => JSON.stringify(x) + ":" + canon(v[x])).join(",") + "}"
    : JSON.stringify(v ?? null);
  const hasBook = b => !!b && (Object.keys(b.ans || {}).length > 0 || Object.keys(b.res || {}).length > 0);

  const session = () => read(SESSION, null);
  const signedIn = () => enabled && !!session();
  const dirtyMap = () => read(DIRTY, {}) || {};
  function markDirty(id) { const d = dirtyMap(); d[id] = token36(); write(DIRTY, d); }
  function localIds() {
    const ids = new Set();
    for (let i = 0; i < localStorage.length; i++) {
      const m = /^spellquest-(?:best|qbest|book|miss|session)-b(\d+)$/.exec(localStorage.key(i) || "");
      if (m) ids.add(m[1]);
    }
    return [...ids];
  }

  /* Phiên đang làm dở: {run, qrun, bex}, mỗi phần {at, d}. Phần nào có at mới hơn thì thắng (giống merge_session trong backend/apps/progress/merge.py). */
  const PARTS = ["run", "qrun", "bex"];
  function cleanSession(v) {
    const out = {};
    if (!v || typeof v !== "object") return out;
    for (const p of PARTS) if (v[p] && typeof v[p] === "object" && Number.isFinite(v[p].at)) out[p] = {at: int(v[p].at), d: v[p].d === undefined ? null : v[p].d};
    return out;
  }
  function mergeSession(a, b) {
    const out = {};
    for (const p of PARTS) { const x = a[p], y = b[p]; if (x || y) out[p] = !x ? y : !y ? x : (y.at > x.at ? y : x); }
    return out;
  }

  function snapshot(id) {
    const meta = read(metaKey(id), {}) || {}, book = read(k("book", id), null), stats = {};
    Object.entries(read(k("miss", id), {}) || {}).forEach(([key, s]) => {
      if (s && s.w) stats[key] = {w: String(s.w), wrong: int(s.wrong), right: int(s.right), streak: int(s.streak), last: int(s.last), lastWrong: int(s.lastWrong)};
    });
    return {
      id: Number(id), best: int(read(k("best", id), 0)), quizBest: int(read(k("qbest", id), 0)),
      book: hasBook(book) ? {ans: book.ans || {}, res: book.res || {}} : {},
      bookAt: int(meta.bookAt), wipedAt: int(meta.wipedAt), stats, session: cleanSession(read(k("session", id), {}))
    };
  }

  function store(id, v) {
    let changed = false;
    const put = (key, value) => {
      const had = read(key, null);
      if (canon(had) === canon(value)) return;
      try { value === null ? localStorage.removeItem(key) : localStorage.setItem(key, JSON.stringify(value)); changed = true; } catch (e) {}
    };
    put(k("best", id), v.best || null);
    put(k("qbest", id), v.quizBest || null);
    put(k("book", id), hasBook(v.book) ? {ans: v.book.ans || {}, res: v.book.res || {}} : null);
    put(k("miss", id), Object.keys(v.stats || {}).length ? v.stats : null);
    /* máy chủ chưa chạy migration phiên thì không trả "session": giữ nguyên bản trên máy */
    if (v.session) put(k("session", id), Object.keys(v.session).length ? v.session : null);
    write(metaKey(id), {bookAt: int(v.bookAt), wipedAt: int(v.wipedAt)});
    return changed;
  }

  /* Cùng quy tắc với sync_lessons() trong backend/apps/progress/merge.py. */
  function mergeLesson(l, s) {
    const wipedAt = Math.max(l.wipedAt, s.wipedAt), stats = {};
    for (const key of new Set([...Object.keys(l.stats), ...Object.keys(s.stats)])) {
      const a = l.stats[key] && l.stats[key].last > wipedAt ? l.stats[key] : null;
      const b = s.stats[key] && s.stats[key].last > wipedAt ? s.stats[key] : null;
      if (!a && !b) continue;
      if (!a || !b) { stats[key] = a || b; continue; }
      const newer = a.last >= b.last ? a : b;
      stats[key] = {...newer, wrong: Math.max(a.wrong, b.wrong), right: Math.max(a.right, b.right), last: Math.max(a.last, b.last), lastWrong: Math.max(a.lastWrong, b.lastWrong)};
    }
    const localBook = l.bookAt >= s.bookAt;
    return {id: l.id, best: Math.max(l.best, s.best), quizBest: Math.max(l.quizBest, s.quizBest), book: localBook ? l.book : s.book, bookAt: Math.max(l.bookAt, s.bookAt), wipedAt, stats, session: mergeSession(l.session, s.session || l.session)};
  }

  function applyServer(data, sent) {
    const changed = [], dirty = dirtyMap();
    let more = false;
    for (const raw of data.lessons || []) {
      const id = String(raw.id), local = snapshot(id);
      const row = {id: raw.id, best: int(raw.best), quizBest: int(raw.quizBest), book: raw.book || {}, bookAt: int(raw.bookAt), wipedAt: int(raw.wipedAt), stats: raw.stats || {}, session: raw.session ? cleanSession(raw.session) : null};
      const touched = (dirty[id] || "") !== (sent[id] || "");
      let next = touched ? mergeLesson(local, row) : row;
      /* Bài làm cũ từ trước khi có đồng bộ không có mốc thời gian: gộp để không thiết bị nào mất bài. */
      if (!local.bookAt && hasBook(local.book)) {
        const book = {ans: {...local.book.ans, ...(row.book.ans || {})}, res: {...local.book.res, ...(row.book.res || {})}};
        if (canon(book) !== canon(row.book)) { next = {...next, book, bookAt: Math.max(Date.now(), row.bookAt + 1)}; dirty[id] = token36(); more = true; }
      }
      if (store(id, next)) changed.push(raw.id);
    }
    for (const id of Object.keys(sent)) if (dirty[id] === sent[id]) delete dirty[id];
    write(DIRTY, dirty);
    if (changed.length) window.dispatchEvent(new CustomEvent("sq-sync", {detail: {lessons: changed}}));
    return more;
  }

  const csrf = () => { const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/); return m ? decodeURIComponent(m[1]) : ""; };
  const post = (path, data, keepalive) => {
    const body = JSON.stringify(data || {});
    return fetch(CFG.api + path, {
      method: "POST", credentials: "same-origin", keepalive: !!keepalive && body.length < 60000, body,
      headers: {"Content-Type": "application/json", "X-CSRFToken": csrf()},
    });
  };

  function saveSession(j) {
    const s = {email: j.email || ""};
    write(SESSION, s);
    return s;
  }
  function dropSession() {
    try { localStorage.removeItem(SESSION); } catch (e) {}
    window.dispatchEvent(new CustomEvent("sq-sync-auth"));
  }

  let busy = false, again = false, timer = 0, retry = 0, retryTimer = 0, lastRun = 0, status = "idle";
  function setStatus(s) { status = s; paint(); }

  async function callSync(lessons, events, keepalive) {
    const payload = {lessons};
    if (events && events.length) payload.events = events;
    const r = await post("sync", {payload}, keepalive);
    /* 401: phiên hết hạn hoặc đã đăng xuất ở nơi khác; 403: thiếu CSRF cookie. Cả hai đều cần đăng nhập lại. */
    if (r.status === 401 || r.status === 403) { dropSession(); return null; }
    if (!r.ok) throw new Error("sync " + r.status);
    return r.json();
  }

  function ackOutbox(ackedIds) {
    if (!Array.isArray(ackedIds) || !ackedIds.length) return;
    const ack = new Set(ackedIds);
    const cur = read(EVENTS_OUTBOX, []) || [];
    const rest = cur.filter(e => e && !ack.has(e.id));
    write(EVENTS_OUTBOX, rest);
  }

  async function run(keepalive) {
    if (!signedIn()) { setStatus("idle"); return; }
    if (busy) { again = true; return; }
    busy = true; clearTimeout(timer); clearTimeout(retryTimer);
    setStatus("busy");
    try {
      const sent = dirtyMap();
      const outbox = read(EVENTS_OUTBOX, []) || [];
      const batch = outbox.slice(0, MAX_SYNC_EVENTS);
      const data = await callSync(Object.keys(sent).map(snapshot), batch, keepalive === true);
      if (!data) { setStatus("idle"); return; }
      if (Array.isArray(data.ackedEvents)) ackOutbox(data.ackedEvents);
      if (applyServer(data, sent)) again = true;
      if ((read(EVENTS_OUTBOX, []) || []).length > 0) again = true;
      retry = 0; lastRun = Date.now();
      setStatus("ok");
    } catch (e) {
      retry = Math.min(retry + 1, 6);
      setStatus(navigator.onLine === false ? "offline" : "error");
      retryTimer = setTimeout(run, Math.min(60000, 2000 * 2 ** retry));
    } finally {
      busy = false;
      if (again) { again = false; schedule(300); }
    }
  }
  function schedule(ms) {
    if (!signedIn()) return;
    clearTimeout(timer);
    timer = setTimeout(run, ms);
  }

  function touch(id) { if (!enabled) return; markDirty(id); schedule(1500); }
  function touchBook(id) {
    if (!enabled) return;
    const meta = read(metaKey(id), {}) || {};
    write(metaKey(id), {...meta, bookAt: Math.max(Date.now(), int(meta.bookAt) + 1)});
    touch(id);
  }
  function wipe(id, maxLast) {
    if (!enabled) return;
    const meta = read(metaKey(id), {}) || {};
    write(metaKey(id), {...meta, wipedAt: Math.max(Date.now(), int(maxLast), int(meta.wipedAt) + 1)});
    touch(id);
  }
  /* Mốc thời gian luôn sau bản ghi trước và sau lần xoá gần nhất, kể cả khi đồng hồ thiết bị chạy chậm. */
  function stamp(id, prev) {
    const meta = enabled ? read(metaKey(id), {}) || {} : {};
    return Math.max(Date.now(), int(prev) + 1, int(meta.wipedAt) + 1);
  }
  function recordEvent(ev) {
    if (!ev || typeof ev !== "object") return null;
    const lessonId = int(ev.lessonId);
    const kind = String(ev.kind || "").trim();
    if (lessonId < 1 || (kind !== "write" && kind !== "quiz" && kind !== "book")) return null;
    const row = {
      id: token36(),
      lessonId,
      kind,
      wordKey: String(ev.wordKey || "").slice(0, 120),
      w: String(ev.w || "").slice(0, 200),
      ok: !!ev.ok,
      isReview: !!ev.isReview,
      at: Math.max(Date.now(), int(ev.at)),
    };
    const log = read(EVENTS_LOG, []) || [];
    log.push(row);
    write(EVENTS_LOG, log.length > MAX_LOG_EVENTS ? log.slice(-MAX_LOG_EVENTS) : log);
    const outbox = read(EVENTS_OUTBOX, []) || [];
    outbox.push(row);
    write(EVENTS_OUTBOX, outbox.length > MAX_LOG_EVENTS ? outbox.slice(-MAX_LOG_EVENTS) : outbox);
    if (enabled && signedIn()) schedule(1500);
    window.dispatchEvent(new CustomEvent("sq-event", {detail: row}));
    return row;
  }

  async function login(email, password) {
    const r = await post("auth/login", {email, password});
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(r.status === 400 ? (j.error || "Sai email hoặc mật khẩu.") : r.status === 403 ? "Phiên trang đã cũ, tải lại trang rồi thử lại." : "Máy chủ đang lỗi, thử lại sau.");
    saveSession(j);
    localIds().forEach(markDirty);
    window.dispatchEvent(new CustomEvent("sq-sync-auth"));
    await run();
  }
  async function logout() {
    dropSession();
    clearTimeout(timer); clearTimeout(retryTimer);
    setStatus("idle");
    post("auth/logout").catch(() => {});
  }

  let pill = null, dlg = null;
  const LABEL = {busy: "Đang đồng bộ…", ok: "Đã đồng bộ", offline: "Chờ có mạng", error: "Lỗi đồng bộ", idle: "Đã đăng nhập"};
  function paint() {
    if (!pill) return;
    const on = signedIn();
    pill.textContent = "☁ " + (on ? LABEL[status] : "Đăng nhập đồng bộ");
    pill.dataset.state = on ? status : "out";
    if (dlg && dlg.open && dlg.dataset.view !== (on ? "in" : "out")) renderDialog();
    window.dispatchEvent(new CustomEvent("sq-sync-paint"));
  }
  function open() { if (!dlg) return; renderDialog(); dlg.showModal(); }
  const label = () => signedIn() ? LABEL[status] : "Đăng nhập";
  function renderDialog() {
    const s = session();
    dlg.dataset.view = s ? "in" : "out";
    if (s) {
      dlg.innerHTML = '<h2>Đồng bộ tiến độ</h2><p class="sqs-who"></p><p class="sqs-msg" role="status"></p><div class="sqs-row"><button type="button" data-a="now" class="sqs-go">Đồng bộ ngay</button><button type="button" data-a="out">Đăng xuất</button><button type="button" data-a="close">Đóng</button></div>';
      dlg.querySelector(".sqs-who").textContent = s.email;
      dlg.querySelector(".sqs-msg").textContent = "Đăng xuất không xoá tiến độ trên máy này.";
      dlg.querySelector('[data-a="now"]').onclick = async () => { await run(); dlg.querySelector(".sqs-msg").textContent = LABEL[status] + "."; };
      dlg.querySelector('[data-a="out"]').onclick = () => { logout(); renderDialog(); };
    } else {
      dlg.innerHTML = '<h2>Đăng nhập để đồng bộ</h2><form><label>Email<input name="email" type="email" required autocomplete="username" autocapitalize="off" spellcheck="false"></label><label>Mật khẩu<input name="password" type="password" required autocomplete="current-password"></label><p class="sqs-msg" role="alert"></p><div class="sqs-row"><button type="submit" class="sqs-go">Đăng nhập</button><button type="button" data-a="close">Để sau</button></div></form>';
      const f = dlg.querySelector("form"), msg = dlg.querySelector(".sqs-msg");
      f.onsubmit = async e => {
        e.preventDefault();
        const b = f.querySelector('[type="submit"]');
        b.disabled = true; msg.textContent = "Đang đăng nhập…";
        try { await login(f.email.value.trim(), f.password.value); dlg.close(); }
        catch (err) { msg.textContent = err instanceof TypeError ? "Không kết nối được máy chủ." : err.message; }
        finally { b.disabled = false; }
      };
    }
    dlg.querySelector('[data-a="close"]').onclick = () => dlg.close();
  }

  /* Trò chơi và bản đồ bắt phím toàn trang, nên phải bỏ qua khi hộp đăng nhập đang mở. */
  window.SQSync = {
    enabled, signedIn, touch, touchBook, wipe, stamp, recordEvent,
    events: () => read(EVENTS_LOG, []) || [],
    pendingEvents: () => read(EVENTS_OUTBOX, []) || [],
    run, open, label, email: () => (session() || {}).email || "", state: () => signedIn() ? status : "out", isOpen: () => !!(dlg && dlg.open),
  };
  if (!enabled) return;

  pill = document.createElement("button");
  pill.type = "button"; pill.className = "sqs-pill";
  dlg = document.createElement("dialog");
  dlg.className = "sqs-dialog";
  pill.onclick = () => { renderDialog(); dlg.showModal(); };
  document.body.append(pill, dlg);
  paint();

  window.addEventListener("sq-sync-auth", paint);
  window.addEventListener("online", () => run());
  const hasPending = () => Object.keys(dirtyMap()).length > 0 || (read(EVENTS_OUTBOX, []) || []).length > 0;
  window.addEventListener("pagehide", () => { if (hasPending()) run(true); });
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "hidden") { if (hasPending()) run(true); }
    else if (Date.now() - lastRun > 15000 || hasPending()) run();
  });
  run();
})();
