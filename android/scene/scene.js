/* The building on the home screen. Real 3D: each window is a home (or a month) and lights up when its rent is paid.
   Bundled into assets/lib/scene3d.js, see package.json. */
import {
  Scene, PerspectiveCamera, WebGLRenderer, Group, Mesh, MeshStandardMaterial, MeshBasicMaterial, SpriteMaterial, Sprite, Shape, Path, ExtrudeGeometry, ShapeGeometry, PlaneGeometry,
  BoxGeometry, CylinderGeometry, SphereGeometry, IcosahedronGeometry, TubeGeometry, CatmullRomCurve3, HemisphereLight, DirectionalLight, PointLight, CanvasTexture, Color, Vector2, Vector3,
  Raycaster, PCFShadowMap, SRGBColorSpace, AdditiveBlending, DoubleSide
} from 'three';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';

const C = {brick: '#a25a44', cap: '#c9775b', sill: '#d99c88', dark: '#12302d', slab: '#2c5652', road: '#17302f', lit: '#f0b952', low: '#ffdc92'};
const mat = (color, o) => new MeshStandardMaterial(Object.assign({color, roughness: .82, metalness: 0}, o));
const M = {};
const material = (k, make) => M[k] || (M[k] = make());
const CW = 1.42, RH = 1.78, WW = 1.04, WH = 1.36, GF = 1.95, DEPTH = 3.3, REVEAL = .3;

function arch(s, x, y, w, h) { // s is a Shape or a Path
  const r = w / 2;
  s.moveTo(x - r, y); s.lineTo(x + r, y); s.lineTo(x + r, y + h - r); s.absarc(x, y + h - r, r, 0, Math.PI, false); s.lineTo(x - r, y);
  return s;
}
function mesh(geo, m, x = 0, y = 0, z = 0, shadow = true) {
  const o = new Mesh(geo, m); o.position.set(x, y, z); o.castShadow = o.receiveShadow = shadow; return o;
}
function canvasTexture(w, h, draw) {
  const c = document.createElement('canvas'); c.width = w; c.height = h; draw(c.getContext('2d'), w, h);
  const t = new CanvasTexture(c); t.colorSpace = SRGBColorSpace; t.anisotropy = 4; return t;
}
function paneTexture(label, lit) {
  return canvasTexture(208, 272, (g, w, h) => {
    if (lit) {
      const l = g.createLinearGradient(0, 0, 0, h); l.addColorStop(0, '#eeb044'); l.addColorStop(1, '#ffe7b0'); g.fillStyle = l; g.fillRect(0, 0, w, h);
      const r = g.createRadialGradient(w / 2, h * .4, 4, w / 2, h * .4, w * .6); r.addColorStop(0, 'rgba(255,250,225,.95)'); r.addColorStop(1, 'rgba(255,240,190,0)'); g.fillStyle = r; g.fillRect(0, 0, w, h);
    } else {
      const l = g.createLinearGradient(0, 0, w, h); l.addColorStop(0, '#1d4a47'); l.addColorStop(.5, '#0f2f2d'); l.addColorStop(1, '#0a2422'); g.fillStyle = l; g.fillRect(0, 0, w, h);
      g.fillStyle = 'rgba(190,230,222,.09)'; g.beginPath(); g.moveTo(w * .1, h); g.lineTo(w * .62, 0); g.lineTo(w * .86, 0); g.lineTo(w * .34, h); g.fill();
    }
    g.fillStyle = lit ? 'rgba(120,70,20,.4)' : 'rgba(0,0,0,.4)'; g.fillRect(w / 2 - 3, 0, 6, h * .6); g.fillRect(0, h * .59, w, 7);
    if (label) {
      let z = 62; g.font = z + 'px R6'; while (g.measureText(label).width > w - 22 && z > 24) g.font = --z + 'px R6';
      g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = lit ? '#1d2a1c' : '#cfe0d9'; g.fillText(label, w / 2, h * .81);
    }
  });
}
const glowTexture = () => canvasTexture(128, 128, g => { const r = g.createRadialGradient(64, 64, 2, 64, 64, 64); r.addColorStop(0, 'rgba(255,205,110,.85)'); r.addColorStop(.4, 'rgba(255,190,90,.25)'); r.addColorStop(1, 'rgba(255,180,80,0)'); g.fillStyle = r; g.fillRect(0, 0, 128, 128); });

function tank() {
  const g = new Group(), k = material('tank', () => mat('#143a38', {roughness: .5})), b = material('band', () => mat('#3d6660', {roughness: .6}));
  g.add(mesh(new CylinderGeometry(.46, .46, .86, 28), k, 0, .92, 0), mesh(new CylinderGeometry(.17, .46, .2, 28), k, 0, 1.45, 0), mesh(new CylinderGeometry(.16, .16, .12, 20), k, 0, 1.6, 0));
  for (const y of [.68, .92, 1.16]) g.add(mesh(new CylinderGeometry(.475, .475, .055, 28), b, 0, y, 0));
  g.add(mesh(new BoxGeometry(1.1, .08, 1.1), k, 0, .46, 0));
  for (const [x, z] of [[-.45, -.45], [.45, -.45], [-.45, .45], [.45, .45]]) g.add(mesh(new BoxGeometry(.08, .46, .08), k, x, .23, z));
  return g;
}
function tree() {
  const g = new Group(), t = material('trunk', () => mat('#5b4032')), l = material('leaf', () => mat('#3f8a72', {flatShading: true})), l2 = material('leaf2', () => mat('#5aa587', {flatShading: true}));
  g.add(mesh(new CylinderGeometry(.06, .1, 1.3, 8), t, 0, .65, 0));
  for (const [x, y, z, s, m] of [[0, 1.55, 0, .78, l], [.45, 1.42, .2, .5, l2], [-.46, 1.46, .1, .52, l2]]) { const o = mesh(new IcosahedronGeometry(s, 1), m, x, y, z); o.scale.y = .5; g.add(o); }
  return g;
}
function lamp() {
  const g = new Group(), k = material('post', () => mat('#0b2422', {roughness: .5}));
  g.add(mesh(new CylinderGeometry(.045, .07, 2.3, 10), k, 0, 1.15, 0), mesh(new BoxGeometry(.5, .06, .06), k, .2, 2.28, 0));
  g.add(mesh(new SphereGeometry(.13, 16, 12), material('bulb', () => new MeshBasicMaterial({color: '#fff0c4'})), .42, 2.2, 0, false));
  const s = new Sprite(material('glow', () => new SpriteMaterial({map: glowTexture(), blending: AdditiveBlending, depthWrite: false}))); s.scale.setScalar(1.7); s.position.set(.42, 2.2, 0); g.add(s);
  return g;
}
function matatu() {
  const g = new Group(), b = material('van', () => mat('#f3f7f4', {roughness: .35})), s = material('stripe', () => mat('#e2a93f', {roughness: .4})), w = material('glass', () => mat('#1a4442', {roughness: .15, metalness: .2})), t = material('tyre', () => mat('#0a1a19'));
  g.add(mesh(new RoundedBoxGeometry(1.9, .82, .84, 4, .16), b, 0, .64, 0), mesh(new BoxGeometry(1.92, .12, .86), s, 0, .5, 0));
  g.add(mesh(new RoundedBoxGeometry(1.3, .27, .88, 3, .06), w, -.14, .82, 0, false), mesh(new RoundedBoxGeometry(.1, .3, .68, 3, .04), w, .92, .82, 0, false));
  for (const x of [-.56, .56]) for (const z of [-.36, .36]) { const o = mesh(new CylinderGeometry(.19, .19, .16, 18), t, x, .2, z); o.rotation.x = Math.PI / 2; g.add(o); }
  g.add(mesh(new SphereGeometry(.06, 10, 8), material("bulb", () => new MeshBasicMaterial({color:"#fff0c4"})), .95, .5, .26, false), mesh(new SphereGeometry(.06, 10, 8), material("bulb", () => new MeshBasicMaterial({color:"#fff0c4"})), .95, .5, -.26, false));
  return g;
}

/* One brick wall with real arched openings. Origin is bottom centre, facing +z, front surface at z = 0. */
function wall(w, h, holes) {
  const s = new Shape(); s.moveTo(-w / 2, 0); s.lineTo(w / 2, 0); s.lineTo(w / 2, h); s.lineTo(-w / 2, h); s.lineTo(-w / 2, 0);
  for (const o of holes) { const p = new Path(); if (o.square) { p.moveTo(o.x - o.w / 2, o.y); p.lineTo(o.x + o.w / 2, o.y); p.lineTo(o.x + o.w / 2, o.y + o.h); p.lineTo(o.x - o.w / 2, o.y + o.h); p.lineTo(o.x - o.w / 2, o.y); } else arch(p, o.x, o.y, o.w, o.h); s.holes.push(p); }
  return mesh(new ExtrudeGeometry(s, {depth: REVEAL, bevelEnabled: false, curveSegments: 14}), material('brick', () => mat(C.brick)), 0, 0, -REVEAL);
}

let R, scene, camera, rig, building, cloths = [], panes = [], host, canvas, light = false, raf = 0, last = 0, awake = 0, yaw = .52, yawTo = .52, vel = 0, drag = null, onPick = null, size = {w: 0, h: 0}, fit = {w: 6, h: 6}, sig = '', sun, pop = 1;
const ray = new Raycaster(), HOME = .52;

function init() {
  if (R) return true;
  canvas = document.createElement('canvas'); canvas.className = 'stage'; canvas.setAttribute('role', 'img');
  try { R = new WebGLRenderer({canvas, alpha: true, antialias: true, powerPreference: 'low-power'}); } catch (e) { return false; }
  R.outputColorSpace = SRGBColorSpace; R.shadowMap.enabled = true; R.shadowMap.type = PCFShadowMap; R.shadowMap.autoUpdate = false;
  scene = new Scene(); camera = new PerspectiveCamera(24, 1, 1, 120); rig = new Group(); scene.add(rig);
  scene.add(scene.userData.hemi = new HemisphereLight('#bfe6e4', '#b98560', 1.75));
  sun = new DirectionalLight('#ffd9a0', 2.7); sun.position.set(-9, 13, 12); sun.castShadow = true; sun.shadow.mapSize.set(1024, 1024); sun.shadow.bias = -.0006; sun.shadow.normalBias = .03;
  Object.assign(sun.shadow.camera, {left: -10, right: 10, top: 13, bottom: -5, near: 2, far: 40}); scene.add(sun);
  const rim = new DirectionalLight('#6fd0c4', 1.1); rim.position.set(9, 6, -6); scene.add(rim); scene.userData.rim = rim;
  canvas.addEventListener('pointerdown', e => { drag = {x: e.clientX, y: e.clientY, at: yawTo, moved: false, t: e.timeStamp}; wake(); });
  addEventListener('pointermove', e => { if (!drag) return; const d = e.clientX - drag.x; if (Math.abs(d) > 7) drag.moved = true; if (drag.moved) { yawTo = Math.max(-1.05, Math.min(1.05, drag.at + d * .0085)); wake(); } });
  const up = e => { if (!drag) return; const d = drag; drag = null; if (!d.moved && e.type === 'pointerup' && Math.hypot(e.clientX - d.x, e.clientY - d.y) < 8) tap(e); if (d.moved) setTimeout(() => { if (!drag) { yawTo = yawTo < -.1 ? -HOME : HOME; wake(); } }, 1400); };
  addEventListener('pointerup', up); addEventListener('pointercancel', up);
  canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); cancelAnimationFrame(raf); raf = 0; });
  canvas.addEventListener('webglcontextrestored', () => { R.shadowMap.needsUpdate = true; wake(); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) wake(); });
  return true;
}
function tap(e) {
  const b = canvas.getBoundingClientRect(); ray.setFromCamera(new Vector2((e.clientX - b.left) / b.width * 2 - 1, 1 - (e.clientY - b.top) / b.height * 2), camera);
  const hit = ray.intersectObject(building, true)[0]; if (!hit || !hit.object.userData.id) return;
  const p = panes.find(x => x.id === hit.object.userData.id); if (p) { p.press = 1; wake(); }
  if (onPick) setTimeout(() => onPick(hit.object.userData.id), 160);
}
function clear(g) { g.traverse(o => { if (o.geometry) o.geometry.dispose(); if (o.userData.own) { if (o.material.map) o.material.map.dispose(); o.material.dispose(); } }); }

function build(o) {
  if (building) { rig.remove(building); clear(building); } building = new Group(); panes = []; cloths = [];
  const cols = o.cols, rows = Math.max(2, Math.ceil(o.windows.length / cols)), W = cols * CW + .55, H = GF + rows * RH + .28, front = DEPTH / 2, g = building;
  const holes = [], slots = [];
  for (let i = 0; i < rows * cols; i++) { const x = (i % cols - (cols - 1) / 2) * CW, y = GF + (rows - 1 - Math.floor(i / cols)) * RH + .2; holes.push({x, y, w: WW, h: WH}); slots.push([x, y]); }
  const shopW = (W - 1.9) / 2, sx = .75 + shopW / 2;
  holes.push({x: 0, y: .02, w: 1.02, h: 1.5}, {x: -sx, y: .42, w: shopW - .3, h: .82, square: 1}, {x: sx, y: .42, w: shopW - .3, h: .82, square: 1});
  const f = wall(W, H, holes); f.position.z = front - REVEAL; g.add(f);
  // sides, with shuttered windows so that a light always means a paid rent
  const SW = DEPTH - REVEAL, sh = [];
  for (let r = 0; r < rows; r++) for (const x of [-.72, .72]) sh.push({x, y: GF + r * RH + .2, w: .8, h: 1.2});
  for (const d of [-1, 1]) {
    const s = wall(SW, H, sh); const q = new Group(); q.add(s); q.rotation.y = d * Math.PI / 2; q.position.set(d * W / 2, 0, -REVEAL / 2); g.add(q);
    for (const a of sh) { q.add(mesh(new PlaneGeometry(.84, 1.24), material('shut', () => mat('#1c4a46', {roughness: .7})), a.x, a.y + .6, -REVEAL + .03, false), mesh(new BoxGeometry(.94, .09, .16), material('sill', () => mat(C.sill)), a.x, a.y - .04, .03)); for (let k = 0; k < 4; k++) q.add(mesh(new BoxGeometry(.78, .035, .05), material('slat', () => mat('#2b6a63')), a.x, a.y + .14 + k * .24, -REVEAL + .06, false)); }
  }
  g.add(mesh(new BoxGeometry(W - REVEAL * 2, H - .1, DEPTH - REVEAL * 2), material('core', () => mat('#5f3225')), 0, H / 2 - .05, 0));
  g.add(mesh(new BoxGeometry(W, H, .1), material('brick', () => 0), 0, H / 2, -DEPTH / 2 + .05));
  // floor band, parapet and roof
  const cap = material('cap', () => mat(C.cap)); g.add(mesh(new BoxGeometry(W + .16, .14, DEPTH + .16), cap, 0, GF + .02, 0));
  g.add(mesh(new BoxGeometry(W + .26, .24, DEPTH + .26), cap, 0, H + .08, 0), mesh(new BoxGeometry(W - .2, .04, DEPTH - .2), material('roof', () => mat('#6d3c2e')), 0, H + .21, 0));
  for (const [w, d, x, z] of [[W + .26, .14, 0, front + .06], [W + .26, .14, 0, -front - .06], [.14, DEPTH + .26, W / 2 + .06, 0], [.14, DEPTH + .26, -W / 2 - .06, 0]]) g.add(mesh(new BoxGeometry(w, .3, d), cap, x, H + .32, z));
  // windows
  slots.forEach(([x, y], i) => {
    const d = o.windows[i] || {label: '', state: 0}, geo = new PlaneGeometry(WW + .04, WH + .04), z = front - REVEAL + .04;
    const dark = mesh(geo, new MeshBasicMaterial({map: paneTexture(d.label, false)}), x, y + WH / 2, z, false), lit = mesh(geo.clone(), new MeshBasicMaterial({map: paneTexture(d.label, true), transparent: true, opacity: 0}), x, y + WH / 2, z + .012, false);
    dark.userData = {own: 1, id: d.id}; lit.userData = {own: 1, id: d.id};
    if (d.state === 2) { lit.geometry.dispose(); const hh = (WH + .04) * .55; lit.geometry = new PlaneGeometry(WW + .04, hh); const uv = lit.geometry.attributes.uv; for (let k = 0; k < uv.count; k++) uv.setY(k, uv.getY(k) * .55); lit.position.y = y - .02 + hh / 2; }
    const glow = new Sprite(new SpriteMaterial({map: material('gt', glowTexture), blending: AdditiveBlending, depthWrite: false, transparent: true, opacity: 0})); glow.scale.set(2.5, 2.7, 1); glow.position.set(x, y + WH * .5, front + .12); glow.raycast = () => {};
    g.add(dark, lit, glow, mesh(new BoxGeometry(WW + .22, .11, .3), material('sill', () => mat(C.sill)), x, y - .05, front + .06));
    panes.push({id: d.id, dark, lit, glow, z, v: 0, to: d.state ? 1 : 0, half: d.state === 2, wait: .25 + i * .07, press: 0});
  });
  // shopfront: door, glass, awnings, sign
  const warm = material('warm', () => new MeshBasicMaterial({color: '#e8a94a'})), door = material('door', () => mat('#1f5f57', {roughness: .5}));
  g.add(mesh(new PlaneGeometry(1.06, 1.54), door, 0, .78, front - REVEAL + .05, false), mesh(new PlaneGeometry(.62, .5), warm, 0, 1.14, front - REVEAL + .07, false), mesh(new SphereGeometry(.05, 12, 8), material('knob', () => mat('#f0c56a', {metalness: .6, roughness: .3})), .34, .72, front - REVEAL + .1, false));
  g.add(mesh(new BoxGeometry(1.3, .12, .5), material('slab2', () => mat('#5d8680')), 0, .06, front + .2));
  for (const d of [-1, 1]) {
    g.add(mesh(new PlaneGeometry(shopW - .2, .9), material('shop', () => new MeshBasicMaterial({color: '#c98c42'})), d * sx, .83, front - REVEAL + .05, false));
    const aw = new Group(), n = Math.max(4, Math.round(shopW / .26)), sw = (shopW - .06) / n;
    for (let k = 0; k < n; k++) { const s = k % 2 ? material('aw1', () => mat('#f2e2c8')) : material('aw2', () => mat('#c65f45')); aw.add(mesh(new BoxGeometry(sw, .05, .62), s, (k - (n - 1) / 2) * sw, 0, .3), mesh(new CylinderGeometry(sw / 2, sw / 2, .05, 12, 1, false, 0, Math.PI), s, (k - (n - 1) / 2) * sw, -.01, .6)); }
    aw.rotation.x = .5; aw.position.set(d * sx, 1.5, front + .01); g.add(aw);
  }
  if (o.sign) {
    const t = canvasTexture(640, 104, (c, w, h) => { c.fillStyle = '#0e2b27'; c.fillRect(0, 0, w, h); c.fillStyle = '#ffdc92'; let z = 62; c.font = z + 'px X7'; while (c.measureText(o.sign).width > w - 50) c.font = --z + 'px X7'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(o.sign, w / 2, h / 2 + 3); });
    const sw = Math.min(W - .7, 3.7), s = mesh(new PlaneGeometry(sw, sw * 104 / 640), new MeshBasicMaterial({map: t}), 0, H + .78, front - .13, false); s.userData.own = 1;
    g.add(s, mesh(new BoxGeometry(sw + .1, sw * 104 / 640 + .1, .1), material('board', () => mat('#0b2422')), 0, H + .78, front - .2));
    for (const x of [-sw * .36, sw * .36]) g.add(mesh(new BoxGeometry(.07, .6, .07), material('post', () => mat('#0b2422')), x, H + .42, front - .24));
  }
  // roof: tanks and a washing line
  const a = tank(), b = tank(); a.position.set(-W / 2 + .85, H + .2, -.35); b.position.set(W / 2 - .85, H + .2, -.65); b.scale.setScalar(.9); g.add(a, b);
  const lx = Math.min(1.1, W / 2 - 1.55);
  if (lx > .5) {
    const k = material("post", () => mat("#0b2422")); for (const d of [-lx, lx]) g.add(mesh(new CylinderGeometry(.03, .03, 1.5, 8), k, d, H + .95, -.9));
    g.add(mesh(new TubeGeometry(new CatmullRomCurve3([new Vector3(-lx, H + 1.62, -.9), new Vector3(0, H + 1.47, -.9), new Vector3(lx, H + 1.62, -.9)]), 16, .014, 5), k));
    [['#e9c9a4', -.55, .42, .5], ['#c65f45', -.02, .3, .4], ['#7fb3a4', .5, .46, .36]].forEach(([c, x, w, h], i) => { const q = new Group(); q.position.set(x * lx, H + 1.5, -.9); q.add(mesh(new BoxGeometry(w * lx, h, .025), material('cloth' + i, () => mat(c, {side: DoubleSide})), 0, -h / 2, 0)); g.add(q); cloths.push(q); });
  }
  // street
  const SWD = W + 3.3, SD = DEPTH + 4.1, zc = .75;
  g.add(mesh(new RoundedBoxGeometry(SWD, .5, SD, 5, .2), material('slab', () => mat(C.slab)), 0, -.25, zc), mesh(new BoxGeometry(SWD - .02, .03, 1.5), material('road', () => mat(C.road)), 0, .012, zc + SD / 2 - 1));
  for (let x = -SWD / 2 + .55; x < SWD / 2 - .3; x += .95) g.add(mesh(new BoxGeometry(.5, .012, .07), material('dash', () => mat('#e8d9b0')), x, .034, zc + SD / 2 - 1, false));
  g.add(mesh(new BoxGeometry(SWD - .3, .06, .1), material('kerb', () => mat('#7fa39c')), 0, .03, zc + SD / 2 - 1.82));
  const t1 = tree(), t2 = tree(), l = lamp(), v = matatu(); t1.position.set(-W / 2 - .85, 0, .9); t2.position.set(W / 2 + .85, 0, -.6); t2.scale.setScalar(1.25); l.position.set(W / 2 + .55, 0, front + .75); l.rotation.y = Math.PI; v.position.set(-W / 2 + .6, .02, zc + SD / 2 - 1); g.add(t1, t2, l, v);
  const p = new PointLight('#ffc36a', 9, 7, 1.8); p.position.set(0, 1.3, front + 1.4); g.add(p); scene.userData.door = p;
  rig.add(g); fit = {w: SWD, h: H + 1.9, d: SD}; R.shadowMap.needsUpdate = true;
}
function daylight(d) {
  const L = scene.userData; L.hemi.color.set(d ? '#ffffff' : '#bfe6e4'); L.hemi.groundColor.set(d ? '#e6c9a6' : '#b98560'); L.hemi.intensity = d ? 2.5 : 1.75;
  sun.color.set(d ? '#fff4dc' : '#ffd9a0'); sun.intensity = d ? 3.1 : 2.7; L.rim.intensity = d ? .3 : 1.1;
  for (const [k, n, y] of [['slab', C.slab, '#a9c7a4'], ['road', C.road, '#5d7177'], ['kerb', '#7fa39c', '#f4f3e6'], ['leaf', '#3f8a72', '#4fa873'], ['leaf2', '#5aa587', '#79c78f'], ['tank', '#143a38', '#2c5b58'], ['band', '#3d6660', '#6fa39a'], ['slab2', '#5d8680', '#e6e3d2']]) if (M[k]) M[k].color.set(d ? y : n);
  if (M.glow) M.glow.opacity = d ? 0 : 1; if (L.door) L.door.intensity = d ? 0 : 9;
}
function frameUp() {
  const w = host.clientWidth, h = host.clientHeight; if (!w || !h) return false;
  if (w !== size.w || h !== size.h) { size = {w, h}; R.setPixelRatio(Math.min(devicePixelRatio || 1, light ? 1.25 : 2)); R.setSize(w, h, false); camera.aspect = w / h; }
  const t = Math.tan(camera.fov * Math.PI / 360), need = Math.max((fit.h + 1.1) / 2 / t, (fit.w * .87 + fit.d * .38) / 2 / t / camera.aspect), d = need + 3.6;
  camera.position.set(0, fit.h * .5 + d * .235, d * .972); camera.lookAt(0, fit.h * .5 - .42, 0); camera.updateProjectionMatrix(); return true;
}
function wake() { awake = performance.now() + (light ? 900 : 7000); if (!raf && host) { last = performance.now(); raf = requestAnimationFrame(tick); } }
function tick(now) {
  raf = 0; if (!host || !host.isConnected || document.hidden) return;
  const dt = Math.min(.05, (now - last) / 1000); last = now;
  if (!frameUp()) return;
  const dim = scene.userData.hemi.intensity > 2 ? .45 : 1, calm = light ? 0 : Math.max(0, Math.min(1, (awake - now) / 1500));
  vel += ((yawTo - yaw) * 60 - vel * 12) * dt; yaw += vel * dt;
  pop += (1 - pop) * Math.min(1, dt * 5); if (light) pop = 1;
  rig.rotation.y = yaw + Math.sin(now / 1900) * .055 * calm; rig.scale.setScalar(.82 + .18 * pop); rig.position.y = (1 - pop) * -1.6;
  cloths.forEach((c, i) => { c.rotation.x = Math.sin(now / 520 + i * 1.3) * .2 * calm; });
  for (const p of panes) {
    if (p.wait > 0) p.wait -= dt; else p.v += (p.to - p.v) * Math.min(1, dt * 7);
    if (light) p.v = p.to;
    const e = p.v, fl = p.to && p.v > .05 && p.v < .7 ? .75 + .25 * Math.sin(now / 28) : 1; p.lit.material.opacity = e * fl; p.lit.visible = e > .01; p.glow.material.opacity = e * fl * (p.half ? .3 : .5) * dim; p.glow.visible = e > .01;
    p.press *= Math.pow(.002, dt); p.dark.position.z = p.z - p.press * .02; p.glow.material.opacity += p.press * .5;
  }
  R.render(scene, camera);
  if (now < awake || drag) raf = requestAnimationFrame(tick);
}
window.Street = {
  mount(el, o) { // false when the phone has no WebGL; the app then shows flat windows
    if (!init()) return false;
    light = !!o.light; onPick = o.pick; host = el; el.prepend(canvas); canvas.setAttribute('aria-label', o.say || ''); size = {w: 0, h: 0};
    const s = JSON.stringify([o.cols, o.windows, o.sign]); if (s !== sig) { const grown = !sig || JSON.parse(sig)[0] !== o.cols || JSON.parse(sig)[1].length !== o.windows.length; const was = Object.fromEntries(panes.map(p => [p.id, p.v])); sig = s; build(o); if (grown) pop = 0; else panes.forEach(p => { if (was[p.id] != null) p.v = p.half ? 0 : was[p.id]; p.wait *= .5; }); }
    daylight(!!o.day); wake(); return true;
  },
  leave() { host = null; cancelAnimationFrame(raf); raf = 0; },
  wake
};
