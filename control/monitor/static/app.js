const REASON = {
  ok: "allowed",
  bypass: "bypass (filter off)",
  replay: "replay",
  unauthorized_ip: "unauthorized IP",
  parse_error: "malformed request",
  no_nonce: "missing nonce",
  connect_fail: "target unreachable",
  no_wssecurity: "no WS-Security",
  incomplete_soap: "truncated SOAP",
};

const SEV = { block: "blocked", allow: "allowed", info: "info" };
const PAGES = ["live", "incidents", "history", "reports"];

let lastSeq = -1;
let lastFilterOn = true;
let seenAlertId = null;
let swReg = null;
let audioCtx = null;
let lastHistory = null;

function $(id) { return document.getElementById(id); }

function syncFilterBtn(on) {
  lastFilterOn = on !== false;
  const btn = $("btnFilterArm");
  if (!btn) return;
  btn.classList.toggle("filter-on", lastFilterOn);
  btn.classList.toggle("filter-off", !lastFilterOn);
  btn.textContent = lastFilterOn ? "Protection ON" : "Protection OFF";
  const banner = $("bypassBanner");
  if (banner) banner.classList.toggle("hidden", lastFilterOn);
}

async function toggleFilter() {
  const next = !lastFilterOn;
  try {
    const r = await fetch("/api/filter", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
      body: JSON.stringify({ on: next }),
    });
    const data = await r.json();
    if (data && typeof data.filter_on === "boolean") syncFilterBtn(data.filter_on);
  } catch (_) {
    /* UART thread will keep last confirmed state */
  }
}

function fmtUp(ms) {
  const s = Math.floor((Number(ms) || 0) / 1000);
  const m = Math.floor(s / 60);
  const h = Math.floor(m / 60);
  if (h) return `${h}h ${m % 60}m`;
  if (m) return `${m}m ${s % 60}s`;
  return `${s}s`;
}

function showPage(name) {
  const page = PAGES.includes(name) ? name : "live";
  PAGES.forEach((p) => {
    $("page-" + p)?.classList.toggle("active", p === page);
    document.querySelector(`.nav-link[data-page="${p}"]`)?.classList.toggle("active", p === page);
  });
  if (location.hash.replace("#", "") !== page) {
    history.replaceState(null, "", "#" + page);
  }
  if (page === "incidents" && lastHistory) {
    drawLineChart($("chartTimeline"), lastHistory.timeline || []);
    drawBars($("chartReasons"), lastHistory.reasons || []);
  }
}

function barList(el, rows, max) {
  el.innerHTML = rows.map(([label, val, cls]) => {
    const pct = max > 0 ? Math.min(100, (val / max) * 100) : 0;
    return `<li><span>${label}</span><div class="bar ${cls}"><i style="width:${pct}%"></i></div><b>${val}</b></li>`;
  }).join("");
}

function rowClass(ev) {
  if (ev.type === "block" || (ev.reason && ev.reason !== "ok" && ev.fwd === false)) return "block";
  if (ev.type === "info") return "info";
  return ev.fwd ? "ok" : "block";
}

function cssVar(name, fallback) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
}

function drawLineChart(canvas, series) {
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  const pad = { l: 36, r: 12, t: 16, b: 36 };
  const blocked = series.map((p) => p.blocked || 0);
  const allowed = series.map((p) => p.allowed || 0);
  const max = Math.max(1, ...blocked, ...allowed);
  const innerW = w - pad.l - pad.r;
  const innerH = h - pad.t - pad.b;

  ctx.strokeStyle = cssVar("--line", "#243044");
  ctx.fillStyle = cssVar("--muted", "#8b9bb4");
  ctx.font = "11px Segoe UI, sans-serif";
  ctx.beginPath();
  ctx.moveTo(pad.l, pad.t);
  ctx.lineTo(pad.l, h - pad.b);
  ctx.lineTo(w - pad.r, h - pad.b);
  ctx.stroke();
  ctx.fillText(String(max), 6, pad.t + 8);
  ctx.fillText("0", 12, h - pad.b);

  if (!series.length) {
    ctx.fillText("No stored events yet.", pad.l + 12, h / 2);
    return;
  }

  function path(values, color) {
    ctx.beginPath();
    values.forEach((v, i) => {
      const x = pad.l + (series.length === 1 ? innerW / 2 : (i / (series.length - 1)) * innerW);
      const y = pad.t + innerH - (v / max) * innerH;
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.stroke();
  }
  path(allowed, cssVar("--ok", "#3dd68c"));
  path(blocked, cssVar("--bad", "#ff6b6b"));

  const last = series[series.length - 1];
  const first = series[0];
  ctx.fillStyle = cssVar("--muted", "#8b9bb4");
  ctx.fillText((first.bucket || "").slice(11), pad.l, h - 10);
  ctx.textAlign = "right";
  ctx.fillText((last.bucket || "").slice(11), w - pad.r, h - 10);
  ctx.textAlign = "left";
  ctx.fillStyle = cssVar("--bad", "#ff6b6b");
  ctx.fillText("blocked", pad.l + 8, 12);
  ctx.fillStyle = cssVar("--ok", "#3dd68c");
  ctx.fillText("allowed", pad.l + 80, 12);
}

function drawBars(canvas, rows) {
  if (!canvas) return;
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);
  if (!rows.length) {
    ctx.fillStyle = cssVar("--muted", "#8b9bb4");
    ctx.font = "12px Segoe UI, sans-serif";
    ctx.fillText("No blocks in history.", 16, h / 2);
    return;
  }
  const max = Math.max(1, ...rows.map((r) => r.n));
  const rowH = Math.min(36, (h - 16) / rows.length);
  rows.forEach((r, i) => {
    const y = 10 + i * rowH;
    const bw = ((w - 180) * r.n) / max;
    ctx.fillStyle = "#1d2736";
    ctx.fillRect(160, y + 8, w - 180, 12);
    ctx.fillStyle = cssVar("--bad", "#ff6b6b");
    ctx.fillRect(160, y + 8, Math.max(2, bw), 12);
    ctx.fillStyle = cssVar("--muted", "#8b9bb4");
    ctx.font = "12px Segoe UI, sans-serif";
    ctx.fillText(REASON[r.reason] || r.reason, 10, y + 18);
    ctx.fillStyle = cssVar("--text", "#e8eef7");
    ctx.fillText(String(r.n), w - 28, y + 18);
  });
}

function toast(title, body) {
  const el = document.createElement("div");
  el.className = "toast";
  el.innerHTML = `<strong>${title}</strong><span>${body}</span>`;
  $("toasts").appendChild(el);
  setTimeout(() => el.remove(), 8000);
}

function alertPayload(alert) {
  const why = REASON[alert.reason] || alert.reason;
  const ip = alert.src || "unknown IP";
  return {
    title: `Blocked: ${why}`,
    body: `${ip} → ${alert.dev || "filter"} · ${alert.op || ""}`.trim(),
    tag: `ip-${ip}`,
  };
}

function unlockAudio() {
  if (!window.AudioContext && !window.webkitAudioContext) return;
  if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  if (audioCtx.state === "suspended") audioCtx.resume();
}

function beepBlock() {
  unlockAudio();
  if (!audioCtx) return;
  const t0 = audioCtx.currentTime;
  const osc = audioCtx.createOscillator();
  const gain = audioCtx.createGain();
  osc.type = "square";
  osc.frequency.setValueAtTime(880, t0);
  osc.frequency.setValueAtTime(660, t0 + 0.09);
  gain.gain.setValueAtTime(0.12, t0);
  gain.gain.exponentialRampToValueAtTime(0.001, t0 + 0.22);
  osc.connect(gain);
  gain.connect(audioCtx.destination);
  osc.start(t0);
  osc.stop(t0 + 0.23);
}

async function notifyBlock(alert) {
  const { title, body, tag } = alertPayload(alert);
  beepBlock();
  toast(title, body);
  if (swReg && Notification.permission === "granted") {
    swReg.active?.postMessage({ type: "block", title, body, tag });
    return;
  }
  if (window.Notification && Notification.permission === "granted") {
    try { new Notification(title, { body, tag }); } catch (_) { /* ignore */ }
  }
}

function handleAlert(s) {
  const a = s.last_alert;
  if (!a || !a.id) return;
  if (seenAlertId === null) {
    seenAlertId = a.id;
    return;
  }
  if (a.id > seenAlertId) {
    seenAlertId = a.id;
    notifyBlock(a);
    loadHistory();
  }
}

function renderLive(s) {
  if (!s || s.seq === lastSeq) {
    if (s) handleAlert(s);
    return;
  }
  lastSeq = s.seq;
  handleAlert(s);
  syncFilterBtn(s.filter_on !== false);

  $("linkDot").className = "dot " + (s.connected ? "on" : "off");
  $("linkLabel").textContent = s.connected ? "UART connected" : "UART disconnected";
  const resetTxt = s.resets ? ` · ${s.resets} resets` : "";
  $("linkMeta").textContent = `${s.port || "?"} · seq ${s.seq}${resetTxt}`;

  const rawEl = $("lastRaw");
  if (s.error) rawEl.textContent = s.error;
  else if (s.last_raw) rawEl.textContent = `last UART: ${s.last_raw}`;
  else rawEl.textContent = "waiting for the first UART line…";

  const lock = s.stats.lock || {};
  const cam = s.stats.cam || {};
  $("kpiFwd").textContent = (lock.fwd || 0) + (cam.fwd || 0);
  $("kpiBlk").textContent = s.stats.blk || 0;
  $("kpiRep").textContent = (lock.rep || 0) + (cam.rep || 0);
  $("kpiUnauth").textContent = (lock.unauth || 0) + (cam.unauth || 0);
  $("kpiUp").textContent = fmtUp(s.filter_up_ms);
  if (s.history) {
    $("kpiAtk").textContent = s.history.attackers || 0;
    $("kpiHistBlk").textContent = s.history.blocked || 0;
    $("kpiHistFwd").textContent = s.history.allowed || 0;
    $("kpiHistTot").textContent = s.history.total || 0;
  }
  renderHealth(s);

  const lmax = Math.max(1, lock.rx || 0, lock.fwd || 0, lock.rep || 0, lock.unauth || 0);
  const cmax = Math.max(1, cam.rx || 0, cam.fwd || 0, cam.nows || 0, cam.rep || 0);
  barList($("lockBars"), [
    ["Received", lock.rx || 0, ""],
    ["Forwarded", lock.fwd || 0, "ok"],
    ["Replay", lock.rep || 0, "warn"],
    ["Unauthorized", lock.unauth || 0, "bad"],
    ["Parse / nonce", lock.parse || 0, "warn"],
    ["Lock offline", lock.cnf || 0, "bad"],
  ], lmax);
  barList($("camBars"), [
    ["Received", cam.rx || 0, ""],
    ["Forwarded", cam.fwd || 0, "ok"],
    ["Replay", cam.rep || 0, "warn"],
    ["No WS-Sec", cam.nows || 0, "bad"],
    ["Truncated SOAP", cam.inc || 0, "warn"],
    ["Camera offline", cam.cnf || 0, "bad"],
  ], cmax);

  const feed = $("feed");
  const events = s.events || [];
  if (!events.length) {
    feed.innerHTML = '<p class="tag">No lock/camera events in this session. History is stored separately.</p>';
    return;
  }
  feed.innerHTML = events.map((ev) => {
    const title = ev.op || ev.info || ev.reason || ev.type;
    const why = REASON[ev.reason] || ev.reason || ev.type;
    return `<div class="row ${rowClass(ev)}">
      <span class="tag">${ev.dev || "sys"}</span>
      <span>${why}</span>
      <span>${title}</span>
      <span class="tag">${ev.src || ""} · ts ${ev.ts ?? ""}</span>
    </div>`;
  }).join("");
}

function healthStatus(h, connected) {
  if (h.last_fail && (!h.last_ok || h.last_fail > h.last_ok)) return ["bad", "target down"];
  if (h.fail_n > 0 && h.last_ok) return ["warn", "filter up, target flaky"];
  if (h.last_ok) return ["ok", "forwarding"];
  if (connected) return ["muted", "no forward yet"];
  return ["muted", "no data"];
}

function renderHealth(s) {
  const box = $("healthRow");
  if (!box) return;
  const h = s.health || {};
  const lock = h.lock || {};
  const cam = h.camera || {};
  const items = [
    ["Filter", s.connected
        ? (s.filter_on !== false ? ["ok", "protection on"] : ["warn", "bypass"])
        : ["bad", "UART down"],
      ["Port", s.port || "—"],
      ["Last UART", (s.last_rx_iso || "—").replace("T", " ").replace("Z", "").slice(0, 19)],
      ["Uptime", fmtUp(s.filter_up_ms)],
      ["Resets", String(s.resets || 0)]],
    ["Smart lock", healthStatus(lock, s.connected),
      ["Last forward", lock.last_ok || "none"],
      ["Last fail", lock.last_fail || "none"],
      ["Forwarded", String(lock.ok_n || 0)],
      ["connect_fail", String(lock.fail_n || 0)]],
    ["Camera", healthStatus(cam, s.connected),
      ["Last forward", cam.last_ok || "none"],
      ["Last fail", cam.last_fail || "none"],
      ["Forwarded", String(cam.ok_n || 0)],
      ["connect_fail", String(cam.fail_n || 0)]],
  ];
  box.innerHTML = items.map(([title, badge, ...rows]) => `
    <article class="health-card">
      <div class="hc-top">
        <h3>${title}</h3>
        <span class="badge ${badge[0]}">${badge[1]}</span>
      </div>
      <dl>${rows.map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join("")}</dl>
    </article>`).join("");
}

function renderIncidents(list) {
  const box = $("incidentCards");
  if (!box) return;
  if (!list || !list.length) {
    box.innerHTML = '<p class="tag">No incidents yet. A card appears when the filter blocks a request.</p>';
    return;
  }
  box.innerHTML = list.map((i) => `
    <article class="incident" data-ip="${i.src_ip || ""}" data-reason="${i.reason || ""}">
      <div class="ip">${i.src_ip || "unknown IP"}</div>
      <div class="why">${REASON[i.reason] || i.reason || "blocked"} · ${i.dev || "filter"}</div>
      <div class="meta">
        <div>first seen<br><strong>${(i.first_seen || "—").slice(0, 19)}</strong></div>
        <div>last seen<br><strong>${(i.last_seen || "—").slice(0, 19)}</strong></div>
        <div>count<br><span class="hits">${i.hits || 0}</span></div>
        <div>last op<br><strong>${i.last_op || "—"}</strong></div>
      </div>
    </article>`).join("");
  box.querySelectorAll(".incident").forEach((el) => {
    el.onclick = () => {
      $("fltIp").value = el.dataset.ip || "";
      $("fltReason").value = el.dataset.reason || "";
      $("fltSev").value = "block";
      showPage("history");
      loadHistory();
    };
  });
}

function histQuery() {
  const q = new URLSearchParams();
  const sev = $("fltSev").value;
  const reason = $("fltReason").value;
  const ip = $("fltIp").value.trim();
  if (sev) q.set("severity", sev);
  if (reason) q.set("reason", reason);
  if (ip) q.set("ip", ip);
  q.set("hours", "24");
  q.set("limit", "80");
  return q.toString();
}

function renderHistory(data) {
  lastHistory = data;
  if (data.summary) {
    $("kpiAtk").textContent = data.summary.attackers || 0;
    $("kpiHistBlk").textContent = data.summary.blocked || 0;
    $("kpiHistFwd").textContent = data.summary.allowed || 0;
    $("kpiHistTot").textContent = data.summary.total || 0;
  }
  drawLineChart($("chartTimeline"), data.timeline || []);
  drawBars($("chartReasons"), data.reasons || []);
  renderIncidents(data.incidents || []);

  const atk = $("attackerBody");
  const attackers = data.attackers || [];
  if (!attackers.length) {
    atk.innerHTML = '<tr><td colspan="5" class="tag">No source IPs stored.</td></tr>';
  } else {
    atk.innerHTML = attackers.map((a) => `
      <tr class="clickable" data-ip="${a.src_ip}">
        <td><code>${a.src_ip}</code></td>
        <td>${a.blocked || 0}</td>
        <td>${a.replay || 0}</td>
        <td>${a.unauth || 0}</td>
        <td>${(a.last_seen || "").slice(0, 19)} · ${REASON[a.last_reason] || a.last_reason || "—"}</td>
      </tr>`).join("");
    atk.querySelectorAll("tr[data-ip]").forEach((tr) => {
      tr.onclick = () => {
        $("fltIp").value = tr.dataset.ip;
        $("fltSev").value = "block";
        showPage("history");
        loadHistory();
      };
    });
  }

  const body = $("histBody");
  const rows = data.events || [];
  if (!rows.length) {
    body.innerHTML = '<tr><td colspan="6" class="tag">History is empty — waiting for the first UART event.</td></tr>';
    return;
  }
  body.innerHTML = rows.map((r) => `
    <tr class="${r.severity || ""}">
      <td>${r.recv_iso || ""}</td>
      <td>${r.src_ip ? `<code>${r.src_ip}</code>` : "—"}</td>
      <td>${r.dev || "—"}</td>
      <td>${REASON[r.reason] || r.reason || "—"}</td>
      <td><span class="chip ${r.severity || ""}">${SEV[r.severity] || r.severity}</span></td>
      <td>${r.op || r.info || "—"}</td>
    </tr>`).join("");
}

async function loadHistory() {
  const qs = histQuery();
  const csv = $("btnCsv");
  if (csv) csv.href = "/api/history.csv?" + qs;
  try {
    const r = await fetch("/api/history?" + qs + "&t=" + Date.now(), { cache: "no-store" });
    renderHistory(await r.json());
  } catch (_) {
    /* keep last view */
  }
}

function syncNotifyBtn() {
  const btn = $("btnNotify");
  if (!window.Notification) {
    btn.textContent = "Alerts not supported";
    btn.disabled = true;
    return;
  }
  const p = Notification.permission;
  btn.classList.toggle("on", p === "granted");
  if (p === "granted") btn.textContent = "Alerts on";
  else if (p === "denied") btn.textContent = "Alerts blocked";
  else btn.textContent = "Enable alerts";
}

async function enableNotify() {
  unlockAudio();
  if (!window.Notification) return;
  const perm = await Notification.requestPermission();
  if (perm === "granted" && navigator.serviceWorker) {
    try { swReg = await navigator.serviceWorker.register("/sw.js", { scope: "/" }); } catch (_) { /* fallback */ }
  }
  syncNotifyBtn();
}

async function pull() {
  try {
    const r = await fetch("/api/state?t=" + Date.now(), { cache: "no-store" });
    renderLive(await r.json());
  } catch (_) {
    $("linkDot").className = "dot off";
    $("linkLabel").textContent = "Dashboard offline";
  }
}

window.addEventListener("hashchange", () => showPage(location.hash.replace("#", "")));
document.addEventListener("click", unlockAudio, { once: true });
$("btnNotify").addEventListener("click", enableNotify);
$("btnFilterArm")?.addEventListener("click", toggleFilter);
$("btnFilter").addEventListener("click", loadHistory);
$("fltIp").addEventListener("keydown", (e) => { if (e.key === "Enter") loadHistory(); });
syncNotifyBtn();
showPage(location.hash.replace("#", "") || "live");
if (window.Notification && Notification.permission === "granted" && navigator.serviceWorker) {
  navigator.serviceWorker.register("/sw.js", { scope: "/" }).then((r) => { swReg = r; }).catch(() => {});
}

pull();
loadHistory();
setInterval(pull, 400);
setInterval(loadHistory, 4000);
try {
  const es = new EventSource("/api/stream");
  es.onmessage = (m) => {
    try { renderLive(JSON.parse(m.data)); } catch (_) { /* ignore */ }
  };
} catch (_) {
  /* polling remains */
}
