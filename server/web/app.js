// TiRail – Märklin-Modellbahnsteuerung
// Copyright (c) 2026 Taxis Instruments
"use strict";

const S = { locos: {}, turnouts: {}, signals: {}, switches: {}, sensors: {}, turntables: {}, accessories: {}, layout: null,
            tileDefs: {}, dirs: [], power: null, devices: [], can: null };
let ws = null;
const $ = (q) => document.querySelector(q);

// ------------------------------------------------------------ Verbindung
function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws`);
  ws.onopen = () => setStatus(true);
  ws.onclose = () => { setStatus(false); setTimeout(connect, 2000); };
  ws.onmessage = (ev) => onMessage(JSON.parse(ev.data));
}
function send(msg) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(msg)); }
function setStatus(ok) {
  const el = $("#status");
  el.textContent = ok ? "verbunden" : "getrennt";
  el.className = "status " + (ok ? "on" : "off");
}
function toast(text) {
  const t = $("#toast"); t.textContent = text; t.style.display = "block";
  clearTimeout(toast.h); toast.h = setTimeout(() => t.style.display = "none", 4000);
}

function byId(list) { const o = {}; for (const i of list) o[i.id] = i; return o; }

function onMessage(m) {
  switch (m.type) {
    case "state":
      S.locos = byId(m.locos); S.turnouts = byId(m.turnouts); S.signals = byId(m.signals);
      S.switches = byId(m.switches); S.sensors = byId(m.sensors || []); S.turntables = byId(m.turntables || []);
      S.layout = m.layout; S.tileDefs = m.tile_defs;
      S.dirs = m.directions; S.power = m.power; S.devices = m.devices; S.can = m.can;
      S.accessories = byId(m.accessories || []);
      renderAll(); renderTurntables(); renderAccessories(); break;
    case "power": S.power = m.on; if (m.overload) toast("Überlast / Kurzschluss – Gleis aus"); renderPower(); break;
    case "loco": S.locos[m.loco.id] = m.loco; updateLoco(m.loco); break;
    case "turnout": if (S.turnouts[m.id]) S.turnouts[m.id].state = m.state; renderItems(); drawPanel(); break;
    case "signal": if (S.signals[m.id]) S.signals[m.id].aspect = m.aspect; renderItems(); drawPanel(); break;
    case "switch": if (S.switches[m.id]) S.switches[m.id].on = m.on; renderItems(); drawPanel(); break;
    case "sensor": if (S.sensors[m.id]) S.sensors[m.id].occupied = m.occupied; renderItems(); drawPanel(); break;
    case "turntable": S.turntables[m.turntable.id] = m.turntable; renderTurntables(); break;
    case "accessory": S.accessories[m.accessory.id] = m.accessory; renderAccessory(m.accessory); break;
    case "layout": S.layout = m.layout; drawPanel(); break;
    case "devices": S.devices = m.devices; renderFooter(); break;
    case "error": toast(m.message); break;
  }
}

// ------------------------------------------------------------ Kopfzeile
function renderPower() {
  const b = $("#btnPower");
  b.className = "btn power " + (S.power === true ? "on" : S.power === false ? "off" : "");
  b.textContent = S.power === true ? "Gleis EIN" : S.power === false ? "Gleis AUS" : "Gleis ?";
}
$("#btnPower").onclick = () => send({ cmd: "power", on: S.power !== true });
$("#btnStopAll").onclick = () => send({ cmd: "stop_all" });

function renderFooter() {
  const dev = S.devices.map(d => `${d.name} (SW ${d.version})`).join(", ") || "keine Gleisbox gefunden";
  const can = S.can ? `CAN: ${S.can.interface} ${S.can.connected ? "ok" : "nicht verbunden"}` : "";
  $("#footer").textContent = `${can} · Geräte: ${dev}`;
}

// ------------------------------------------------------------ Fahrpult
const dragging = new Set();
function renderLocos() {
  const box = $("#locos"); box.innerHTML = "";
  for (const l of Object.values(S.locos)) {
    const c = document.createElement("div");
    c.className = "card"; c.id = "loco-" + l.id;
    const vmax = l.vmax || 1000;
    c.innerHTML = `
      <h3>${esc(l.name)}</h3>
      <div class="sub">Adresse ${l.address} · ${String(l.protocol || "mm").toUpperCase()}</div>
      <div class="speedrow">
        <input type="range" min="0" max="${vmax}" step="10" value="${l.speed}">
        <span class="speedval"></span>
      </div>
      <div class="row">
        <button class="btn dir" data-d="rev">◀</button>
        <button class="btn stop">Halt</button>
        <button class="btn dir" data-d="fwd">▶</button>
      </div>
      <div class="row fns"></div>`;
    const range = c.querySelector("input");
    let timer = null;
    range.addEventListener("pointerdown", () => dragging.add(l.id));
    range.addEventListener("pointerup", () => dragging.delete(l.id));
    range.addEventListener("input", () => {
      c.querySelector(".speedval").textContent = pct(range.value, vmax);
      if (!timer) timer = setTimeout(() => { timer = null;
        send({ cmd: "loco_speed", id: l.id, speed: +range.value }); }, 80);
    });
    range.addEventListener("change", () => send({ cmd: "loco_speed", id: l.id, speed: +range.value }));
    c.querySelectorAll(".dir").forEach(b => b.onclick = () =>
      send({ cmd: "loco_direction", id: l.id, direction: b.dataset.d }));
    c.querySelector(".stop").onclick = () => send({ cmd: "loco_speed", id: l.id, speed: 0 });
    const fns = c.querySelector(".fns");
    for (const f of (l.functions || [])) {
      const b = document.createElement("button");
      b.className = "btn fn"; b.dataset.fn = f.fn; b.textContent = f.name || ("F" + f.fn);
      if (f.momentary) {
        b.onpointerdown = () => send({ cmd: "loco_function", id: l.id, fn: f.fn, on: true });
        b.onpointerup = b.onpointerleave = () => send({ cmd: "loco_function", id: l.id, fn: f.fn, on: false });
      } else {
        b.onclick = () => send({ cmd: "loco_function", id: l.id, fn: f.fn,
                                 on: !(S.locos[l.id].functions_on || {})[f.fn] });
      }
      fns.appendChild(b);
    }
    box.appendChild(c);
    updateLoco(l);
  }
  if (!Object.keys(S.locos).length) box.innerHTML = '<p class="hint">Keine Loks angelegt.</p>';
}
function updateLoco(l) {
  const c = document.getElementById("loco-" + l.id);
  if (!c) return;
  const vmax = l.vmax || 1000;
  if (!dragging.has(l.id)) c.querySelector("input").value = l.speed;
  c.querySelector(".speedval").textContent = pct(dragging.has(l.id) ? c.querySelector("input").value : l.speed, vmax);
  c.querySelectorAll(".dir").forEach(b => b.classList.toggle("sel", b.dataset.d === l.direction));
  c.querySelectorAll(".fn").forEach(b => b.classList.toggle("on", !!(l.functions_on || {})[b.dataset.fn]));
}
const pct = (v, max) => Math.round(100 * v / max) + "%";
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[ch]));

// ------------------------------------------------------------ Listen
function aspectColor(a) {
  const s = String(a || "").toLowerCase();
  if (/hp0|sh0|rot|halt|stop/.test(s)) return "#da3633";
  if (/hp2|gelb|vr2|langsam/.test(s)) return "#d29922";
  if (/sh1|weiß|weiss|rangier/.test(s)) return "#e6e9ec";
  if (/hp1|grün|gruen|fahrt|go/.test(s)) return "#2ea043";
  return "#3d8bfd";
}
function renderItems() {
  const t = $("#turnouts"); t.innerHTML = "";
  for (const w of Object.values(S.turnouts)) {
    const d = item(w.name, w.state === "turn" ? "abzweigend" : "gerade",
      w.state === "turn" ? "#d29922" : "#2ea043");
    d.append(btn("Gerade", () => send({ cmd: "turnout", id: w.id, state: "straight" }), w.state === "straight"),
             btn("Abzweig", () => send({ cmd: "turnout", id: w.id, state: "turn" }), w.state === "turn"));
    t.appendChild(d);
  }
  const s = $("#signals"); s.innerHTML = "";
  for (const g of Object.values(S.signals)) {
    const d = item(g.name, g.aspect, aspectColor(g.aspect));
    for (const a of Object.keys(g.aspects || {}))
      d.append(btn(a, () => send({ cmd: "signal", id: g.id, aspect: a }), a === g.aspect));
    s.appendChild(d);
  }
  const sw = $("#switches"); sw.innerHTML = "";
  for (const o of Object.values(S.switches)) {
    const pulse = +o.pulse_ms > 0;
    const d = item(o.name, pulse ? (o.on ? "Impuls …" : `Impuls ${o.pulse_ms} ms`) : (o.on ? "ein" : "aus"),
                   o.on ? "#d29922" : "#8b949e");
    d.append(btn(pulse ? "Auslösen" : (o.on ? "Aus" : "Ein"),
                 () => send({ cmd: "switch", id: o.id, on: !o.on }), o.on));
    sw.appendChild(d);
  }
  const se = $("#sensors"); se.innerHTML = "";
  for (const b of Object.values(S.sensors)) {
    if (b.kind === "contact") {
      se.appendChild(item(b.name + " (Reed)", b.occupied ? "ausgelöst" : "bereit", b.occupied ? "#d29922" : "#8b949e"));
      continue;
    }
    const d = item(b.name + (b.kind === "block" ? " (Block)" : ""), b.occupied ? "besetzt" : "frei",
                   b.occupied ? "#f85149" : "#2ea043");
    if (b.kind === "block")
      d.append(btn(b.occupied ? "Freigeben" : "Besetzen",
                   () => send({ cmd: "sensor_set", id: b.id, occupied: !b.occupied })));
    se.appendChild(d);
  }
}
function renderTurntables() {
  const box = $("#turntables"); if (!box) return;
  box.innerHTML = "";
  $("#h-turntables").style.display = Object.keys(S.turntables).length ? "" : "none";
  for (const d of Object.values(S.turntables)) {
    const lage = !d.homed ? "nicht referenziert" :
      (d.track ? `Gleis ${d.track}` : "zwischen den Gleisen") + ` · ${d.angle.toFixed(1)}°`;
    const it = item(d.name, d.busy ? "fährt …  " + lage : lage, d.busy ? "#d29922" : d.homed ? "#2ea043" : "#8b949e");
    it.classList.add("tt");
    const tracks = Object.keys(d.tracks || {}).sort((x, y) => (+x) - (+y));
    for (const t of tracks)
      it.append(btn(`Gl. ${t}`, () => send({ cmd: "turntable", id: d.id, action: "track", track: t }), d.track === t));
    it.append(btn("◀", () => send({ cmd: "turntable", id: d.id, action: "step", dir: -1 })),
              btn("Wenden", () => send({ cmd: "turntable", id: d.id, action: "turn" })),
              btn("▶", () => send({ cmd: "turntable", id: d.id, action: "step", dir: 1 })),
              btn(d.busy ? "Halt" : "Referenz", () => send({ cmd: "turntable", id: d.id, action: d.busy ? "stop" : "home" })));
    box.appendChild(it);
  }
}
// ------------------------------------------------------------ Zubehör (TiH0-Funktionsmodelle)
// Die Bedienelemente kommen vom Server ("controls"), siehe docs/zubehoer.md.
let holding = null;          // gehaltene Taste: {timer, release}
let dragging_acc = null;     // Zubehör, dessen Schieberegler gerade bewegt wird
function accSend(id, c, value) {
  const m = { cmd: "accessory", id, action: c.action };
  if (value !== undefined) m.value = value; else if (c.value !== undefined) m.value = c.value;
  if (c.args) m.args = c.args;
  send(m);
}
function endHold() {
  if (!holding) return;
  clearInterval(holding.timer);
  if (holding.release) send({ cmd: "accessory", id: holding.id, action: holding.release.action, args: holding.release.args || {} });
  holding = null;
}
window.addEventListener("pointerup", endHold);
window.addEventListener("pointercancel", endHold);
window.addEventListener("blur", endHold);
function renderAccessories() {
  const box = $("#accessories"); if (!box) return;
  box.innerHTML = "";
  $("#tabAcc").style.display = Object.keys(S.accessories).length ? "" : "none";
  for (const a of Object.values(S.accessories)) renderAccessory(a);
}
function renderAccessory(a) {
  const box = $("#accessories"); if (!box) return;
  if (dragging_acc === a.id) return;
  let card = document.getElementById("acc-" + a.id);
  if (!card) { card = document.createElement("div"); card.className = "card acc"; card.id = "acc-" + a.id; box.appendChild(card); }
  const live = a.live || {};
  const color = live.online === false ? "#da3633" : a.busy ? "#d29922" : "#2ea043";
  card.innerHTML = `<h3><span class="dot" style="background:${color}"></span> ${esc(a.name)}</h3><div class="sub">${esc(a.status)}</div>`;
  const rows = new Map();
  for (const c of a.controls || []) {
    const key = c.row || "";
    if (!rows.has(key)) {
      if (key) { const l = document.createElement("div"); l.className = "rowlabel"; l.textContent = key; card.appendChild(l); }
      const r = document.createElement("div"); r.className = "row"; card.appendChild(r); rows.set(key, r);
    }
    rows.get(key).appendChild(accControl(a, c));
  }
}
function accControl(a, c) {
  if (c.kind === "slider") {
    const w = document.createElement("label"); w.className = "accslider";
    const val = document.createElement("span"); val.className = "speedval";
    const r = document.createElement("input"); r.type = "range"; r.min = c.min; r.max = c.max; r.value = c.current;
    const show = () => val.textContent = r.value + (c.unit || "");
    show();
    r.oninput = show;
    r.onpointerdown = () => dragging_acc = a.id;
    r.onchange = () => { dragging_acc = null; accSend(a.id, c, +r.value); };
    w.append(document.createTextNode(c.label + " "), r, val);
    return w;
  }
  const b = btn(c.label, () => {}, c.active);
  if (c.kind === "hold") {
    b.onclick = null;
    b.classList.add("hold"); b.title = "gedrückt halten";
    b.onpointerdown = (ev) => {
      ev.preventDefault(); endHold();
      accSend(a.id, c);
      holding = { id: a.id, release: c.release, timer: setInterval(() => accSend(a.id, c), 300) };
    };
    b.oncontextmenu = (ev) => ev.preventDefault();
  } else {
    b.onclick = () => accSend(a.id, c);
  }
  return b;
}

function item(name, state, color) {
  const d = document.createElement("div"); d.className = "item";
  d.innerHTML = `<span class="dot" style="background:${color}"></span><span class="name">${esc(name)}<br><small style="color:var(--muted)">${esc(state)}</small></span>`;
  return d;
}
function btn(text, fn, sel) {
  const b = document.createElement("button"); b.className = "btn" + (sel ? " sel" : "");
  b.textContent = text; b.onclick = fn; return b;
}

// ------------------------------------------------------------ Gleisbild
const DIRVEC = { N: [0, -.5], NE: [.5, -.5], E: [.5, 0], SE: [.5, .5], S: [0, .5],
                 SW: [-.5, .5], W: [-.5, 0], NW: [-.5, -.5], C: [0, 0] };
function rotDir(d, rot) {
  if (d === "C") return d;
  const i = S.dirs.indexOf(d);
  return S.dirs[(i + rot) % 8];
}
let tileSize = 36;
function drawPanel() {
  const cv = $("#panel"); if (!S.layout) return;
  const wrap = cv.parentElement;
  const cols = S.layout.cols || 32, rows = S.layout.rows || 16;
  tileSize = Math.max(28, Math.min(56, Math.floor((wrap.clientWidth || 800) / cols)));
  const dpr = window.devicePixelRatio || 1;
  cv.width = cols * tileSize * dpr; cv.height = rows * tileSize * dpr;
  cv.style.width = cols * tileSize + "px"; cv.style.height = rows * tileSize + "px";
  const g = cv.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.fillStyle = "#0f1215"; g.fillRect(0, 0, cols * tileSize, rows * tileSize);
  g.strokeStyle = "#1a1f24"; g.lineWidth = 1;
  for (let x = 0; x <= cols; x++) { g.beginPath(); g.moveTo(x * tileSize + .5, 0); g.lineTo(x * tileSize + .5, rows * tileSize); g.stroke(); }
  for (let y = 0; y <= rows; y++) { g.beginPath(); g.moveTo(0, y * tileSize + .5); g.lineTo(cols * tileSize, y * tileSize + .5); g.stroke(); }
  for (const t of S.layout.tiles) drawTile(g, t);
}
function drawPath(g, cx, cy, path, rot, color, width) {
  const a = DIRVEC[rotDir(path[0], rot)], b = DIRVEC[rotDir(path[1], rot)];
  g.strokeStyle = color; g.lineWidth = width; g.lineCap = "round";
  g.beginPath();
  g.moveTo(cx + a[0] * tileSize, cy + a[1] * tileSize);
  g.quadraticCurveTo(cx, cy, cx + b[0] * tileSize, cy + b[1] * tileSize);
  g.stroke();
}
function drawTile(g, t) {
  const def = S.tileDefs[t.type]; if (!def) return;
  const s = tileSize, cx = t.x * s + s / 2, cy = t.y * s + s / 2, rot = t.rot || 0;
  const occ = t.sensor && S.sensors[t.sensor] && S.sensors[t.sensor].occupied;
  const track = occ ? "#f85149" : "#c9d1d9", w = Math.max(3, s / 9);
  for (const p of def.base || []) drawPath(g, cx, cy, p, rot, track, w);
  if (def.end) { // Prellbock
    const a = DIRVEC[rotDir("E", rot)]; const n = [-a[1], a[0]];
    g.strokeStyle = "#da3633"; g.lineWidth = w;
    g.beginPath(); g.moveTo(cx + n[0] * s * .3, cy + n[1] * s * .3); g.lineTo(cx - n[0] * s * .3, cy - n[1] * s * .3); g.stroke();
  }
  if (def.ref === "turnout") {
    const st = (S.turnouts[t.ref] || {}).state || "straight";
    const other = st === "turn" ? "straight" : "turn";
    for (const p of def[other]) drawPath(g, cx, cy, p, rot, "#3b434c", w * .7);
    for (const p of def[st]) drawPath(g, cx, cy, p, rot, occ ? "#f85149" : st === "turn" ? "#d29922" : "#2ea043", w);
  }
  if (def.ref === "signal") {
    const sig = S.signals[t.ref];
    const a = DIRVEC[rotDir("N", rot)];
    g.fillStyle = aspectColor(sig && sig.aspect);
    g.beginPath(); g.arc(cx + a[0] * s * .55, cy + a[1] * s * .55, s * .16, 0, 7); g.fill();
  }
  if (def.ref === "switch") {
    const on = (S.switches[t.ref] || {}).on;
    g.fillStyle = on ? "#d29922" : "#3b434c";
    g.beginPath(); g.roundRect(cx - s * .32, cy - s * .32, s * .64, s * .64, 6); g.fill();
  }
  if (def.text && t.text) {
    g.fillStyle = "#c9d1d9"; g.font = `${Math.round(s * .38)}px system-ui`;
    g.textBaseline = "middle"; g.fillText(t.text, t.x * s + 3, cy);
  }
}
$("#panel").addEventListener("click", (ev) => {
  if (!S.layout) return;
  const r = ev.target.getBoundingClientRect();
  const x = Math.floor((ev.clientX - r.left) / tileSize), y = Math.floor((ev.clientY - r.top) / tileSize);
  const t = S.layout.tiles.find(t => t.x === x && t.y === y);
  if (!t || !t.ref) return;
  const def = S.tileDefs[t.type];
  if (def.ref === "turnout") send({ cmd: "turnout", id: t.ref, state: "toggle" });
  else if (def.ref === "signal") send({ cmd: "signal", id: t.ref, aspect: "next" });
  else if (def.ref === "switch") send({ cmd: "switch", id: t.ref });
});
window.addEventListener("resize", drawPanel);

// ------------------------------------------------------------ Tabs
document.querySelectorAll(".tab").forEach(b => b.onclick = () => {
  document.querySelectorAll(".tab").forEach(x => x.classList.toggle("active", x === b));
  document.querySelectorAll(".tabpane").forEach(p => p.classList.toggle("active", p.id === "tab-" + b.dataset.tab));
  if (b.dataset.tab === "panel") drawPanel();
});

function renderAll() { renderPower(); renderLocos(); renderItems(); drawPanel(); renderFooter(); }
connect();
