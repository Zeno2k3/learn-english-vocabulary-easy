/* Dashboard thống kê học tập theo Tuần / Tháng / Quý.
   Khi đã đăng nhập: đồng bộ outbox rồi lấy dữ liệu trực tiếp từ bảng StudyEvent / WordStat / LessonProgress qua /api/stats.
   Khi chưa đăng nhập hoặc mất mạng: tự tổng hợp từ localStorage (spellquest-events-log, spellquest-miss-b*, spellquest-best-b*...). */
(() => {
  const $ = id => document.getElementById(id);
  const MASTER = 3;
  const PER_WORD = 150;
  const WEEKDAYS = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"];
  const KIND_LABEL = {write: "Viết từ", quiz: "Trắc nghiệm", book: "Bài tập"};

  let META = {lessons: [], topics: {}, lessonCount: 0, wordCount: 0};
  try { META = JSON.parse($("dashboard-data").textContent) || META; } catch (e) {}
  const LESSONS = new Map((META.lessons || []).map(l => [Number(l.id), l]));

  const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;"
  }[c]));
  const readLS = (k, fb) => { try { return JSON.parse(localStorage.getItem(k)) ?? fb; } catch (e) { return fb; } };
  const pad2 = n => String(n).padStart(2, "0");
  const fmt = n => Number(n || 0).toLocaleString("vi-VN");
  const fmtDay = ms => {
    if (!ms) return "";
    const d = new Date(ms);
    return `${pad2(d.getDate())}/${pad2(d.getMonth() + 1)}`;
  };
  const fmtDateTime = ms => {
    if (!ms) return "";
    const d = new Date(ms);
    return `${pad2(d.getHours())}:${pad2(d.getMinutes())} · ${pad2(d.getDate())}/${pad2(d.getMonth() + 1)}`;
  };
  const norm = s => String(s || "").toLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replace(/đ/g, "d").trim();

  const state = {
    period: "week",    // week | month | quarter
    offset: 0,         // 0 = hiện tại, -1 = kỳ trước...
    mode: "all",       // all | write | quiz | book
    qGran: "month",    // month | week (chỉ dùng khi period === "quarter")
    year: new Date().getFullYear(), // năm cho khối Phân bổ & Nhịp độ
    wrongTab: "period",// period | need | fixed
    rightTab: "lessons",// lessons | events
    search: "",
    sort: "wrong",
    data: null,
  };

  /* ---------- Tổng hợp cục bộ (fallback / khách) ---------- */
  function dateKey(d) {
    return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
  }
  function monthKey(d) {
    return `${d.getFullYear()}-${pad2(d.getMonth() + 1)}`;
  }
  function emptyBucket(key, label, fullLabel, startMs, endMs) {
    return {
      key, label, fullLabel, startMs, endMs,
      writeRight: 0, writeWrong: 0, quizRight: 0, quizWrong: 0, bookRight: 0, bookWrong: 0, total: 0,
    };
  }
  function bumpBucket(b, kind, ok) {
    if (kind === "write") b[ok ? "writeRight" : "writeWrong"]++;
    else if (kind === "quiz") b[ok ? "quizRight" : "quizWrong"]++;
    else if (kind === "book") b[ok ? "bookRight" : "bookWrong"]++;
    b.total++;
  }
  function computeWindow(period, offset) {
    const now = new Date();
    const today0 = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    if (period === "month") {
      const base = new Date(today0.getFullYear(), today0.getMonth() + offset, 1);
      const y = base.getFullYear(), m = base.getMonth() + 1;
      const days = new Date(y, m, 0).getDate();
      const start = new Date(y, m - 1, 1);
      const end = new Date(y, m, 1);
      const prevStart = new Date(y, m - 2, 1);
      const py = prevStart.getFullYear(), pm = prevStart.getMonth() + 1;
      const label = offset === 0 ? "Tháng này" : offset === -1 ? "Tháng trước" : `Tháng ${pad2(m)}/${y}`;
      const buckets = [];
      for (let d = 1; d <= days; d++) {
        const bs = new Date(y, m - 1, d);
        const be = new Date(y, m - 1, d + 1);
        buckets.push(emptyBucket(dateKey(bs), pad2(d), `${pad2(d)}/${pad2(m)}/${y}`, bs.getTime(), be.getTime() - 1));
      }
      return {
        start, end, prevStart, prevEnd: start,
        label,
        rangeText: `01/${pad2(m)} – ${pad2(days)}/${pad2(m)}/${y}`,
        prevLabel: `Tháng ${pad2(pm)}/${py}`,
        totalDays: days,
        buckets,
        mode: "day",
      };
    }
    if (period === "quarter") {
      const curQ = Math.floor(today0.getMonth() / 3);
      const totalQ = today0.getFullYear() * 4 + curQ + offset;
      const y = Math.floor(totalQ / 4);
      const q0 = ((totalQ % 4) + 4) % 4;
      const startM = q0 * 3;
      const start = new Date(y, startM, 1);
      const end = new Date(y, startM + 3, 1);
      const prevStart = new Date(y, startM - 3, 1);
      const pq = Math.floor(prevStart.getMonth() / 3) + 1;
      const buckets = [];
      for (let i = 0; i < 3; i++) {
        const bs = new Date(y, startM + i, 1);
        const be = new Date(y, startM + i + 1, 1);
        const m = startM + i + 1;
        buckets.push(emptyBucket(monthKey(bs), `Tháng ${m}`, `Tháng ${pad2(m)}/${y}`, bs.getTime(), be.getTime() - 1));
      }
      const totalDays = Math.round((end - start) / 86400000);
      return {
        start, end, prevStart, prevEnd: start,
        label: `Quý ${q0 + 1}/${y}` + (offset === 0 ? " (Hiện tại)" : ""),
        rangeText: `Tháng ${startM + 1} – ${startM + 3}/${y}`,
        prevLabel: `Quý ${pq}/${prevStart.getFullYear()}`,
        totalDays,
        buckets,
        mode: "month",
      };
    }
    const wd = (today0.getDay() + 6) % 7; // T2 = 0 .. CN = 6
    const monday = new Date(today0.getFullYear(), today0.getMonth(), today0.getDate() - wd + offset * 7);
    const end = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + 7);
    const prevStart = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() - 7);
    const lastDay = new Date(end.getTime() - 1);
    const prevLast = new Date(monday.getTime() - 1);
    const buckets = [];
    for (let i = 0; i < 7; i++) {
      const bs = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + i);
      const be = new Date(monday.getFullYear(), monday.getMonth(), monday.getDate() + i + 1);
      buckets.push(emptyBucket(dateKey(bs), WEEKDAYS[i], `${WEEKDAYS[i]} · ${fmtDay(bs.getTime())}/${bs.getFullYear()}`, bs.getTime(), be.getTime() - 1));
    }
    return {
      start: monday, end, prevStart, prevEnd: monday,
      label: offset === 0 ? "Tuần này" : offset === -1 ? "Tuần trước" : `Tuần ${fmtDay(monday.getTime())}`,
      rangeText: `${fmtDay(monday.getTime())} – ${fmtDay(lastDay.getTime())}/${lastDay.getFullYear()}`,
      prevLabel: `${fmtDay(prevStart.getTime())} – ${fmtDay(prevLast.getTime())}`,
      totalDays: 7,
      buckets,
      mode: "day",
    };
  }

  function summarizeLocal(events) {
    let writeRight = 0, writeWrong = 0, quizRight = 0, quizWrong = 0, bookRight = 0, bookWrong = 0, reviewTotal = 0;
    const activeDates = new Set(), uniqueWords = new Set(), uniqueWrong = new Set();
    events.forEach(ev => {
      activeDates.add(dateKey(new Date(ev.at)));
      if (ev.kind === "write") {
        if (ev.ok) writeRight++;
        else {
          writeWrong++;
          if (ev.wordKey) uniqueWrong.add(ev.lessonId + ":" + ev.wordKey);
        }
        if (ev.wordKey) uniqueWords.add(ev.lessonId + ":" + ev.wordKey);
        if (ev.isReview) reviewTotal++;
      } else if (ev.kind === "quiz") {
        if (ev.ok) quizRight++; else quizWrong++;
      } else if (ev.kind === "book") {
        if (ev.ok) bookRight++; else bookWrong++;
      }
    });
    const rightTotal = writeRight + quizRight + bookRight;
    const wrongTotal = writeWrong + quizWrong + bookWrong;
    const total = rightTotal + wrongTotal;
    const writeTotal = writeRight + writeWrong;
    return {
      totalEvents: total,
      rightTotal, wrongTotal,
      accuracy: total ? Math.round(rightTotal * 100 / total) : null,
      writeTotal, writeRight, writeWrong,
      writeAccuracy: writeTotal ? Math.round(writeRight * 100 / writeTotal) : null,
      quizTotal: quizRight + quizWrong, quizRight, quizWrong,
      bookTotal: bookRight + bookWrong, bookRight, bookWrong,
      reviewTotal,
      activeDays: activeDates.size,
      uniqueWords: uniqueWords.size,
      uniqueWrongWords: uniqueWrong.size,
    };
  }

  function computeLocalYearly(allEvents, selectedYear) {
    const currentYear = new Date().getFullYear();
    let earliestYear = currentYear;
    allEvents.forEach(ev => {
      if (ev && ev.at) {
        const y = new Date(ev.at).getFullYear();
        if (y < earliestYear) earliestYear = y;
      }
    });
    const minYear = Math.max(currentYear - 9, Math.min(earliestYear, currentYear - 1));
    const availableYears = [];
    for (let y = currentYear; y >= minYear; y--) availableYears.push(y);

    let year = Number(selectedYear);
    if (!Number.isInteger(year) || year < minYear || year > currentYear) year = currentYear;

    const yStart = new Date(year, 0, 1);
    const yEnd = new Date(year + 1, 0, 1);
    const yStartMs = yStart.getTime();
    const yEndMs = yEnd.getTime() - 1;
    const yearEvents = allEvents.filter(e => e && e.at >= yStartMs && e.at <= yEndMs);

    const byDay = new Map();
    yearEvents.forEach(ev => {
      const k = dateKey(new Date(ev.at));
      const row = byDay.get(k) || {total: 0, right: 0, wrong: 0};
      row.total++;
      if (ev.ok) row.right++; else row.wrong++;
      byDay.set(k, row);
    });

    const days = [];
    for (let d = new Date(yStart); d < yEnd; d = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1)) {
      const k = dateKey(d);
      const info = byDay.get(k) || {total: 0, right: 0, wrong: 0};
      days.push({
        date: k,
        label: fmtDay(d.getTime()),
        weekday: (d.getDay() + 6) % 7,
        total: info.total,
        right: info.right,
        wrong: info.wrong,
      });
    }

    return {
      year,
      availableYears,
      summary: summarizeLocal(yearEvents),
      days,
    };
  }

  function computeLocalStats(period, offset, selectedYear) {
    const win = computeWindow(period, offset);
    const startMs = win.start.getTime();
    const endMs = win.end.getTime() - 1;
    const prevStartMs = win.prevStart.getTime();
    const prevEndMs = win.prevEnd.getTime() - 1;

    const allEvents = (window.SQSync && SQSync.events ? SQSync.events() : readLS("spellquest-events-log", [])) || [];
    const curEvents = allEvents.filter(e => e && e.at >= startMs && e.at <= endMs);
    const prevEvents = allEvents.filter(e => e && e.at >= prevStartMs && e.at <= prevEndMs);

    const byKey = new Map(win.buckets.map(b => [b.key, b]));
    curEvents.forEach(ev => {
      const d = new Date(ev.at);
      const k = win.mode === "day" ? dateKey(d) : monthKey(d);
      const b = byKey.get(k);
      if (b) bumpBucket(b, ev.kind, ev.ok);
    });

    const summary = summarizeLocal(curEvents);
    const prevSummary = summarizeLocal(prevEvents);
    summary.periodDays = win.totalDays;

    // Chuỗi ngày học liên tục
    const daySet = new Set(allEvents.map(e => dateKey(new Date(e.at))));
    let streak = 0;
    const now = new Date();
    let cursor = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    if (!daySet.has(dateKey(cursor))) cursor.setDate(cursor.getDate() - 1);
    while (daySet.has(dateKey(cursor))) {
      streak++;
      cursor.setDate(cursor.getDate() - 1);
    }
    summary.streakDays = streak;

    // Đọc WordStat & LessonProgress từ localStorage
    const allWrongWords = [];
    const wsByKey = new Map();
    const lessonIds = new Set([...LESSONS.keys()]);
    for (let i = 0; i < localStorage.length; i++) {
      const m = /^spellquest-(?:best|qbest|book|miss)-b(\d+)$/.exec(localStorage.key(i) || "");
      if (m) lessonIds.add(Number(m[1]));
    }
    let needReviewCount = 0, masteredCount = 0;
    const lessonNeed = new Map();
    const lessonProgress = new Map();
    let legacyWrongInPeriod = 0;

    lessonIds.forEach(lid => {
      const miss = readLS("spellquest-miss-b" + lid, {}) || {};
      Object.entries(miss).forEach(([wk, s]) => {
        if (!s || !(s.wrong > 0)) return;
        const need = (s.streak || 0) < MASTER;
        if (need) {
          needReviewCount++;
          lessonNeed.set(lid, (lessonNeed.get(lid) || 0) + 1);
        } else {
          masteredCount++;
        }
        if (s.lastWrong >= startMs && s.lastWrong <= endMs) legacyWrongInPeriod++;
        const row = {
          lessonId: lid,
          wordKey: wk,
          w: s.w || wk,
          wrongCount: Number(s.wrong) || 0,
          rightCount: Number(s.right) || 0,
          streak: Number(s.streak) || 0,
          needReview: need,
          lastAt: Number(s.last) || 0,
          lastWrongAt: Number(s.lastWrong) || 0,
        };
        allWrongWords.push(row);
        wsByKey.set(lid + ":" + wk, row);
      });
      const book = readLS("spellquest-book-b" + lid, null);
      const bookDone = book && book.res ? Object.values(book.res).filter(v => v === true).length : 0;
      lessonProgress.set(lid, {
        best: Number(readLS("spellquest-best-b" + lid, 0)) || 0,
        quizBest: Number(readLS("spellquest-qbest-b" + lid, 0)) || 0,
        bookDone,
      });
    });

    summary.needReviewCount = needReviewCount;
    summary.masteredCount = masteredCount;
    summary.totalTrackedWrongWords = needReviewCount + masteredCount;

    allWrongWords.sort((a, b) => (a.needReview === b.needReview ? 0 : a.needReview ? -1 : 1) || b.wrongCount - a.wrongCount || b.lastWrongAt - a.lastWrongAt);

    const wrongPeriodMap = new Map();
    const rightPeriodMap = new Map();
    curEvents.forEach(ev => {
      if (ev.kind !== "write" || !ev.wordKey) return;
      const k = ev.lessonId + ":" + ev.wordKey;
      if (ev.ok) {
        rightPeriodMap.set(k, (rightPeriodMap.get(k) || 0) + 1);
      } else {
        let item = wrongPeriodMap.get(k);
        if (!item) {
          item = {lessonId: ev.lessonId, wordKey: ev.wordKey, w: ev.w || ev.wordKey, wrongCount: 0, lastWrongAt: ev.at};
          wrongPeriodMap.set(k, item);
        }
        item.wrongCount++;
        if (ev.at > item.lastWrongAt) { item.lastWrongAt = ev.at; if (ev.w) item.w = ev.w; }
      }
    });
    const topWrongWords = [...wrongPeriodMap.values()].map(item => {
      const ws = wsByKey.get(item.lessonId + ":" + item.wordKey);
      return {
        ...item,
        rightCount: rightPeriodMap.get(item.lessonId + ":" + item.wordKey) || 0,
        currentStreak: ws ? ws.streak : 0,
        needReview: ws ? ws.needReview : true,
      };
    }).sort((a, b) => b.wrongCount - a.wrongCount || b.lastWrongAt - a.lastWrongAt);

    // Heatmap
    const hmMap = new Map();
    curEvents.forEach(ev => {
      const k = dateKey(new Date(ev.at));
      const cur = hmMap.get(k) || {total: 0, right: 0, wrong: 0};
      cur.total++;
      if (ev.ok) cur.right++; else cur.wrong++;
      hmMap.set(k, cur);
    });
    const heatmap = [];
    for (let d = new Date(win.start); d < win.end; d = new Date(d.getFullYear(), d.getMonth(), d.getDate() + 1)) {
      const k = dateKey(d);
      const info = hmMap.get(k) || {total: 0, right: 0, wrong: 0};
      heatmap.push({
        date: k,
        label: fmtDay(d.getTime()),
        weekday: (d.getDay() + 6) % 7,
        total: info.total,
        right: info.right,
        wrong: info.wrong,
      });
    }

    // Lesson breakdown
    const lessonPeriod = new Map();
    curEvents.forEach(ev => {
      let row = lessonPeriod.get(ev.lessonId);
      if (!row) {
        row = {writeRight: 0, writeWrong: 0, quizRight: 0, quizWrong: 0, bookRight: 0, bookWrong: 0, total: 0};
        lessonPeriod.set(ev.lessonId, row);
      }
      bumpBucket(row, ev.kind, ev.ok);
    });
    const lessonBreakdown = [...lessonIds].sort((a, b) => a - b).map(lid => ({
      lessonId: lid,
      ...(lessonPeriod.get(lid) || {writeRight: 0, writeWrong: 0, quizRight: 0, quizWrong: 0, bookRight: 0, bookWrong: 0, total: 0}),
      needReview: lessonNeed.get(lid) || 0,
      ...(lessonProgress.get(lid) || {best: 0, quizBest: 0, bookDone: 0}),
    }));

    const out = {
      source: "local",
      period: {type: period, offset, label: win.label, rangeText: win.rangeText, prevLabel: win.prevLabel, startMs, endMs},
      summary,
      prevSummary,
      series: win.buckets,
      heatmap,
      topWrongWords: topWrongWords.slice(0, 50),
      allWrongWords: allWrongWords.slice(0, 200),
      lessonBreakdown,
      recentEvents: curEvents.slice(-30).reverse(),
      hasAnyEvents: allEvents.length > 0,
      legacyWrongInPeriod,
      yearly: computeLocalYearly(allEvents, selectedYear),
    };

    if (period === "quarter") {
      const weeks = [];
      let cur = new Date(win.start), idx = 1;
      while (cur < win.end) {
        const nxt = new Date(Math.min(win.end.getTime(), new Date(cur.getFullYear(), cur.getMonth(), cur.getDate() + 7).getTime()));
        const last = new Date(nxt.getTime() - 1);
        weeks.push(emptyBucket("W" + idx, "T" + idx, `Tuần ${idx} (${fmtDay(cur.getTime())} – ${fmtDay(last.getTime())})`, cur.getTime(), nxt.getTime() - 1));
        cur = nxt;
        idx++;
      }
      curEvents.forEach(ev => {
        const w = weeks.find(x => ev.at >= x.startMs && ev.at <= x.endMs);
        if (w) bumpBucket(w, ev.kind, ev.ok);
      });
      out.weeklySeries = weeks;
    }
    return out;
  }

  /* ---------- Lọc theo chế độ (all | write | quiz | book) ---------- */
  function bucketCounts(b, mode) {
    if (mode === "write") return {ok: b.writeRight, bad: b.writeWrong, total: b.writeRight + b.writeWrong};
    if (mode === "quiz") return {ok: b.quizRight, bad: b.quizWrong, total: b.quizRight + b.quizWrong};
    if (mode === "book") return {ok: b.bookRight, bad: b.bookWrong, total: b.bookRight + b.bookWrong};
    const ok = b.writeRight + b.quizRight + b.bookRight;
    const bad = b.writeWrong + b.quizWrong + b.bookWrong;
    return {ok, bad, total: ok + bad};
  }
  function summaryCounts(s, mode) {
    if (mode === "write") return {ok: s.writeRight, bad: s.writeWrong, total: s.writeTotal};
    if (mode === "quiz") return {ok: s.quizRight, bad: s.quizWrong, total: s.quizTotal};
    if (mode === "book") return {ok: s.bookRight, bad: s.bookWrong, total: s.bookTotal};
    return {ok: s.rightTotal, bad: s.wrongTotal, total: s.totalEvents};
  }

  function renderDelta(el, cur, prev, invertColor) {
    if (prev == null || cur == null || (cur === 0 && prev === 0)) { el.textContent = ""; el.className = "delta"; return; }
    const diff = cur - prev;
    if (diff === 0) { el.textContent = "= kỳ trước"; el.className = "delta flat"; return; }
    const sign = diff > 0 ? "+" : "";
    const pct = prev > 0 ? ` (${sign}${Math.round(diff * 100 / prev)}%)` : "";
    el.textContent = `${sign}${fmt(diff)}${pct}`;
    const good = invertColor ? diff < 0 : diff > 0;
    el.className = "delta " + (good ? "up" : "down");
  }

  /* ---------- Render từng khối ---------- */
  function renderHeaderAndKpis(d) {
    const sb = $("sourceBadge");
    if (d.source === "database") {
      sb.textContent = "Đồng bộ từ Database";
      sb.dataset.kind = "db";
    } else {
      sb.textContent = window.SQSync && SQSync.signedIn() ? "Dữ liệu cục bộ (ngoại tuyến)" : "Lưu trên máy";
      sb.dataset.kind = "local";
    }

    $("periodLabel").textContent = d.period.label;
    $("periodRange").textContent = d.period.rangeText;
    $("nextPeriod").disabled = state.offset >= 0;
    $("todayBtn").hidden = state.offset >= 0;
    $("quarterGranularity").hidden = state.period !== "quarter";

    const s = d.summary, ps = d.prevSummary;
    const curC = summaryCounts(s, state.mode);
    const prevC = summaryCounts(ps, state.mode);

    $("kpiTotal").textContent = fmt(curC.total);
    renderDelta($("kpiTotalDelta"), curC.total, prevC.total, false);
    $("kpiTotalSub").textContent = state.mode === "all"
      ? `Viết ${fmt(s.writeTotal)} · Trắc nghiệm ${fmt(s.quizTotal)} · Bài tập ${fmt(s.bookTotal)}`
      : `${KIND_LABEL[state.mode]}: ${fmt(curC.ok)} đúng · ${fmt(curC.bad)} sai`;

    const acc = curC.total ? Math.round(curC.ok * 100 / curC.total) : null;
    const prevAcc = prevC.total ? Math.round(prevC.ok * 100 / prevC.total) : null;
    $("kpiAcc").textContent = acc == null ? "—" : `${acc}%`;
    $("kpiAccBar").style.width = `${acc ?? 0}%`;
    if (acc != null && prevAcc != null) {
      const diff = acc - prevAcc;
      $("kpiAccDelta").textContent = diff === 0 ? "= kỳ trước" : `${diff > 0 ? "+" : ""}${diff}%`;
      $("kpiAccDelta").className = "delta " + (diff > 0 ? "up" : diff < 0 ? "down" : "flat");
    } else {
      $("kpiAccDelta").textContent = "";
      $("kpiAccDelta").className = "delta";
    }
    $("kpiAccSub").textContent = curC.total ? `${fmt(curC.ok)}/${fmt(curC.total)} lượt đúng` : "Chưa có lượt nào";

    $("kpiWrong").textContent = fmt(s.writeWrong);
    renderDelta($("kpiWrongDelta"), s.writeWrong, ps.writeWrong, true);
    $("kpiWrongSub").textContent = `${fmt(s.uniqueWrongWords)} từ viết sai trong kỳ`;

    $("kpiNeed").textContent = fmt(s.needReviewCount);
    $("kpiNeedSub").textContent = `${fmt(s.masteredCount)} từ đã sửa (${MASTER} lần đúng liền)`;

    $("kpiDays").textContent = fmt(s.activeDays);
    $("kpiDaysOf").textContent = `/${s.periodDays} ngày`;
    $("kpiStreak").textContent = `${s.streakDays || 0} ngày liên tiếp`;
    $("kpiWordsSub").textContent = `${fmt(s.uniqueWords)} từ đã luyện trong kỳ`;
  }

  function monotonePath(pts) {
    if (!pts.length) return "";
    if (pts.length === 1) return `M${pts[0].x.toFixed(1)},${pts[0].y.toFixed(1)}`;
    const n = pts.length;
    const dx = [], dy = [], m = [];
    for (let i = 0; i < n - 1; i++) {
      dx[i] = pts[i + 1].x - pts[i].x;
      dy[i] = pts[i + 1].y - pts[i].y;
      m[i] = dx[i] ? dy[i] / dx[i] : 0;
    }
    const tangents = new Array(n);
    tangents[0] = m[0];
    tangents[n - 1] = m[n - 2];
    for (let i = 1; i < n - 1; i++) {
      if (m[i - 1] * m[i] <= 0) {
        tangents[i] = 0;
      } else {
        const w1 = 2 * dx[i] + dx[i - 1];
        const w2 = dx[i] + 2 * dx[i - 1];
        tangents[i] = (w1 + w2) / (w1 / m[i - 1] + w2 / m[i]);
      }
    }
    let d = `M${pts[0].x.toFixed(1)},${pts[0].y.toFixed(1)}`;
    for (let i = 0; i < n - 1; i++) {
      const h = dx[i] / 3;
      const cp1x = pts[i].x + h;
      const cp1y = pts[i].y + tangents[i] * h;
      const cp2x = pts[i + 1].x - h;
      const cp2y = pts[i + 1].y - tangents[i + 1] * h;
      d += ` C${cp1x.toFixed(1)},${cp1y.toFixed(1)} ${cp2x.toFixed(1)},${cp2y.toFixed(1)} ${pts[i + 1].x.toFixed(1)},${pts[i + 1].y.toFixed(1)}`;
    }
    return d;
  }

  function monotoneAreaPath(pts, baseY) {
    if (!pts.length) return "";
    if (pts.length === 1) return "";
    return `${monotonePath(pts)} L${pts[pts.length - 1].x.toFixed(1)},${baseY.toFixed(1)} L${pts[0].x.toFixed(1)},${baseY.toFixed(1)} Z`;
  }

  function renderTrendChart(d) {
    const svg = $("trendSvg");
    const tip = $("chartTooltip");
    const empty = $("chartEmpty");
    tip.hidden = true;
    tip.classList.remove("is-left");

    const rawSeries = (state.period === "quarter" && state.qGran === "week" && d.weeklySeries) ? d.weeklySeries : d.series;
    const series = rawSeries.map(b => ({...b, ...bucketCounts(b, state.mode)}));
    const totalSum = series.reduce((acc, b) => acc + b.total, 0);

    $("chartDesc").textContent = state.period === "week"
      ? "Xu hướng lượt đúng và sai từng ngày trong tuần (T2 – CN)"
      : state.period === "month"
      ? "Xu hướng lượt đúng và sai từng ngày trong tháng"
      : state.qGran === "week"
      ? "Xu hướng lượt đúng và sai theo từng tuần trong quý"
      : "Xu hướng tổng hợp theo 3 tháng trong quý";

    if (totalSum === 0) {
      svg.innerHTML = "";
      empty.hidden = false;
      $("chartEmptyMsg").textContent = d.legacyWrongInPeriod > 0
        ? `Chưa có nhật ký sự kiện chi tiết trong kỳ này (có ${d.legacyWrongInPeriod} từ từng sai ở bảng WordStat trước khi bật nhật ký). Luyện tiếp để biểu đồ tự cập nhật theo ngày.`
        : "Chưa có hoạt động luyện tập nào được ghi lại trong kỳ này.";
      return;
    }
    empty.hidden = true;

    const W = Math.max(460, Math.round(svg.clientWidth || 1040));
    const H = 260;
    const padL = 38, padR = 16, padT = 16, padB = 30;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const baseY = padT + plotH;
    const maxVal = Math.max(4, ...series.map(b => Math.max(b.ok, b.bad)));
    const niceMax = maxVal <= 5 ? 5 : Math.ceil(maxVal / 5) * 5;
    const ticks = 4;

    let g = `<defs>
      <linearGradient id="trendGradOk" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="var(--ok)" stop-opacity="0.22"/>
        <stop offset="100%" stop-color="var(--ok)" stop-opacity="0"/>
      </linearGradient>
      <linearGradient id="trendGradBad" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0%" stop-color="var(--bad)" stop-opacity="0.16"/>
        <stop offset="100%" stop-color="var(--bad)" stop-opacity="0"/>
      </linearGradient>
    </defs>`;

    for (let i = 0; i <= ticks; i++) {
      const v = Math.round(niceMax * i / ticks);
      const y = baseY - (plotH * i / ticks);
      g += `<line class="${i === 0 ? "baseline" : "gridline"}" x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}"/>`;
      g += `<text class="axis-lbl" x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end">${v}</text>`;
    }

    const n = series.length;
    const step = plotW / n;
    const showEvery = n > 20 ? 3 : n > 12 ? 2 : 1;
    const ptR = n > 18 ? 3 : 4;

    const okPts = [];
    const badPts = [];
    series.forEach((b, i) => {
      const cx = padL + step * i + step / 2;
      okPts.push({x: cx, y: baseY - (b.ok / niceMax) * plotH});
      badPts.push({x: cx, y: baseY - (b.bad / niceMax) * plotH});
    });

    g += `<path class="trend-area-bad" d="${monotoneAreaPath(badPts, baseY)}"/>`;
    g += `<path class="trend-area-ok" d="${monotoneAreaPath(okPts, baseY)}"/>`;
    g += `<path class="trend-line trend-line-bad" d="${monotonePath(badPts)}"/>`;
    g += `<path class="trend-line trend-line-ok" d="${monotonePath(okPts)}"/>`;

    series.forEach((b, i) => {
      const cx = okPts[i].x;
      const okY = okPts[i].y;
      const badY = badPts[i].y;
      const lbl = (i % showEvery === 0 || i === n - 1)
        ? `<text class="axis-lbl" x="${cx.toFixed(1)}" y="${H - 8}" text-anchor="middle">${esc(b.label)}</text>`
        : "";
      g += `<g class="trend-col" data-idx="${i}">
        <line class="trend-guide" x1="${cx.toFixed(1)}" y1="${padT}" x2="${cx.toFixed(1)}" y2="${baseY}"/>
        <circle class="trend-halo trend-halo-bad" cx="${cx.toFixed(1)}" cy="${badY.toFixed(1)}" r="8"/>
        <circle class="trend-halo trend-halo-ok" cx="${cx.toFixed(1)}" cy="${okY.toFixed(1)}" r="8"/>
        <circle class="trend-pt trend-pt-bad" cx="${cx.toFixed(1)}" cy="${badY.toFixed(1)}" r="${ptR}"/>
        <circle class="trend-pt trend-pt-ok" cx="${cx.toFixed(1)}" cy="${okY.toFixed(1)}" r="${ptR}"/>
        ${lbl}
        <rect class="trend-hit" x="${(padL + step * i).toFixed(1)}" y="${padT}" width="${step.toFixed(1)}" height="${plotH + 22}" tabindex="0" aria-label="${esc(b.fullLabel)}: ${b.ok} đúng, ${b.bad} sai"/>
      </g>`;
    });

    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.innerHTML = g;

    const showTip = idx => {
      const b = series[idx];
      if (!b) return;
      svg.querySelectorAll(".trend-col.is-active").forEach(el => el.classList.remove("is-active"));
      const activeCol = svg.querySelector(`.trend-col[data-idx="${idx}"]`);
      if (activeCol) activeCol.classList.add("is-active");
      const acc = b.total ? Math.round(b.ok * 100 / b.total) : null;
      tip.innerHTML = `<strong>${esc(b.fullLabel)}</strong>
        <div class="tt-row"><span>Tổng lượt</span><b>${fmt(b.total)}</b></div>
        <div class="tt-row"><span>Đúng</span><b class="tt-ok">${fmt(b.ok)}</b></div>
        <div class="tt-row"><span>Sai</span><b class="tt-bad">${fmt(b.bad)}</b></div>
        <div class="tt-row"><span>Tỉ lệ đúng</span><b>${acc == null ? "—" : acc + "%"}</b></div>`;
      tip.classList.toggle("is-left", okPts[idx].x > W * 0.55);
      tip.hidden = false;
    };
    svg.querySelectorAll(".trend-col").forEach(col => {
      const idx = Number(col.dataset.idx);
      col.addEventListener("mouseenter", () => showTip(idx));
      col.addEventListener("focusin", () => showTip(idx));
      col.addEventListener("click", () => showTip(idx));
    });
  }

  const FULL_WEEKDAYS = ["Chủ Nhật", "Thứ Hai", "Thứ Ba", "Thứ Tư", "Thứ Năm", "Thứ Sáu", "Thứ Bảy"];
  function fmtFullDate(dateStr) {
    const parts = String(dateStr || "").split("-").map(Number);
    if (parts.length !== 3) return dateStr;
    const d = new Date(parts[0], parts[1] - 1, parts[2]);
    return `${FULL_WEEKDAYS[d.getDay()]}, ${pad2(parts[2])}/${pad2(parts[1])}/${parts[0]}`;
  }

  function renderYearlyAllocationAndHeatmap(d) {
    const yearly = d.yearly || {
      year: state.year,
      availableYears: [state.year, state.year - 1],
      summary: d.summary,
      days: [],
    };
    state.year = yearly.year;
    const s = yearly.summary || d.summary;

    $("yearlyBadge").textContent = `Năm ${yearly.year}`;
    $("yearlyDesc").textContent = `Tỉ trọng từng phần và mật độ luyện tập cả năm ${yearly.year}`;

    const c = summaryCounts(s, state.mode);
    const acc = c.total ? Math.round(c.ok * 100 / c.total) : null;
    $("donutPct").textContent = acc == null ? "—" : `${acc}%`;

    const r = 42, circ = 2 * Math.PI * r;
    const svg = $("donutSvg");
    if (!c.total) {
      svg.innerHTML = `<circle cx="60" cy="60" r="${r}" fill="none" stroke="var(--surface-2)" stroke-width="12"/>`;
    } else {
      const okLen = (c.ok / c.total) * circ;
      const badLen = circ - okLen;
      svg.innerHTML = `
        <circle cx="60" cy="60" r="${r}" fill="none" stroke="var(--bad)" stroke-width="12"/>
        <circle cx="60" cy="60" r="${r}" fill="none" stroke="var(--ok)" stroke-width="12" stroke-dasharray="${okLen.toFixed(2)} ${badLen.toFixed(2)}" stroke-linecap="butt"/>`;
    }

    const modes = [
      {id: "write", name: "Viết từ", ok: s.writeRight, bad: s.writeWrong, total: s.writeTotal, color: "var(--ok)"},
      {id: "quiz", name: "Trắc nghiệm", ok: s.quizRight, bad: s.quizWrong, total: s.quizTotal, color: "var(--accent)"},
      {id: "book", name: "Bài tập sách", ok: s.bookRight, bad: s.bookWrong, total: s.bookTotal, color: "var(--violet)"},
    ];
    const maxM = Math.max(1, ...modes.map(m => m.total));
    $("modeBars").innerHTML = modes.map(m => {
      const pct = Math.round(m.total * 100 / maxM);
      const mAcc = m.total ? `${Math.round(m.ok * 100 / m.total)}% đúng` : "0 lượt";
      return `<div class="mbar-row">
        <div class="mbar-top"><span><i style="background:${m.color}"></i>${m.name}</span><b>${fmt(m.total)} · ${mAcc}</b></div>
        <div class="mbar-track"><div class="mbar-fill" style="width:${pct}%;background:${m.color}"></div></div>
      </div>`;
    }).join("");

    // GitHub-style yearly contribution graph
    const days = yearly.days || [];
    $("ghTotalLabel").textContent = `${fmt(s.totalEvents)} lượt luyện tập trong năm ${yearly.year}`;
    $("ghActiveDays").textContent = `${fmt(s.activeDays)} ngày hoạt động · ${fmt(s.uniqueWords)} từ`;

    const grid = $("heatmapGrid");
    const tip = $("heatmapTip");
    const pop = $("ghTooltip");
    const box = $("ghGraphBox");
    pop.hidden = true;
    tip.textContent = "Rê hoặc chạm vào một ô ngày để xem chi tiết.";

    const jan1 = new Date(yearly.year, 0, 1);
    const dec31 = new Date(yearly.year, 11, 31);
    const startPad = jan1.getDay(); // 0=CN .. 6=T7
    const endPad = 6 - dec31.getDay();
    const numWeeks = Math.ceil((startPad + days.length + endPad) / 7);
    grid.style.setProperty("--weeks", String(numWeeks));

    const maxDay = Math.max(4, ...days.map(x => x.total));
    const lvOf = t => !t ? 0 : t >= maxDay * 0.75 ? 4 : t >= maxDay * 0.45 ? 3 : t >= maxDay * 0.2 ? 2 : 1;

    let html = "";
    for (let m = 0; m < 12; m++) {
      const firstOfMonth = new Date(yearly.year, m, 1);
      const dayIdx = Math.round((firstOfMonth - jan1) / 86400000);
      const weekCol = Math.floor((startPad + dayIdx) / 7);
      html += `<span class="gh-month-lbl" style="grid-column:${weekCol + 2} / span 3">Th${m + 1}</span>`;
    }

    const wdayLabels = [{dow: 1, text: "T2"}, {dow: 3, text: "T4"}, {dow: 5, text: "T6"}];
    wdayLabels.forEach(w => {
      html += `<span class="gh-wday-lbl" style="grid-row:${w.dow + 2}">${w.text}</span>`;
    });

    for (let i = 0; i < startPad; i++) {
      html += `<span class="gh-cell is-pad" style="grid-column:2;grid-row:${i + 2}" aria-hidden="true"></span>`;
    }
    days.forEach((x, idx) => {
      const cellPos = startPad + idx;
      const col = Math.floor(cellPos / 7);
      const dow = cellPos % 7;
      const lv = lvOf(x.total);
      const desc = x.total
        ? `${fmt(x.total)} lượt luyện tập vào ${fmtFullDate(x.date)} (${fmt(x.right)} đúng, ${fmt(x.wrong)} sai)`
        : `Chưa luyện tập vào ${fmtFullDate(x.date)}`;
      html += `<button type="button" class="gh-cell" data-lv="${lv}" data-idx="${idx}" style="grid-column:${col + 2};grid-row:${dow + 2}" aria-label="${esc(desc)}"></button>`;
    });
    for (let i = 0; i < endPad; i++) {
      const cellPos = startPad + days.length + i;
      const col = Math.floor(cellPos / 7);
      const dow = cellPos % 7;
      html += `<span class="gh-cell is-pad" style="grid-column:${col + 2};grid-row:${dow + 2}" aria-hidden="true"></span>`;
    }
    grid.innerHTML = html;

    const showDayTip = btn => {
      const x = days[Number(btn.dataset.idx)];
      if (!x) return;
      const fullDate = fmtFullDate(x.date);
      const line = x.total
        ? `${fmt(x.total)} lượt (${fmt(x.right)} đúng, ${fmt(x.wrong)} sai) · ${fullDate}`
        : `Chưa luyện tập · ${fullDate}`;
      tip.textContent = line;

      pop.innerHTML = x.total
        ? `<strong>${fmt(x.total)} lượt luyện tập</strong> vào ${esc(fullDate)}<br><span>${fmt(x.right)} đúng · ${fmt(x.wrong)} sai</span>`
        : `<strong>Chưa có hoạt động</strong> vào ${esc(fullDate)}`;
      pop.hidden = false;

      const boxRect = box.getBoundingClientRect();
      const btnRect = btn.getBoundingClientRect();
      const rawLeft = btnRect.left - boxRect.left + btnRect.width / 2;
      const halfPop = pop.offsetWidth / 2;
      const clampedLeft = Math.max(halfPop + 8, Math.min(boxRect.width - halfPop - 8, rawLeft));
      pop.style.left = `${clampedLeft.toFixed(1)}px`;
      pop.style.top = `${(btnRect.top - boxRect.top).toFixed(1)}px`;
    };

    grid.querySelectorAll(".gh-cell[data-idx]").forEach(btn => {
      btn.addEventListener("mouseenter", () => showDayTip(btn));
      btn.addEventListener("focus", () => showDayTip(btn));
      btn.addEventListener("click", () => showDayTip(btn));
    });

    const years = yearly.availableYears || [yearly.year];
    $("yearTabs").innerHTML = years.map(y =>
      `<button type="button" class="gh-year-btn" data-year="${y}" aria-pressed="${String(y === yearly.year)}">${y}</button>`
    ).join("");
  }

  function sayWord(w) {
    if (!window.speechSynthesis || !w) return;
    try {
      speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(w);
      u.lang = "en-US";
      u.rate = 0.95;
      speechSynthesis.speak(u);
    } catch (e) {}
  }

  function renderWrongWords(d) {
    let list = state.wrongTab === "period"
      ? (d.topWrongWords || [])
      : state.wrongTab === "need"
      ? (d.allWrongWords || []).filter(w => w.needReview)
      : (d.allWrongWords || []).filter(w => !w.needReview);

    const q = norm(state.search);
    list = list.map(item => {
      const l = LESSONS.get(Number(item.lessonId));
      const wmeta = l && l.wordMap ? l.wordMap[item.wordKey] : null;
      return {
        ...item,
        w: item.w || (wmeta && wmeta.w) || item.wordKey,
        vi: (wmeta && wmeta.vi) || "",
        ipa: (wmeta && wmeta.ipa) || "",
        lessonTitle: l ? l.title : `Bài ${item.lessonId}`,
        lessonUrl: l ? l.url : `/lessons/${item.lessonId}/`,
      };
    }).filter(x => !q || norm(x.w).includes(q) || norm(x.vi).includes(q) || norm(x.lessonTitle).includes(q));

    if (state.sort === "recent") {
      list.sort((a, b) => (b.lastWrongAt || 0) - (a.lastWrongAt || 0) || b.wrongCount - a.wrongCount);
    } else if (state.sort === "lesson") {
      list.sort((a, b) => a.lessonId - b.lessonId || b.wrongCount - a.wrongCount);
    } else {
      list.sort((a, b) => b.wrongCount - a.wrongCount || (b.lastWrongAt || 0) - (a.lastWrongAt || 0));
    }

    const box = $("wordList");
    if (!list.length) {
      box.innerHTML = `<div class="emptybox">${q
        ? "Không tìm thấy từ nào khớp từ khoá."
        : state.wrongTab === "period"
        ? "Không có từ nào bị viết sai trong kỳ này. Tuyệt vời!"
        : state.wrongTab === "need"
        ? "Bạn không còn từ nào đang cần ôn."
        : "Chưa có từ nào chuyển sang mục Đã sửa."}</div>`;
      return;
    }

    box.innerHTML = list.map(x => {
      const streak = x.currentStreak ?? x.streak ?? 0;
      const fixed = !x.needReview;
      const dots = [0, 1, 2].map(i => `<i class="${i < Math.min(MASTER, streak) ? "on" : ""}"></i>`).join("");
      const lastStr = x.lastWrongAt ? `Sai gần nhất ${fmtDay(x.lastWrongAt)}` : "";
      return `<div class="wrow">
        <button class="saybtn" type="button" data-say="${esc(x.w)}" aria-label="Nghe ${esc(x.w)}">▶</button>
        <div class="wmain">
          <div class="wline">
            <strong>${esc(x.w)}</strong>
            ${x.ipa ? `<span class="wipa">/${esc(x.ipa)}/</span>` : ""}
            <span class="ltag">Bài ${pad2(x.lessonId)}</span>
          </div>
          <div class="wvi">${esc(x.vi || x.lessonTitle)}</div>
        </div>
        <div class="wright">
          <span class="wbad${fixed ? " fixed" : ""}">${fmt(x.wrongCount)} lần sai</span>
          <span class="wmeta"><span class="sdots" title="Chuỗi đúng ${streak}/${MASTER}">${dots}</span>${fixed ? "Đã sửa" : `${Math.min(streak, MASTER)}/${MASTER}`} · ${esc(lastStr)}</span>
          <a class="wgo" href="${esc(x.lessonUrl)}#tu-hay-sai">Ôn bài ↗</a>
        </div>
      </div>`;
    }).join("");

    box.querySelectorAll("[data-say]").forEach(b => b.addEventListener("click", () => sayWord(b.dataset.say)));
  }

  function renderLessonsAndEvents(d) {
    const isLessons = state.rightTab === "lessons";
    $("lessonList").hidden = !isLessons;
    $("eventList").hidden = isLessons;
    $("rightPaneTitle").textContent = isLessons ? "Theo bài học" : "Nhật ký gần đây";
    $("rightPaneDesc").textContent = isLessons
      ? "Kỷ lục điểm số và lượt luyện tập trong kỳ theo từng bài"
      : "30 sự kiện luyện tập gần nhất trong kỳ đang chọn";

    if (isLessons) {
      const byId = new Map((d.lessonBreakdown || []).map(x => [Number(x.lessonId), x]));
      const rows = (META.lessons || []).map(l => ({
        ...l,
        ...(byId.get(Number(l.id)) || {writeRight: 0, writeWrong: 0, quizRight: 0, quizWrong: 0, bookRight: 0, bookWrong: 0, total: 0, needReview: 0, best: 0, quizBest: 0, bookDone: 0}),
      }));

      const box = $("lessonList");
      if (!rows.length) {
        box.innerHTML = `<div class="emptybox">Chưa có bài học nào.</div>`;
        return;
      }
      box.innerHTML = rows.map(r => {
        const c = bucketCounts(r, state.mode);
        const okW = c.total ? Math.round(c.ok * 100 / c.total) : 0;
        const badW = c.total ? 100 - okW : 0;
        const maxScore = (r.words || 0) * PER_WORD;
        return `<a class="lrow" href="${esc(r.url)}">
          <div class="lrow-top">
            <span class="lrow-title"><small>${pad2(r.id)}</small>${esc(r.title)}</span>
            <span class="ltag">${fmt(c.total)} lượt</span>
          </div>
          <div class="lrow-bar" aria-hidden="true">
            ${c.total ? `<span class="b-ok" style="width:${okW}%"></span><span class="b-bad" style="width:${badW}%"></span>` : ""}
          </div>
          <div class="lrow-stats">
            <span>Đúng/Sai kỳ: <b>${fmt(c.ok)}/${fmt(c.bad)}</b></span>
            <span>Kỷ lục: <b>${fmt(r.best)}</b>/${fmt(maxScore)}</span>
            ${r.quiz ? `<span>Trắc nghiệm: <b>${fmt(r.quizBest)}</b>/${r.quiz}</span>` : ""}
            ${r.needReview ? `<span class="pill-need">Cần ôn ${r.needReview} từ</span>` : ""}
          </div>
        </a>`;
      }).join("");
      return;
    }

    const evs = (d.recentEvents || []).filter(e => state.mode === "all" || e.kind === state.mode);
    const ebox = $("eventList");
    if (!evs.length) {
      ebox.innerHTML = `<div class="emptybox">Chưa có sự kiện nào trong kỳ này.</div>`;
      return;
    }
    ebox.innerHTML = evs.map(e => {
      const l = LESSONS.get(Number(e.lessonId));
      const wmeta = l && l.wordMap ? l.wordMap[e.wordKey] : null;
      const label = e.w || (wmeta && wmeta.w) || e.wordKey || `Bài ${e.lessonId}`;
      return `<div class="erow">
        <div class="erow-l">
          <span class="ekind">${esc(KIND_LABEL[e.kind] || e.kind)}</span>
          <span class="eword">${esc(label)}</span>
          <span class="ltag">Bài ${pad2(e.lessonId)}</span>
          ${e.isReview ? `<span class="ltag">Ôn sai</span>` : ""}
        </div>
        <div class="erow-r">
          <span class="eres ${e.ok ? "ok" : "bad"}">${e.ok ? "Đúng" : "Sai"}</span>
          <span>${esc(fmtDateTime(e.at))}</span>
        </div>
      </div>`;
    }).join("");
  }

  function renderAll() {
    if (!state.data) return;
    renderHeaderAndKpis(state.data);
    renderTrendChart(state.data);
    renderYearlyAllocationAndHeatmap(state.data);
    renderWrongWords(state.data);
    renderLessonsAndEvents(state.data);
  }

  let fetchSeq = 0;
  async function loadStats() {
    const seq = ++fetchSeq;
    const S = window.SQSync;
    if (S && S.signedIn()) {
      try {
        if (S.pendingEvents && S.pendingEvents().length > 0 && S.run) {
          await Promise.race([S.run(), new Promise(r => setTimeout(r, 2500))]);
        }
        const res = await fetch(`/api/stats?period=${encodeURIComponent(state.period)}&offset=${encodeURIComponent(state.offset)}&year=${encodeURIComponent(state.year)}`, {
          credentials: "same-origin",
        });
        if (seq !== fetchSeq) return;
        if (res.ok) {
          state.data = await res.json();
          renderAll();
          return;
        }
      } catch (e) {}
    }
    if (seq !== fetchSeq) return;
    state.data = computeLocalStats(state.period, state.offset, state.year);
    renderAll();
  }

  /* ---------- Điều khiển UI ---------- */
  $("periodTabs").addEventListener("click", e => {
    const btn = e.target.closest("button[data-period]");
    if (!btn) return;
    state.period = btn.dataset.period;
    state.offset = 0;
    $("periodTabs").querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b === btn)));
    loadStats();
  });

  $("prevPeriod").addEventListener("click", () => {
    state.offset = Math.max(-52, state.offset - 1);
    loadStats();
  });
  $("nextPeriod").addEventListener("click", () => {
    if (state.offset >= 0) return;
    state.offset = Math.min(0, state.offset + 1);
    loadStats();
  });
  $("todayBtn").addEventListener("click", () => {
    state.offset = 0;
    loadStats();
  });

  $("modeFilter").addEventListener("click", e => {
    const btn = e.target.closest("button[data-mode]");
    if (!btn) return;
    state.mode = btn.dataset.mode;
    $("modeFilter").querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b === btn)));
    renderAll();
  });

  $("quarterGranularity").addEventListener("click", e => {
    const btn = e.target.closest("button[data-qgran]");
    if (!btn) return;
    state.qGran = btn.dataset.qgran;
    $("quarterGranularity").querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b === btn)));
    if (state.data) renderTrendChart(state.data);
  });

  $("wrongTab").addEventListener("click", e => {
    const btn = e.target.closest("button[data-wtab]");
    if (!btn) return;
    state.wrongTab = btn.dataset.wtab;
    $("wrongTab").querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b === btn)));
    if (state.data) renderWrongWords(state.data);
  });

  $("rightTab").addEventListener("click", e => {
    const btn = e.target.closest("button[data-rtab]");
    if (!btn) return;
    state.rightTab = btn.dataset.rtab;
    $("rightTab").querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b === btn)));
    if (state.data) renderLessonsAndEvents(state.data);
  });

  $("wordSearch").addEventListener("input", e => {
    state.search = e.target.value;
    if (state.data) renderWrongWords(state.data);
  });
  $("wordSort").addEventListener("change", e => {
    state.sort = e.target.value;
    if (state.data) renderWrongWords(state.data);
  });

  $("yearTabs").addEventListener("click", e => {
    const btn = e.target.closest("button[data-year]");
    if (!btn) return;
    const y = Number(btn.dataset.year);
    if (!Number.isInteger(y) || y === state.year) return;
    state.year = y;
    loadStats();
  });

  $("trendSvg").addEventListener("mouseleave", () => {
    $("chartTooltip").hidden = true;
    $("trendSvg").querySelectorAll(".trend-col.is-active").forEach(el => el.classList.remove("is-active"));
  });

  $("heatmapGrid").addEventListener("mouseleave", () => {
    $("ghTooltip").hidden = true;
  });
  $("ghCalendarScroll").addEventListener("scroll", () => {
    $("ghTooltip").hidden = true;
  }, {passive: true});

  if (window.ResizeObserver) {
    let lastChartW = 0;
    new ResizeObserver(entries => {
      const w = Math.round(entries[0]?.contentRect?.width || 0);
      if (w && w !== lastChartW) {
        lastChartW = w;
        if (state.data) renderTrendChart(state.data);
      }
    }).observe($("chartWrap"));
  }

  /* ---------- Tài khoản ---------- */
  function renderAccount() {
    const S = window.SQSync, b = $("acct");
    if (!S || !S.enabled) return;
    b.hidden = false;
    b.dataset.state = S.state();
    $("acctText").textContent = S.signedIn() ? S.label() : "Đăng nhập";
    b.title = S.signedIn() ? S.email() + " · bấm để đồng bộ hoặc đăng xuất" : "Đăng nhập để đồng bộ tiến độ";
  }
  $("acct").addEventListener("click", () => window.SQSync && SQSync.open());
  window.addEventListener("sq-sync-paint", renderAccount);
  window.addEventListener("sq-sync-auth", () => { renderAccount(); loadStats(); });
  window.addEventListener("sq-sync", loadStats);
  window.addEventListener("sq-event", loadStats);
  window.addEventListener("storage", e => {
    if (e.key && e.key.startsWith("spellquest-")) loadStats();
  });

  renderAccount();
  loadStats();
})();
