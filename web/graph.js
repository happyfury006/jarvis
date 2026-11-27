// Vue « cerveau » : graphe de forces (2D ou 3D) des hubs, agents, outils, skills,
// candidatures et conversations de Jarvis. Les nœuds s'allument quand Jarvis les utilise.
(function () {
  "use strict";
  const $ = (s) => document.querySelector(s);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  const TYPES = {
    core: { label: "Cœur", color: "#f2c14e" },
    brain: { label: "Cerveaux", color: "#e9fbff" },
    hub: { label: "Hubs", color: "#f2c14e" },
    agent: { label: "Agents", color: "#b48cff" },
    tool: { label: "Outils", color: "#4fd8ff" },
    skill: { label: "Skills", color: "#ff7ac6" },
    stage: { label: "Candidatures", color: "#46f3a8" },
    conversation: { label: "Conversations", color: "#5b7fff" },
    memory: { label: "Mémoire", color: "#ff9f43" },
  };
  const LABELLED = new Set(["core", "brain", "hub", "agent"]);

  const view = $("#graph-view"), host = $("#graph-canvas"), labelsLayer = $("#graph-labels");
  const pref = (k, d) => { try { const v = localStorage.getItem("jarvis.graph." + k); return v === null ? d : v === "1"; } catch { return d; } };
  const savePref = (k, v) => { try { localStorage.setItem("jarvis.graph." + k, v ? "1" : "0"); } catch {} };
  let data = null, graph = null, mode3d = pref("3d", true), focusNode = null, hits = null;
  let rotating = pref("rotate", true), lastInteract = 0;
  const hidden = new Set(), pulses = new Map();
  let byId = new Map(), neighbors = new Map();

  const nodeOf = (x) => (typeof x === "object" ? x : byId.get(x));
  const color = (n) => {
    if (n.id === "brain:local" || (n.type === "agent" && n.brain === "local")) return "#ff5d5d";
    if (n.id === "brain:claude") return "#4fd8ff";
    return (TYPES[n.type] || {}).color || "#8aa";
  };
  const size = (n) => ({ core: 9, brain: 6, hub: 4.8, agent: 4.2 }[n.type] || 1.8 + Math.min(2.5, Math.sqrt(n.degree || 1) * 0.6));
  const visible = (n) => !!n && !hidden.has(n.type);
  const isDim = (n) => {
    if (hits && !hits.has(n.id)) return true;
    if (!focusNode) return false;
    return n.id !== focusNode.id && !neighbors.get(focusNode.id)?.has(n.id);
  };
  const isFocusLink = (l) => focusNode && (nodeOf(l.source)?.id === focusNode.id || nodeOf(l.target)?.id === focusNode.id);
  const hexA = (hex, a) => {
    const v = parseInt(hex.slice(1), 16);
    return `rgba(${v >> 16},${(v >> 8) & 255},${v & 255},${a})`;
  };

  function index() {
    byId = new Map(data.nodes.map((n) => [n.id, n]));
    neighbors = new Map(data.nodes.map((n) => [n.id, new Set()]));
    for (const l of data.links) {
      const s = nodeOf(l.source)?.id, t = nodeOf(l.target)?.id;
      neighbors.get(s)?.add(t);
      neighbors.get(t)?.add(s);
    }
  }

  // ---------------------------------------------------------------- rendu
  function draw2d(n, ctx, scale) {
    const r = size(n), c = color(n), dim = isDim(n), now = performance.now();
    ctx.globalAlpha = dim ? 0.12 : 1;
    const p = pulses.get(n.id);
    if (p && now < p) {
      const k = (p - now) / 2500;
      ctx.beginPath();
      ctx.arc(n.x, n.y, r * (1.6 + (1 - k) * 2), 0, 2 * Math.PI);
      ctx.fillStyle = hexA("#f2c14e", 0.35 * k);
      ctx.fill();
    }
    ctx.shadowColor = c;
    ctx.shadowBlur = LABELLED.has(n.type) ? 14 : 5;
    ctx.beginPath();
    ctx.arc(n.x, n.y, r, 0, 2 * Math.PI);
    ctx.fillStyle = n.type === "core" ? hexA(c, 0.25) : c;
    ctx.fill();
    ctx.shadowBlur = 0;
    if (n.type === "core" || n.type === "hub") {
      ctx.lineWidth = n.type === "core" ? 1.6 : 0.8;
      ctx.strokeStyle = c;
      ctx.beginPath();
      ctx.arc(n.x, n.y, r + (n.type === "core" ? 3 : 1.5), 0, 2 * Math.PI);
      ctx.stroke();
      if (n.type === "core") {
        ctx.beginPath(); ctx.arc(n.x, n.y, r * 0.45, 0, 2 * Math.PI); ctx.fillStyle = "#e9fbff"; ctx.fill();
      }
    }
    const show = (LABELLED.has(n.type) && (n.type !== "agent" || scale > 1.4)) || scale > 2.4 || (focusNode && !dim) || (hits && hits.has(n.id));
    if (show) {
      const px = n.type === "core" ? 13 : LABELLED.has(n.type) ? 11 : 9;
      ctx.font = `${n.type === "core" ? 700 : 600} ${px / scale}px Rajdhani, sans-serif`;
      ctx.textAlign = "center";
      ctx.textBaseline = "top";
      ctx.fillStyle = dim ? "rgba(200,225,240,.25)" : n.type === "core" || n.type === "hub" ? "#f6dc93" : "rgba(220,242,255,.9)";
      ctx.fillText(n.label, n.x, n.y + r + 3 / scale);
    }
    ctx.globalAlpha = 1;
  }

  function linkColor(l) {
    if (isFocusLink(l)) return "rgba(242,193,78,.85)";
    const s = nodeOf(l.source), t = nodeOf(l.target);
    if ((s && isDim(s)) || (t && isDim(t))) return "rgba(79,216,255,.04)";
    return l.kind === "brain" ? "rgba(255,255,255,.25)" : l.kind === "uses" ? "rgba(180,140,255,.28)" : "rgba(79,216,255,.16)";
  }

  function render() {
    host.innerHTML = "";
    labelsLayer.innerHTML = "";
    if (!data) return;
    const Factory = mode3d ? window.ForceGraph3D : window.ForceGraph;
    if (!Factory) { host.textContent = "Bibliothèque de graphe introuvable."; return; }
    graph = (mode3d ? Factory({ controlType: "orbit" }) : Factory())(host)
      .backgroundColor("rgba(0,0,0,0)")
      .graphData(data)
      .nodeId("id")
      .nodeVal((n) => size(n))
      .nodeLabel((n) => `<div class="g-tip"><b>${esc(n.label)}</b><br>${esc(n.desc)}</div>`)
      .nodeVisibility(visible)
      .linkVisibility((l) => visible(nodeOf(l.source)) && visible(nodeOf(l.target)))
      .linkColor(linkColor)
      .linkWidth((l) => (isFocusLink(l) ? 1.6 : 0.5))
      .linkDirectionalParticleWidth(mode3d ? 1.6 : 2.4)
      .linkDirectionalParticleSpeed(0.012)
      .linkDirectionalParticleColor(() => "#f2c14e")
      .onNodeClick(focus)
      .onBackgroundClick(() => focus(null))
      .cooldownTicks(400);
    if (mode3d) {
      graph.nodeColor((n) => (isDim(n) ? "rgba(70,90,110,.25)" : pulses.get(n.id) > performance.now() ? "#ffffff" : color(n)))
        .nodeOpacity(0.92).nodeResolution(14).linkOpacity(0.5)
        .showNavInfo(false);
      buildLabels();
    } else {
      graph.nodeCanvasObject(draw2d)
        .nodePointerAreaPaint((n, c, ctx) => { ctx.fillStyle = c; ctx.beginPath(); ctx.arc(n.x, n.y, size(n) + 3, 0, 2 * Math.PI); ctx.fill(); })
        .autoPauseRedraw(false);
    }
    applyForces();
    sizeGraph();
    let fitted = false;
    settled = false;
    const fit = () => { if (!fitted && graph) { fitted = true; settled = true; graph.zoomToFit(700, fitPad()); } };
    graph.onEngineStop(fit);
    setTimeout(fit, 2500);
  }

  // étiquettes HTML en 3D (projetées à l'écran à chaque image)
  let labelEls = [];
  function buildLabels() {
    labelEls = data.nodes.filter((n) => LABELLED.has(n.type)).map((n) => {
      const el = document.createElement("div");
      el.className = "g-label g-" + n.type;
      el.textContent = n.label;
      labelsLayer.appendChild(el);
      return { n, el };
    });
  }
  // priorité d'affichage : nœud sélectionné et ses voisins > cœur > cerveaux > hubs > agents
  const RANK = { core: 0, brain: 1, hub: 2, agent: 3 };
  function tickLabels() {
    requestAnimationFrame(tickLabels);
    if (!mode3d || !graph || view.hidden) return;
    const items = [];
    for (const it of labelEls) {
      const { n, el } = it;
      if (!visible(n) || n.x === undefined) { el.style.display = "none"; continue; }
      const p = graph.graph2ScreenCoords(n.x, n.y, n.z);
      const hot = focusNode && !isDim(n) ? -10 : 0;
      items.push({ it, p, rank: hot + (RANK[n.type] ?? 4), w: (it.w ||= el.offsetWidth || n.label.length * 7) });
    }
    // on n'affiche pas une étiquette qui en chevaucherait une plus importante
    items.sort((a, b) => a.rank - b.rank);
    const placed = [];
    for (const { it, p, w } of items) {
      const box = { l: p.x - w / 2 - 3, r: p.x + w / 2 + 3, t: p.y + 8, b: p.y + 24 };
      const clash = placed.some((q) => box.l < q.r && box.r > q.l && box.t < q.b && box.b > q.t);
      if (clash) { it.el.style.display = "none"; continue; }
      placed.push(box);
      it.el.style.display = "";
      it.el.style.transform = `translate(-50%, 0) translate(${p.x}px, ${p.y + 10}px)`;
      it.el.style.opacity = isDim(it.n) ? 0.2 : 1;
    }
  }
  requestAnimationFrame(tickLabels);

  function refreshStyles() {
    if (!graph) return;
    graph.linkColor(linkColor).linkWidth((l) => (isFocusLink(l) ? 1.6 : 0.5));
    if (mode3d) graph.nodeColor(graph.nodeColor());
  }

  function applyForces() {
    if (!graph) return;
    graph.d3Force("charge").strength(-+$("#g-repel").value);
    graph.d3Force("link").distance((l) => (nodeOf(l.target)?.type === "conversation" ? +$("#g-link").value * 0.8 : +$("#g-link").value));
    graph.d3ReheatSimulation();
  }
  $("#g-repel").oninput = applyForces;
  $("#g-link").oninput = applyForces;

  // à chaque changement de taille (rotation du téléphone, panneau replié…) le graphe se recadre
  // (seulement une fois le graphe déployé, sinon la caméra zoome sur des nœuds encore empilés)
  let refitTimer = null, settled = false;
  function sizeGraph() {
    if (!graph || !host.clientWidth) return;
    graph.width(host.clientWidth).height(host.clientHeight);
    clearTimeout(refitTimer);
    if (settled) refitTimer = setTimeout(() => graph && !view.hidden && !focusNode && graph.zoomToFit(500, fitPad()), 250);
  }
  const fitPad = () => (host.clientWidth < 700 ? 30 : 90);
  new ResizeObserver(sizeGraph).observe(host);

  // petits écrans : inspecteur et filtre repliés, ouverts à la demande
  const togglePanel = (cls) => { view.classList.toggle(cls); };
  $("#g-panel-btn").onclick = () => { view.classList.remove("filter-open"); togglePanel("panel-open"); };
  $("#g-filter-btn").onclick = () => { view.classList.remove("panel-open"); togglePanel("filter-open"); };

  // ---------------------------------------------------------------- panneaux
  function focus(n) {
    focusNode = n || null;
    refreshStyles();
    const box = $("#g-inspector");
    if (!n) {
      box.innerHTML = "Clique sur un nœud : lui et ses connexions s'allument, les détails apparaissent ici.";
      return;
    }
    const groups = {};
    for (const id of neighbors.get(n.id) || []) {
      const m = byId.get(id);
      if (m) (groups[m.type] ||= []).push(m);
    }
    box.innerHTML = `
      <div class="gi-type" style="color:${color(n)}">${esc((TYPES[n.type] || {}).label || n.type)}${n.brain ? " · " + esc(n.brain) : ""}${n.private ? " · 🔒" : ""}</div>
      <div class="gi-name">${esc(n.label)}</div>
      <div class="gi-desc">${esc(n.desc)}</div>
      ${Object.entries(groups).map(([t, list]) => `
        <div class="gi-group">${esc((TYPES[t] || {}).label || t)} (${list.length})</div>
        ${list.slice(0, 12).map((m) => `<a href="#" data-id="${esc(m.id)}">${esc(m.label)}</a>`).join("")}`).join("")}`;
    box.querySelectorAll("a[data-id]").forEach((a) => (a.onclick = (e) => { e.preventDefault(); focus(byId.get(a.dataset.id)); }));
    if (n.x !== undefined && graph) {
      if (mode3d) {
        const d = 90, r = 1 + d / Math.hypot(n.x || 1, n.y || 1, n.z || 1);
        graph.cameraPosition({ x: n.x * r, y: n.y * r, z: n.z * r }, n, 900);
      } else {
        graph.centerAt(n.x, n.y, 700);
        graph.zoom(Math.max(graph.zoom(), 2.2), 700);
      }
    }
  }

  function fillPanels() {
    const counts = {};
    data.nodes.forEach((n) => (counts[n.type] = (counts[n.type] || 0) + 1));
    $("#g-count").textContent = `${data.nodes.length} nœuds · ${data.links.length} connexions`;
    $("#g-filter").innerHTML = Object.entries(TYPES).filter(([t]) => counts[t]).map(([t, v]) => `
      <li data-type="${t}" class="${hidden.has(t) ? "off" : ""}">
        <span class="g-dot" style="background:${v.color}"></span>${v.label}<span class="g-n">${counts[t]}</span>
      </li>`).join("");
    $("#g-filter").querySelectorAll("li").forEach((li) => (li.onclick = () => {
      const t = li.dataset.type;
      hidden.has(t) ? hidden.delete(t) : hidden.add(t);
      li.classList.toggle("off");
      graph && graph.nodeVisibility(visible).linkVisibility((l) => visible(nodeOf(l.source)) && visible(nodeOf(l.target)));
    }));
    const top = data.nodes.filter((n) => ["hub", "agent", "brain"].includes(n.type)).sort((a, b) => b.degree - a.degree).slice(0, 9);
    $("#g-hubs").innerHTML = top.map((n) => `<li data-id="${esc(n.id)}"><span class="g-dot" style="background:${color(n)}"></span>${esc(n.label)}<span class="g-n">${n.degree}</span></li>`).join("");
    $("#g-hubs").querySelectorAll("li").forEach((li) => (li.onclick = () => focus(byId.get(li.dataset.id))));
  }

  $("#g-search").addEventListener("input", (e) => {
    const q = e.target.value.trim().toLowerCase();
    hits = q ? new Set(data.nodes.filter((n) => (n.label + " " + n.desc).toLowerCase().includes(q)).map((n) => n.id)) : null;
    refreshStyles();
  });
  $("#g-search").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && hits && hits.size) focus(byId.get([...hits][0]));
    if (e.key === "Escape") { e.target.value = ""; hits = null; focus(null); }
  });
  $("#g-fit").onclick = () => graph && graph.zoomToFit(600, fitPad());
  const syncButtons = () => {
    $("#g-dim").setAttribute("aria-checked", String(mode3d));
    document.querySelectorAll("[data-dim]").forEach((l) => l.classList.toggle("on", (l.dataset.dim === "3d") === mode3d));
    $("#g-rotate-wrap").hidden = !mode3d;
    $("#g-rotate").setAttribute("aria-checked", String(rotating));
    document.querySelector("[data-rot]").classList.toggle("on", rotating);
  };
  const setDim = (is3d) => {
    if (is3d === mode3d) return;
    mode3d = is3d;
    savePref("3d", mode3d);
    syncButtons();
    focusNode = null;
    render();
  };
  $("#g-dim").onclick = () => setDim(!mode3d);
  document.querySelectorAll("[data-dim]").forEach((l) => (l.onclick = () => setDim(l.dataset.dim === "3d")));
  const toggleRotate = () => { rotating = !rotating; savePref("rotate", rotating); syncButtons(); };
  $("#g-rotate").onclick = toggleRotate;
  document.querySelector("[data-rot]").onclick = toggleRotate;
  syncButtons();

  // rotation lente autour de l'axe vertical (en 3D) ; se met en pause quand tu manipules le graphe
  ["pointerdown", "wheel"].forEach((ev) => host.addEventListener(ev, () => (lastInteract = performance.now()), { passive: true }));
  function spin() {
    requestAnimationFrame(spin);
    if (!mode3d || !rotating || !graph || view.hidden || focusNode) return;
    if (performance.now() - lastInteract < 4000) return;
    const cam = graph.camera().position;
    const dist = Math.hypot(cam.x, cam.z);
    if (dist < 1) return;
    const a = Math.atan2(cam.x, cam.z) + 0.0022;
    graph.cameraPosition({ x: dist * Math.sin(a), y: cam.y, z: dist * Math.cos(a) });
  }
  requestAnimationFrame(spin);
  $("#g-refresh").onclick = () => load(true);

  async function load(force) {
    if (data && !force) return;
    try {
      const fresh = await (await fetch("/api/graph")).json();
      data = fresh;
      index();
      fillPanels();
      render();
    } catch (e) {
      host.textContent = "Impossible de charger le graphe : " + e.message;
    }
  }

  // ---------------------------------------------------------------- API publique
  window.brainGraph = {
    setDim(is3d) { setDim(!!is3d); },
    setRotation(on) { if (rotating !== !!on) toggleRotate(); },
    async focusByName(name) {
      if (!data) await load();
      const q = String(name || "").toLowerCase();
      const n = data.nodes.find((x) => x.label.toLowerCase() === q) || data.nodes.find((x) => x.label.toLowerCase().includes(q));
      if (n) focus(n);
    },
    show() { view.hidden = false; load(); setTimeout(sizeGraph, 50); },
    hide() { view.hidden = true; },
    refresh() { if (!view.hidden) load(true); else data = null; },
    pulse(id) {
      if (!data || !byId.has(id)) return;
      pulses.set(id, performance.now() + 2500);
      if (graph) {
        data.links
          .filter((l) => nodeOf(l.target)?.id === id || nodeOf(l.source)?.id === id)
          .slice(0, 3)
          .forEach((l) => graph.emitParticle(l));
        if (mode3d) { refreshStyles(); setTimeout(refreshStyles, 2600); }
      }
    },
  };
})();
