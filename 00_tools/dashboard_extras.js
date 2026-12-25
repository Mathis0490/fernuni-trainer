/* dashboard_extras.js – Punkte-Replay (Animation), 3D-Themenraum, Sankey und Seite „Anforderungen & Statistik“.
   Wird von build_dashboard.py vor dem Haupt-Skript eingebettet. Keine externen Bibliotheken. */
(function () {
  "use strict";
  const payload = JSON.parse(document.getElementById("dashboardData").textContent);
  const A = payload.anforderungen || { teile: [], events: [], score_quelle: "keine" };
  const MODS = payload.stats.module_order;

  // ------------------------------------------------------------------ Helfer
  const TEIL_FARBE = Object.fromEntries(A.teile.map((t) => [t.key, t.farbe]));
  const TEIL_KURZ = Object.fromEntries(A.teile.map((t) => [t.key, t.kurz]));
  const BUCKETS = [
    { key: "sicher", label: "sicher (≥ 50 %)", farbe: "var(--green)" },
    { key: "wackelig", label: "wackelig (25–50 %)", farbe: "var(--amber)" },
    { key: "kritisch", label: "kritisch (< 25 %)", farbe: "var(--red)" },
    { key: "ungeprueft", label: "noch nicht geprüft", farbe: "var(--muted)" },
  ];
  const BEZUG = {
    direkt: { label: "direkt", farbe: "var(--green)" },
    konzept: { label: "Konzept", farbe: "var(--cyan)" },
    indirekt: { label: "indirekt", farbe: "var(--amber)" },
    keiner: { label: "kein Bezug", farbe: "var(--red)" },
    offen: { label: "unklar", farbe: "var(--muted)" },
  };
  const bezug = (k) => BEZUG[k] || BEZUG.offen;
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const de = (x, nk = 1) => (x == null || !isFinite(x) ? "–" : Number(x).toFixed(nk).replace(".", ","));
  const pct = (x, nk = 0) => (x == null ? "–" : de(100 * x, nk) + " %");
  const bucketOf = (q) => (q == null ? "ungeprueft" : q >= 0.5 ? "sicher" : q >= 0.25 ? "wackelig" : "kritisch");
  const bucketFarbe = (q) => BUCKETS.find((b) => b.key === bucketOf(q)).farbe;
  const short = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
  const teileFuer = (mod) => A.teile.filter((t) => mod === "all" || t.modul === mod);
  // Themen-ID → Klausurteil und Modul (aus der Klausurstatistik, sonst aus themen_status.md)
  const ID_TEIL = {}, ID_MOD = {};
  for (const code of MODS) for (const t of payload.stats.modules[code].themen) ID_MOD[t.ID] = code;
  for (const teil of A.teile) for (const t of teil.themen) for (const id of t.ids) { ID_TEIL[id] = ID_TEIL[id] || teil.key; ID_MOD[id] = ID_MOD[id] || teil.modul; }
  const teilVonId = (id) => ID_TEIL[id];
  const modVonId = (id) => ID_MOD[id];
  const LEER = '<p class="muted">Für dieses Modul gibt es noch keine Klausurstatistik.</p>';
  const reduceMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  const tip = document.createElement("div");
  tip.className = "fx-tip";
  document.body.appendChild(tip);
  function showTip(ev, html) {
    tip.innerHTML = html;
    tip.style.display = "block";
    const w = tip.offsetWidth, h = tip.offsetHeight;
    let x = ev.clientX + 14, y = ev.clientY + 14;
    if (x + w > window.innerWidth - 8) x = ev.clientX - w - 14;
    if (y + h > window.innerHeight - 8) y = ev.clientY - h - 14;
    tip.style.left = Math.max(8, x) + "px";
    tip.style.top = Math.max(8, y) + "px";
  }
  const hideTip = () => { tip.style.display = "none"; };

  function onVisible(el, cb) {
    if (!("IntersectionObserver" in window)) { cb(true); return null; }
    const io = new IntersectionObserver((ents) => ents.forEach((e) => cb(e.isIntersecting)), { threshold: 0.15 });
    io.observe(el);
    return io;
  }

  // Erwartete Punkte je Themen-ID (Summe der Anforderungsthemen mit dieser ID)
  const ERW_ID = {};
  const THEMEN_ID = {};
  for (const teil of A.teile) {
    for (const t of teil.themen) {
      const anteil = 1 / t.ids.length;
      for (const id of t.ids) {
        ERW_ID[id] = (ERW_ID[id] || 0) + t.erwartung * anteil;
        (THEMEN_ID[id] = THEMEN_ID[id] || []).push(t.thema);
      }
    }
  }
  const idName = (id) => {
    for (const code of MODS) {
      const t = (payload.stats.modules[code].themen || []).find((x) => x.ID === id);
      if (t) return t.Thema;
    }
    return (THEMEN_ID[id] || [id])[0];
  };

  // ================================================================== 1) Punkte-Replay
  const replay = { mod: null, frames: [], ids: [], cur: {}, f: 0, playing: false, timer: null, raf: null, seen: false };

  function buildFrames(ids) {
    const frames = [{ label: "Start", sub: "vor der ersten Übungsklausur", werte: {} }];
    const cum = {};
    const evs = A.events.filter((e) => ids.some((id) => e.punkte[id]));
    for (const e of evs) {
      for (const [id, p] of Object.entries(e.punkte)) {
        const c = (cum[id] = cum[id] || { max: 0, err: 0, n: 0 });
        c.max += p.max; c.err += p.erreicht; c.n += 1;
      }
      const werte = {};
      for (const [id, c] of Object.entries(cum)) werte[id] = { q: c.err / c.max, max: c.max, n: c.n };
      const d = e.datum.split("-");
      frames.push({ datum: e.datum, label: `${d[2]}.${d[1]}. · ${e.modul} ${e.nr}`, sub: Object.keys(e.punkte).join(", "), werte, neu: Object.keys(e.punkte) });
    }
    return frames;
  }

  const RP = { W: 660, H: 396, x0: 54, x1: 640, yTop: 24, y0: 300, yU: 364 };
  function rpTarget(id, frame, xMax) {
    const w = frame.werte[id];
    const x = RP.x0 + (ERW_ID[id] / xMax) * (RP.x1 - RP.x0);
    if (!w) return { x, y: RP.yU, r: 6, q: null, filled: 0 };
    return { x, y: RP.y0 - w.q * (RP.y0 - RP.yTop), r: 6 + 2.3 * Math.sqrt(w.max), q: w.q, filled: 1 };
  }

  function renderReplay(mod) {
    const host = document.getElementById("fxReplay");
    if (!host) return;
    if (replay.mod === mod && host.firstChild) return;
    stopReplay();
    replay.mod = mod;
    const ids = Object.keys(ERW_ID).filter((id) => mod === "all" || modVonId(id) === mod).sort((a, b) => ERW_ID[b] - ERW_ID[a]);
    replay.ids = ids;
    if (!ids.length) { host.innerHTML = LEER; replay.frames = []; return; }
    replay.frames = buildFrames(ids);
    const xMax = Math.ceil(Math.max(...ids.map((id) => ERW_ID[id])) / 2) * 2 + 2;
    replay.xMax = xMax;
    const totalE = ids.reduce((s, id) => s + ERW_ID[id], 0);
    replay.totalE = totalE;

    let g = "";
    for (let q = 0; q <= 1.0001; q += 0.25) {
      const y = RP.y0 - q * (RP.y0 - RP.yTop);
      g += `<line class="fx-grid-line" x1="${RP.x0}" x2="${RP.x1}" y1="${y}" y2="${y}"/>` +
        `<text class="fx-axis" x="${RP.x0 - 8}" y="${y + 4}" text-anchor="end">${Math.round(q * 100)} %</text>`;
    }
    const y50 = RP.y0 - 0.5 * (RP.y0 - RP.yTop);
    g += `<line x1="${RP.x0}" x2="${RP.x1}" y1="${y50}" y2="${y50}" style="stroke:var(--green);stroke-width:1.4;stroke-dasharray:6 4;opacity:.8"/>` +
      `<text class="fx-small" x="${RP.x1}" y="${y50 - 5}" text-anchor="end" style="fill:var(--green)">Bestehens-Niveau 50 %</text>`;
    for (let x = 0; x <= xMax; x += 2) {
      const px = RP.x0 + (x / xMax) * (RP.x1 - RP.x0);
      g += `<line class="fx-grid-line" x1="${px}" x2="${px}" y1="${RP.yTop}" y2="${RP.y0}" style="opacity:.45"/>` +
        `<text class="fx-axis" x="${px}" y="${RP.y0 + 16}" text-anchor="middle">${x}</text>`;
    }
    g += `<text class="fx-axis-title" x="${(RP.x0 + RP.x1) / 2}" y="${RP.y0 + 32}" text-anchor="middle">Erwartete Punkte je echter Klausur (aus Altklausuren)</text>`;
    g += `<text class="fx-axis-title" transform="translate(14 ${(RP.yTop + RP.y0) / 2}) rotate(-90)" text-anchor="middle">Eigene Quote (kumuliert)</text>`;
    g += `<rect x="${RP.x0}" y="${RP.yU - 13}" width="${RP.x1 - RP.x0}" height="26" rx="6" style="fill:var(--card-2);stroke:var(--border)"/>` +
      `<text class="fx-small" x="${RP.x0 + 6}" y="${RP.yU - 16}">noch nicht in einer Übungsklausur geprüft</text>`;

    let trails = "", bubbles = "";
    for (const id of ids) {
      const col = TEIL_FARBE[teilVonId(id)];
      trails += `<path id="fxTr_${id}" d="" style="fill:none;stroke:${col};stroke-width:1.5;stroke-dasharray:2 3;opacity:.55"/>`;
      bubbles += `<g id="fxB_${id}" data-id="${id}"><circle class="fx-bubble" r="6" style="fill:${col}"/>` +
        `<text class="fx-bubble-label" text-anchor="middle">${id}</text></g>`;
    }
    host.innerHTML = `
      <svg viewBox="0 0 ${RP.W} ${RP.H}" class="fx-svg" role="img" aria-label="Animierter Verlauf der eigenen Quote je Thema">
        ${g}
        <text class="fx-small" x="${RP.x1}" y="${RP.yTop + 4}" text-anchor="end">erwartbar heute</text>
        <text id="fxRpCounter" class="fx-counter" x="${RP.x1}" y="${RP.yTop + 32}" text-anchor="end">0,0 P.</text>
        <text class="fx-small" x="${RP.x1}" y="${RP.yTop + 46}" text-anchor="end">von ${de(totalE, 0)} erwartbaren Punkten</text>
        ${trails}${bubbles}
      </svg>
      <div class="fx-controls">
        <button class="fx-btn" id="fxRpPlay" type="button">▶ Abspielen</button>
        <input type="range" id="fxRpSlider" min="0" max="${replay.frames.length - 1}" value="0" aria-label="Zeitpunkt">
        <span class="fx-frame-label" id="fxRpLabel"></span>
      </div>`;

    replay.cur = {};
    for (const id of ids) replay.cur[id] = rpTarget(id, replay.frames[0], xMax);
    replay.counter = 0;
    replay.f = 0;
    drawReplay();
    updateReplayLabel();

    const svg = host.querySelector("svg");
    svg.addEventListener("pointermove", (ev) => {
      const gEl = ev.target.closest("g[data-id]");
      if (!gEl) { hideTip(); return; }
      const id = gEl.dataset.id;
      const w = replay.frames[replay.f].werte[id];
      showTip(ev, `<b>${id} · ${esc(idName(id))}</b>` +
        `Erwartet je Klausur: <b style="display:inline">${de(ERW_ID[id])} P.</b><br>` +
        (w ? `Eigene Quote: ${pct(w.q)} aus ${de(w.max)} geübten P. (${w.n}× geprüft)` : "Noch nicht geprüft"));
    });
    svg.addEventListener("pointerleave", hideTip);
    document.getElementById("fxRpPlay").addEventListener("click", () => (replay.playing ? stopReplay() : playReplay()));
    document.getElementById("fxRpSlider").addEventListener("input", (ev) => { stopReplay(); goReplay(+ev.target.value); });

    if (!replay.io) {
      replay.io = onVisible(host, (vis) => {
        if (vis && !replay.seen && !reduceMotion) { replay.seen = true; setTimeout(playReplay, 400); }
      });
    } else if (replay.seen) {
      goReplay(replay.frames.length - 1, true);
    }
  }

  function frameCounter(f) {
    const fr = replay.frames[f];
    return replay.ids.reduce((s, id) => s + ERW_ID[id] * (fr.werte[id] ? fr.werte[id].q : 0), 0);
  }

  function drawReplay() {
    for (const id of replay.ids) {
      const c = replay.cur[id];
      const gEl = document.getElementById("fxB_" + id);
      if (!gEl) continue;
      const circ = gEl.firstChild, txt = gEl.lastChild;
      circ.setAttribute("cx", c.x.toFixed(1));
      circ.setAttribute("cy", c.y.toFixed(1));
      circ.setAttribute("r", c.r.toFixed(1));
      circ.style.fillOpacity = (0.25 + 0.6 * c.filled).toFixed(2);
      txt.setAttribute("x", c.x.toFixed(1));
      txt.setAttribute("y", (c.y - c.r - 3).toFixed(1));
      txt.style.opacity = Math.max(0, (c.filled - 0.5) * 2).toFixed(2);
    }
    const cnt = document.getElementById("fxRpCounter");
    if (cnt) cnt.textContent = de(replay.counter) + " P.";
  }

  function updateTrails(f) {
    for (const id of replay.ids) {
      const pts = [];
      for (let i = 1; i <= f; i++) {
        const fr = replay.frames[i];
        if (fr.werte[id] && (fr.neu || []).includes(id)) {
          const t = rpTarget(id, fr, replay.xMax);
          pts.push(`${t.x.toFixed(1)},${t.y.toFixed(1)}`);
        }
      }
      const p = document.getElementById("fxTr_" + id);
      if (p) p.setAttribute("d", pts.length > 1 ? "M" + pts.join(" L") : "");
    }
  }

  function updateReplayLabel() {
    const fr = replay.frames[replay.f];
    const lab = document.getElementById("fxRpLabel");
    if (lab) lab.innerHTML = `<b>${esc(fr.label)}</b> · ${replay.f}/${replay.frames.length - 1}` + (fr.neu ? ` · geprüft: ${esc(fr.sub)}` : "");
    const sl = document.getElementById("fxRpSlider");
    if (sl) sl.value = replay.f;
  }

  function goReplay(f, instant) {
    if (!replay.frames.length) return;
    replay.f = f;
    const from = {}; for (const id of replay.ids) from[id] = { ...replay.cur[id] };
    const to = {}; for (const id of replay.ids) to[id] = rpTarget(id, replay.frames[f], replay.xMax);
    const c0 = replay.counter, c1 = frameCounter(f);
    updateReplayLabel();
    updateTrails(f);
    cancelAnimationFrame(replay.raf);
    const dur = instant || reduceMotion ? 0 : 850;
    const t0 = performance.now();
    const step = (now) => {
      const k = dur ? Math.min(1, (now - t0) / dur) : 1;
      const e = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
      for (const id of replay.ids) {
        const a = from[id], b = to[id];
        replay.cur[id] = { x: a.x + (b.x - a.x) * e, y: a.y + (b.y - a.y) * e, r: a.r + (b.r - a.r) * e, filled: a.filled + (b.filled - a.filled) * e, q: b.q };
      }
      replay.counter = c0 + (c1 - c0) * e;
      drawReplay();
      if (k < 1) replay.raf = requestAnimationFrame(step);
    };
    replay.raf = requestAnimationFrame(step);
  }

  function playReplay() {
    if (!replay.frames.length) return;
    if (replay.f >= replay.frames.length - 1) goReplay(0, true);
    replay.playing = true;
    const btn = document.getElementById("fxRpPlay");
    if (btn) { btn.textContent = "⏸ Pause"; btn.classList.add("on"); }
    const tick = () => {
      if (!replay.playing) return;
      if (replay.f >= replay.frames.length - 1) { stopReplay(); return; }
      goReplay(replay.f + 1);
      replay.timer = setTimeout(tick, 1350);
    };
    replay.timer = setTimeout(tick, 250);
  }

  function stopReplay() {
    replay.playing = false;
    clearTimeout(replay.timer);
    const btn = document.getElementById("fxRpPlay");
    if (btn) { btn.textContent = "▶ Abspielen"; btn.classList.remove("on"); }
  }

  // ================================================================== 2) 3D-Themenraum
  const td = { yaw: -0.75, pitch: 0.42, auto: true, drag: null, raf: null, visible: false, pts: [], mod: null, hover: -1 };
  const TD = { W: 660, H: 430, cx: 330, cy: 228, S: 150, D: 4.2 };

  function proj(x, y, z) {
    const cy = Math.cos(td.yaw), sy = Math.sin(td.yaw), cp = Math.cos(td.pitch), sp = Math.sin(td.pitch);
    const x1 = x * cy - z * sy, z1 = x * sy + z * cy;
    const y2 = y * cp - z1 * sp, z2 = y * sp + z1 * cp;
    const f = TD.D / (TD.D + z2);
    return { x: TD.cx + x1 * TD.S * f, y: TD.cy - y2 * TD.S * f, z: z2, f };
  }

  function render3D(mod) {
    const host = document.getElementById("fx3d");
    if (!host) return;
    if (td.mod === mod && host.firstChild) return;
    td.mod = mod;
    const themen = [];
    for (const teil of teileFuer(mod)) for (const t of teil.themen) themen.push({ ...t, teil: teil.key, teilLabel: teil.label });
    if (!themen.length) { td.pts = []; host.innerHTML = LEER; return; }
    td.avgMax = Math.ceil(Math.max(...themen.map((t) => t.avg_wenn)) / 4) * 4;
    td.pts = themen.map((t) => ({
      t,
      x: (t.k / t.n) * 2 - 1,
      z: (t.avg_wenn / td.avgMax) * 2 - 1,
      y: (t.quote ?? 0) * 2 - 1,
      r: 3.5 + 1.6 * Math.sqrt(t.erwartung * 2),
      col: TEIL_FARBE[t.teil],
    }));
    host.innerHTML = `
      <div class="fx-3d-wrap" id="fx3dWrap"><svg viewBox="0 0 ${TD.W} ${TD.H}" class="fx-svg" id="fx3dSvg" role="img"
        aria-label="3D-Streudiagramm: Häufigkeit, Punkte je Auftreten und eigene Quote je Thema"></svg></div>
      <div class="fx-controls">
        <button class="fx-btn on" id="fx3dAuto" type="button">⟳ Auto-Rotation</button>
        <button class="fx-btn" id="fx3dFront" type="button">Ansicht: Häufigkeit × Quote</button>
        <button class="fx-btn" id="fx3dTop" type="button">Draufsicht</button>
        <button class="fx-btn" id="fx3dReset" type="button">3D</button>
        <span class="fx-frame-label">Ziehen zum Drehen · Punkt antippen für Details</span>
      </div>`;
    const wrap = document.getElementById("fx3dWrap");
    const svg = document.getElementById("fx3dSvg");
    const toView = (yaw, pitch) => { td.auto = false; setAutoBtn(); animateView(yaw, pitch); };
    document.getElementById("fx3dAuto").addEventListener("click", () => { td.auto = !td.auto; setAutoBtn(); loop3D(); });
    document.getElementById("fx3dFront").addEventListener("click", () => toView(0, 0));
    document.getElementById("fx3dTop").addEventListener("click", () => toView(0, Math.PI / 2 - 0.02));
    document.getElementById("fx3dReset").addEventListener("click", () => toView(-0.75, 0.42));

    wrap.addEventListener("pointerdown", (ev) => {
      td.drag = { x: ev.clientX, y: ev.clientY, yaw: td.yaw, pitch: td.pitch, moved: false };
      wrap.classList.add("drag");
      wrap.setPointerCapture(ev.pointerId);
    });
    wrap.addEventListener("pointermove", (ev) => {
      if (td.drag) {
        const dx = ev.clientX - td.drag.x, dy = ev.clientY - td.drag.y;
        if (Math.abs(dx) + Math.abs(dy) > 3) { td.drag.moved = true; td.auto = false; setAutoBtn(); hideTip(); }
        td.yaw = td.drag.yaw + dx * 0.01;
        td.pitch = Math.max(-0.2, Math.min(Math.PI / 2 - 0.02, td.drag.pitch + dy * 0.01));
        draw3D();
        return;
      }
      hover3D(ev);
    });
    const endDrag = (ev) => {
      if (td.drag && !td.drag.moved) hover3D(ev);
      td.drag = null; wrap.classList.remove("drag");
    };
    wrap.addEventListener("pointerup", endDrag);
    wrap.addEventListener("pointercancel", endDrag);
    wrap.addEventListener("pointerleave", () => { if (!td.drag) { td.hover = -1; hideTip(); draw3D(); } });
    svg.addEventListener("mouseenter", () => { td.pausedByHover = true; });
    svg.addEventListener("mouseleave", () => { td.pausedByHover = false; loop3D(); });
    if (!td.io) td.io = onVisible(host, (vis) => { td.visible = vis; if (vis) loop3D(); });
    draw3D();
    loop3D();
  }

  function setAutoBtn() {
    const b = document.getElementById("fx3dAuto");
    if (b) b.classList.toggle("on", td.auto);
  }

  function animateView(yaw, pitch) {
    const y0 = td.yaw, p0 = td.pitch, t0 = performance.now();
    let dy = ((yaw - y0) % (2 * Math.PI) + 3 * Math.PI) % (2 * Math.PI) - Math.PI;
    const step = (now) => {
      const k = reduceMotion ? 1 : Math.min(1, (now - t0) / 700);
      const e = 1 - Math.pow(1 - k, 3);
      td.yaw = y0 + dy * e; td.pitch = p0 + (pitch - p0) * e;
      draw3D();
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  function hover3D(ev) {
    const svg = document.getElementById("fx3dSvg");
    if (!svg) return;
    const r = svg.getBoundingClientRect();
    const mx = ((ev.clientX - r.left) / r.width) * TD.W, my = ((ev.clientY - r.top) / r.height) * TD.H;
    let best = -1, bd = 1e9;
    td.proj.forEach((p, i) => {
      const d = Math.hypot(p.x - mx, p.y - my);
      if (d < Math.max(10, p.rr + 4) && d < bd) { bd = d; best = i; }
    });
    if (best !== td.hover) { td.hover = best; draw3D(); }
    if (best < 0) { hideTip(); return; }
    const t = td.pts[best].t;
    showTip(ev, `<b>${esc(t.thema)}</b>${esc(t.teilLabel)} · ${esc(t.bereich)}<br>` +
      `Häufigkeit: <b style="display:inline">${t.k}/${t.n}</b> ${esc(A.teile.find((x) => x.key === t.teil).einheit)}<br>` +
      `Ø Punkte, wenn dran: <b style="display:inline">${de(t.avg_wenn)}</b> · erwartet: ${de(t.erwartung)} P.<br>` +
      `Eigene Quote: <b style="display:inline">${t.quote == null ? "noch nicht geprüft" : pct(t.quote)}</b>`);
  }

  function loop3D() {
    cancelAnimationFrame(td.raf);
    if (!td.auto || !td.visible || reduceMotion) return;
    const step = () => {
      if (!td.auto || !td.visible || document.hidden) return;
      if (!td.pausedByHover && !td.drag) { td.yaw += 0.0045; draw3D(); }
      td.raf = requestAnimationFrame(step);
    };
    td.raf = requestAnimationFrame(step);
  }

  function draw3D() {
    const svg = document.getElementById("fx3dSvg");
    if (!svg) return;
    let s = "";
    const line = (a, b, cls, style) => {
      const p = proj(...a), q = proj(...b);
      return `<line class="${cls || ""}" x1="${p.x.toFixed(1)}" y1="${p.y.toFixed(1)}" x2="${q.x.toFixed(1)}" y2="${q.y.toFixed(1)}" style="${style || ""}"/>`;
    };
    const text = (pt, str, cls, anchor) => {
      const p = proj(...pt);
      return `<text class="${cls}" x="${p.x.toFixed(1)}" y="${p.y.toFixed(1)}" text-anchor="${anchor || "middle"}">${str}</text>`;
    };
    // Boden-Gitter (y = -1) und Rückwände
    for (let i = 0; i <= 4; i++) {
      const v = -1 + i * 0.5;
      s += line([v, -1, -1], [v, -1, 1], "fx-grid-line", "opacity:.6");
      s += line([-1, -1, v], [1, -1, v], "fx-grid-line", "opacity:.6");
    }
    const edges = [[[-1, -1, -1], [-1, 1, -1]], [[1, -1, -1], [1, 1, -1]], [[-1, -1, 1], [-1, 1, 1]], [[1, -1, 1], [1, 1, 1]],
      [[-1, 1, -1], [1, 1, -1]], [[-1, 1, 1], [1, 1, 1]], [[-1, 1, -1], [-1, 1, 1]], [[1, 1, -1], [1, 1, 1]]];
    for (const [a, b] of edges) s += line(a, b, "fx-grid-line", "opacity:.35;stroke-dasharray:3 4");
    // Quote 50 %-Ebene als Rahmen
    s += line([-1, 0, -1], [1, 0, -1], "", "stroke:var(--green);stroke-dasharray:5 4;opacity:.55");
    s += line([1, 0, -1], [1, 0, 1], "", "stroke:var(--green);stroke-dasharray:5 4;opacity:.55");
    s += line([1, 0, 1], [-1, 0, 1], "", "stroke:var(--green);stroke-dasharray:5 4;opacity:.55");
    s += line([-1, 0, 1], [-1, 0, -1], "", "stroke:var(--green);stroke-dasharray:5 4;opacity:.55");
    // Achsen-Beschriftung
    for (let i = 0; i <= 4; i++) {
      const v = -1 + i * 0.5;
      s += text([v, -1.13, 1.08], `${i * 25} %`, "fx-axis");
      s += text([1.12, -1.13, v], de((i / 4) * td.avgMax, 0), "fx-axis", "start");
      s += text([-1.1, v, 1.05], `${i * 25} %`, "fx-axis", "end");
    }
    s += text([0, -1.38, 1.15], "Häufigkeit in Altklausuren →", "fx-axis-title");
    s += text([1.25, -1.36, 0], "Ø Punkte, wenn dran →", "fx-axis-title", proj(1.25, -1.36, 0).x > TD.W - 140 ? "end" : "start");
    s += text([-1.05, 1.22, 1], "↑ eigene Quote", "fx-axis-title", "middle");

    // Punkte, hinten zuerst
    const proj2 = td.pts.map((p, i) => {
      const pp = proj(p.x, p.y, p.z);
      return { ...pp, i, rr: p.r * pp.f };
    });
    td.proj = proj2;
    const order = [...proj2].sort((a, b) => b.z - a.z);
    for (const pp of order) {
      const p = td.pts[pp.i];
      const fl = proj(p.x, -1, p.z);
      const hl = td.hover === pp.i;
      s += `<line x1="${pp.x.toFixed(1)}" y1="${pp.y.toFixed(1)}" x2="${fl.x.toFixed(1)}" y2="${fl.y.toFixed(1)}" style="stroke:${p.col};opacity:${hl ? 0.9 : 0.3}"/>`;
      s += `<ellipse cx="${fl.x.toFixed(1)}" cy="${fl.y.toFixed(1)}" rx="${(pp.rr * 0.7).toFixed(1)}" ry="${(pp.rr * 0.25).toFixed(1)}" style="fill:${p.col};opacity:.18"/>`;
      const untested = p.t.quote == null;
      s += `<circle cx="${pp.x.toFixed(1)}" cy="${pp.y.toFixed(1)}" r="${(pp.rr * (hl ? 1.35 : 1)).toFixed(1)}" ` +
        `style="fill:${p.col};fill-opacity:${untested ? 0.15 : 0.85};stroke:${untested ? p.col : "var(--card)"};stroke-width:${untested ? 1.6 : 1.2}${untested ? ";stroke-dasharray:2 2" : ""}"/>`;
      if (hl) s += `<text class="fx-bubble-label" x="${pp.x.toFixed(1)}" y="${(pp.y - pp.rr * 1.35 - 5).toFixed(1)}" text-anchor="middle">${esc(short(p.t.thema, 34))}</text>`;
    }
    svg.innerHTML = s;
  }

  // ================================================================== 3) Sankey (mit Zeitleiste)
  const sk = { mod: null, frames: [], f: 0, playing: false, timer: null, raf: null, seen: false, cur: null, io: null };
  const SK = { W: 660, H: 460, nodeW: 14, pad: 9, top: 16, bottom: 12, colX: [132, 350, 660 - 165] };

  function stopSankey() {
    sk.playing = false;
    clearTimeout(sk.timer);
    const btn = document.getElementById("fxSkPlay");
    if (btn) { btn.textContent = "▶ Abspielen"; btn.classList.remove("on"); }
  }

  function renderSankey(mod) {
    const host = document.getElementById("fxSankey");
    if (!host) return;
    if (host.dataset.mod === mod && host.firstChild) return;
    stopSankey();
    cancelAnimationFrame(sk.raf);
    host.dataset.mod = mod;
    sk.mod = mod;
    const { W, H, nodeW, pad, top, bottom, colX } = SK;
    const teile = teileFuer(mod);
    if (!teile.length) { sk.frames = []; host.innerHTML = LEER; return; }
    const ids = Object.keys(ERW_ID).filter((id) => mod === "all" || modVonId(id) === mod);
    sk.frames = buildFrames(ids);

    // --- statische Knoten (Klausurteil, Bereich) und Themen
    const cols = [[], []];
    const nodes = {};
    const themen = [];
    const addNode = (col, key, label, farbe) => {
      if (!nodes[key]) { nodes[key] = { key, label, farbe, col, value: 0 }; cols[col].push(nodes[key]); }
      return nodes[key];
    };
    for (const teil of teile) {
      const tn = addNode(0, "T:" + teil.key, short(`${teil.modul} ${teil.kurz}`, 18), TEIL_FARBE[teil.key]);
      for (const t of teil.themen) {
        const bn = addNode(1, "B:" + teil.key + ":" + t.bereich, `${TEIL_KURZ[teil.key]} · ${t.bereich}`, TEIL_FARBE[teil.key]);
        tn.value += t.erwartung; bn.value += t.erwartung;
        themen.push({ t, tn, bn, idx: themen.length });
      }
    }
    const bnodes = BUCKETS.map((b) => ({ key: "S:" + b.key, bk: b.key, label: b.label, farbe: b.farbe, col: 2, value: 0 }));
    for (const b of bnodes) nodes[b.key] = b;
    const total = themen.reduce((s, o) => s + o.t.erwartung, 0);
    const scale = Math.min(
      (H - top - bottom - pad * (cols[0].length - 1)) / total,
      (H - top - bottom - pad * (cols[1].length - 1)) / total,
      (H - top - bottom - pad * (bnodes.length - 1)) / total);
    for (let ci = 0; ci < 2; ci++) {
      const c = cols[ci];
      let y = top + (H - top - bottom - (total * scale + pad * (c.length - 1))) / 2;
      for (const n of c) { n.x = colX[ci]; n.y = y; n.h = Math.max(2, n.value * scale); y += n.h + pad; }
    }
    for (const b of bnodes) b.x = colX[2];
    const y2Start = top + (H - top - bottom - (total * scale + pad * (bnodes.length - 1))) / 2;

    // --- statische Wege Teil → Bereich
    const links0 = [];
    for (const o of themen) {
      let l = links0.find((x) => x.a === o.tn && x.b === o.bn);
      if (!l) { l = { a: o.tn, b: o.bn, v: 0 }; links0.push(l); }
      l.v += o.t.erwartung;
    }
    links0.sort((p, q) => p.a.y - q.a.y || p.b.y - q.b.y);
    for (const n of Object.values(nodes)) { n.oy = n.y; n.iy = n.y; }
    const bez = (x1, y1, x2, y2) => { const xm = (x1 + x2) / 2; return `M${x1},${y1.toFixed(1)} C${xm},${y1.toFixed(1)} ${xm},${y2.toFixed(1)} ${x2},${y2.toFixed(1)}`; };
    let paths0 = "";
    links0.forEach((l, i) => {
      const w = Math.max(1, l.v * scale);
      const y1 = l.a.oy + w / 2, y2 = l.b.iy + w / 2;
      l.a.oy += w; l.b.iy += w;
      const x1 = l.a.x + nodeW, x2 = l.b.x;
      const len = Math.round(Math.hypot(x2 - x1, y2 - y1) * 1.25 + 40);
      paths0 += `<path class="fx-sankey-link fx-draw" data-a="${esc(l.a.key)}" data-b="${esc(l.b.key)}" data-k="0:${i}" ` +
        `d="${bez(x1, y1, x2, y2)}" style="stroke:${l.a.farbe};stroke-width:${w.toFixed(1)};--len:${len};animation-delay:${(i * 0.015).toFixed(2)}s"/>`;
    });

    // --- Geometrie je Frame: Bucket je Thema, Knoten rechts, Wege Bereich → Thema → Bucket
    const themeQuote = (t, fr) => {
      const qs = t.ids.map((id) => fr.werte[id]).filter(Boolean).map((w) => w.q);
      return qs.length ? qs.reduce((s, x) => s + x, 0) / qs.length : null;
    };
    function geom(fi) {
      const fr = sk.frames[fi];
      for (const o of themen) { o.q = themeQuote(o.t, fr); o.bk = bucketOf(o.q); o.bi = BUCKETS.findIndex((b) => b.key === o.bk); }
      const val = {}; BUCKETS.forEach((b) => { val[b.key] = 0; });
      for (const o of themen) val[o.bk] += o.t.erwartung;
      const nodeG = {};
      let y = y2Start;
      for (const b of bnodes) { const h = Math.max(2, val[b.bk] * scale); nodeG[b.bk] = { y, h, v: val[b.bk], oy: y }; y += h + pad; }
      // Ausgang je Bereich: nach Bucket sortiert (weniger Überkreuzungen)
      const out = {};
      for (const o of themen) (out[o.bn.key] = out[o.bn.key] || []).push(o);
      const off = new Map();
      for (const [k, arr] of Object.entries(out)) {
        arr.sort((p, q) => p.bi - q.bi || p.idx - q.idx);
        let yy = nodes[k].y;
        for (const o of arr) { const w = Math.max(1, o.t.erwartung * scale); off.set(o, { y1: yy + w / 2, w }); yy += w; }
      }
      // Eingang je Bucket: nach Lage des Bereichs
      const links = new Array(themen.length);
      for (const b of bnodes) {
        const arr = themen.filter((o) => o.bk === b.bk).sort((p, q) => p.bn.y - q.bn.y || off.get(p).y1 - off.get(q).y1);
        let yy = nodeG[b.bk].y;
        for (const o of arr) { const e = off.get(o); links[o.idx] = { y1: e.y1, y2: yy + e.w / 2, w: e.w, bk: o.bk }; yy += e.w; }
      }
      return { nodeG, links };
    }

    // --- Markup
    let paths1 = "";
    themen.forEach((o, i) => {
      paths1 += `<path class="fx-sankey-link" data-a="${esc(o.bn.key)}" data-b="" data-k="1:${i}" d="" style="stroke:var(--muted);stroke-width:1"/>`;
    });
    let rects = "";
    for (const n of Object.values(nodes)) {
      const left = n.col === 0;
      const lx = left ? n.x - 8 : n.x + nodeW + 8;
      const anchor = left ? "end" : "start";
      if (n.col < 2) {
        rects += `<g class="fx-sankey-node" data-key="${esc(n.key)}"><rect x="${n.x}" y="${n.y.toFixed(1)}" width="${nodeW}" height="${n.h.toFixed(1)}" rx="3" style="fill:${n.farbe}"/>` +
          `<text class="fx-sankey-label" x="${lx}" y="${(n.y + n.h / 2 - (n.h > 22 ? 3 : -4)).toFixed(1)}" text-anchor="${anchor}">${esc(n.label)}</text>` +
          (n.h > 22 ? `<text class="fx-sankey-val" x="${lx}" y="${(n.y + n.h / 2 + 10).toFixed(1)}" text-anchor="${anchor}">${de(n.value)} P.</text>` : "") + `</g>`;
      } else {
        rects += `<g class="fx-sankey-node" data-key="${esc(n.key)}" id="fxSkN_${n.bk}"><rect x="${n.x}" y="0" width="${nodeW}" height="2" rx="3" style="fill:${n.farbe}"/>` +
          `<text class="fx-sankey-label" x="${lx}" y="0" text-anchor="start">${esc(n.label)}</text>` +
          `<text class="fx-sankey-val" x="${lx}" y="0" text-anchor="start"></text></g>`;
      }
    }
    const tlDots = sk.frames.map((fr, i) => {
      const lab = i === 0 ? "Start" : fr.label.split(" · ")[0];
      return `<button type="button" class="fx-tl-dot" data-f="${i}" title="${esc(fr.label)}"><i></i><span>${esc(lab)}</span></button>`;
    }).join("");
    host.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" class="fx-svg" role="img" aria-label="Sankey: erwartete Klausurpunkte nach Bereich und eigenem Stand, animiert über die Übungsklausuren">
        <text class="fx-small" x="${colX[0] + nodeW}" y="9" text-anchor="end">Klausurteil</text>
        <text class="fx-small" x="${colX[1] + nodeW / 2}" y="9" text-anchor="middle">Bereich (KE / Lektion)</text>
        <text class="fx-small" x="${colX[2]}" y="9">eigener Stand</text>
        ${paths0}${paths1}${rects}
      </svg>
      <div class="fx-controls">
        <button class="fx-btn" id="fxSkPlay" type="button">▶ Abspielen</button>
        <span class="fx-frame-label" id="fxSkLabel"></span>
      </div>
      <div class="fx-tl" id="fxSkTl"><div class="fx-tl-line"><div class="fx-tl-prog" id="fxSkProg"></div></div>${tlDots}</div>
      <div class="split-row" id="fxSkChips"></div>`;

    const svg = host.querySelector("svg");
    const linkEls = [...svg.querySelectorAll('.fx-sankey-link[data-k^="1:"]')];
    const nodeEl = {};
    for (const b of bnodes) {
      const g = document.getElementById("fxSkN_" + b.bk);
      nodeEl[b.bk] = { rect: g.querySelector("rect"), label: g.querySelector(".fx-sankey-label"), val: g.querySelector(".fx-sankey-val") };
    }
    const lx2 = colX[2] + nodeW + 8;

    function paint(g) {
      themen.forEach((o, i) => {
        const l = g.links[i];
        const el = linkEls[i];
        el.setAttribute("d", bez(colX[1] + nodeW, l.y1, colX[2], l.y2));
        el.style.strokeWidth = l.w.toFixed(1);
      });
      for (const b of bnodes) {
        const n = g.nodeG[b.bk], e = nodeEl[b.bk];
        e.rect.setAttribute("y", n.y.toFixed(1)); e.rect.setAttribute("height", n.h.toFixed(1));
        e.label.setAttribute("y", (n.y + n.h / 2 - (n.h > 22 ? 3 : -4)).toFixed(1));
        e.val.setAttribute("y", (n.y + n.h / 2 + 10).toFixed(1));
        e.val.textContent = n.h > 22 ? de(n.v) + " P." : "";
      }
    }
    function setTargetStyle(fi) {
      const g = geom(fi);
      themen.forEach((o, i) => {
        const el = linkEls[i], bu = BUCKETS.find((b) => b.key === g.links[i].bk);
        el.style.stroke = bu.farbe;
        el.dataset.b = "S:" + bu.key;
      });
      return g;
    }
    const lerpG = (a, b, e) => ({
      nodeG: Object.fromEntries(Object.keys(b.nodeG).map((k) => [k, {
        y: a.nodeG[k].y + (b.nodeG[k].y - a.nodeG[k].y) * e, h: a.nodeG[k].h + (b.nodeG[k].h - a.nodeG[k].h) * e,
        v: a.nodeG[k].v + (b.nodeG[k].v - a.nodeG[k].v) * e }])),
      links: b.links.map((l, i) => { const p = a.links[i]; return { y1: p.y1 + (l.y1 - p.y1) * e, y2: p.y2 + (l.y2 - p.y2) * e, w: p.w + (l.w - p.w) * e, bk: l.bk }; }),
    });
    function updateChrome(fi, g) {
      const fr = sk.frames[fi];
      const lab = document.getElementById("fxSkLabel");
      if (lab) lab.innerHTML = `<b>${esc(fr.label)}</b>` + (fr.neu ? ` · geprüft: ${esc(fr.sub)}` : " · vor der ersten Übungsklausur");
      const n = sk.frames.length - 1;
      const prog = document.getElementById("fxSkProg");
      if (prog) prog.style.width = (n ? (100 * fi) / n : 0) + "%";
      host.querySelectorAll(".fx-tl-dot").forEach((d) => { const k = +d.dataset.f; d.classList.toggle("cur", k === fi); d.classList.toggle("past", k <= fi); });
      const v = (k) => g.nodeG[k].v;
      document.getElementById("fxSkChips").innerHTML =
        `<span class="chip ok">sicher: ${de(v("sicher"))} P.</span><span class="chip warn">wackelig: ${de(v("wackelig"))} P.</span>` +
        `<span class="chip bad">kritisch: ${de(v("kritisch"))} P.</span><span class="chip">ungeprüft: ${de(v("ungeprueft"))} P.</span>` +
        `<span class="chip info">Σ ${de(teile.reduce((s, t) => s + t.klausur_punkte, 0), 0)} Klausurpunkte</span>`;
    }
    function goSankey(fi, instant) {
    if (!sk.frames.length) return;
      sk.f = fi;
      const to = setTargetStyle(fi);
      updateChrome(fi, to);
      cancelAnimationFrame(sk.raf);
      const from = sk.cur || to;
      const dur = instant || reduceMotion ? 0 : 1000;
      const t0 = performance.now();
      const step = (now) => {
        const k = dur ? Math.min(1, (now - t0) / dur) : 1;
        const e = k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2;
        sk.cur = k < 1 ? lerpG(from, to, e) : to;
        paint(sk.cur);
        if (k < 1) sk.raf = requestAnimationFrame(step);
      };
      sk.raf = requestAnimationFrame(step);
    }
    function playSankey() {
    if (!sk.frames.length) return;
      if (sk.f >= sk.frames.length - 1) goSankey(0, true);
      sk.playing = true;
      const btn = document.getElementById("fxSkPlay");
      if (btn) { btn.textContent = "⏸ Pause"; btn.classList.add("on"); }
      const tick = () => {
        if (!sk.playing) return;
        if (sk.f >= sk.frames.length - 1) { stopSankey(); return; }
        goSankey(sk.f + 1);
        sk.timer = setTimeout(tick, 1500);
      };
      sk.timer = setTimeout(tick, 300);
    }

    sk.cur = null;
    sk.f = sk.frames.length - 1;
    goSankey(sk.f, true);  // Grundzustand = heutiger Stand (Wege zeichnen sich ein)
    svg.querySelectorAll(".fx-draw").forEach((p) => p.addEventListener("animationend", () => p.classList.remove("fx-draw")));
    document.getElementById("fxSkPlay").addEventListener("click", () => (sk.playing ? stopSankey() : playSankey()));
    document.getElementById("fxSkTl").addEventListener("click", (ev) => {
      const d = ev.target.closest(".fx-tl-dot");
      if (d) { stopSankey(); goSankey(+d.dataset.f); }
    });

    // --- Hover
    const all = svg.querySelectorAll(".fx-sankey-link");
    const highlight = (fn) => all.forEach((p) => { const on = fn(p); p.classList.toggle("hl", on); p.classList.toggle("dim", !on); });
    const clear = () => all.forEach((p) => p.classList.remove("hl", "dim"));
    svg.addEventListener("pointermove", (ev) => {
      const link = ev.target.closest(".fx-sankey-link");
      const node = ev.target.closest(".fx-sankey-node");
      if (link) {
        const [lv, li] = link.dataset.k.split(":").map(Number);
        highlight((p) => p === link);
        if (lv === 0) {
          const l = links0[li];
          showTip(ev, `<b>${esc(l.a.label)} → ${esc(l.b.label)}</b>${de(l.v)} erwartete Punkte`);
        } else {
          const o = themen[li];
          showTip(ev, `<b>${esc(o.bn.label)} · ${esc(short(o.t.thema, 48))}</b>${de(o.t.erwartung)} erwartete Punkte<br>` +
            `Quote: ${o.q == null ? "noch nicht geprüft" : pct(o.q)} → ${esc(BUCKETS.find((b) => b.key === o.bk).label)}`);
        }
      } else if (node) {
        const key = node.dataset.key;
        const n = nodes[key];
        const verbunden = new Set([key]);
        all.forEach((p) => { if (p.dataset.a === key) verbunden.add(p.dataset.b); if (p.dataset.b === key) verbunden.add(p.dataset.a); });
        highlight((p) => p.dataset.a === key || p.dataset.b === key ||
          (n.col === 2 && verbunden.has(p.dataset.b)) || (n.col === 0 && verbunden.has(p.dataset.a)));
        const v = n.col === 2 ? sk.cur.nodeG[n.bk].v : n.value;
        showTip(ev, `<b>${esc(n.label)}</b>${de(v)} erwartete Punkte`);
      } else { clear(); hideTip(); }
    });
    svg.addEventListener("pointerleave", () => { clear(); hideTip(); });

    // --- Autoplay beim ersten Sichtbarwerden (ab Start), danach direkt heutiger Stand
    if (!sk.io) {
      sk.io = onVisible(host, (vis) => {
        if (vis && !sk.seen && !reduceMotion) { sk.seen = true; setTimeout(() => { goSankey(0, true); playSankey(); }, 900); }
        else if (vis) sk.seen = true;
      });
    }
  }

  // ================================================================== Seite „Anforderungen & Statistik“
  const req = { teil: null, sort: { key: "potenzial", asc: false } };

  function kpiCard(teil) {
    const th = [...teil.themen].sort((a, b) => b.erwartung - a.erwartung);
    let cum = 0, n80 = 0;
    for (const t of th) { if (cum < 0.8 * teil.erwartung_summe) { cum += t.erwartung; n80++; } }
    const top3 = th.slice(0, 3).reduce((s, t) => s + t.erwartung, 0);
    const heute = teil.themen.reduce((s, t) => s + t.erwartung * (t.quote || 0), 0);
    const geprueft = teil.themen.filter((t) => t.quote != null).reduce((s, t) => s + t.erwartung, 0);
    const eaSum = teil.aufgaben.reduce((s, a) => s + a.punkte, 0);
    const eaDirekt = teil.aufgaben.filter((a) => a.bezug === "direkt").reduce((s, a) => s + a.punkte, 0);
    const corpus = teil.exams.reduce((s, e) => s + e.punkte, 0);
    return `<div class="card">
      <div class="kpi-kicker"><span><span class="fx-kpi-dot" style="background:${TEIL_FARBE[teil.key]}"></span>${esc(teil.label)}</span>
        <span class="chip info">${teil.exams.length} ${esc(teil.einheit)} · ${corpus} P.</span></div>
      <div class="kpi-val">${de(heute)} <span class="muted" style="font-size:1rem;font-weight:600">/ ${teil.klausur_punkte} P. erwartbar</span></div>
      <div class="progress-bar" title="Grün: erwartbar heute · Gelb: geprüft, aber noch nicht sicher · Grau: ungeprüft">
        <div class="seg-sitzt" style="width:${(100 * heute / teil.klausur_punkte).toFixed(1)}%"></div>
        <div class="seg-aufbau" style="width:${(100 * (geprueft - heute) / teil.klausur_punkte).toFixed(1)}%"></div>
      </div>
      <div class="fx-mini-row"><span>Top 3 Themen</span><b>${pct(top3 / teil.erwartung_summe)} der Punkte</b></div>
      <div class="fx-mini-row"><span>80 % der Punkte stecken in</span><b>${n80} von ${teil.themen.length} Themen</b></div>
      <div class="fx-mini-row"><span>Schon geprüfte Themen decken</span><b>${pct(geprueft / teil.erwartung_summe)} ab</b></div>
      <div class="fx-mini-row"><span>Modulaufgaben mit direktem Klausurbezug</span><b>${pct(eaDirekt / eaSum)} der EA-Punkte</b></div>
    </div>`;
  }

  function rankingChart() {
    const rows = [];
    for (const teil of A.teile) for (const t of teil.themen) rows.push({ ...t, teil: teil.key });
    rows.sort((a, b) => b.potenzial - a.potenzial);
    const top = rows.slice(0, 15);
    const W = 660, rowH = 22, x0 = 250, x1 = 600, H = top.length * rowH + 34;
    const xMax = Math.ceil(Math.max(...top.map((t) => t.erwartung)) / 2) * 2;
    const sx = (v) => x0 + (v / xMax) * (x1 - x0);
    let s = "";
    for (let v = 0; v <= xMax; v += 2) s += `<line class="fx-grid-line" x1="${sx(v)}" x2="${sx(v)}" y1="4" y2="${H - 26}" style="opacity:.5"/><text class="fx-axis" x="${sx(v)}" y="${H - 12}" text-anchor="middle">${v}</text>`;
    top.forEach((t, i) => {
      const y = 6 + i * rowH;
      const sicher = t.erwartung * (t.quote || 0);
      s += `<text class="fx-axis" x="${x0 - 8}" y="${y + 13}" text-anchor="end" style="fill:var(--text)"><tspan style="fill:${TEIL_FARBE[t.teil]};font-weight:700">${TEIL_KURZ[t.teil]}</tspan> ${esc(short(t.thema, 34))}</text>`;
      s += `<g class="fx-grow-x" style="animation-delay:${(i * 0.04).toFixed(2)}s">` +
        `<rect x="${x0}" y="${y + 3}" width="${(sx(sicher) - x0).toFixed(1)}" height="14" rx="3" style="fill:var(--green)"/>` +
        `<rect x="${sx(sicher).toFixed(1)}" y="${y + 3}" width="${(sx(t.erwartung) - sx(sicher)).toFixed(1)}" height="14" rx="3" style="fill:${bucketFarbe(t.quote)};opacity:.55"/></g>` +
        `<text class="fx-small" x="${sx(t.erwartung) + 5}" y="${y + 14}" style="fill:var(--text)">+${de(t.potenzial)} P.</text>`;
    });
    return `<svg viewBox="0 0 ${W} ${H}" class="fx-svg" role="img" aria-label="Ranking nach Punktepotenzial">${s}</svg>`;
  }

  function paretoChart(teil) {
    const th = [...teil.themen].sort((a, b) => b.erwartung - a.erwartung);
    const W = 660, H = 330, x0 = 100, x1 = 620, yT = 16, yB = 200;
    const bw = (x1 - x0) / th.length;
    const yMax = Math.ceil(Math.max(...th.map((t) => t.erwartung)) / 2) * 2;
    const sy = (v) => yB - (v / yMax) * (yB - yT);
    const sp = (p) => yB - p * (yB - yT);
    let s = "";
    for (let v = 0; v <= yMax; v += yMax > 10 ? 4 : 2) s += `<line class="fx-grid-line" x1="${x0}" x2="${x1}" y1="${sy(v)}" y2="${sy(v)}" style="opacity:.5"/><text class="fx-axis" x="${x0 - 6}" y="${sy(v) + 4}" text-anchor="end">${v}</text>`;
    for (const p of [0.5, 1]) s += `<text class="fx-axis" x="${x1 + 6}" y="${sp(p) + 4}">${p * 100} %</text>`;
    s += `<line x1="${x0}" x2="${x1}" y1="${sp(0.8)}" y2="${sp(0.8)}" style="stroke:var(--amber);stroke-dasharray:5 4;opacity:.8"/><text class="fx-small" x="${x1 + 6}" y="${sp(0.8) + 3}" style="fill:var(--amber)">80 %</text>`;
    let cum = 0;
    const pts = [];
    th.forEach((t, i) => {
      const x = x0 + i * bw;
      cum += t.erwartung;
      pts.push(`${(x + bw / 2).toFixed(1)},${sp(cum / teil.erwartung_summe).toFixed(1)}`);
      s += `<rect class="fx-grow" x="${(x + 3).toFixed(1)}" y="${sy(t.erwartung).toFixed(1)}" width="${(bw - 6).toFixed(1)}" height="${(yB - sy(t.erwartung)).toFixed(1)}" rx="3" ` +
        `style="fill:${bucketFarbe(t.quote)};opacity:.85;animation-delay:${(i * 0.035).toFixed(2)}s"><title>${esc(t.thema)}: ${de(t.erwartung)} P. erwartet · Quote ${t.quote == null ? "ungeprüft" : pct(t.quote)}</title></rect>`;
      s += `<text class="fx-small" transform="translate(${(x + bw / 2 + 3).toFixed(1)} ${yB + 8}) rotate(-50)" text-anchor="end">${esc(short(t.thema, 26))}</text>`;
    });
    const len = Math.round(x1 - x0 + 200);
    s += `<polyline class="fx-draw" points="${pts.join(" ")}" style="fill:none;stroke:var(--accent);stroke-width:2.2;--len:${len};animation-delay:.4s"/>`;
    s += pts.map((p) => `<circle cx="${p.split(",")[0]}" cy="${p.split(",")[1]}" r="2.8" style="fill:var(--accent)"/>`).join("");
    s += `<text class="fx-axis-title" transform="translate(${x0 - 34} ${(yT + yB) / 2}) rotate(-90)" text-anchor="middle">erwartete P. je Klausur</text>`;
    return `<svg viewBox="0 0 ${W} ${H}" class="fx-svg" role="img" aria-label="Pareto-Diagramm">${s}</svg>`;
  }

  function wilsonChart(teil) {
    const th = [...teil.themen].sort((a, b) => b.k / b.n - a.k / a.n || b.erwartung - a.erwartung);
    const W = 660, rowH = 19, x0 = 250, x1 = 610, H = th.length * rowH + 36;
    const sx = (p) => x0 + p * (x1 - x0);
    let s = "";
    for (let p = 0; p <= 1.0001; p += 0.25) s += `<line class="fx-grid-line" x1="${sx(p)}" x2="${sx(p)}" y1="2" y2="${H - 28}" style="opacity:.5"/><text class="fx-axis" x="${sx(p)}" y="${H - 14}" text-anchor="middle">${p * 100} %</text>`;
    th.forEach((t, i) => {
      const y = 10 + i * rowH;
      const col = TEIL_FARBE[teil.key];
      s += `<text class="fx-axis" x="${x0 - 8}" y="${y + 4}" text-anchor="end" style="fill:var(--text)">${esc(short(t.thema, 36))}</text>`;
      s += `<line x1="${sx(t.wilson[0])}" x2="${sx(t.wilson[1])}" y1="${y}" y2="${y}" style="stroke:${col};stroke-width:5;stroke-linecap:round;opacity:.3"/>`;
      s += `<circle cx="${sx(t.k / t.n)}" cy="${y}" r="5" style="fill:${col}"><title>${t.k}/${t.n} · 95-%-KI ${pct(t.wilson[0])}–${pct(t.wilson[1])}</title></circle>`;
      s += `<text class="fx-small" x="${x1 + 6}" y="${y + 3}">${t.k}/${t.n}</text>`;
    });
    return `<svg viewBox="0 0 ${W + 20} ${H}" class="fx-svg" role="img" aria-label="Häufigkeit mit Konfidenzintervall">${s}</svg>`;
  }

  function heatmap(teil) {
    const th = [...teil.themen].sort((a, b) => b.k - a.k || b.erwartung - a.erwartung);
    const maxP = Math.max(...th.flatMap((t) => (t.punkte ? Object.values(t.punkte) : [t.k ? t.gesamt / t.k : 0])));
    const col = TEIL_FARBE[teil.key];
    let h = `<table class="fx-heat"><thead><tr><th class="row">Thema</th>` +
      teil.exams.map((e) => `<th title="${esc(e.info)} (${e.punkte} P.)">${esc(e.label)}</th>`).join("") + `<th>k/n</th></tr></thead><tbody>`;
    for (const t of th) {
      h += `<tr><th class="row">${esc(t.thema)}</th>`;
      for (const e of teil.exams) {
        const p = t.punkte ? t.punkte[e.key] : (t.vorkommen.includes(e.key) ? null : undefined);
        if (p === undefined || p === 0) { h += `<td class="empty">·</td>`; continue; }
        const v = p == null ? t.gesamt / t.k : p;
        const a = 0.18 + 0.72 * (v / maxP);
        h += `<td style="background:color-mix(in srgb, ${col} ${Math.round(a * 100)}%, transparent);color:var(--text)" ` +
          `title="${esc(t.thema)} · ${esc(e.label)}: ${p == null ? "kam vor (Ø " + de(v) + " P.)" : p + " P."}">${p == null ? "●" : p}</td>`;
      }
      h += `<td class="kn">${t.k}/${t.n}</td></tr>`;
    }
    return h + `</tbody></table>`;
  }

  function anforderungsTabelle(teil) {
    const { key, asc } = req.sort;
    const val = (t) => (key === "thema" || key === "bereich" ? t[key] : key === "k" ? t.k / t.n : key === "quote" ? (t.quote ?? -1) : t[key]);
    const th = [...teil.themen].sort((a, b) => {
      const va = val(a), vb = val(b);
      const c = typeof va === "string" ? va.localeCompare(vb, "de") : va - vb;
      return asc ? c : -c;
    });
    const head = [["thema", "Thema"], ["bereich", "Bereich"], ["k", "Vorkommen"], ["avg_wenn", "Ø P. wenn dran"], ["erwartung", "Erwartung"],
      ["abfrage", "Typische Abfrage"], ["fundstelle", "Fundstelle"], ["quote", "Eigene Quote"], ["potenzial", "Potenzial"]];
    let h = `<div class="fx-scroll"><table class="fx-table" data-teil="${teil.key}"><thead><tr>` +
      head.map(([k, l]) => `<th data-sort="${k}" class="${k === key ? "sorted" + (asc ? " asc" : "") : ""}">${l}</th>`).join("") + `</tr></thead><tbody>`;
    for (const t of th) {
      h += `<tr><td>${esc(t.thema)}<div class="muted" style="font-size:.74rem">${t.ids.join(", ")}</div></td><td>${esc(t.bereich)}</td>` +
        `<td class="num">${t.k}/${t.n} <span class="muted">(${pct(t.k / t.n)})</span></td><td class="num">${de(t.avg_wenn)}</td>` +
        `<td class="num"><b>${de(t.erwartung, 2)}</b></td><td>${esc(t.abfrage)}</td><td class="muted">${esc(t.fundstelle)}</td>` +
        `<td class="num"><span class="fx-qbar"><span style="width:${Math.round(100 * (t.quote || 0))}%;background:${bucketFarbe(t.quote)}"></span></span>${t.quote == null ? "ungeprüft" : pct(t.quote)}</td>` +
        `<td class="num"><b>${de(t.potenzial, 2)}</b></td></tr>`;
    }
    return h + `</tbody></table></div>`;
  }

  function aufgabenBlock(teil) {
    const sum = teil.aufgaben.reduce((s, a) => s + a.punkte, 0);
    const per = {};
    if (!sum) return '<p class="muted">Noch keine Einsendearbeiten ausgewertet.</p>';
    for (const a of teil.aufgaben) { const k = BEZUG[a.bezug] ? a.bezug : "offen"; per[k] = (per[k] || 0) + a.punkte; }
    const order = ["direkt", "konzept", "indirekt", "keiner", "offen"].filter((k) => per[k]);
    let h = `<div class="fx-stack">` + order.map((k) => `<div title="${bezug(k).label}: ${per[k]} P." style="width:${(100 * per[k] / sum).toFixed(1)}%;background:${bezug(k).farbe}"></div>`).join("") + `</div>`;
    h += `<div class="legend" style="margin-bottom:8px">` + order.map((k) => `<span><b style="color:${bezug(k).farbe}">●</b> ${bezug(k).label} ${pct(per[k] / sum)} (${per[k]} P.)</span>`).join("") + `</div>`;
    h += `<div class="fx-scroll" style="max-height:300px">` + teil.aufgaben.map((a) =>
      `<div class="fx-ea"><b>${esc(a.ea)}</b><span>${esc(a.thema)}</span><span class="muted" style="text-align:right">${a.punkte} P.</span>` +
      `<span class="fx-tag" style="color:${bezug(a.bezug).farbe}">${bezug(a.bezug).label}</span></div>`).join("") + `</div>`;
    return h;
  }

  function abfrageBlock(teil) {
    let h = "";
    for (const a of teil.abfragearten) {
      const p = a.k / a.n;
      h += `<div class="fx-mini-row" style="border:0;padding-bottom:0"><span>${esc(a.label)}</span><b>${a.k}/${a.n}</b></div>` +
        `<div class="progress-bar" style="margin-top:4px"><div style="width:${(100 * p).toFixed(0)}%;background:${TEIL_FARBE[teil.key]}"></div></div>`;
    }
    if (teil.vorlaeufer) {
      h += `<div class="sub-head" style="margin-top:12px">Aufgaben mit Vorläufer in früheren Klausuren</div>`;
      for (const v of teil.vorlaeufer) {
        h += `<div class="fx-mini-row" style="border:0;padding-bottom:0"><span>${esc(v.label)}</span><b>${v.wiederholt}/${v.gesamt} P. (${pct(v.wiederholt / v.gesamt)})</b></div>` +
          `<div class="progress-bar" style="margin-top:4px"><div style="width:${(100 * v.wiederholt / v.gesamt).toFixed(0)}%;background:var(--green)"></div></div>`;
      }
    }
    h += (teil.fakten.length ? `<div class="sub-head" style="margin-top:12px">Belegte Fakten</div>` : "") + teil.fakten.map((f) => `<div class="fx-fact" style="border-color:${TEIL_FARBE[teil.key]}">${esc(f)}</div>`).join("");
    return h || '<p class="muted">Noch keine Abfragearten ausgezählt.</p>';
  }

  function renderReq() {
    const host = document.getElementById("reqContent");
    if (!host || !A.teile.length) return;
    const teil = A.teile.find((t) => t.key === req.teil) || A.teile[0];
    const quelle = A.score_quelle === "keine" ? `<span class="chip warn">keine Korrekturen gefunden</span>` :
      `<span class="chip ok">${A.events.length} korrigierte Übungsklausuren${A.score_quelle === "cache" ? " (Cache)" : ""}</span>`;
    host.innerHTML = `
      <section class="fx-kpis">${A.teile.map(kpiCard).join("")}</section>
      <section class="card" style="margin-bottom:14px">
        <div class="chart-head"><h2>Wo liegen die meisten erreichbaren Punkte? · Top 15 über alle Teile</h2>
          <div class="chart-head-right">${quote_legend()}${quelle}</div></div>
        ${rankingChart()}
        <div class="fx-note">Balkenlänge = erwartete Punkte je echter Klausur. <b>Grün</b> = davon heute schon erwartbar (Erwartung × eigene Quote), Rest = <b>Potenzial</b> (Zahl rechts). Sortiert nach Potenzial.</div>
      </section>
      <div class="toolbar"><div class="btn-group" id="reqTeilNav">
        ${A.teile.map((t) => `<button class="pill ${t.key === teil.key ? "active" : ""}" data-teil="${t.key}" type="button">${esc(t.label)}</button>`).join("")}
      </div><span class="filter-label">Detailansicht je Klausurteil</span></div>
      <section class="fx-grid">
        <div class="card"><div class="chart-head"><h2>Pareto: Erwartete Punkte je Thema</h2>${quote_legend()}</div>
          ${paretoChart(teil)}
          <div class="fx-note">Balken = erwartete Punkte je Klausur (Farbe = eigener Stand), Linie = kumulierter Anteil. Links der <b>80-%-Linie</b> liegt der Pflichtstoff.</div></div>
        <div class="card"><div class="chart-head"><h2>Häufigkeit mit 95-%-Konfidenzintervall</h2><span class="chip">Wilson, n = ${teil.exams.length}</span></div>
          ${wilsonChart(teil)}
          <div class="fx-note">Punkt = Anteil der ${esc(teil.einheit)}, in denen das Thema vorkam. Der Balken zeigt, wie unsicher das bei nur <b>${teil.exams.length}</b> Belegen ist: 1/${teil.exams.length} schließt eine hohe Wahrscheinlichkeit nicht aus.</div></div>
        <div class="card fx-wide"><div class="chart-head"><h2>Vorkommen je Altklausur</h2><span class="chip">${teil.themen[0].punkte ? "Zahl = Punkte" : "● = kam vor (Punkte je Klausur nicht einzeln belegt)"}</span></div>
          <div class="table-wrap">${heatmap(teil)}</div></div>
        <div class="card fx-wide"><div class="chart-head"><h2>Anforderungen nach Thema</h2><span class="chip">Spaltenkopf klicken zum Sortieren</span></div>
          ${anforderungsTabelle(teil)}</div>
        <div class="card"><div class="chart-head"><h2>${esc(teil.aufgaben_titel)} ↔ Klausur</h2></div>${aufgabenBlock(teil)}
          <div class="fx-note">Anteil der Punkte der Modulaufgaben, die ein Klausurthema direkt, nur als Konzept oder indirekt treffen.</div></div>
        <div class="card"><div class="chart-head"><h2>Abfragearten & Wiederholungen</h2></div>${abfrageBlock(teil)}</div>
      </section>
      <section class="card">
        <div class="chart-head"><h2>Methode & Grenzen</h2></div>
        <ul class="fx-method">
          <li><b>Erwartung je Thema</b> = Klausurpunkte × mittlerer Punkteanteil des Themas über alle unabhängigen ${esc(teil.einheit)} (fehlt das Thema, zählt 0). Sätze mit verschiedener Gesamtpunktzahl werden dadurch vergleichbar.</li>
          <li><b>Eigene Quote</b> = erreichte ÷ maximale Punkte aller Übungsklausur-Aufgaben zu den Themen-IDs (aus <code>korrektur.md</code>). Eine Themen-ID kann mehrere Klausurthemen umfassen.</li>
          <li><b>Potenzial</b> = Erwartung × (1 − Quote); ungeprüfte Themen zählen mit Quote 0.</li>
          <li><b>Konfidenzintervall</b> nach Wilson (95 %). Bei wenigen Belegen sind Häufigkeiten ein Hinweis, keine Vorhersage. Mustersätze, die nur Varianten eines Satzes sind, zählen einmal.</li>
          <li>Quelle der Häufigkeiten: <code>00_tools/anforderungen.json</code> oder <code>&lt;Modul&gt;/00_start/altklausur_statistik.md</code>. Gesperrte Generalproben zählen nicht mit.</li>
        </ul>
      </section>`;
    host.querySelector("#reqTeilNav").addEventListener("click", (ev) => {
      const b = ev.target.closest("button[data-teil]");
      if (!b) return;
      req.teil = b.dataset.teil;
      renderReq();
    });
    host.querySelector(".fx-table thead").addEventListener("click", (ev) => {
      const th = ev.target.closest("th[data-sort]");
      if (!th) return;
      const k = th.dataset.sort;
      req.sort = req.sort.key === k ? { key: k, asc: !req.sort.asc } : { key: k, asc: k === "thema" || k === "bereich" };
      renderReq();
    });
  }

  function quote_legend() {
    return `<div class="legend"><span class="l-sitzt">≥ 50 %</span><span class="l-geuebt">25–50 %</span><span class="l-err0">&lt; 25 %</span><span class="l-plan">ungeprüft</span></div>`;
  }

  // ================================================================== Geschafft: alle erledigten Blöcke über die Zeit
  const G_MOD = {
    ...Object.fromEntries(MODS.map((c) => { const i = payload.stats.modules[c].index % 6; return [c, { label: esc(c), farbe: `var(--mod-${i})`, cls: `l-mi${i}`, nr: i }]; })),
    beide: { label: MODS.length > 2 ? "mehrere Module" : "beide Module", farbe: "var(--g-beide)", cls: "l-gbeide", nr: "b" },
  };
  const G_ART = {
    lernblock: ["Lernblock", "Lernblöcke"], wiederholung: ["Wiederholung", "Wiederholungen"],
    nacharbeit: ["Nacharbeit", "Nacharbeiten"], klausur: ["Übungsklausur", "Übungsklausuren"],
  };
  const gListe = (mod) => (payload.stats.geschafft || []).filter((b) => mod === "all" || b.modul === mod || b.modul === "beide");
  const gTag = (iso) => Math.round(Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)) / 864e5);
  const gDatum = (t) => { const d = new Date(t * 864e5); return String(d.getUTCDate()).padStart(2, "0") + "." + String(d.getUTCMonth() + 1).padStart(2, "0") + "."; };
  const gName = (b) => [b.modul === "beide" ? "" : b.modul, G_ART[b.art][0], b.nr, b.thema].filter(Boolean).join(" ");
  const gLegende = (id, liste) => {
    const mods = [...MODS, "beide"].filter((m) => liste.some((b) => b.modul === m));
    document.getElementById(id).innerHTML = mods.length > 1 ? mods.map((m) => `<span class="${G_MOD[m].cls}">${G_MOD[m].label}</span>`).join("") : "";
    return mods;
  };

  /** Weiche Kurve, die nie unter den vorigen Wert fällt (monotone kubische Interpolation). */
  function gKurve(pts) {
    const n = pts.length, d = [], m = [];
    for (let i = 0; i < n - 1; i++) d.push((pts[i + 1][1] - pts[i][1]) / (pts[i + 1][0] - pts[i][0]));
    for (let i = 0; i < n; i++) m.push(i === 0 ? d[0] : i === n - 1 ? d[n - 2] : d[i - 1] * d[i] <= 0 ? 0 : (2 * d[i - 1] * d[i]) / (d[i - 1] + d[i]));
    let s = `${pts[0][0].toFixed(1)},${pts[0][1].toFixed(1)}`;
    for (let i = 0; i < n - 1; i++) {
      const h = (pts[i + 1][0] - pts[i][0]) / 3;
      s += ` C${(pts[i][0] + h).toFixed(1)},${(pts[i][1] + m[i] * h).toFixed(1)} ${(pts[i + 1][0] - h).toFixed(1)},${(pts[i + 1][1] - m[i + 1] * h).toFixed(1)} ${pts[i + 1][0].toFixed(1)},${pts[i + 1][1].toFixed(1)}`;
    }
    return s;
  }

  function renderGeschafft(mod) {
    const el = document.getElementById("fxGeschafft");
    if (!el) return;
    const liste = gListe(mod);
    const mods = gLegende("fxGeschafftLegende", liste);
    if (!liste.length) { el.innerHTML = '<p class="muted">Noch keine erledigten Blöcke.</p>'; return; }
    const t0 = gTag(liste[0].datum);
    const t1 = Math.max(t0 + 1, gTag(liste[liste.length - 1].datum), gTag(payload.stats.date));
    const tage = [];
    const summe = Object.fromEntries(mods.map((m) => [m, 0]));
    for (let t = t0; t <= t1; t++) {
      const neu = liste.filter((b) => gTag(b.datum) === t);
      neu.forEach((b) => { summe[b.modul]++; });
      tage.push({ t, neu, stand: { ...summe }, ges: mods.reduce((s, m) => s + summe[m], 0) });
    }
    const n = liste.length;
    const lerntage = tage.filter((d) => d.neu.length).length;
    const tageBisher = tage.length - (tage[tage.length - 1].neu.length ? 0 : 1); // heute zählt erst mit einem erledigten Block
    const ziel = (Math.floor(n / 10) + 1) * 10;

    const W = 560, H = 250, l = 30, r = 34, o = 22, u = 24;
    const schritt = [5, 10, 20, 50, 100].find((s) => ziel / s <= 5) || 200;
    const yMax = Math.ceil(ziel / schritt) * schritt;
    const x = (t) => l + ((W - l - r) * (t - t0)) / (t1 - t0);
    const y = (v) => o + (H - o - u) * (1 - v / yMax);
    const p = [`<svg viewBox="0 0 ${W} ${H}" class="fx-svg" role="img" aria-label="${n} erledigte Blöcke seit ${gDatum(t0)}">`];
    for (let v = 0; v <= yMax; v += schritt) {
      p.push(`<line x1="${l}" x2="${W - r}" y1="${y(v)}" y2="${y(v)}" class="fx-grid-line"/><text x="${l - 7}" y="${y(v) + 4}" class="fx-axis" text-anchor="end">${v}</text>`);
    }
    const jeder = Math.max(1, Math.ceil((t1 - t0) / 8));
    for (let t = t1; t >= t0; t -= jeder) p.push(`<text x="${x(t)}" y="${H - 6}" class="fx-small" text-anchor="middle">${gDatum(t)}</text>`);
    p.push("<defs>" + mods.map((m) => `<linearGradient id="gVerlauf${G_MOD[m].nr}" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="${G_MOD[m].farbe}" stop-opacity="0.55"/><stop offset="100%" stop-color="${G_MOD[m].farbe}" stop-opacity="0.12"/></linearGradient>`).join("") + '</defs><g class="g-wisch">');
    let unten = tage.map((d) => [x(d.t), y(0)]);
    const texte = [];
    const summeBis = tage.map(() => 0);
    for (const m of mods) {
      const oben = tage.map((d, i) => [x(d.t), y((summeBis[i] += d.stand[m]))]);
      const kante = gKurve(oben);
      p.push(`<path d="M${kante} L${gKurve([...unten].reverse())} Z" fill="url(#gVerlauf${G_MOD[m].nr})"/>`);
      p.push(`<path d="M${kante}" fill="none" stroke="${G_MOD[m].farbe}" stroke-width="2.5" stroke-linejoin="round" stroke-linecap="round"/>`);
      const k = tage.length - 1, hoehe = unten[k][1] - oben[k][1];
      if (mods.length > 1 && hoehe > 34) texte.push(`<text x="${W - r - 12}" y="${unten[k][1] - hoehe * 0.42}" class="g-flaechentext" text-anchor="end">${G_MOD[m].label}: ${summe[m]}</text>`);
      unten = oben;
    }
    p.push(...texte);
    // Meilensteine: Tag, an dem der 10., 20., 30. … Block erledigt war
    for (let z = 10; z <= n; z += 10) {
      const d = tage.find((q) => q.ges >= z);
      if (d.t === t1) continue;
      p.push(`<circle cx="${x(d.t)}" cy="${y(d.ges)}" r="10" class="g-stein"/><text x="${x(d.t)}" y="${y(d.ges) + 3.4}" class="g-steinzahl" text-anchor="middle">${z}</text>`);
    }
    p.push(`<circle cx="${x(t1)}" cy="${y(n)}" r="5.5" fill="var(--text)" stroke="var(--card)" stroke-width="2"/><text x="${x(t1)}" y="${y(n) - 11}" class="g-ende" text-anchor="middle">${n}</text></g>`);
    p.push(`<line class="g-kreuz" y1="${o}" y2="${H - u}" visibility="hidden"/><rect class="g-flaeche" x="${l - 8}" y="${o}" width="${W - l - r + 16}" height="${H - o - u}" fill="transparent"/></svg>`);

    const arten = Object.entries(G_ART).map(([a, [ez, mz]]) => [liste.filter((b) => b.art === a).length, ez, mz])
      .filter(([c]) => c).map(([c, ez, mz]) => `<div><b>${c}</b>${c === 1 ? ez : mz}</div>`).join("");
    const heute = liste.filter((b) => b.datum === payload.stats.date).length;
    el.innerHTML = `<div class="g-kopf"><div class="g-zahl">${n}</div><div class="g-text">${n === 1 ? "Block" : "Blöcke"} geschafft<span>an ${lerntage} von ${tageBisher} Tagen gelernt</span></div>`
      + (heute ? `<div class="g-heute"><b>+${heute}</b>heute</div>` : "") + "</div>"
      + `<div class="g-fort"><div><i style="width:${(10 - (ziel - n)) * 10}%"></i></div>noch ${ziel - n} bis ${ziel}</div>`
      + p.join("") + `<div class="g-arten">${arten}</div>`;

    const svg = el.querySelector("svg"), kreuz = el.querySelector(".g-kreuz"), flaeche = el.querySelector(".g-flaeche");
    flaeche.addEventListener("pointermove", (ev) => {
      const b = svg.getBoundingClientRect();
      const px = ((ev.clientX - b.left) * W) / b.width;
      const i = Math.max(0, Math.min(tage.length - 1, Math.round(((px - l) / (W - l - r)) * (t1 - t0))));
      const d = tage[i];
      kreuz.setAttribute("x1", x(d.t)); kreuz.setAttribute("x2", x(d.t)); kreuz.setAttribute("visibility", "visible");
      showTip(ev, `<b>${gDatum(d.t)} · ${d.ges} geschafft</b>${d.neu.length ? d.neu.map((q) => esc(gName(q))).join("<br>") : "kein Block an diesem Tag"}`);
    });
    flaeche.addEventListener("pointerleave", () => { hideTip(); kreuz.setAttribute("visibility", "hidden"); });
  }

  const LB_MAX = 14;
  function renderLernbloecke(mod) {
    const el = document.getElementById("fxLernbloecke");
    if (!el) return;
    const alle = gListe(mod).filter((b) => b.art !== "klausur" && b.pct != null);
    const liste = alle.slice(-LB_MAX);
    gLegende("fxLernblockLegende", liste);
    if (!liste.length) { el.innerHTML = '<p class="muted">Noch keine ausgewerteten Lernblöcke.</p>'; return; }
    const W = 560, H = 250, l = 40, r = 8, o = 20, u = 46;
    const y = (v) => o + (H - o - u) * (1 - v / 100);
    const slot = (W - l - r) / Math.max(liste.length, 6), bw = Math.min(24, slot * 0.6);
    const p = [`<svg viewBox="0 0 ${W} ${H}" class="fx-svg" role="img" aria-label="Ergebnis je Lernblock, Nacharbeit und Wiederholung">`];
    const heute = liste.filter((b) => b.datum === payload.stats.date).length;
    if (heute) {
      const bx = l + slot * (liste.length - heute), mitte = bx + (slot * heute) / 2;
      p.push(`<rect x="${bx}" y="0" width="${slot * heute}" height="${H}" rx="8" class="g-heuteband"/><text x="${mitte}" y="13" class="g-wert" text-anchor="middle">${heute > 1 ? `heute: ${heute} Blöcke` : "heute"}</text>`);
    }
    for (const v of [0, 25, 50, 75, 100]) {
      p.push(`<line x1="${l}" x2="${W - r}" y1="${y(v)}" y2="${y(v)}" class="fx-grid-line"/><text x="${l - 7}" y="${y(v) + 4}" class="fx-axis" text-anchor="end">${v} %</text>`);
    }
    liste.forEach((b, i) => {
      const cx = l + slot * (i + 0.5), x0 = cx - bw / 2, x1 = cx + bw / 2, yo = Math.min(y(b.pct), y(0) - 4), y0 = y(0);
      p.push(`<g class="g-saeule" data-i="${i}"><rect x="${cx - slot / 2}" y="${o - 16}" width="${slot}" height="${H - o + 14}" fill="transparent"/>`
        + `<path class="fx-grow" d="M${x0},${y0}V${yo + 4}Q${x0},${yo} ${x0 + 4},${yo}H${x1 - 4}Q${x1},${yo} ${x1},${yo + 4}V${y0}Z" fill="${G_MOD[b.modul].farbe}"/>`
        + `<text x="${cx}" y="${yo - 6}" class="g-wert" text-anchor="middle">${de(b.pct, 0)}</text>`
        + `<text x="${cx}" y="${y0 + 15}" class="fx-axis" text-anchor="middle">${b.art === "nacharbeit" ? "N " : ""}${esc(b.nr)}</text>`
        + `<text x="${cx}" y="${y0 + 28}" class="fx-small" text-anchor="middle">${esc(b.thema)}</text>`
        + `<text x="${cx}" y="${y0 + 40}" class="fx-small" text-anchor="middle">${gDatum(gTag(b.datum))}</text></g>`);
    });
    p.push("</svg>");
    const rest = alle.length > liste.length ? `Die letzten ${liste.length} von ${alle.length}. ` : "";
    el.innerHTML = p.join("") + `<div class="fx-note">${rest}L = Lernblock, N = Nacharbeit, W = Wiederholung. Säule = Punkte im ganzen Blatt in %. Ob ein Thema frei wird, entscheiden Stufe 3 und die Wiederholung (siehe Freigabeliste).</div>`;
    el.querySelectorAll(".g-saeule").forEach((g) => {
      const b = liste[+g.dataset.i];
      g.addEventListener("pointermove", (ev) => showTip(ev, `<b>${esc(gName(b))} · ${gDatum(gTag(b.datum))}</b>${esc(b.titel)}<br>Gesamt: ${de(b.pct)} %${b.stufe3 != null ? `<br>Stufe 3: ${de(b.stufe3)} % (nötig: 60 %)` : ""}`));
      g.addEventListener("pointerleave", hideTip);
    });
  }

  // ================================================================== Routing
  function applyRoute() {
    const isReq = location.hash === "#anforderungen" && A.teile.length > 0;
    const main = document.getElementById("pageMain"), reqPage = document.getElementById("pageReq");
    if (!main || !reqPage) return;
    const wasReq = !reqPage.hidden;
    main.hidden = isReq;
    reqPage.hidden = !isReq;
    document.querySelectorAll("[data-page-link]").forEach((a) => a.classList.toggle("active", (a.dataset.pageLink === "req") === isReq));
    if (isReq) { renderReq(); if (!wasReq) window.scrollTo(0, 0); }
    else if (wasReq) {
      replay.mod = null; td.mod = null;
      const skEl = document.getElementById("fxSankey"); if (skEl) skEl.dataset.mod = "";
      if (window.FUExtras.lastMod) window.FUExtras.render(window.FUExtras.lastMod);
    }
  }
  window.addEventListener("hashchange", applyRoute);
  document.addEventListener("DOMContentLoaded", applyRoute);

  window.FUExtras = {
    lastMod: "all",
    render(mod) {
      this.lastMod = mod;
      if (location.hash === "#anforderungen" && A.teile.length) return;
      renderGeschafft(mod);
      renderLernbloecke(mod);
      if (!A.teile.length || document.body.classList.contains("einfach")) return;
      renderReplay(mod);
      render3D(mod);
      renderSankey(mod);
    },
  };
})();
