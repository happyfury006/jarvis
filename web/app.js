"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => document.querySelectorAll(s);
const stage = $("#stage"), notesLayer = $("#notes"), input = $("#input"), holo = $("#holo"), stateLabel = $("#state-label");
const sendBtn = $("#send"), micBtn = $("#mic");
const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)").matches;

const store = {
  get(k, d) { try { const v = localStorage.getItem("jarvis." + k); return v === null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem("jarvis." + k, JSON.stringify(v)); } catch {} },
};

let mode = store.get("mode", "auto");
let convId = store.get("conv", null);
let busy = false, speaking = false, listening = false, state = "idle";
let current = null; // message Jarvis en cours : { el, body, raw, trace }

// =====================================================================
// SONS (synthétisés, aucun fichier)
// =====================================================================
const audio = {
  ctx: null,
  get() {
    if (!this.ctx) this.ctx = new (window.AudioContext || window.webkitAudioContext)();
    if (this.ctx.state === "suspended") this.ctx.resume();
    return this.ctx;
  },
  tone(freq, dur, { type = "sine", gain = 0.06, to = null, delay = 0 } = {}) {
    const ctx = this.get(), t = ctx.currentTime + delay;
    const o = ctx.createOscillator(), g = ctx.createGain();
    o.type = type;
    o.frequency.setValueAtTime(freq, t);
    if (to) o.frequency.exponentialRampToValueAtTime(to, t + dur);
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(gain, t + 0.015);
    g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
    o.connect(g).connect(ctx.destination);
    o.start(t); o.stop(t + dur + 0.02);
  },
};
const SFX = {
  boot() {
    audio.tone(110, 1.2, { type: "sawtooth", gain: 0.025, to: 440 });
    [523, 659, 784, 1047].forEach((f, i) => audio.tone(f, 0.5, { type: "triangle", gain: 0.04, delay: 0.35 + i * 0.11 }));
  },
  listenOn() { audio.tone(660, 0.09, { gain: 0.05 }); audio.tone(990, 0.12, { gain: 0.05, delay: 0.08 }); },
  listenOff() { audio.tone(880, 0.14, { gain: 0.04, to: 440 }); },
  send() { audio.tone(1200, 0.08, { type: "triangle", gain: 0.03, to: 1800 }); },
  tick() { audio.tone(2200, 0.03, { type: "square", gain: 0.012 }); },
  done() { audio.tone(1320, 0.18, { type: "triangle", gain: 0.035 }); audio.tone(1760, 0.3, { type: "triangle", gain: 0.03, delay: 0.09 }); },
  error() { audio.tone(160, 0.35, { type: "sawtooth", gain: 0.04, to: 90 }); },
};
const sfxBox = $("#sfx");
sfxBox.checked = store.get("sfx", true);
sfxBox.onchange = () => store.set("sfx", sfxBox.checked);
function play(name) { if (sfxBox.checked) try { SFX[name](); } catch {} }

let booted = false;
function boot() {
  if (booted) return;
  booted = true;
  play("boot");
  activity("Systèmes en ligne", "ok");
  maybeAutoBriefing(); // l'audio n'est autorisé qu'après une première interaction
}
addEventListener("pointerdown", boot, { once: true });
addEventListener("keydown", boot, { once: true });

// =====================================================================
// ÉTAT VISUEL
// =====================================================================
const LABELS = { idle: "EN VEILLE", listening: "À L'ÉCOUTE", thinking: "ANALYSE EN COURS", speaking: "TRANSMISSION" };
let accentColor = "#4fd8ff", goldColor = "#f2c14e";
function readColors() {
  const cs = getComputedStyle(document.body);
  accentColor = cs.getPropertyValue("--accent").trim() || accentColor;
  goldColor = cs.getPropertyValue("--gold").trim() || goldColor;
}
function settle() {
  state = speaking ? "speaking" : busy ? "thinking" : listening ? "listening" : "idle";
  holo.dataset.state = state;
  stateLabel.textContent = LABELS[state];
  window.holo3d?.setState(state);
}
function setBusy(b) {
  busy = b;
  sendBtn.classList.toggle("busy", b);
  sendBtn.title = b ? "Arrêter" : "Envoyer";
  settle();
}
function setPrivate(on) { document.body.classList.toggle("private", on); readColors(); window.holo3d?.setPrivate(on); }
addEventListener("holo3d-ready", () => { settle(); window.holo3d.setPrivate(document.body.classList.contains("private")); });

// =====================================================================
// FOND ÉTOILÉ
// =====================================================================
const starCanvas = $("#stars"), sctx = starCanvas.getContext("2d");
let stars = [];
function resizeStars() {
  const dpr = devicePixelRatio || 1;
  starCanvas.width = innerWidth * dpr; starCanvas.height = innerHeight * dpr;
  const n = Math.min(260, Math.round((innerWidth * innerHeight) / 7000));
  stars = Array.from({ length: n }, () => ({ x: Math.random(), y: Math.random(), z: Math.random(), p: Math.random() * 6.28 }));
}
function drawStars(t) {
  const W = starCanvas.width, H = starCanvas.height;
  sctx.clearRect(0, 0, W, H);
  for (const s of stars) {
    if (!reduceMotion) { s.x -= 0.000012 * (1 + s.z * 4); if (s.x < 0) { s.x = 1; s.y = Math.random(); } }
    const a = (0.25 + 0.75 * s.z) * (0.65 + 0.35 * Math.sin(t / 900 + s.p));
    sctx.fillStyle = s.z > 0.85 ? `rgba(242,193,78,${a})` : `rgba(190,235,255,${a})`;
    const r = (0.6 + s.z * 1.4) * (devicePixelRatio || 1);
    sctx.fillRect(s.x * W, s.y * H, r, r);
  }
  if (!reduceMotion) requestAnimationFrame(drawStars);
}
addEventListener("resize", resizeStars);
resizeStars();
requestAnimationFrame(drawStars);

// =====================================================================
// VISUALISEUR DE VOIX (barres circulaires autour du réacteur)
// =====================================================================
const viz = $("#viz"), vctx = viz.getContext("2d");
const BARS = 72, levels = new Float32Array(BARS);
let analyser = null, freq = null, micLevel = 0; // alimentés par le micro (section VOIX)

function drawViz(t) {
  const W = viz.width, cx = W / 2, cy = W / 2, r0 = W * 0.285, maxLen = W * 0.19;
  vctx.clearRect(0, 0, W, W);
  if (analyser && state === "listening") analyser.getByteFrequencyData(freq);
  const realSpeech = state === "speaking" && ttsAnalyser && currentSource;
  if (realSpeech) ttsAnalyser.getByteFrequencyData(ttsFreq);

  for (let i = 0; i < BARS; i++) {
    const half = i < BARS / 2 ? i : BARS - 1 - i; // symétrique
    let v;
    if (state === "listening" && analyser) v = Math.pow(freq[2 + half * 2] / 255, 1.4);
    else if (state === "listening") v = 0.12 + 0.1 * Math.sin(t / 200 + i);
    else if (realSpeech) v = Math.pow(ttsFreq[2 + half] / 255, 1.3);
    else if (state === "speaking") v = 0.2 + 0.6 * Math.abs(Math.sin(t / 110 + half * 0.55) * Math.sin(t / 290 + half * 0.17)) * (0.75 + 0.25 * Math.random());
    else if (state === "thinking") v = 0.08 + 0.75 * Math.pow(Math.max(0, Math.cos((i / BARS) * 6.283 - t / 260)), 6);
    else v = 0.05 + 0.04 * Math.sin(t / 1100 + i * 0.35);
    levels[i] += (v - levels[i]) * 0.22;

    const a = (i / BARS) * Math.PI * 2 - Math.PI / 2;
    const len = 4 + levels[i] * maxLen;
    const x1 = cx + Math.cos(a) * r0, y1 = cy + Math.sin(a) * r0;
    const x2 = cx + Math.cos(a) * (r0 + len), y2 = cy + Math.sin(a) * (r0 + len);
    vctx.strokeStyle = levels[i] > 0.55 ? goldColor : accentColor;
    vctx.globalAlpha = 0.35 + Math.min(0.65, levels[i]);
    vctx.lineWidth = W / 170;
    vctx.lineCap = "round";
    vctx.beginPath(); vctx.moveTo(x1, y1); vctx.lineTo(x2, y2); vctx.stroke();
  }
  vctx.globalAlpha = 1;
  if (window.holo3d) {
    let sum = 0;
    for (let i = 0; i < BARS; i++) sum += levels[i];
    window.holo3d.setLevel(state === "speaking" || state === "listening" ? sum / BARS : 0);
  }
  const lvl = $("#mic-level i");
  if (lvl) lvl.style.width = Math.min(100, micLevel * 900) + "%";
  requestAnimationFrame(drawViz);
}
requestAnimationFrame(drawViz);

// =====================================================================
// RENDU DES MESSAGES
// =====================================================================
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const stripThink = (t) => t.replace(/<think>[\s\S]*?(<\/think>|$)/g, "");
function render(md) {
  const blocks = [];
  let s = esc(stripThink(md)).replace(/```(\w*)\n?([\s\S]*?)(```|$)/g, (_, l, code) => {
    blocks.push(`<pre><code>${code}</code></pre>`);
    return `\u0000${blocks.length - 1}\u0000`;
  });
  s = s
    .replace(/`([^`\n]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>')
    .replace(/\n/g, "<br>");
  return s.replace(/\u0000(\d+)\u0000/g, (_, i) => blocks[+i]);
}
const scroll = () => {}; // (ancien chat) — les notes se placent toutes seules

// =====================================================================
// NOTES HOLOGRAPHIQUES : chaque échange devient une note posée autour du réacteur
// =====================================================================
let notes = [];          // { kind:"chat"|"panel", k, q, raw, brain, reason, tools[], usage, t, el, body, trace, error }
let openNote = null;
let pairCount = 0;       // nombre de paires question/réponse enregistrées dans la conversation (masquées comprises)
const NUM_WORDS = { un: 1, une: 1, premiere: 1, premier: 1, deux: 2, trois: 3, quatre: 4, cinq: 5, six: 6, sept: 7, huit: 8, neuf: 9, dix: 10, onze: 11, douze: 12 };
const chatNotes = () => notes.filter((n) => n.kind === "chat");
const hhmm = (t) => new Date(t).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });

function metaHtml(n) {
  const brain = n.brain || "claude";
  const who = n.model ? modelLabel(n.model) : brain === "local" ? "local" : "claude";
  const bits = [`<span class="who-${brain}">${brain === "local" ? "🔒 " : "☁ "}${esc(who)}</span>`, hhmm(n.t)];
  if (n.usage) bits.push(`<span class="tok">${fmtTok(n.usage.input + n.usage.cache_read + n.usage.cache_write)} → ${fmtTok(n.usage.output)} · ${fmtCost(n.usage.cost)}</span>`);
  return bits.join(" · ");
}
function noteNumber(n) { return chatNotes().indexOf(n) + 1; }

function buildNote(n) {
  const el = document.createElement("article");
  el.className = "note" + (n.brain === "local" ? " local" : "") + (n.error ? " error" : "");
  el.innerHTML = `
    <header><span class="n-num"></span><span class="n-meta"></span>
      <span class="n-actions">
        <button class="n-speak" title="Lire à voix haute">🔊</button>
        <button class="n-copy" title="Copier">📋</button>
        <button class="n-del" title="Supprimer la note">🗑</button>
        <button class="n-close" title="Fermer">✕</button>
      </span></header>
    <h3 class="n-q"></h3>
    <div class="n-body"></div>
    <div class="n-trace"></div>`;
  n.el = el;
  n.body = el.querySelector(".n-body");
  n.trace = el.querySelector(".n-trace");
  el.addEventListener("click", (e) => {
    if (e.target.closest(".n-actions") || e.target.closest("a")) return;
    if (openNote === n) return;
    if (n.kind === "panel") { openNoteFn(n); return; }
    showNoteMenu(n, e); // un clic : menu d'options ; double-clic : ouverture directe
  });
  el.addEventListener("dblclick", (e) => { if (!e.target.closest(".n-actions") && openNote !== n) { hideNoteMenu(); openNoteFn(n); } });
  el.addEventListener("contextmenu", (e) => { if (n.kind === "chat" && openNote !== n) { e.preventDefault(); showNoteMenu(n, e); } });
  el.querySelector(".n-close").onclick = (e) => { e.stopPropagation(); closeNote(); };
  el.querySelector(".n-del").onclick = (e) => { e.stopPropagation(); deleteNote(n); };
  el.querySelector(".n-copy").onclick = (e) => { e.stopPropagation(); navigator.clipboard?.writeText(stripThink(n.raw)); activity("Note copiée", "ok"); };
  el.querySelector(".n-speak").onclick = (e) => { e.stopPropagation(); speak(stripThink(n.raw), n.brain === "local", true); };
  notesLayer.appendChild(el);
  updateNote(n);
  // la note « sort » du cœur : elle part du centre du réacteur, minuscule, puis rejoint sa place
  const c = coreCenter();
  el.style.left = c.x - 60 + "px";
  el.style.top = c.y - 30 + "px";
  el.style.width = "120px";
  el.style.height = "60px";
  el.style.transform = "scale(.15)";
  void el.offsetWidth; // force le navigateur à partir de cette position
  requestAnimationFrame(() => el.classList.add("in"));
  return n;
}

// ---------- menu d'options d'une note ----------
let menuFor = null;
const noteMenu = document.createElement("div");
noteMenu.className = "note-menu";
noteMenu.hidden = true;
noteMenu.innerHTML = `
  <button data-act="open">⤢ Ouvrir</button>
  <button data-act="speak">🔊 Écouter</button>
  <button data-act="copy">📋 Copier</button>
  <button data-act="delete" class="danger">🗑 Supprimer</button>`;
stage.appendChild(noteMenu);
function showNoteMenu(n, e) {
  menuFor = n;
  const s = stage.getBoundingClientRect();
  noteMenu.hidden = false;
  const w = noteMenu.offsetWidth, h = noteMenu.offsetHeight;
  noteMenu.style.left = Math.min(s.width - w - 6, Math.max(6, e.clientX - s.left + 6)) + "px";
  noteMenu.style.top = Math.min(s.height - h - 6, Math.max(6, e.clientY - s.top + 6)) + "px";
  noteMenu.querySelector('[data-act="delete"]').textContent = "🗑 Supprimer";
  play("tick");
}
function hideNoteMenu() { noteMenu.hidden = true; menuFor = null; }
noteMenu.addEventListener("click", (e) => {
  const act = e.target.closest("button")?.dataset.act, n = menuFor;
  if (!act || !n) return;
  e.stopPropagation();
  if (act === "open") { hideNoteMenu(); openNoteFn(n); }
  if (act === "speak") { hideNoteMenu(); speak(stripThink(n.raw), n.brain === "local", true); }
  if (act === "copy") { hideNoteMenu(); navigator.clipboard?.writeText(stripThink(n.raw)); activity("Note copiée", "ok"); }
  if (act === "delete") { hideNoteMenu(); deleteNote(n); activity(`Note « ${(n.q || "").slice(0, 40)} » supprimée`, "ok"); }
});
document.addEventListener("pointerdown", (e) => { if (!noteMenu.hidden && !noteMenu.contains(e.target) && !e.target.closest(".note")) hideNoteMenu(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") hideNoteMenu(); });

// ---------- liens énergétiques cœur → notes ----------
const beamsSvg = $("#beams");
function coreCenter() {
  const s = stage.getBoundingClientRect(), h = holo.getBoundingClientRect();
  if (!h.width) return { x: s.width / 2, y: s.height / 2 };
  return { x: h.left - s.left + h.width / 2, y: h.top - s.top + h.height / 2 };
}
function beamPath(c, r, from = 70) {
  // point de la note le plus proche du cœur, et départ sur le bord du réacteur
  const tx = Math.max(r.x, Math.min(c.x, r.x + r.w)), ty = Math.max(r.y, Math.min(c.y, r.y + r.h));
  const dx = tx - c.x, dy = ty - c.y, d = Math.hypot(dx, dy) || 1;
  const sx = c.x + (dx / d) * from, sy = c.y + (dy / d) * from;
  const mx = (sx + tx) / 2 - (dy / d) * 40, my = (sy + ty) / 2 + (dx / d) * 40; // légère courbe
  return { d: `M${sx.toFixed(1)},${sy.toFixed(1)} Q${mx.toFixed(1)},${my.toFixed(1)} ${tx.toFixed(1)},${ty.toFixed(1)}`, tx, ty };
}
function drawTethers() {
  const W = stage.clientWidth, H = stage.clientHeight;
  beamsSvg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  const keep = [...beamsSvg.querySelectorAll(".beam")];
  if (document.body.classList.contains("view-graph") || stage.classList.contains("has-open")) {
    beamsSvg.replaceChildren(...keep);
    return;
  }
  const c = coreCenter();
  const parts = [];
  for (const n of chatNotes()) {
    if (!n.slot || n.el.classList.contains("chip-hidden")) continue;
    const p = beamPath(c, n.slot);
    parts.push(`<path class="tether${n.el.classList.contains("live") ? " live" : ""}${n.brain === "local" ? " local" : ""}" d="${p.d}"/>` +
      `<circle class="anchor${n.brain === "local" ? " local" : ""}" cx="${p.tx.toFixed(1)}" cy="${p.ty.toFixed(1)}" r="2.6"/>`);
  }
  beamsSvg.innerHTML = parts.join("");
  keep.forEach((b) => beamsSvg.appendChild(b));
}
function emitBeam(n) {
  if (!n.slot) return;
  const p = beamPath(coreCenter(), n.slot, 20);
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", p.d);
  path.setAttribute("class", "beam" + (n.brain === "local" ? " local" : ""));
  beamsSvg.appendChild(path);
  const len = path.getTotalLength();
  path.style.strokeDasharray = `${len}`;
  path.style.strokeDashoffset = `${len}`;
  void path.getBoundingClientRect();
  path.style.strokeDashoffset = "0";
  setTimeout(() => path.classList.add("fade"), 900);
  setTimeout(() => path.remove(), 1700);
  const ring = $("#emit-ring");
  ring.classList.remove("go");
  void ring.offsetWidth;
  ring.classList.add("go");
  window.holo3d?.setLevel(0.9);
}
// fond holographique (cercles) toujours centré sur le cœur, même quand il se déplace
function alignBackdrop() {
  const h = holo.getBoundingClientRect();
  if (!h.width) return;
  document.documentElement.style.setProperty("--cx", `${Math.round(h.left + h.width / 2)}px`);
  document.documentElement.style.setProperty("--cy", `${Math.round(h.top + h.height / 2)}px`);
}
function followCore(ms = 900) {
  const end = performance.now() + ms;
  const step = () => { alignBackdrop(); if (performance.now() < end) requestAnimationFrame(step); else drawTethers(); };
  requestAnimationFrame(step);
}
function updateNote(n) {
  n.el.querySelector(".n-q").textContent = n.q || "";
  n.el.querySelector(".n-meta").innerHTML = n.kind === "chat" ? metaHtml(n) : esc(n.subtitle || "");
  n.el.classList.toggle("local", n.brain === "local");
  n.el.classList.toggle("error", !!n.error);
  if (n.kind === "chat") n.body.innerHTML = render(n.raw || "") || '<span class="n-wait">Analyse en cours…</span>';
  n.trace.innerHTML = (n.tools || []).length ? "⚙ " + n.tools.map(esc).join(" · ") : "";
}
function renumber() {
  chatNotes().forEach((n, i) => (n.el.querySelector(".n-num").textContent = "#" + (i + 1)));
  $("#notes-clear").hidden = chatNotes().length < 1;
}
function addChatNote(data) {
  const n = buildNote({ kind: "chat", tools: [], t: Date.now(), raw: "", ...data });
  notes.push(n);
  renumber();
  layoutNotes();
  return n;
}
function clearNotes() {
  closeNote();
  notes.forEach((n) => n.el.remove());
  notes = [];
  layoutNotes();
}
function deleteNote(n) {
  if (openNote === n) closeNote();
  if (n.kind === "chat" && n.k !== undefined) wsSend({ type: "note_hide", index: n.k });
  n.el.classList.add("out");
  setTimeout(() => n.el.remove(), 350);
  notes = notes.filter((x) => x !== n);
  renumber();
  layoutNotes();
  play("tick");
}
function deleteAllNotes() {
  wsSend({ type: "notes_clear" });
  clearNotes();
  renumber();
  activity("Notes effacées", "ok");
}
// effacement en deux temps (pas de fenêtre de confirmation du navigateur)
let clearArmed = null;
$("#notes-clear").onclick = () => {
  const b = $("#notes-clear");
  if (clearArmed) { clearTimeout(clearArmed); clearArmed = null; b.classList.remove("armed"); b.innerHTML = '<span>🗑</span> Effacer les notes'; deleteAllNotes(); return; }
  b.classList.add("armed");
  b.innerHTML = `<span>⚠</span> Confirmer : effacer ${chatNotes().length} note${chatNotes().length > 1 ? "s" : ""} ?`;
  play("tick");
  clearArmed = setTimeout(() => { clearArmed = null; b.classList.remove("armed"); b.innerHTML = '<span>🗑</span> Effacer les notes'; }, 3500);
};

function openNoteFn(n) {
  if (openNote && openNote !== n) closeNote(true);
  openNote = n;
  n.el.classList.add("open");
  stage.classList.add("has-open");
  n.el.style.left = n.el.style.top = "";
  n.el.style.transform = "";
  drawTethers();
  followCore();
  play("tick");
}
function closeNote(silent) {
  if (!openNote) return;
  const n = openNote;
  openNote = null;
  n.el.classList.remove("open");
  stage.classList.remove("has-open");
  if (n.kind === "panel") { n.el.classList.add("out"); setTimeout(() => n.el.remove(), 350); notes = notes.filter((x) => x !== n); }
  layoutNotes();
  followCore();
  if (!silent) play("tick");
}
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeNote(); });

// Placement : grille de cases autour du réacteur ; les plus récentes au plus près du cœur
function layoutNotes() {
  const W = stage.clientWidth, H = stage.clientHeight;
  if (!W || !H) return;
  const list = chatNotes();
  const graphView = document.body.classList.contains("view-graph");
  // téléphone : pas la place de disposer les notes autour du cœur → le cœur monte, les notes
  // forment une liste qui défile dessous (la plus récente en haut)
  const listMode = W < 620 && !graphView;
  stage.classList.toggle("list-mode", listMode);
  stage.classList.toggle("has-notes", listMode && list.length > 0);
  if (listMode) {
    list.forEach((n, i) => {
      n.el.classList.remove("chip-hidden");
      n.el.style.order = String(list.length - i);
      if (n === openNote) return;
      n.el.style.left = n.el.style.top = n.el.style.width = n.el.style.height = n.el.style.transform = "";
    });
    $("#note-chips").innerHTML = "";
    alignBackdrop();
    return;
  }
  list.forEach((n) => (n.el.style.order = ""));
  const compact = H < 520 || W < 1200; // petit écran (MacBook Air…) : notes plus petites
  const nw = Math.round(Math.min(340, Math.max(compact ? 210 : 240, W * 0.19))), nh = compact ? 120 : 156, gap = compact ? 20 : 18;
  const cc = stage.classList.contains("has-open") ? { x: W / 2, y: H / 2 } : coreCenter();
  const holoR = holo.getBoundingClientRect().width / 2 || Math.min(W, H) * 0.2;
  const core = { x: cc.x, y: cc.y, r: holoR + (compact ? 14 : 30) }; // zone réservée = vraie taille du réacteur
  const cols = Math.max(1, Math.floor((W - gap) / (nw + gap))), rows = Math.max(1, Math.floor((H - gap) / (nh + gap)));
  const offX = (W - cols * (nw + gap) + gap) / 2, offY = (H - rows * (nh + gap) + gap) / 2;
  const slots = [];
  // bloc du cœur entier (réacteur + état + phrase d'accueil), à ne jamais recouvrir
  const sr = stage.getBoundingClientRect(), wr = $("#core-wrap").getBoundingClientRect(), m = 12;
  const block = stage.classList.contains("has-open") ? null
    : { l: wr.left - sr.left - m, t: wr.top - sr.top - m, r: wr.right - sr.left + m, b: wr.bottom - sr.top + m };
  for (let r = 0; r < rows; r++) for (let c = 0; c < cols; c++) {
    const x = offX + c * (nw + gap), y = offY + r * (nh + gap);
    const nx = Math.max(x, Math.min(core.x, x + nw)), ny = Math.max(y, Math.min(core.y, y + nh));
    if (Math.hypot(nx - core.x, ny - core.y) < core.r) continue; // la case mordrait sur le réacteur
    if (block && x < block.r && x + nw > block.l && y < block.b && y + nh > block.t) continue; // ou sur le texte sous le cœur
    slots.push({ x, y, d: Math.hypot(x + nw / 2 - core.x, (y + nh / 2 - core.y) * 1.25) });
  }
  slots.sort((a, b) => a.d - b.d);
  const shown = graphView ? list.slice(-1) : slots.length ? list.slice(-slots.length) : [];
  const hiddenOnes = list.slice(0, list.length - shown.length);
  shown.slice().reverse().forEach((n, i) => {
    n.el.classList.remove("chip-hidden");
    if (n === openNote) return;
    n.el.style.width = nw + "px";
    n.el.style.height = nh + "px";
    if (graphView) {
      const gw = Math.min(W - 16, Math.max(300, Math.min(640, W - 520)));
      n.el.style.left = (W - gw) / 2 + "px";
      n.el.style.top = H - nh - 8 + "px";
      n.el.style.width = gw + "px";
      n.el.style.transform = "none";
      return;
    }
    const s = slots[i];
    const side = s.x + nw / 2 < core.x ? 1 : -1;
    n.el.style.left = s.x + "px";
    n.el.style.top = s.y + "px";
    n.el.style.transform = `perspective(900px) rotateY(${side * 9}deg)`;
    n.slot = { x: s.x, y: s.y, w: nw, h: nh };
  });
  hiddenOnes.forEach((n) => { if (n !== openNote) n.el.classList.add("chip-hidden"); });
  // pastilles pour les notes qui n'ont plus de place
  $("#note-chips").innerHTML = hiddenOnes.map((n) => `<button data-i="${notes.indexOf(n)}" title="${esc(n.q)}">#${noteNumber(n)} ${esc((n.q || "").slice(0, 22))}</button>`).join("");
  $$("#note-chips button").forEach((b) => (b.onclick = () => openNoteFn(notes[+b.dataset.i])));
  drawTethers();
  alignBackdrop();
}
new ResizeObserver(() => layoutNotes()).observe(stage);

function startJarvisMsg(question) {
  current = addChatNote({ q: question, brain: mode === "local" ? "local" : "claude" });
  current.el.classList.add("live");
  emitBeam(current);
  drawTethers();
}
function addTrace(n, text) {
  (n.tools ||= []).push(text);
  updateNote(n);
}
function noteError(message) {
  if (current) {
    current.error = true;
    current.raw += (current.raw ? "\n\n" : "") + "⚠ " + message;
    current.el.classList.remove("live");
    updateNote(current);
    current = null;
  } else {
    addChatNote({ q: "Erreur", raw: "⚠ " + message, error: true });
  }
}

// ---------- panneaux de détail (widgets) ----------
async function openPanel(name) {
  const titles = { meteo: "Météo", conso: "Consommation Claude", systeme: "Système", cerveaux: "Cerveaux" };
  if (!titles[name]) return;
  const n = { kind: "panel", q: titles[name], subtitle: "Détail", raw: "", tools: [], t: Date.now() };
  buildNote(n);
  n.el.classList.add("panel");
  n.el.querySelector(".n-del").hidden = true;
  n.el.querySelector(".n-copy").hidden = true;
  n.el.querySelector(".n-speak").hidden = true;
  notes.push(n);
  openNoteFn(n);
  n.body.innerHTML = '<span class="n-wait">Chargement…</span>';
  try { n.body.innerHTML = await PANELS[name](); } catch (e) { n.body.textContent = "Indisponible : " + e.message; }
  if (name === "conso") bindCreditForm(n.body);
}
$$(".widget.clickable").forEach((w) => (w.onclick = () => openPanel(w.dataset.panel)));

const PANELS = {
  async meteo() {
    const w = await (await fetch("/api/weather")).json();
    const days = ["Aujourd'hui", "Demain", "Après-demain"];
    return `<div class="p-big">${w.icon} ${w.temp}° <small>ressenti ${w.feels}° · ${esc(w.label)}</small></div>
      <div class="p-grid"><div><b>${w.humidity}%</b>humidité</div><div><b>${w.wind} km/h</b>vent</div><div><b>${w.rain ?? "–"}%</b>pluie</div></div>
      <div class="p-days">${w.days.map((d, i) => `<div><span>${days[i] || d.date}</span><i>${d.icon}</i><b>${d.min}° / ${d.max}°</b><small>${esc(d.label)} · 💧${d.rain}%</small></div>`).join("")}</div>
      <p class="hint">${esc(w.city)} — données Open-Meteo.</p>`;
  },
  async conso() {
    const u = await (await fetch("/api/usage")).json();
    const c = u.credit;
    const max = Math.max(0.0001, ...u.history.map((h) => h.cost));
    const row = (label, d) => `<tr><td>${label}</td><td>${fmtTok(d.input)}</td><td>${fmtTok(d.cache_read)}</td><td>${fmtTok(d.cache_write)}</td><td>${fmtTok(d.output)}</td><td>${d.searches || 0}</td><td>${d.requests}</td><td><b>${fmtCost(d.cost)}</b></td></tr>`;
    return `
      <div class="p-big">${c.known ? `${c.remaining.toFixed(2).replace(".", ",")} $ <small>de crédit restant (estimation)</small>` : `<small>Crédit restant : inconnu</small>`}</div>
      ${c.known ? `<p class="hint">Solde de ${c.amount.toFixed(2).replace(".", ",")} $ indiqué le ${c.set_at.replace("T", " à ")} · ${fmtCost(c.spent_since)} consommés depuis.</p>` : ""}
      <form class="credit-form"><label>Solde actuel affiché sur la console (Settings → Billing) :
        <input name="amount" inputmode="decimal" placeholder="ex. 18,50"> $</label><button>Enregistrer</button>
        <a href="https://console.anthropic.com/settings/billing" target="_blank" rel="noopener">Ouvrir la console ↗</a></form>
      <table class="usage-table">
        <tr><th></th><th>Entrée</th><th>Cache lu</th><th>Cache écrit</th><th>Sortie</th><th>Web</th><th>Req.</th><th>Coût</th></tr>
        ${row("Aujourd'hui", u.today)}${row("Ce mois", u.month)}
      </table>
      <div class="usage-chart big">${u.history.map((h) => `<i style="height:${Math.max(3, (h.cost / max) * 100)}%" title="${h.date} : ${fmtCost(h.cost)}"></i>`).join("")}</div>
      <p class="hint">Anthropic ne fournit pas le solde par API : Jarvis le déduit du solde que tu indiques et de ce qu'il consomme (estimation selon les tarifs publics). Tu peux aussi dire « J'ai 20 dollars de crédit ».</p>`;
  },
  async systeme() {
    const s = await (await fetch("/api/system/details")).json();
    const bar = (p) => `<span class="p-bar"><i style="width:${Math.min(100, p)}%"></i></span>`;
    return `
      <div class="p-rows">
        <div><span>Processeur (${s.cores} threads)</span>${bar(s.cpu)}<b>${Math.round(s.cpu)}%</b></div>
        <div><span>Mémoire</span>${bar(s.ram)}<b>${Math.round(s.ram)}%</b></div>
        ${s.gpu ? `<div><span>${esc(s.gpu.name)}</span>${bar((s.gpu.used_gb / s.gpu.total_gb) * 100)}<b>${s.gpu.used_gb}/${s.gpu.total_gb} Go · ${s.gpu.util}% · ${s.gpu.temp}°C</b></div>` : ""}
        <div><span>Disque C:</span>${bar(s.disk.percent)}<b>${s.disk.used_gb}/${s.disk.total_gb} Go</b></div>
      </div>
      <h4>Programmes les plus gourmands en mémoire</h4>
      <ol class="p-top">${s.top.map((p) => `<li>${esc(p.name)} <b>${(p.mb / 1000).toFixed(1)} Go</b></li>`).join("")}</ol>
      <p class="hint">PC allumé depuis ${s.uptime_h} h.</p>`;
  },
  async cerveaux() {
    const [st, w, brains] = await Promise.all(["/api/status", "/api/stt", "/api/agents/brains"].map((u) => fetch(u).then((r) => r.json())));
    return `
      <div class="p-rows">
        <div><span>☁ Claude</span><b>${esc(st.claude_model)}</b></div>
        <div><span>💻 Local (Ollama)</span><b>${esc(st.local_model)} · ${st.local_online ? "en ligne" : "hors ligne"}</b></div>
        <div><span>🎙 Whisper</span><b>${w.ready ? `${esc(w.model)} sur ${w.device === "cuda" ? "GPU" : "CPU"}` : "chargement…"}</b></div>
      </div>
      <h4>Cerveau des agents</h4>
      <ul class="p-top">${brains.map((a) => `<li>${esc(a.name)}${a.private ? " 🔒" : ""} <b>${a.brain === "local" ? "💻" : "☁"} ${esc(modelLabel(a.model))}${a.choice === "auto" ? " (auto)" : ""}</b></li>`).join("")}</ul>
      <p class="hint">Change les modèles dans les Paramètres ⚙ (« ouvre les paramètres »).</p>`;
  },
};
function bindCreditForm(root) {
  const f = root.querySelector(".credit-form");
  if (!f) return;
  f.onsubmit = async (e) => {
    e.preventDefault();
    const r = await fetch("/api/credit", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ amount: f.amount.value }) });
    if (r.ok) { activity("Solde de crédit enregistré", "ok"); loadUsage(); root.innerHTML = await PANELS.conso(); bindCreditForm(root); }
    else activity("Montant invalide", "ko");
  };
}

// ---------- actions d'interface demandées par Jarvis (outil ui_action) ----------
const norm = (s) => String(s || "").toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
function findNote(target) {
  const list = chatNotes().filter((n) => n !== current); // pas la note en cours de rédaction
  const t = norm(target).trim();
  if (!list.length) return null;
  if (!t || /derni|recent|precedent/.test(t)) return list[list.length - 1];
  if (/premi/.test(t)) return list[0];
  const num = parseInt(t.replace(/\D+/g, " ").trim().split(" ")[0], 10) || NUM_WORDS[t.split(/\s+/).pop()];
  if (num && chatNotes()[num - 1]) return chatNotes()[num - 1];
  const words = t.split(/[^a-z0-9]+/).filter((w) => w.length > 2 && !["note", "sur", "les", "des", "qui", "parle", "dans", "avec"].includes(w));
  let best = null, bestScore = 0;
  for (const n of list) {
    const q = norm(n.q), a = norm(n.raw);
    const score = words.reduce((s, w) => s + (q.includes(w) ? 3 : 0) + (a.includes(w) ? 1 : 0), 0);
    if (score > bestScore) { best = n; bestScore = score; }
  }
  return best;
}
const SETTINGS_SECTIONS = { memoire: "#memory-section", modeles: "#main-claude", agents: "#agent-brains", voix: "#voice-select", micro: "#mic-select", interface: "#pref-side", conso: "#usage-box" };
function uiAct(action, target = "") {
  const t = norm(target);
  const on = !/off|non|cache|masque|desactiv|arret|hide|false/.test(t);
  switch (action) {
    case "open_note": { const n = findNote(target); if (n) openNoteFn(n); else activity("Aucune note ne correspond", "ko"); break; }
    case "delete_note": { const n = findNote(target); if (n) deleteNote(n); break; }
    case "clear_notes": deleteAllNotes(); break;
    case "close": hideNoteMenu(); closeNote(); closeSettings(); break;
    case "show_view": setView(/graph/.test(t) ? "graph" : "main"); break;
    case "open_panel": openPanel({ meteo: "meteo", conso: "conso", consommation: "conso", credit: "conso", systeme: "systeme", cerveaux: "cerveaux" }[t.split(/\s+/)[0]] || "systeme"); break;
    case "open_settings": openSettings(SETTINGS_SECTIONS[Object.keys(SETTINGS_SECTIONS).find((k) => t.includes(k))] || undefined); break;
    case "sidebar": setSide(on); break;
    case "input_bar": setDock(on); break;
    case "open_tab": {
      const tab = ["archives", "stages", "systems", "log"][["archive", "stage", "system", "journal"].findIndex((k) => t.includes(k))];
      if (tab) { setSide(true); $(`.tab[data-tab="${tab}"]`).click(); }
      break;
    }
    case "set_mode": if (["auto", "claude", "local"].includes(t)) setMode(t); break;
    case "set_model": {
      const all = [...modelCatalog.claude.map((x) => ({ id: x.id, key: x.label })), ...modelCatalog.local.map((x) => ({ id: x.id, key: x.id }))];
      const want = t.replace(/claude|\s/g, "");
      const hit = all.find((x) => norm(x.key).replace(/[\s.:-]/g, "").includes(want.replace(/[.:-]/g, "")));
      if (hit) chooseModel(hit.id);
      break;
    }
    case "graph_dim": setView("graph"); setTimeout(() => window.brainGraph?.setDim?.(/3/.test(t)), 120); break;
    case "graph_rotation": setView("graph"); setTimeout(() => window.brainGraph?.setRotation?.(on), 120); break;
    case "graph_focus": setView("graph"); setTimeout(() => window.brainGraph?.focusByName?.(target), 900); break;
    case "new_conversation": wsSend({ type: "new" }); break;
    case "open_conversation": {
      fetch("/api/conversations").then((r) => r.json()).then((list) => {
        const words = t.split(/\s+/).filter((w) => w.length > 2);
        const c = list.find((x) => words.every((w) => norm(x.title).includes(w))) || list.find((x) => words.some((w) => norm(x.title).includes(w)));
        if (c) setTimeout(() => wsSend({ type: "load", id: c.id }), 2500); // après la fin de la réponse en cours
      });
      break;
    }
    case "option": {
      const box = /voix|lecture/.test(t) ? ttsBox : /son/.test(t) ? sfxBox : /ecoute|jarvis/.test(t) ? wakeBox : null;
      if (box && box.checked !== on) { box.checked = on; box.dispatchEvent(new Event("change")); }
      break;
    }
    case "stop_voice": stopSpeaking(); break;
  }
  activity(`Interface : ${action}${target ? " · " + target : ""}`, "ok");
}

// ---------- commandes vocales / écrites pour l'interface ----------
function uiCommand(text) {
  const t = text.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/^jarvis[\s,.!]*/, "").replace(/[.!?]+$/, "").trim();
  const num = (w) => (w === "derniere" || w === "dernier" ? chatNotes().length : NUM_WORDS[w] || parseInt(w, 10));
  let m;
  if ((m = t.match(/^(?:ouvre|affiche|montre|agrandis|lis)\s+(?:moi\s+)?(?:la\s+)?(?:note|reponse)\s+(?:numero\s+|n\s*)?(\w+)$/))) {
    const n = chatNotes()[num(m[1]) - 1];
    if (n) { openNoteFn(n); return true; }
  }
  if ((m = t.match(/^(?:supprime|efface|retire|enleve)\s+(?:la\s+)?note\s+(?:numero\s+)?(\w+)$/))) {
    const n = chatNotes()[num(m[1]) - 1];
    if (n) { deleteNote(n); return true; }
  }
  if (/^(?:supprime|efface|retire|enleve)\s+(?:toutes\s+les\s+notes|les\s+notes|tout)$/.test(t)) { deleteAllNotes(); return true; }
  if ((m = t.match(/^(ouvre|affiche|montre|cache|masque|ferme|retire)\s+(?:la\s+|le\s+)?(?:barre|panneau|menu)\s*(laterale|lateral|de gauche|du bas|de saisie|d'?en bas)?$/))) {
    const show = ["ouvre", "affiche", "montre"].includes(m[1]);
    if (!m[2] || /lateral|gauche/.test(m[2])) setSide(show); else setDock(show);
    return true;
  }
  // « passe sur la version graphe », « change en mode graph », « affiche le graphe », « reviens au cœur »…
  if ((m = t.match(/^(?:passe|change|bascule|mets|va|reviens|retourne|ouvre|affiche|montre)\s+(?:moi\s+)?(?:sur|en|vers|a|au|a la|dans)?\s*(?:la\s+|le\s+|l')?(?:vue|version|mode|ecran|interface)?\s*(?:du\s+|en\s+|de\s+)?(graphe?|graph|coeur|interface|normal|normale)$/))) {
    setView(/^graph/.test(m[1]) ? "graph" : "main");
    return true;
  }
  if (/^(?:ouvre|affiche|montre)\s+(?:les\s+)?(?:parametres|reglages|configuration|options)$/.test(t)) { openSettings(); return true; }
  if (/^(?:ouvre|affiche|montre)\s+(?:moi\s+)?(?:ta|ma|la)\s+memoire$/.test(t)) { openSettings("#memory-section"); return true; }
  // « utilise Haiku », « passe sur Mistral », « prends qwen 4b »…
  if ((m = t.match(/^(?:utilise|passe\s+(?:sur|a|en)|prends|bascule\s+sur|choisis)\s+(?:le\s+modele\s+|le\s+)?([\w.:\- ]+)$/))) {
    const want = m[1].replace(/\s+/g, "").replace(/claude/, "");
    const all = [...modelCatalog.claude.map((x) => ({ id: x.id, key: x.label })), ...modelCatalog.local.map((x) => ({ id: x.id, key: x.id }))];
    const hit = all.find((x) => x.key.toLowerCase().replace(/[\s.:\-]/g, "").includes(want.replace(/[.:\-]/g, "")));
    if (hit) { chooseModel(hit.id); return true; }
  }
  if (/^(?:ferme|reduis|cache|range)(?:\s+(?:la\s+|les\s+)?(?:note|fenetre|panneau|parametres|ca|tout))?$/.test(t)) { closeNote(); closeSettings(); return true; }
  if ((m = t.match(/^(?:ouvre|affiche|montre|detaille)\s+(?:moi\s+)?(?:la\s+|le\s+|les\s+|mon\s+|ma\s+|mes\s+)?(meteo|consommation|conso|credit|credits|processeur|cpu|memoire|ram|systeme|pc|cerveaux|cerveau|modeles|graphe|interface)$/))) {
    const k = m[1];
    if (k === "graphe") setView("graph");
    else if (k === "interface") setView("main");
    else openPanel({ meteo: "meteo", consommation: "conso", conso: "conso", credit: "conso", credits: "conso", processeur: "systeme", cpu: "systeme", memoire: "systeme", ram: "systeme", systeme: "systeme", pc: "systeme", cerveaux: "cerveaux", cerveau: "cerveaux", modeles: "cerveaux" }[k]);
    return true;
  }
  return false;
}
function activity(text, cls = "run") {
  const li = document.createElement("li");
  li.className = cls;
  li.textContent = `${new Date().toLocaleTimeString("fr-FR")}  ${text}`;
  const ul = $("#activity");
  ul.prepend(li);
  while (ul.children.length > 100) ul.lastChild.remove();
}
function renderConversation(messages) {
  clearNotes();
  current = null;
  pairCount = Math.floor(messages.length / 2);
  $("#greeting").textContent = greeting();
  for (let k = 0; k < pairCount; k++) {
    const u = messages[2 * k], a = messages[2 * k + 1];
    if (!u || !a || u.hidden || a.hidden) continue;
    addChatNote({ k, q: u.text, raw: a.text || "", brain: a.brain, reason: a.reason, tools: a.tools || [], t: (a.t || Date.now() / 1000) * 1000 });
  }
  renumber();
  layoutNotes();
}
function greeting() {
  const h = new Date().getHours();
  const hello = h < 6 ? "Encore debout ? Les partiels n'attendent pas, mais le sommeil non plus." : h < 12 ? "Bonjour. Tous les systèmes sont opérationnels." : h < 18 ? "Bon après-midi. Je suis à ton écoute." : "Bonsoir. Que puis-je faire pour toi ?";
  return hello;
}

// =====================================================================
// WEBSOCKET
// =====================================================================
let ws;
function connect() {
  ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  ws.onopen = () => {
    activity("Liaison établie", "ok");
    const linked = new URLSearchParams(location.search).get("conv"); // lien direct vers une conversation
    if (linked) convId = linked;
    ws.send(JSON.stringify(convId ? { type: "load", id: convId } : { type: "new" }));
  };
  ws.onclose = (e) => {
    if (e.code === 4401) { location.reload(); return; } // accès distant : session expirée -> page du code
    activity("Liaison perdue, reconnexion…", "ko"); setBusy(false); setTimeout(connect, 1500);
  };
  ws.onmessage = (e) => handle(JSON.parse(e.data));
}
const wsSend = (obj) => { if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj)); };
const fmtArgs = (o) => { const s = JSON.stringify(o || {}); return s === "{}" ? "" : " " + (s.length > 90 ? s.slice(0, 90) + "…" : s); };

let bootId = null;
function handle(ev) {
  switch (ev.type) {
    case "hello":
      // le serveur a redémarré (mise à jour) : on recharge pour avoir la dernière interface
      if (bootId && bootId !== ev.boot && !busy) { location.reload(); return; }
      bootId = ev.boot;
      break;
    case "conversation":
      convId = ev.id;
      store.set("conv", convId);
      renderConversation(ev.messages || []);
      setBusy(false);
      markActiveConv();
      break;
    case "usage":
      addUsage(ev);
      break;
    case "brain":
      lastBrain = ev.brain;
      window.brainGraph?.pulse("jarvis");
      window.brainGraph?.pulse("brain:" + ev.brain);
      if (!current) startJarvisMsg("");
      current.brain = ev.brain;
      current.reason = ev.reason;
      current.model = ev.model;
      updateNote(current);
      setPrivate(ev.brain === "local" || mode === "local");
      activity(`Cerveau : ${ev.brain} (${ev.reason})`);
      break;
    case "token":
      if (!current) startJarvisMsg("");
      current.raw += ev.text;
      current.body.innerHTML = render(current.raw);
      if (current === openNote) current.body.scrollTop = current.body.scrollHeight;
      break;
    case "tool": {
      const who = ev.agent ? `[${ev.agent}] ` : "";
      window.brainGraph?.pulse(ev.name === "delegate_to_agent" ? "agent:" + ev.input.agent : "tool:" + ev.name);
      play("tick");
      activity(`${who}${ev.name}${fmtArgs(ev.input)}`);
      if (current) addTrace(current, ev.name === "delegate_to_agent" ? `→ agent ${ev.input.agent}` : `${who}${ev.name}`);
      break;
    }
    case "tool_result":
      activity(`${ev.agent ? `[${ev.agent}] ` : ""}${ev.name} → ${ev.preview}`, ev.ok ? "ok" : "ko");
      break;
    case "agent":
      window.brainGraph?.pulse("agent:" + ev.agent);
      activity(`Agent ${ev.agent} ${ev.status === "start" ? "démarre" : "terminé"} (${ev.brain})`, ev.status === "start" ? "run" : "ok");
      break;
    case "agent_token":
      break;
    case "done": {
      if (current) {
        current.el.classList.remove("live");
        if (!current.raw && ev.text) current.raw = ev.text;
        if (ev.cancelled) current.raw += " _(interrompu)_";
        else current.k = pairCount++; // position dans l'historique (pour pouvoir la supprimer)
        updateNote(current);
        setTimeout(drawTethers, 0);
      }
      const text = stripThink(ev.text || (current && current.raw) || "");
      current = null;
      setBusy(false);
      if (!ev.cancelled) { play("done"); speak(text, lastBrain === "local"); }
      break;
    }
    case "saved":
      refreshConvs();
      loadStages();
      loadUsage();
      window.brainGraph?.refresh();
      break;
    case "confirm":
      showConfirm(ev);
      break;
    case "ui":
      uiAct(ev.action, ev.target);
      break;
    case "notify":
      notify(ev);
      break;
    case "error":
      noteError(ev.message);
      activity(ev.message, "ko");
      play("error");
      setBusy(false);
      break;
  }
}

function send(text) {
  text = text.trim();
  if (!text) return;
  if (uiCommand(text)) { input.value = ""; return; } // « ouvre la note 2 », « ferme », « ouvre la météo »…
  if (busy || !ws || ws.readyState !== WebSocket.OPEN) return;
  stopSpeaking();
  play("send");
  setPrivate(mode === "local");
  input.value = "";
  setBusy(true);
  startJarvisMsg(text);
  wsSend({ type: "message", text, mode });
}
$("#composer").addEventListener("submit", (e) => {
  e.preventDefault();
  if (busy) wsSend({ type: "stop" });
  else send(input.value);
});

// =====================================================================
// CONFIRMATIONS, NOTIFICATIONS, BRIEFING
// =====================================================================
const TOOL_LABELS = {
  agenda_add: "Ajouter à ton agenda Google", mail_draft: "Créer un brouillon de mail",
  dev_run: "Lancer une commande dans ton projet", stage_delete: "Supprimer une candidature",
};
function showConfirm(ev) {
  const label = TOOL_LABELS[ev.name] || ev.description || ev.name;
  const args = Object.entries(ev.args || {}).map(([k, v]) => `${k} : ${typeof v === "string" ? v : JSON.stringify(v)}`).join("\n");
  const el = document.createElement("div");
  el.className = "confirm-card";
  el.innerHTML = `
    <div class="c-title">🔐 Validation requise${ev.agent ? " · agent " + esc(ev.agent) : ""}</div>
    <div>${esc(label)}</div>
    <div class="c-args">${esc(args)}</div>
    <div class="c-actions"><button class="ok">✔ Autoriser</button><button class="no">✖ Refuser</button></div>`;
  stage.appendChild(el);
  const reply = (ok) => {
    wsSend({ type: "confirm_reply", id: ev.id, ok });
    activity(`${label} : ${ok ? "autorisé" : "refusé"}`, ok ? "ok" : "ko");
    if (current) addTrace(current, `${ok ? "✔" : "✖"} ${label}`);
    el.classList.add("out");
    setTimeout(() => el.remove(), 300);
  };
  el.querySelector(".ok").onclick = () => reply(true);
  el.querySelector(".no").onclick = () => reply(false);
  play("tick");
  speakShort("J'ai besoin de ta validation.");
}

function notify(ev) {
  const box = document.createElement("div");
  box.className = "toast";
  box.innerHTML = `<b>${esc(ev.title || "Jarvis")}</b>${esc(ev.text)}`;
  $("#toasts").appendChild(box);
  setTimeout(() => box.remove(), 20000);
  box.onclick = () => box.remove();
  activity(`${ev.title} : ${ev.text}`, "run");
  if (ev.silent) return;
  play("done");
  const say = () => speak(`${ev.kind === "reminder" ? "Rappel : " : ""}${ev.text}`);
  if (speaking || busy) setTimeout(say, 4000); else say();
}

const autoBriefBox = $("#auto-briefing");
autoBriefBox.checked = store.get("autoBriefing", true);
autoBriefBox.onchange = () => store.set("autoBriefing", autoBriefBox.checked);
function runBriefing() {
  send("Lance l'agent briefing et lis-moi son briefing du jour tel quel.");
}
$("#briefing-btn").onclick = () => { boot(); runBriefing(); };
function maybeAutoBriefing() {
  const today = new Date().toDateString(), h = new Date().getHours();
  if (!autoBriefBox.checked || store.get("lastBriefing", "") === today || h < 5 || h >= 13) return;
  store.set("lastBriefing", today);
  setTimeout(runBriefing, 600);
}

// ---------- onglet Stages ----------
const slug = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z]+/g, "-");
async function loadStages() {
  try {
    const items = await (await fetch("/api/stages")).json();
    const counts = {};
    items.forEach((s) => (counts[s.statut] = (counts[s.statut] || 0) + 1));
    $("#stage-stats").innerHTML = items.length
      ? `<span><b>${items.length}</b> candidatures</span>` + Object.entries(counts).map(([k, v]) => `<span>${esc(k)} <b>${v}</b></span>`).join("")
      : "";
    const order = ["offre reçue", "entretien", "test technique", "relancé", "postulé", "à postuler", "accepté", "sans réponse", "refusé", "abandonné"];
    items.sort((a, b) => order.indexOf(a.statut) - order.indexOf(b.statut) || (b.derniere_maj || "").localeCompare(a.derniere_maj || ""));
    $("#stage-list").innerHTML = items.length ? items.map((s) => `
      <li class="st-${slug(s.statut)}">
        <div class="s-top"><span class="s-ent">${s.lien ? `<a href="${esc(s.lien)}" target="_blank" rel="noopener" style="color:inherit">${esc(s.entreprise)}</a>` : esc(s.entreprise)}</span>
        <span class="badge st-${slug(s.statut)}">${esc(s.statut)}</span></div>
        <div class="s-poste">${esc(s.poste)}${s.lieu ? " · " + esc(s.lieu) : ""}${s.date_candidature ? " · " + esc(s.date_candidature) : ""}</div>
        ${s.prochaine_etape ? `<div class="s-next">→ ${esc(s.prochaine_etape)}</div>` : ""}
      </li>`).join("") : '<li class="empty">Aucune candidature suivie pour l\'instant.</li>';
  } catch {}
}
async function loadGoogleStatus() {
  try {
    const g = await (await fetch("/api/google")).json();
    const ok = g.connected && g.valid !== false;
    $("#google-status").textContent = g.connecting ? "Google : autorise Jarvis dans la page qui s'est ouverte…"
      : ok ? "Google : connecté (Agenda + Gmail) ✔"
      : g.connected ? "Google : autorisation expirée (mode Test, 7 jours) — reconnecte en un clic."
      : g.client_file ? "Google : prêt à connecter."
      : "Google : fichier de clé manquant (data/google_credentials.json).";
    const btn = $("#google-connect");
    btn.hidden = !g.client_file || ok;
    btn.textContent = g.connected ? "Reconnecter Google" : "Connecter Google";
    btn.disabled = g.connecting;
    return g;
  } catch {}
}

$("#google-connect").onclick = async () => {
  const r = await fetch("/api/google/connect", { method: "POST" });
  if (!r.ok) { activity("Connexion Google impossible : " + ((await r.json()).detail || r.status), "ko"); return; }
  activity("Page d'autorisation Google ouverte dans ton navigateur", "run");
  const t0 = Date.now();
  const poll = async () => {
    const g = await loadGoogleStatus();
    if (g && g.connected && g.valid !== false && !g.connecting) { activity("Google connecté ✔", "ok"); play("done"); return; }
    if (Date.now() - t0 < 5 * 60 * 1000) setTimeout(poll, 3000);
  };
  setTimeout(poll, 2000);
};

// =====================================================================
// CONSOMMATION CLAUDE
// =====================================================================
const fmtTok = (n) => (n >= 1e6 ? (n / 1e6).toFixed(2) + " M" : n >= 1e3 ? (n / 1e3).toFixed(1) + " k" : String(n));
const fmtCost = (c) => (!c ? "0,00 $" : c < 0.01 ? "<0,01 $" : c.toFixed(c < 1 ? 3 : 2).replace(".", ",") + " $");
let usageToday = null;
function addUsage(u) {
  if (current) {
    current.usage ||= { input: 0, output: 0, cache_read: 0, cache_write: 0, cost: 0 };
    for (const k in current.usage) current.usage[k] += u[k] || 0;
    updateNote(current);
  }
  if (creditRemaining !== null) creditRemaining -= u.cost || 0;
  if (usageToday) {
    for (const k of ["input", "output", "cache_read", "cache_write", "searches", "cost", "requests"]) usageToday[k] = (usageToday[k] || 0) + (u[k] || 0);
    renderUsageWidget();
  }
}
let creditRemaining = null;
function renderUsageWidget() {
  const d = usageToday;
  $("#usage-cost").textContent = fmtCost(d.cost);
  $("#usage-sub").textContent = `${fmtTok(d.input + d.cache_read + d.cache_write)} → ${fmtTok(d.output)} · ${d.requests} req.`;
  const cl = $("#credit-line");
  cl.textContent = creditRemaining === null ? "crédit : clique pour l'indiquer" : `crédit restant ≈ ${creditRemaining.toFixed(2).replace(".", ",")} $`;
  cl.classList.toggle("low", creditRemaining !== null && creditRemaining < 2);
}
async function loadUsage() {
  try {
    const u = await (await fetch("/api/usage")).json();
    usageToday = u.today;
    creditRemaining = u.credit && u.credit.known ? u.credit.remaining : null;
    renderUsageWidget();
    const max = Math.max(0.0001, ...u.history.map((h) => h.cost));
    const row = (label, d) => `<tr><td>${label}</td><td>${fmtTok(d.input)}</td><td>${fmtTok(d.cache_read)}</td><td>${fmtTok(d.output)}</td><td>${d.searches || 0}</td><td><b>${fmtCost(d.cost)}</b></td></tr>`;
    $("#usage-box").innerHTML = `
      <table class="usage-table">
        <tr><th></th><th>Entrée</th><th>Cache</th><th>Sortie</th><th>Web</th><th>Coût</th></tr>
        ${row("Aujourd'hui", u.today)}${row("Ce mois", u.month)}
      </table>
      <div class="usage-chart" title="Coût par jour (14 derniers jours)">
        ${u.history.map((h) => `<i style="height:${Math.max(3, (h.cost / max) * 100)}%" title="${h.date} : ${fmtCost(h.cost)} · ${fmtTok(h.tokens)} tokens"></i>`).join("")}
      </div>
      <p class="hint">Estimation d'après les tarifs publics (Opus 5.5 : 4 $ / 20 $ par million de tokens en entrée / sortie, cache 0,20 $). Le montant exact est sur console.anthropic.com.</p>`;
  } catch {}
}

// =====================================================================
// CERVEAU DES AGENTS
// =====================================================================
// ---------- mémoire à long terme ----------
async function loadMemory() {
  try {
    const { items, categories } = await (await fetch("/api/memory")).json();
    const sel = $("#memory-cat");
    if (!sel.options.length) sel.innerHTML = categories.map((c) => `<option>${esc(c)}</option>`).join("");
    const byCat = {};
    items.forEach((i) => (byCat[i.category] ||= []).push(i));
    $("#memory-list").innerHTML = items.length ? categories.filter((c) => byCat[c]).map((c) => `
      <li class="mem-cat"><b>${esc(c)}</b>
        ${byCat[c].map((i) => `<div class="mem-item${i.sensitive ? " sensitive" : ""}" data-id="${i.id}">
          <button type="button" class="mem-lock" title="${i.sensitive ? "Sensible : local uniquement (clique pour autoriser Claude)" : "Visible par Claude (clique pour le réserver au local)"}">${i.sensitive ? "🔒" : "☁"}</button>
          <span>${esc(i.text)}</span><small>${esc(i.created.slice(0, 10))}${i.source === "toi" ? " · ajouté par toi" : ""}</small>
          <button type="button" class="mem-del" title="Oublier">✕</button></div>`).join("")}
      </li>`).join("") : '<li class="empty">Jarvis ne sait encore rien de toi au-delà de ton profil. Parle-lui de toi : il retiendra ce qui compte.</li>';
    $$("#memory-list .mem-item").forEach((el) => {
      const id = el.dataset.id, it = items.find((x) => x.id === id);
      el.querySelector(".mem-del").onclick = async () => { await fetch(`/api/memory/${id}`, { method: "DELETE" }); activity("Souvenir oublié", "ok"); loadMemory(); };
      el.querySelector(".mem-lock").onclick = async () => {
        const r = await fetch(`/api/memory/${id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ sensitive: !it.sensitive }) });
        if (r.ok && (await r.json()).sensitive === it.sensitive) activity("Ce type de souvenir (santé, argent) reste toujours local", "ko");
        loadMemory();
      };
    });
  } catch {}
}
$("#memory-add").onsubmit = async (e) => {
  e.preventDefault();
  const f = e.target;
  if (!f.text.value.trim()) return;
  await fetch("/api/memory", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text: f.text.value, category: f.category.value, sensitive: f.sensitive.checked }) });
  f.text.value = ""; f.sensitive.checked = false;
  activity("Souvenir ajouté", "ok");
  loadMemory();
};

// ---------- catalogue des modèles ----------
let modelCatalog = { claude: [], local: [], selected: { claude: "", local: "" } };
const modelLabel = (id) => (modelCatalog.claude.find((m) => m.id === id) || {}).label || id || "";
const isClaudeModel = (id) => /^claude-/.test(id || "");
function modelOptions({ claudeOk = true, localOk = true, auto = "" } = {}) {
  const c = modelCatalog.claude.map((m) => `<option value="${m.id}">☁ ${esc(m.label)}</option>`).join("");
  const l = modelCatalog.local.map((m) => `<option value="${esc(m.id)}">💻 ${esc(m.id)}${m.size_gb ? ` · ${m.size_gb} Go` : ""}</option>`).join("");
  return (auto ? `<option value="auto">${esc(auto)}</option>` : "") +
    (claudeOk && c ? `<optgroup label="Claude (cloud)">${c}</optgroup>` : "") +
    (localOk && l ? `<optgroup label="Local (sur ton PC)">${l}</optgroup>` : "");
}
let modelsSig = "";
async function loadModels() {
  try { modelCatalog = await (await fetch("/api/models")).json(); } catch { return; }
  const sig = JSON.stringify([modelCatalog.local.map((m) => m.id), modelCatalog.selected]);
  if (sig === modelsSig) return; // rien de nouveau : on ne touche pas à la liste (elle peut être ouverte)
  modelsSig = sig;
  $("#model-pick").innerHTML = modelOptions();
  $("#main-claude").innerHTML = modelOptions({ localOk: false });
  $("#main-local").innerHTML = modelOptions({ claudeOk: false }) || '<option value="">Aucun modèle local</option>';
  $("#main-claude").value = modelCatalog.selected.claude;
  $("#main-local").value = modelCatalog.selected.local;
  describeMain();
  syncModelPick();
}
function describeMain() {
  const c = modelCatalog.claude.find((m) => m.id === $("#main-claude").value);
  const l = modelCatalog.local.find((m) => m.id === $("#main-local").value);
  $("#main-claude-desc").textContent = c ? c.desc : "";
  $("#main-local-desc").textContent = l ? l.desc : "";
}
function syncModelPick() {
  const sel = modelCatalog.selected;
  $("#model-pick").value = mode === "local" ? sel.local : sel.claude;
}
async function chooseModel(id, { switchMode = true } = {}) {
  const claude = isClaudeModel(id);
  const r = await fetch("/api/models", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(claude ? { claude: id } : { local: id }) });
  if (!r.ok) { activity("Modèle refusé : " + id, "ko"); return; }
  modelCatalog.selected = await r.json();
  if (switchMode) {
    if (!claude && mode !== "local") setMode("local");
    if (claude && mode === "local") setMode("claude");
  }
  $("#main-claude").value = modelCatalog.selected.claude;
  $("#main-local").value = modelCatalog.selected.local;
  describeMain();
  syncModelPick();
  loadStatus();
  window.brainGraph?.refresh();
  activity(`Modèle ${claude ? "Claude" : "local"} : ${modelLabel(id)}`, "ok");
  play("tick");
}
$("#model-pick").onchange = (e) => chooseModel(e.target.value);
// la liste se met à jour toute seule (nouveau modèle installé avec Ollama…)
let modelsFetchedAt = 0;
function refreshModelsSoon() { if (Date.now() - modelsFetchedAt > 5000) { modelsFetchedAt = Date.now(); loadModels(); } }
["pointerdown", "focus"].forEach((ev) => $("#model-pick").addEventListener(ev, refreshModelsSoon));
setInterval(() => { modelsFetchedAt = Date.now(); loadModels(); }, 60000);
$("#main-claude").onchange = (e) => chooseModel(e.target.value, { switchMode: false });
$("#main-local").onchange = (e) => chooseModel(e.target.value, { switchMode: false });

async function loadAgentBrains() {
  try {
    if (!modelCatalog.claude.length) await loadModels();
    const list = await (await fetch("/api/agents/brains")).json();
    $("#agent-brains").innerHTML = list.map((a) => `
      <li class="brain-row">
        <span><b>${esc(a.name)}</b>${a.private ? " 🔒" : ""}<span class="d">actuel : ${a.brain === "local" ? "💻" : "☁"} ${esc(modelLabel(a.model))}${a.web ? " · web" : ""}</span></span>
        <select data-agent="${esc(a.name)}">${modelOptions({ claudeOk: !a.private, auto: `Auto (${a.private ? "local" : a.default})` })}</select>
      </li>`).join("");
    $$("#agent-brains select").forEach((sel) => {
      const a = list.find((x) => x.name === sel.dataset.agent);
      sel.value = a.choice;
      if (sel.value !== a.choice) sel.value = "auto";
      sel.onchange = async () => {
        const r = await fetch("/api/agents/brains", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: a.name, choice: sel.value }) });
        activity(r.ok ? `Agent ${a.name} : ${sel.value === "auto" ? "automatique" : modelLabel(sel.value)}` : `Impossible de changer le modèle de ${a.name}`, r.ok ? "ok" : "ko");
        loadAgentBrains();
        window.brainGraph?.refresh();
      };
    });
  } catch {}
}

// =====================================================================
// VUE GRAPHE
// =====================================================================
const viewBtn = $("#view-toggle");
function setView(v) {
  const graphView = v === "graph";
  document.body.classList.toggle("view-graph", graphView);
  viewBtn.setAttribute("aria-checked", String(graphView));
  $$(".vs-label[data-v]").forEach((l) => l.classList.toggle("on", l.dataset.v === (graphView ? "graph" : "main")));
  store.set("view", v);
  if (graphView) window.brainGraph?.show(); else window.brainGraph?.hide();
  closeNote(true);
  setTimeout(layoutNotes, 50);
  followCore();
}
$$(".vs-label[data-v]").forEach((l) => (l.onclick = () => setView(l.dataset.v)));

// =====================================================================
// PARAMÈTRES, PANNEAU LATÉRAL, BARRE DE SAISIE
// =====================================================================
function openSettings(section) {
  $("#settings").hidden = false; loadUsage(); loadAgentBrains(); populateMics(); loadMemory(); play("tick");
  if (section) setTimeout(() => $(section)?.scrollIntoView({ behavior: "smooth", block: "start" }), 80);
}
function closeSettings() { $("#settings").hidden = true; }
$("#settings-btn").onclick = () => openSettings();
$("#settings-close").onclick = closeSettings;
$("#settings").addEventListener("click", (e) => { if (e.target.id === "settings") closeSettings(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSettings(); });

// petit écran (téléphone, tablette) : le panneau latéral devient un tiroir par-dessus l'interface
const narrowMQ = matchMedia("(max-width: 900px)");
const isNarrow = () => narrowMQ.matches;
function setDrawer(open) {
  document.body.classList.toggle("side-open", open);
  $("#side-scrim").hidden = !open;
}
function setSide(show) {
  if (isNarrow()) { setDrawer(show); return; }
  document.body.classList.toggle("side-hidden", !show);
  $("#pref-side").checked = show;
  store.set("side", show);
  setTimeout(() => { layoutNotes(); followCore(400); }, 360);
}
$("#side-scrim").onclick = () => setDrawer(false);
narrowMQ.addEventListener?.("change", () => { setDrawer(false); if (!isNarrow()) setSide(store.get("side", true)); });
// dans le tiroir, ouvrir une conversation referme le tiroir
$(".side").addEventListener("click", (e) => { if (isNarrow() && e.target.closest(".conv-list li:not(.empty)") && !e.target.closest(".c-del")) setTimeout(() => setDrawer(false), 150); });
function setDock(show) {
  document.body.classList.toggle("dock-hidden", !show);
  $("#pref-dock").checked = show;
  $("#dock-toggle").textContent = show ? "⌄" : "⌃ Saisie";
  store.set("dock", show);
  setTimeout(() => { layoutNotes(); followCore(400); }, 360);
}
$("#side-toggle").onclick = () => isNarrow() ? setDrawer(!document.body.classList.contains("side-open")) : setSide(document.body.classList.contains("side-hidden"));
$("#dock-toggle").onclick = () => setDock(document.body.classList.contains("dock-hidden"));
$("#pref-side").onchange = (e) => setSide(e.target.checked);
$("#pref-dock").onchange = (e) => setDock(e.target.checked);
if (isNarrow()) setDrawer(false); else setSide(store.get("side", true));
setDock(store.get("dock", true));

// clic sur le cœur = parler (pratique quand la barre de saisie est masquée)
holo.addEventListener("click", () => { boot(); micBtn.click(); });

// la page ne doit jamais défiler (l'interface tient dans la fenêtre)
addEventListener("scroll", () => scrollTo(0, 0));
viewBtn.onclick = () => setView(document.body.classList.contains("view-graph") ? "main" : "graph");

// =====================================================================
// ARCHIVES (historique des conversations)
// =====================================================================
function relDate(ts) {
  const d = new Date(ts * 1000), now = new Date();
  const days = Math.floor((new Date(now.toDateString()) - new Date(d.toDateString())) / 864e5);
  const hm = d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
  if (days === 0) return "Aujourd'hui " + hm;
  if (days === 1) return "Hier " + hm;
  if (days < 7) return d.toLocaleDateString("fr-FR", { weekday: "long" }) + " " + hm;
  return d.toLocaleDateString("fr-FR", { day: "numeric", month: "short", year: "numeric" });
}
async function refreshConvs() {
  try {
    const list = await (await fetch("/api/conversations")).json();
    const ul = $("#conv-list");
    if (!list.length) { ul.innerHTML = '<li class="empty">Aucune archive pour l\'instant.</li>'; return; }
    ul.innerHTML = list.map((c) => `
      <li data-id="${esc(c.id)}">
        <div class="c-main">
          <div class="c-title">${c.private ? "🔒 " : ""}${esc(c.title)}</div>
          <div class="c-date">${relDate(c.updated)} · ${Math.ceil(c.count / 2)} échange${c.count > 2 ? "s" : ""}</div>
        </div>
        <button class="c-del" title="Supprimer">✕</button>
      </li>`).join("");
    markActiveConv();
  } catch {}
}
function markActiveConv() {
  $$("#conv-list li[data-id]").forEach((li) => li.classList.toggle("active", li.dataset.id === convId));
}
$("#conv-list").addEventListener("click", async (e) => {
  const li = e.target.closest("li[data-id]");
  if (!li) return;
  const id = li.dataset.id;
  if (e.target.closest(".c-del")) {
    if (!confirm("Supprimer définitivement cette conversation ?")) return;
    await fetch(`/api/conversations/${encodeURIComponent(id)}`, { method: "DELETE" });
    if (id === convId) wsSend({ type: "new" });
    refreshConvs();
    return;
  }
  if (id !== convId) { stopSpeaking(); wsSend({ type: "load", id }); }
});
$("#new-conv").onclick = () => { stopSpeaking(); wsSend({ type: "new" }); };

// onglets
$$(".tab").forEach((tab) => (tab.onclick = () => {
  $$(".tab").forEach((t) => t.classList.toggle("active", t === tab));
  $$(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === "tab-" + tab.dataset.tab));
}));

// =====================================================================
// MODES
// =====================================================================
function setMode(m) {
  mode = m;
  store.set("mode", m);
  $$(".mode").forEach((b) => b.classList.toggle("active", b.dataset.mode === m));
  $("#brain-switch").dataset.mode = m;
  if (typeof syncModelPick === "function" && modelCatalog.claude.length) syncModelPick();
  setPrivate(m === "local");
}
$$(".mode").forEach((b) => (b.onclick = () => setMode(b.dataset.mode)));
setMode(mode);

// =====================================================================
// SYNTHÈSE VOCALE
// =====================================================================
const ttsBox = $("#tts");
ttsBox.checked = store.get("tts", true);
ttsBox.onchange = () => { store.set("tts", ttsBox.checked); if (!ttsBox.checked) stopSpeaking(); };
// Deux moteurs :
//   - « piper:<id> » : voix neuronale locale (Piper) + chaîne d'effets « IA » (WebAudio)
//   - nom d'une voix du navigateur (Edge « Online (Natural) », voix Windows…)
const voiceSelect = $("#voice-select"), pitchInput = $("#voice-pitch"), rateInput = $("#voice-rate"), fxInput = $("#voice-fx");
let browserVoices = [], piperVoices = [];
let voiceChoice = store.get("voiceChoice", "piper:pierre");
let voicePitch = store.get("voicePitch", 0.9), voiceRate = store.get("voiceRate", 0.97), voiceFx = store.get("voiceFx", 0.55);
let lastBrain = "claude";
const isOnline = (v) => /online|natural|neural/i.test(v.name) || !v.localService;
const shortName = (v) => v.name.replace(/^Microsoft /, "").replace(/ - .*$/, "");

function voiceScore(v) {
  let s = 0;
  if (/natural|neural/i.test(v.name)) s += 100;
  if (/henri|r[ée]my|multilingual/i.test(v.name)) s += 30;
  if (/fr-FR/i.test(v.lang)) s += 10;
  if (/paul|hortense|julie/i.test(v.name) && !/natural/i.test(v.name)) s -= 50;
  return s;
}
async function loadVoices() {
  if ("speechSynthesis" in window) {
    browserVoices = speechSynthesis.getVoices()
      .filter((v) => v.lang.toLowerCase().startsWith("fr") || /multilingual/i.test(v.name))
      .sort((a, b) => voiceScore(b) - voiceScore(a));
  }
  if (!piperVoices.length) {
    try { piperVoices = await (await fetch("/api/voices")).json(); } catch {}
  }
  voiceSelect.innerHTML =
    (piperVoices.length ? `<optgroup label="💻 Jarvis local (voix + effets IA)">${piperVoices.map((p) => `<option value="piper:${p.id}">Jarvis · ${esc(p.label)}</option>`).join("")}</optgroup>` : "") +
    (browserVoices.length ? `<optgroup label="Voix du navigateur">${browserVoices.map((v) => `<option value="${esc(v.name)}">${isOnline(v) ? "☁ " : "💻 "}${esc(shortName(v))}</option>`).join("")}</optgroup>` : "");
  if (![...voiceSelect.options].some((o) => o.value === voiceChoice)) voiceChoice = voiceSelect.options[0]?.value || "";
  voiceSelect.value = voiceChoice;
  fxInput.disabled = !voiceChoice.startsWith("piper:");
}
if ("speechSynthesis" in window) speechSynthesis.onvoiceschanged = loadVoices;
loadVoices();

voiceSelect.onchange = () => { voiceChoice = voiceSelect.value; store.set("voiceChoice", voiceChoice); fxInput.disabled = !voiceChoice.startsWith("piper:"); testVoice(); };
function syncSliders() {
  pitchInput.value = voicePitch; rateInput.value = voiceRate; fxInput.value = voiceFx;
  $("#pitch-val").textContent = (+voicePitch).toFixed(2);
  $("#rate-val").textContent = (+voiceRate).toFixed(2);
  $("#fx-val").textContent = Math.round(voiceFx * 100) + "%";
}
pitchInput.oninput = () => { voicePitch = +pitchInput.value; store.set("voicePitch", voicePitch); syncSliders(); };
rateInput.oninput = () => { voiceRate = +rateInput.value; store.set("voiceRate", voiceRate); syncSliders(); };
fxInput.oninput = () => { voiceFx = +fxInput.value; store.set("voiceFx", voiceFx); syncSliders(); if (fx) fx.setAmount(voiceFx); };
pitchInput.onchange = rateInput.onchange = fxInput.onchange = () => testVoice();
syncSliders();
function testVoice() {
  speak("Bonsoir Julen. Tous les systèmes sont opérationnels, et j'ai pris la liberté de préparer ta soirée.", false, true);
}
$("#voice-test").onclick = testVoice;

// ---------- chaîne d'effets « IA » ----------
let fx = null, ttsAnalyser = null, ttsFreq = null;
function makeImpulse(ctx, seconds, decay) {
  const len = Math.floor(ctx.sampleRate * seconds), buf = ctx.createBuffer(2, len, ctx.sampleRate);
  for (let ch = 0; ch < 2; ch++) {
    const d = buf.getChannelData(ch);
    for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, decay);
  }
  return buf;
}
function getFx() {
  if (fx) return fx;
  const ctx = audio.get();
  const input = ctx.createGain();
  const hp = ctx.createBiquadFilter(); hp.type = "highpass"; hp.frequency.value = 95;
  const body = ctx.createBiquadFilter(); body.type = "lowshelf"; body.frequency.value = 200; body.gain.value = 3;
  const presence = ctx.createBiquadFilter(); presence.type = "peaking"; presence.frequency.value = 3200; presence.Q.value = 0.9;
  const air = ctx.createBiquadFilter(); air.type = "highshelf"; air.frequency.value = 8000;
  // reflet métallique : délai court modulé (flanger léger)
  const flDelay = ctx.createDelay(0.05); flDelay.delayTime.value = 0.0045;
  const lfo = ctx.createOscillator(); lfo.frequency.value = 0.25;
  const lfoDepth = ctx.createGain(); lfoDepth.gain.value = 0.0015;
  lfo.connect(lfoDepth).connect(flDelay.delayTime); lfo.start();
  const flWet = ctx.createGain();
  // « salle » : réverbération courte
  const verb = ctx.createConvolver(); verb.buffer = makeImpulse(ctx, 1.1, 3.2);
  const verbWet = ctx.createGain();
  const dry = ctx.createGain();
  const comp = ctx.createDynamicsCompressor(); comp.threshold.value = -22; comp.ratio.value = 3; comp.attack.value = 0.005; comp.release.value = 0.15;
  const out = ctx.createGain(); out.gain.value = 1.1;
  ttsAnalyser = ctx.createAnalyser(); ttsAnalyser.fftSize = 256; ttsAnalyser.smoothingTimeConstant = 0.6;
  ttsFreq = new Uint8Array(ttsAnalyser.frequencyBinCount);

  input.connect(hp).connect(body).connect(presence).connect(air);
  air.connect(dry).connect(comp);
  air.connect(flDelay).connect(flWet).connect(comp);
  air.connect(verb).connect(verbWet).connect(comp);
  comp.connect(out).connect(ctx.destination);
  out.connect(ttsAnalyser);

  fx = {
    ctx, input,
    setAmount(a) {
      presence.gain.value = 1 + 4 * a;
      air.gain.value = 2 * a;
      flWet.gain.value = 0.38 * a;
      verbWet.gain.value = 0.2 * a;
      dry.gain.value = 1;
    },
  };
  fx.setAmount(voiceFx);
  return fx;
}

// ---------- lecture ----------
let speechToken = 0, currentSource = null;
// Lexique de prononciation (plugins/prononciation.txt) : ne change que ce qui est lu à voix haute
let lexicon = [];
async function loadLexicon() {
  try {
    const pairs = await (await fetch("/api/lexicon")).json();
    lexicon = pairs.map(([w, s]) => [new RegExp(`(?<![\\p{L}\\p{N}])${w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&").replace(/\s+/g, "\\s+")}(?![\\p{L}\\p{N}])`, "giu"), s]);
  } catch {}
}
loadLexicon();
function pronounce(t) {
  for (const [re, spoken] of lexicon) t = t.replace(re, spoken);
  return t;
}
function speakable(t) {
  return pronounce(t)
    .replace(/```[\s\S]*?```/g, " (voir le code à l'écran) ")
    .replace(/https?:\/\/\S+/g, " ")
    .replace(/[*_#`>|]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}
function splitSentences(t) {
  const parts = (t.match(/[^.!?…]+[.!?…]*/g) || [t]).map((p) => p.trim()).filter(Boolean);
  const out = []; // regroupe les phrases très courtes
  for (const p of parts) {
    if (out.length && (out[out.length - 1].length < 25)) out[out.length - 1] += " " + p; else out.push(p);
  }
  return out;
}
function pickEngine(isPrivate) {
  if (voiceChoice.startsWith("piper:")) return voiceChoice;
  const v = browserVoices.find((b) => b.name === voiceChoice);
  // Mode privé : jamais de voix « Online », le texte partirait chez Microsoft -> voix Jarvis locale
  if (isPrivate && (!v || isOnline(v))) return piperVoices.length ? "piper:" + (piperVoices.find((p) => p.id === "pierre") || piperVoices[0]).id : (browserVoices.find((b) => !isOnline(b)) || null);
  return v || null;
}
function speak(text, isPrivate = false, force = false) {
  if (!force && !ttsBox.checked) return;
  const clean = speakable(text);
  if (!clean) return;
  stopSpeaking();
  const engine = pickEngine(isPrivate);
  const parts = splitSentences(clean);
  speaking = true;
  pauseRecognition();
  settle();
  if (typeof engine === "string") speakPiper(parts, engine.slice(6));
  else speakBrowser(parts, engine);
}
function speakBrowser(parts, v) {
  if (!("speechSynthesis" in window)) { onSpeechEnd(); return; }
  parts.forEach((p, i) => {
    const u = new SpeechSynthesisUtterance(p);
    u.lang = v ? v.lang : "fr-FR";
    if (v) u.voice = v;
    u.pitch = voicePitch;
    u.rate = voiceRate;
    if (i === parts.length - 1) u.onend = u.onerror = onSpeechEnd;
    speechSynthesis.speak(u);
  });
}
async function speakPiper(parts, voiceId) {
  const token = ++speechToken;
  const chain = getFx();
  const ctx = chain.ctx;
  // hauteur = vitesse de lecture ; on compense la durée à la synthèse pour garder la vitesse voulue
  const lengthScale = Math.min(2, Math.max(0.5, voicePitch / voiceRate));
  const fetchOne = async (text) => {
    const r = await fetch("/api/tts", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, voice: voiceId, length_scale: lengthScale }) });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    return ctx.decodeAudioData(await r.arrayBuffer());
  };
  try {
    let next = fetchOne(parts[0]);
    for (let i = 0; i < parts.length; i++) {
      const buf = await next;
      if (token !== speechToken) return;
      if (i + 1 < parts.length) next = fetchOne(parts[i + 1]); // synthèse de la phrase suivante pendant la lecture
      await new Promise((resolve) => {
        const src = ctx.createBufferSource();
        src.buffer = buf;
        src.playbackRate.value = voicePitch;
        src.connect(chain.input);
        src.onended = resolve;
        currentSource = src;
        src.start();
      });
      if (token !== speechToken) return;
    }
  } catch (e) {
    activity("Voix locale indisponible : " + e.message, "ko");
  }
  if (token === speechToken) { currentSource = null; onSpeechEnd(); }
}
function onSpeechEnd() { speaking = false; settle(); resumeRecognition(); }
function stopSpeaking() {
  speechToken++;
  if (currentSource) { try { currentSource.stop(); } catch {} currentSource = null; }
  if ("speechSynthesis" in window) speechSynthesis.cancel();
  if (speaking) onSpeechEnd();
}
function speakShort(t) {
  if (!ttsBox.checked) return;
  const engine = pickEngine(mode === "local");
  if (typeof engine === "string") speakPiper([t], engine.slice(6)).then(() => {});
  else speakBrowser([t], engine);
}

// =====================================================================
// VOIX : micro choisi + détection de parole + transcription Whisper locale
// =====================================================================
const wakeBox = $("#wake"), micSelect = $("#mic-select");
const PLACEHOLDER = input.placeholder;
let micDeviceId = store.get("micDevice", "");
let mic = null;                  // { stream, ctx, proc, rate }
let pttActive = false, pttStart = 0, wakeMode = false;
let segment = null, preroll = [], speechFrames = 0, silenceFrames = 0, noiseFloor = 0.003;
let awaitingCommand = false, awaitTimer = null, transcribing = 0;

const MIC_ERRORS = {
  NotAllowedError: "Accès au micro refusé. Clique sur l'icône à gauche de l'adresse (ou … > Paramètres du site), autorise le microphone, puis recharge (F5).",
  NotFoundError: "Aucun micro trouvé : vérifie que ton casque est allumé et branché.",
  NotReadableError: "Le micro est occupé ou bloqué par une autre application.",
  OverconstrainedError: "Le micro choisi n'est plus disponible : choisis-en un autre dans la liste.",
};
function micError(e) {
  const msg = MIC_ERRORS[e.name] || `Micro indisponible : ${e.message || e}`;
  activity(msg, "ko"); notify({ title: "Micro", text: msg, silent: true }); play("error");
}

async function populateMics() {
  if (!navigator.mediaDevices) return;
  const devs = (await navigator.mediaDevices.enumerateDevices()).filter((d) => d.kind === "audioinput" && !["default", "communications"].includes(d.deviceId));
  if (!micDeviceId) {
    const arctis = devs.find((d) => /arctis/i.test(d.label) && !/sonar/i.test(d.label));
    if (arctis) { micDeviceId = arctis.deviceId; store.set("micDevice", micDeviceId); }
  }
  micSelect.innerHTML = '<option value="">Micro par défaut (Windows)</option>' +
    devs.map((d, i) => `<option value="${esc(d.deviceId)}">${esc(d.label || "Micro " + (i + 1) + " (autorise le micro pour voir le nom)")}</option>`).join("");
  micSelect.value = devs.some((d) => d.deviceId === micDeviceId) ? micDeviceId : "";
}
micSelect.onchange = async () => {
  micDeviceId = micSelect.value;
  store.set("micDevice", micDeviceId);
  const keep = wakeMode;
  closeMic();
  activity("Micro : " + micSelect.options[micSelect.selectedIndex].text, "ok");
  if (keep) await startWake();
};
navigator.mediaDevices?.addEventListener?.("devicechange", populateMics);

async function openMic() {
  if (mic) return mic;
  const base = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };
  const stream = await navigator.mediaDevices.getUserMedia({ audio: micDeviceId ? { ...base, deviceId: { exact: micDeviceId } } : base });
  const ctx = new AudioContext({ sampleRate: 16000 });
  if (ctx.state === "suspended") await ctx.resume();
  const src = ctx.createMediaStreamSource(stream);
  analyser = ctx.createAnalyser();
  analyser.fftSize = 256;
  analyser.smoothingTimeConstant = 0.7;
  freq = new Uint8Array(analyser.frequencyBinCount);
  const proc = ctx.createScriptProcessor(1024, 1, 1);
  const sink = ctx.createGain(); sink.gain.value = 0; // nécessaire pour que le traitement tourne, sans son en sortie
  src.connect(analyser); src.connect(proc); proc.connect(sink); sink.connect(ctx.destination);
  mic = { stream, ctx, proc, rate: ctx.sampleRate };
  proc.onaudioprocess = (e) => onFrame(e.inputBuffer.getChannelData(0));
  const label = stream.getAudioTracks()[0]?.label || "micro";
  activity(`Micro ouvert : ${label}`, "ok");
  populateMics();
  return mic;
}
function closeMic() {
  if (!mic) return;
  mic.proc.onaudioprocess = null;
  mic.stream.getTracks().forEach((t) => t.stop());
  mic.ctx.close().catch(() => {});
  mic = null; analyser = null; micLevel = 0;
  segment = null; preroll = [];
}

function onFrame(buf) {
  let sum = 0;
  for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
  const rms = Math.sqrt(sum / buf.length);
  micLevel = rms;
  const capturing = pttActive || (wakeMode && !busy);
  if (!capturing || speaking) { segment = null; preroll = []; speechFrames = 0; return; }

  const frameMs = (buf.length / mic.rate) * 1000;
  const thr = Math.max(0.006, noiseFloor * 3.5);
  const chunk = new Float32Array(buf);

  if (!segment) {
    preroll.push(chunk);
    if (preroll.length > 6) preroll.shift();
    if (rms < thr) noiseFloor = noiseFloor * 0.97 + rms * 0.03;
    speechFrames = rms > thr ? speechFrames + 1 : 0;
    if (speechFrames >= 2) { segment = preroll.slice(); preroll = []; silenceFrames = 0; }
    else if (pttActive && performance.now() - pttStart > 8000) endPtt(true);
    return;
  }
  segment.push(chunk);
  silenceFrames = rms > thr ? 0 : silenceFrames + 1;
  const dur = segment.length * frameMs;
  if (silenceFrames * frameMs > 1000 || dur > 25000) finishSegment();
}

function finishSegment() {
  const seg = segment;
  segment = null; speechFrames = 0; silenceFrames = 0;
  if (pttActive) endPtt(false);
  if (!seg || !mic) return;
  let n = 0; for (const c of seg) n += c.length;
  const pcm = new Int16Array(n);
  let o = 0;
  for (const c of seg) for (let i = 0; i < c.length; i++) pcm[o++] = Math.max(-1, Math.min(1, c[i])) * 32767;
  transcribe(pcm, mic.rate);
}

async function transcribe(pcm, rate) {
  transcribing++;
  input.placeholder = "✍ Transcription…";
  try {
    const r = await fetch(`/api/transcribe?rate=${rate}`, { method: "POST", body: pcm.buffer, headers: { "Content-Type": "application/octet-stream" } });
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
    const { text } = await r.json();
    onTranscript((text || "").trim());
  } catch (e) {
    activity("Transcription impossible : " + e.message, "ko");
    notify({ title: "Micro", text: "Transcription impossible : " + e.message, silent: true });
    play("error");
  } finally {
    transcribing--;
    if (!transcribing) input.placeholder = wakeMode ? "En attente de « Jarvis, … »" : PLACEHOLDER;
  }
}

function onTranscript(text) {
  if (!wakeMode) {
    if (text) { input.value = text; send(text); }
    else { activity("Rien compris", "ko"); input.placeholder = "Je n'ai rien compris… réessaie."; }
    return;
  }
  if (!text) return;
  activity(`Entendu : « ${text} »`);
  if (awaitingCommand) { awaitingCommand = false; clearTimeout(awaitTimer); send(text); return; }
  const m = text.match(/\b(?:jarvis|jarvi|djarvis)\b[\s,.!?:]*(.*)$/i);
  if (!m) return;
  play("listenOn");
  if (m[1].trim().length > 2) send(m[1]);
  else {
    awaitingCommand = true;
    speakShort("Oui ?");
    awaitTimer = setTimeout(() => (awaitingCommand = false), 8000);
  }
}

// ---- appui sur 🎙 : une phrase ----
async function startPtt() {
  try { await openMic(); } catch (e) { micError(e); return; }
  pttActive = true; pttStart = performance.now();
  segment = null; preroll = []; speechFrames = 0;
  listening = true;
  micBtn.classList.add("recording");
  input.placeholder = "🎙 J'écoute… parle maintenant.";
  play("listenOn");
  settle();
}
function endPtt(nothingHeard) {
  pttActive = false;
  listening = wakeMode;
  micBtn.classList.remove("recording");
  play("listenOff");
  if (nothingHeard) {
    activity("Aucune voix détectée", "ko");
    input.placeholder = "Je n'ai rien entendu… regarde la jauge à côté du choix du micro quand tu parles.";
  }
  if (!wakeMode) setTimeout(() => { if (!pttActive && !wakeMode) closeMic(); }, 300);
  settle();
}

// ---- écoute continue « Jarvis, … » ----
async function startWake() {
  try { await openMic(); } catch (e) { micError(e); wakeMode = false; wakeBox.checked = false; return; }
  listening = true;
  input.placeholder = "En attente de « Jarvis, … »";
  settle();
}
function pauseRecognition() { /* la capture est ignorée pendant que Jarvis parle */ }
function resumeRecognition() {}

micBtn.onclick = () => {
  stopSpeaking();
  boot();
  if (wakeMode) return;
  if (pttActive) { if (segment) finishSegment(); else endPtt(false); }
  else startPtt();
};
wakeBox.checked = false;
wakeBox.onchange = async () => {
  wakeMode = wakeBox.checked;
  activity(wakeMode ? "Écoute continue activée : dis « Jarvis, … »" : "Écoute continue désactivée", "ok");
  if (wakeMode) await startWake();
  else { listening = false; closeMic(); input.placeholder = PLACEHOLDER; settle(); }
};
populateMics();
document.addEventListener("keydown", (e) => {
  if (e.code === "Space" && document.activeElement !== input && !e.repeat && !wakeMode && e.target.tagName !== "BUTTON") {
    e.preventDefault(); micBtn.click();
  }
});

// =====================================================================
// WIDGETS : horloge, météo, système, statut
// =====================================================================
function tickClock() {
  const d = new Date();
  $("#clock").textContent = d.toLocaleTimeString("fr-FR");
  $("#date").textContent = d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" });
}
async function loadWeather() {
  try {
    const r = await fetch("/api/weather");
    if (!r.ok) throw 0;
    const w = await r.json();
    $("#w-city").textContent = w.city;
    $("#w-icon").textContent = w.icon;
    $("#w-temp").textContent = `${w.temp}°`;
    $("#w-desc").textContent = `${w.label} · ${w.min}°/${w.max}° · 💧${w.rain ?? "–"}%`;
    $("#weather").title = `Ressenti ${w.feels}°`;
  } catch { $("#w-desc").textContent = "Satellite injoignable"; }
}
function setGauge(bar, label, pct, text) {
  bar.style.width = Math.min(100, pct) + "%";
  bar.classList.toggle("hot", pct > 85);
  label.textContent = text;
}
async function loadSystem() {
  try {
    const s = await (await fetch("/api/system")).json();
    setGauge($("#cpu-bar"), $("#cpu-val"), s.cpu, `${Math.round(s.cpu)}%`);
    setGauge($("#ram-bar"), $("#ram-val"), s.ram, `${s.ram_used_gb} / ${s.ram_total_gb} Go`);
    setGauge($("#pm-cpu"), $("#pm-cpu-v"), s.cpu, `${Math.round(s.cpu)}%`);
    setGauge($("#pm-ram"), $("#pm-ram-v"), s.ram, `${Math.round(s.ram)}%`);
    if (s.gpu) {
      const pct = (s.gpu.used_gb / s.gpu.total_gb) * 100;
      $("#gpu-name").textContent = "GPU · " + s.gpu.name.replace(/^NVIDIA GeForce /, "");
      setGauge($("#gpu-bar"), $("#gpu-val"), pct, `${s.gpu.used_gb}/${s.gpu.total_gb} Go · ${s.gpu.util}% · ${s.gpu.temp}°C`);
      setGauge($("#pm-gpu"), $("#pm-gpu-v"), pct, `${Math.round(pct)}%`);
      $("#pm-gpu-row").title = `${s.gpu.name} · ${s.gpu.used_gb}/${s.gpu.total_gb} Go · ${s.gpu.util}% · ${s.gpu.temp}°C`;
    } else { $("#gpu-widget").hidden = true; $("#pm-gpu-row").hidden = true; }
  } catch {}
}
async function loadStatus() {
  try {
    const s = await (await fetch("/api/status")).json();
    $("#dot-claude").classList.add("on");
    $("#dot-claude").parentElement.title = s.claude_model;
    $("#dot-local").classList.toggle("on", s.local_online);
    $("#dot-local").parentElement.title = s.local_model + (s.local_online ? "" : " (hors ligne)");
  } catch { $("#dot-claude").classList.remove("on"); }
  try {
    const w = await (await fetch("/api/stt")).json();
    $("#dot-stt").classList.toggle("on", w.ready);
    $("#dot-stt").parentElement.title = w.ready ? `Whisper ${w.model} sur ${w.device === "cuda" ? "GPU" : "CPU"}` : (w.error || "Chargement…");
  } catch {}
}

// =====================================================================
// PLUGINS
// =====================================================================
function li(name, desc, extra = "") { return `<li><b>${esc(name)}</b>${extra}<span class="d">${esc(desc || "")}</span></li>`; }
async function loadPlugins(reload = false) {
  try {
    const p = await (await fetch(reload ? "/api/reload" : "/api/plugins", { method: reload ? "POST" : "GET" })).json();
    $("#agents").innerHTML = p.agents.map((a) => li(a.name, a.description, `<span class="tag ${a.brain}">${a.brain}</span>`)).join("") || '<li class="empty">Aucun agent</li>';
    $("#skills").innerHTML = p.skills.map((s) => li(s.name, s.description)).join("") || '<li class="empty">Aucun skill</li>';
    $("#tools").innerHTML = p.tools.map((t) => li(t.name, t.description, t.private ? '<span class="tag local">privé</span>' : "")).join("");
    $("#plugin-errors").innerHTML = p.errors.map((e) => `<li>${esc(e)}</li>`).join("");
    if (reload) activity("Plugins rechargés", "ok");
  } catch {}
}
$("#reload").onclick = () => { loadPlugins(true); loadLexicon(); };

// =====================================================================
// DÉMARRAGE
// =====================================================================
readColors();
settle();
connect();
loadPlugins();
refreshConvs();
loadStages();
loadGoogleStatus();
loadUsage();
loadModels().then(loadAgentBrains);
fetch("/api/client").then((r) => r.json()).then((c) => {
  if (!c.remote) return;
  document.body.classList.add("remote");
  $("#remote-badge").hidden = false;
  activity(`Connecté à distance (${c.user}) : le calcul se fait sur le PC`, "ok");
}).catch(() => {});
$("#reload").addEventListener("click", loadAgentBrains);
addEventListener("load", () => { if (location.hash === "#graph" || store.get("view", "main") === "graph") setView("graph"); });
tickClock(); setInterval(tickClock, 1000);
loadWeather(); setInterval(loadWeather, 10 * 60 * 1000);
loadSystem(); setInterval(loadSystem, 3000);
loadStatus(); setInterval(loadStatus, 15000);
input.focus();
