// Réacteur J.A.R.V.I.S. en 3D (three.js) : anneaux HUD inclinés, noyau lumineux,
// orbite de particules. Réagit à l'état (veille / écoute / analyse / réponse) et au niveau sonore.
import * as THREE from "/static/vendor/three.module.min.js";

const host = document.getElementById("holo");
const GOLD = new THREE.Color("#f2c14e");
const COLORS = { normal: new THREE.Color("#4fd8ff"), private: new THREE.Color("#ff4d4d") };

function glowTexture() {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d");
  const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  grd.addColorStop(0, "rgba(255,255,255,1)");
  grd.addColorStop(0.25, "rgba(255,255,255,.55)");
  grd.addColorStop(1, "rgba(255,255,255,0)");
  g.fillStyle = grd;
  g.fillRect(0, 0, 128, 128);
  return new THREE.CanvasTexture(c);
}

function textTexture() {
  const c = document.createElement("canvas");
  c.width = 1024; c.height = 160;
  const draw = () => {
    const g = c.getContext("2d");
    g.clearRect(0, 0, c.width, c.height);
    g.font = "900 76px Orbitron, 'Segoe UI', sans-serif";
    g.textAlign = "center"; g.textBaseline = "middle";
    g.shadowColor = "#4fd8ff"; g.shadowBlur = 24;
    g.fillStyle = "#e9fbff";
    g.fillText("J.A.R.V.I.S.", 512, 84);
    tex.needsUpdate = true;
  };
  const tex = new THREE.CanvasTexture(c);
  draw();
  document.fonts?.ready.then(draw);
  return tex;
}

function init() {
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  renderer.setPixelRatio(Math.min(2, devicePixelRatio || 1));
  renderer.domElement.className = "holo3d-canvas";
  host.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(38, 1, 0.1, 100);
  camera.position.set(0, 0, 7.4);
  const root = new THREE.Group();
  scene.add(root);
  const add = (o) => (root.add(o), o);
  const additive = { transparent: true, blending: THREE.AdditiveBlending, depthWrite: false };

  // --- noyau
  const coreMat = new THREE.MeshBasicMaterial({ color: COLORS.normal, ...additive, opacity: 0.95 });
  const core = add(new THREE.Mesh(new THREE.SphereGeometry(0.42, 32, 32), coreMat));
  const glowMat = new THREE.SpriteMaterial({ map: glowTexture(), color: COLORS.normal, ...additive, opacity: 0.9 });
  const glow = add(new THREE.Sprite(glowMat));
  glow.scale.set(2.6, 2.6, 1);
  const wireMat = new THREE.LineBasicMaterial({ color: COLORS.normal, ...additive, opacity: 0.45 });
  const wire = add(new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.IcosahedronGeometry(0.78, 1)), wireMat));

  // --- anneaux (arcs HUD) : [rayon, épaisseur, arc, couleur, inclinaison x, y, vitesse]
  const accentMats = [coreMat, glowMat, wireMat];
  const rings = [
    [1.18, 0.022, Math.PI * 2, "gold", 0.0, 0.0, 0.25],
    [1.38, 0.016, Math.PI * 1.35, "accent", 1.15, 0.35, -0.6],
    [1.52, 0.012, Math.PI * 0.9, "accent", -0.9, 0.6, 0.9],
    [1.7, 0.03, Math.PI * 0.5, "gold", 0.45, -1.1, -0.45],
    [1.95, 0.008, Math.PI * 2, "accent", 1.45, 0.1, 0.18],
  ].map(([r, t, arc, col, rx, ry, speed]) => {
    const mat = new THREE.MeshBasicMaterial({ color: col === "gold" ? GOLD : COLORS.normal, ...additive, opacity: col === "gold" ? 0.85 : 0.7 });
    if (col !== "gold") accentMats.push(mat);
    const pivot = add(new THREE.Group());
    pivot.rotation.set(rx, ry, 0);
    const mesh = new THREE.Mesh(new THREE.TorusGeometry(r, t, 6, 160, arc), mat);
    pivot.add(mesh);
    return { mesh, speed };
  });

  // --- graduations
  const ticks = [];
  for (let i = 0; i < 144; i++) {
    const a = (i / 144) * Math.PI * 2, r1 = 2.15, r2 = i % 6 === 0 ? 2.32 : 2.22;
    ticks.push(Math.cos(a) * r1, Math.sin(a) * r1, 0, Math.cos(a) * r2, Math.sin(a) * r2, 0);
  }
  const tickGeo = new THREE.BufferGeometry();
  tickGeo.setAttribute("position", new THREE.Float32BufferAttribute(ticks, 3));
  const tickMat = new THREE.LineBasicMaterial({ color: COLORS.normal, ...additive, opacity: 0.55 });
  accentMats.push(tickMat);
  const tickRing = add(new THREE.LineSegments(tickGeo, tickMat));

  // --- particules en orbite
  const N = 420, pos = new Float32Array(N * 3);
  for (let i = 0; i < N; i++) {
    const r = 1.1 + Math.random() * 1.5, th = Math.random() * Math.PI * 2, ph = (Math.random() - 0.5) * 0.9;
    pos.set([Math.cos(th) * r, Math.sin(ph) * r * 0.5, Math.sin(th) * r], i * 3);
  }
  const pGeo = new THREE.BufferGeometry();
  pGeo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  const pMat = new THREE.PointsMaterial({ color: COLORS.normal, size: 0.03, ...additive, opacity: 0.8 });
  accentMats.push(pMat);
  const particles = add(new THREE.Points(pGeo, pMat));
  particles.rotation.x = 0.35;

  // --- texte
  const label = new THREE.Sprite(new THREE.SpriteMaterial({ map: textTexture(), transparent: true, depthWrite: false, depthTest: false }));
  label.scale.set(2.5, 0.39, 1);
  label.position.set(0, 0, 1.4);
  label.renderOrder = 10; // toujours par-dessus la lueur du noyau
  add(label);

  // --- état
  let state = "idle", level = 0, smooth = 0, target = new THREE.Vector2(), privateMode = false;
  const SPEED = { idle: 1, listening: 1.6, thinking: 4.5, speaking: 2 };
  host.addEventListener("pointermove", (e) => {
    const b = host.getBoundingClientRect();
    target.set(((e.clientX - b.left) / b.width - 0.5) * 0.8, ((e.clientY - b.top) / b.height - 0.5) * 0.8);
  });
  host.addEventListener("pointerleave", () => target.set(0, 0));
  addEventListener("pointermove", (e) => {
    if (host.matches(":hover")) return;
    target.set((e.clientX / innerWidth - 0.5) * 0.35, (e.clientY / innerHeight - 0.5) * 0.35);
  });

  function resize() {
    const w = host.clientWidth, h = host.clientHeight;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
  }
  new ResizeObserver(resize).observe(host);
  resize();

  const t0 = performance.now();
  let last = t0;
  function frame(now = performance.now()) {
    requestAnimationFrame(frame);
    if (document.hidden) { last = now; return; }
    const dt = Math.min(0.05, (now - last) / 1000), t = (now - t0) / 1000, sp = SPEED[state] || 1;
    last = now;
    smooth += (level - smooth) * 0.25;
    root.rotation.y += (target.x - root.rotation.y) * 0.04;
    root.rotation.x += (target.y - root.rotation.x) * 0.04;
    rings.forEach((r) => (r.mesh.rotation.z += r.speed * dt * sp));
    tickRing.rotation.z -= 0.05 * dt * sp;
    particles.rotation.y += 0.12 * dt * sp;
    wire.rotation.x += 0.2 * dt * sp;
    wire.rotation.y += 0.3 * dt * sp;
    const beat = state === "speaking" || state === "listening" ? smooth * 1.4 : 0;
    const breathe = state === "idle" ? Math.sin(t * 1.6) * 0.05 : state === "thinking" ? Math.sin(t * 9) * 0.06 : 0;
    const s = 1 + beat + breathe;
    core.scale.setScalar(s);
    glow.scale.setScalar(2.6 * (1 + beat * 1.2 + breathe));
    glowMat.opacity = 0.75 + Math.min(0.25, beat);
    coreMat.opacity = 0.85 + (Math.random() < 0.015 ? -0.4 : 0); // léger scintillement holographique
    renderer.render(scene, camera);
  }
  frame();

  host.classList.add("has3d");
  window.holo3d = {
    setState(s) { state = s; },
    setLevel(v) { level = Math.max(0, Math.min(1, v)); },
    setPrivate(on) {
      if (on === privateMode) return;
      privateMode = on;
      const c = on ? COLORS.private : COLORS.normal;
      accentMats.forEach((m) => m.color.copy(c));
    },
  };
  window.dispatchEvent(new Event("holo3d-ready"));
}

try {
  init();
} catch (e) {
  console.warn("Réacteur 3D indisponible (WebGL ?) — affichage 2D conservé.", e);
}
