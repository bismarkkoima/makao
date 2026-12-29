(function () {
'use strict';
const {MONTHS, FIELDS, DEFAULT_ROWS, esc, num, money} = Receipt;
const $ = (s, el) => (el || document).querySelector(s), $$ = (s, el) => [...(el || document).querySelectorAll(s)];
const N = window.Native || null;
const pad = (n, l) => String(n).padStart(l, '0');
const today = () => { const d = new Date(); return d.getFullYear() + '-' + pad(d.getMonth() + 1, 2) + '-' + pad(d.getDate(), 2); };
const clone = o => JSON.parse(JSON.stringify(o));
const uid = () => Date.now().toString(36) + Math.random().toString(36).slice(2, 7);
const I = {
  back: '<path d="M15 5l-7 7 7 7"/>', next: '<path d="M9 5l7 7-7 7"/>', plus: '<path d="M12 5v14M5 12h14"/>', x: '<path d="M6 6l12 12M18 6L6 18"/>',
  more: '<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>', down: '<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>'
};
const icon = k => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${I[k]}</svg>`;
const MARK = '<svg class="mark" viewBox="0 0 36 48" aria-hidden="true"><path fill="#fff" d="M0 48V18A18 18 0 0 1 18 0v48z"/><path fill="#cf9f4e" d="M18 0a18 18 0 0 1 18 18v30H18z"/></svg>';

/* ---------- data, kept only on this phone ---------- */
const BLANK = {v: 1, receipts: [], tenants: [], draft: null, settings: {
  brand: 'Makao', currency: 'KES', unit: 'shillings', prefix: 'RCPT-', next: 1, digits: 6, rentNote: 'flat', by: '', footer: '', logo: '', logoW: 54,
  method: 'M-Pesa', rows: DEFAULT_ROWS, page: 'receipt', light: false, theme: 'auto', look: 'dusk', pin: '', salt: ''}};
let db;
function normal(o) {
  if (!o || typeof o !== 'object' || !Array.isArray(o.receipts)) throw new Error('That file is not a Makao backup');
  const d = Object.assign(clone(BLANK), o); d.settings = Object.assign(clone(BLANK.settings), o.settings || {});
  if (!Array.isArray(d.tenants)) d.tenants = [];
  if (!Array.isArray(d.settings.rows)) d.settings.rows = clone(DEFAULT_ROWS);
  if (!/^data:image\/(png|jpeg);base64,[A-Za-z0-9+/=]+$/.test(d.settings.logo)) d.settings.logo = '';
  d.receipts = d.receipts.filter(r => r && r.id && Array.isArray(r.rows));
  return d;
}
let damaged = false;
function load() {
  let raw = ''; try { raw = N ? N.load() : localStorage.getItem('makao') || ''; } catch (e) {}
  if (!raw) return clone(BLANK);
  try { return normal(JSON.parse(raw)); } catch (e) { damaged = true; return clone(BLANK); }
}
function save() {
  const s = JSON.stringify(db);
  let ok = true; try { ok = N ? N.store(s) : (localStorage.setItem('makao', s), true); } catch (e) { ok = false; }
  if (!ok) toast('Could not save. Free some space on this phone, then try again.');
  return ok;
}
let st; const saveSoon = () => { clearTimeout(st); st = setTimeout(save, 400); };

/* ---------- small helpers ---------- */
let tt;
function toast(m) { const t = $('#toast'); t.textContent = m; t.classList.add('on'); clearTimeout(tt); tt = setTimeout(() => t.classList.remove('on'), 3800); }
function sheet(title, text, buttons) {
  const s = $('#sheet');
  s.innerHTML = `<div class="glass" role="dialog" aria-modal="true" aria-label="${esc(title)}"><h2>${esc(title)}</h2>${text ? `<p>${esc(text)}</p>` : ''}<div class="stack">${buttons.map((b, i) => `<button class="btn wide ${b.gold ? 'gold' : 'glass'}" data-i="${i}">${esc(b.t)}</button>`).join('')}</div></div>`;
  s.hidden = false; $('button', s).focus();
  s.onclick = e => { const b = e.target.closest('[data-i]'); if (b) { s.hidden = true; const f = buttons[b.dataset.i].f; if (f) f(); } else if (e.target === s) s.hidden = true; };
}
const waits = {}; let wid = 0;
window.nativeDone = (id, ok, msg) => { const w = waits[id]; delete waits[id]; if (w) ok ? w[0](msg) : w[1](new Error(msg)); };
function native(fn, ...a) {
  return new Promise((ok, no) => {
    if (N) { const id = ++wid; waits[id] = [ok, no]; N[fn](id, ...a); return; }
    const [name, mime, b64] = a, l = document.createElement('a'); // browser preview
    l.href = `data:${mime};base64,${b64}`; l.download = name; l.click(); ok('Downloaded ' + name);
  });
}
const utf8 = s => { let o = ''; new TextEncoder().encode(s).forEach(b => { o += String.fromCharCode(b); }); return btoa(o); };

/* ---------- glass that bends what is behind it ---------- */
function lens(el) {
  if (!el || el.hidden) return;
  const w = Math.round(el.offsetWidth), h = Math.round(el.offsetHeight), key = 'lens' + w + 'x' + h;
  if (db.settings.light) { el.style.backdropFilter = 'none'; el.classList.remove('rf'); el.style.backgroundColor = 'var(--solid)'; return; }
  el.style.backgroundColor = ''; el.classList.add('rf');
  if (!w || !h) return;
  if (!document.getElementById(key)) {
    const c = document.createElement('canvas'); c.width = w; c.height = h;
    const g = c.getContext('2d'), d = g.createImageData(w, h), r = h / 2, edge = 17;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      const cx = Math.max(r, Math.min(w - r, x + .5)), dx = x + .5 - cx, dy = y + .5 - r, len = Math.hypot(dx, dy) || 1;
      const inside = Math.max(0, r - len), t = inside < edge ? Math.pow(1 - inside / edge, 2) : 0, i = (y * w + x) * 4;
      d.data[i] = 128 - dx / len * t * 127; d.data[i + 1] = 128 - dy / len * t * 127; d.data[i + 2] = 128; d.data[i + 3] = 255;
    }
    g.putImageData(d, 0, 0);
    $('#lenses').innerHTML += `<filter id="${key}" x="0" y="0" width="${w}" height="${h}" filterUnits="userSpaceOnUse" primitiveUnits="userSpaceOnUse" color-interpolation-filters="sRGB"><feGaussianBlur in="SourceGraphic" stdDeviation="3.500" result="b"/><feImage href="${c.toDataURL()}" x="0" y="0" width="${w}" height="${h}" result="m" preserveAspectRatio="none"/><feDisplacementMap in="b" in2="m" scale="44" xChannelSelector="R" yChannelSelector="G"/></filter>`;
  }
  el.style.backdropFilter = `url(#${key}) saturate(1.6)`;
}

/* ---------- light and dark ---------- */
let phoneDark = true;
try { phoneDark = N && N.night ? N.night() : matchMedia('(prefers-color-scheme:dark)').matches; } catch (e) {}
const isDay = () => db.settings.theme === 'day' || (db.settings.theme !== 'night' && !phoneDark);
function paint() { const d = isDay(); document.documentElement.classList.toggle('day', d); try { if (N && N.bars) N.bars(d); } catch (e) {} }
window.onNight = v => { phoneDark = v; const was = document.documentElement.classList.contains('day'); paint(); if (was !== isDay()) { bars(); street(); const b = $('[data-act=theme]'); if (b) b.outerHTML = themeButton(); } };
if (!N) matchMedia('(prefers-color-scheme:dark)').addEventListener('change', e => onNight(e.matches));
const themeButton = () => `<button class="round glass" data-act="theme" aria-label="Switch to ${isDay() ? 'dark' : 'light'} mode"><svg class="i" viewBox="0 0 24 24" aria-hidden="true">${isDay() ? '<path d="M20 14.500A8.500 8.500 0 0 1 9.500 4a8.500 8.500 0 1 0 10.500 10.500z"/>' : '<circle cx="12" cy="12" r="4.200"/><path d="M12 2.500v2M12 19.500v2M2.500 12h2M19.500 12h2M5.300 5.300l1.400 1.400M17.300 17.300l1.400 1.400M18.700 5.300l-1.400 1.400M6.700 17.300l-1.400 1.400"/>'}</svg></button>`;

/* ---------- screens ---------- */
const view = $('#view'), nav = $('#nav'), actions = $('#actions');
const S = {screen: 'home', mode: 'month', y: new Date().getFullYear(), m: new Date().getMonth(), q: '', id: null};
let ed = null; // {r, isNew, base}
const TABS = ['home', 'tenants', 'settings'];
function go(screen, extra) { S.born = false; base = null; Object.assign(S, {screen}, extra); draw(); scrollTo(0, 0); view.classList.remove('land'); void view.offsetWidth; view.classList.add('land'); }
function bars() {
  const tab = TABS.indexOf(S.screen); nav.hidden = $('#orb').hidden = tab < 0; document.body.classList.toggle('lite', !!db.settings.light); actions.hidden = S.screen !== 'edit' && S.screen !== 'tenant' && S.screen !== 'show';
  if (tab >= 0) { $('.lens').style.setProperty('--at', tab); $$('button', nav).forEach((b, i) => i === tab ? b.setAttribute('aria-current', 'page') : b.removeAttribute('aria-current')); lens(nav); }
  actions.className = 'bar' + (S.screen === 'show' ? ' duo' : '');
  if (S.screen === 'edit') actions.innerHTML = '<button class="gold" data-act="save">Save and view receipt</button>';
  if (S.screen === 'tenant') actions.innerHTML = '<button class="gold" data-act="saveTenant">Save tenant</button>';
  if (S.screen === 'show') actions.innerHTML = '<button data-act="edit">Edit</button><button class="gold" data-act="print">Print</button>';
  lens(actions);
}
function draw() { view.innerHTML = ({home, tenants, settings, edit, tenant, show})[S.screen](); bars(); street(); if (S.screen === 'edit') live(); }
const seg = (name, opts, val) => `<div class="seg" role="group" data-seg="${name}" style="--n:${opts.length};--at:${Math.max(0, opts.findIndex(o => o[0] === val))}"><i></i>${opts.map(o => `<button type="button" data-act="seg" data-v="${o[0]}" aria-pressed="${o[0] === val}">${o[1]}</button>`).join('')}</div>`;
const headBar = (title, right) => `<header class="top"><button class="round glass" data-act="back" aria-label="Back">${icon('back')}</button><h1>${esc(title)}</h1>${right || ''}</header>`;

const paidIn = (r, y, m) => { const p = /^(\d{4})-(\d\d)/.exec(r.date || ''); return p && +p[1] === y && (m == null || +p[2] - 1 === m); };
const sum = l => l.reduce((a, r) => a + num(r.amount), 0);
function shown() {
  const q = S.q.trim().toLowerCase();
  let l = q ? db.receipts.filter(r => [r.tenant, r.phone, r.house, r.property, r.number, r.code].join(' ').toLowerCase().includes(q))
    : db.receipts.filter(r => paidIn(r, S.y, S.mode === 'month' ? S.m : null));
  return l.sort((a, b) => (b.date + b.time + b.id).localeCompare(a.date + a.time + a.id));
}
function listHTML() {
  const l = shown(), s = db.settings;
  if (l.length) return `<div class="glass list">${l.map(r => `<button class="row" data-act="open" data-id="${r.id}"><i class="pane ${num(r.amount) < Receipt.due(r) ? 'part' : ''}"></i><span><b>${esc(r.tenant || 'No name')}</b><small>${esc([r.house && 'House ' + r.house, r.property].filter(Boolean).join(', ') || r.number)}</small></span><b>${money(num(r.amount))}<small>${esc(Receipt.periodLabel(+r.year, +r.month, Receipt.span(r)))}</small></b></button>`).join('')}</div>`;
  if (S.q) return '<div class="glass empty"><h2>No receipt matches that</h2><p>Try a name, house number, phone or M-Pesa code.</p></div>';
  return `<div class="glass empty"><h2>${db.receipts.length ? 'Nothing received in ' + (S.mode === 'month' ? MONTHS[S.m] + ' ' + S.y : S.y) : 'Write your first receipt'}</h2><p>${db.receipts.length ? 'Receipts show here by the date they were paid.' : 'Fill in the tenant and the rent. Everything stays on this phone.'}</p><button class="btn gold" data-act="new">New receipt</button></div>`;
}
function home() {
  const W = windowsNow(), yr = S.mode === 'year', l = db.receipts.filter(r => paidIn(r, S.y, yr ? null : S.m)), a = money(sum(l)), owe = l.reduce((t, r) => t + Receipt.arrears(r), 0);
  return `<header class="top">${MARK}<h1>${esc(db.settings.brand || 'Receipts')}</h1>${themeButton()}</header>
  <p class="lead">${yr ? S.y : MONTHS[S.m] + ' ' + S.y} rent received</p>
  <p class="big" style="font-size:${Math.min(62, Math.floor(440 / Math.max(6, a.length)))}px"><i>${esc(db.settings.currency)}</i>${flip(a)}</p>
  <div id="stage">${W.map(w => `<button class="sr" data-act="win" data-id="${w.id}">${esc(saying(w))}</button>`).join('')}</div>
  <div class="glass hero">${seg('mode', [['month', 'Monthly'], ['year', 'Yearly']], S.mode)}
  <div class="step"><button data-act="step" data-d="-1" aria-label="Earlier">${icon('back')}</button><b>${yr ? S.y : MONTHS[S.m] + ' ' + S.y}</b><button data-act="step" data-d="1" aria-label="Later">${icon('next')}</button></div>
  <dl class="facts"><div><dt>${yr ? 'Months paid' : 'Homes paid'}</dt><dd>${W.filter(w => w.state === 1).length}<small> of ${W.length}</small></dd></div><div><dt>Receipts</dt><dd>${l.length}</dd></div><div><dt>Arrears</dt><dd${owe >= 100000 ? ' style="font-size:16px"' : ''}>${owe ? money(Math.round(owe)) : 'Nil'}</dd></div></dl></div>
  <div class="find"><input class="in" id="q" type="search" placeholder="Search all receipts" aria-label="Search all receipts" value="${esc(S.q)}">${l.length ? `<button class="round glass" data-act="csv" aria-label="Save this list as a spreadsheet">${icon('down')}</button>` : ''}</div>
  <div id="list">${listHTML()}</div>`;
}
function tenants() {
  const l = db.tenants.slice().sort(byHouse), d = new Date(), y = d.getFullYear(), m = d.getMonth();
  return `<header class="top"><h1>Tenants</h1><button class="round glass" data-act="newTenant" aria-label="Add a tenant">${icon('plus')}</button></header>` + (l.length
    ? `<p class="lead" style="margin:-8px 0 16px">An open door has paid for ${MONTHS[m]}</p><div class="doors">${l.map(t => { const p = paidFor(t, y, m).s; return `<button class="glass home" data-act="tenant" data-id="${t.id}">${door(t.house || '', p)}<b>${esc(t.tenant)}</b><small>${esc(t.property || '')}</small><span class="tag s${p}">${p === 1 ? 'Paid' : p ? 'Part paid' : 'Not paid'}</span></button>`; }).join('')}</div>`
    : '<div class="glass empty">' + door('', 0, 'lg') + '<h2>No tenants saved</h2><p>Save a tenant once, then their receipts fill themselves in. Anyone you write a receipt for is saved here too.</p><button class="btn gold" data-act="newTenant">Add a tenant</button></div>');
}

/* ---------- 3D pieces ---------- */
const TOK = {rent: ['gold', '<path d="M4 8h16v10H4zM4 11h16M8 15h3"/>'], home: ['brick', '<path d="M5 21V10a7 7 0 0 1 14 0v11zM10 21v-6h4v6"/>'], pay: ['teal', '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6"/>'],
  lines: ['cream', '<path d="M5 6h14M5 12h14M5 18h9"/>'], text: ['teal', '<path d="M5 19l1-4L16 5l3 3L9 18zM14 7l3 3"/>'], eye: ['gold', '<path d="M3 12s3.500-6 9-6 9 6 9 6-3.500 6-9 6-9-6-9-6z"/><circle cx="12" cy="12" r="2.500"/>'],
  shop: ['brick', '<path d="M4 9l1-4h14l1 4M5 9v11h14V9M4 9h16M10 20v-6h4v6"/>'], safe: ['teal', '<path d="M12 3l7 3v6c0 5-3.500 8-7 9-3.500-1-7-4-7-9V6zM9 12l2 2 4-4"/>'], glass: ['cream', '<path d="M12 3l1.800 5.200L19 10l-5.200 1.800L12 17l-1.800-5.200L5 10l5.200-1.800zM19 16v4M17 18h4"/>']};
const tok = k => `<i class="tok ${TOK[k][0]}"><svg viewBox="0 0 24 24">${TOK[k][1]}</svg></i>`;
const h2 = (k, t) => `<h2 class="hd">${tok(k)}${t}</h2>`;
const flip = s => `<span class="flip" aria-hidden="true">${[...s].map((c, i) => `<b style="--i:${i}">${c}</b>`).join('')}</span><span class="sr">${s}</span>`;
const door = (n, st, x) => `<i class="door s${st} ${x || ''}"><i class="room"></i><i class="leaf"><em>${esc(n)}</em><u></u></i></i>`;
/* Did this tenant pay for that month? 1 yes, 2 in part, 0 no */
const theirs = (r, t) => (r.tenant || '').toLowerCase() === t.tenant.toLowerCase() && (r.house || '') === (t.house || '');
function paidFor(t, y, m) {
  let best = 0, id = null;
  for (const r of db.receipts) {
    if (!theirs(r, t)) continue;
    const i = y * 12 + m - (+r.year * 12 + +r.month); if (i < 0 || i >= Receipt.span(r)) continue;
    const s = r.cycle === 'yearly' ? Receipt.monthStates(r)[i] : num(r.amount) < Receipt.due(r) ? 2 : 1;
    if (s === 1) return {s, id: r.id}; if (s) { best = s; id = r.id; }
  }
  return {s: best, id};
}
const byHouse = (a, b) => (a.property || '').localeCompare(b.property || '') || (a.house || '').localeCompare(b.house || '', undefined, {numeric: true}) || a.tenant.localeCompare(b.tenant);
function windowsNow() {
  if (S.mode === 'year') return MONTHS.map((m, i) => ({id: 'm' + i, label: m.slice(0, 3), state: db.receipts.some(r => paidIn(r, S.y, i)) ? 1 : 0, say: m}));
  return db.tenants.slice().sort(byHouse).slice(0, 30).map(t => { const p = paidFor(t, S.y, S.m); return {id: t.id, label: t.house || t.tenant.replace(/^(mrs?|ms|miss|dr)\.?\s+/i, '').split(' ')[0], state: p.s, say: t.tenant}; });
}
const saying = w => `${w.say}, ${w.state === 1 ? 'paid' : w.state ? 'part paid' : 'not paid'}`;
function pickWindow(id) {
  if (S.screen !== 'home') return;
  if (S.mode === 'year') return act.month({dataset: {m: id.slice(1)}});
  const t = db.tenants.find(x => x.id === id); if (!t) return;
  const p = paidFor(t, S.y, S.m); if (p.id) return go('show', {id: p.id});
  newReceipt(t); if (ed.r.cycle === 'monthly') { ed.r.year = S.y; ed.r.month = S.m; ed.base = JSON.stringify(ed.r); draw(); }
}
function street() {
  const el = $('#stage'); if (!el) return Street.leave();
  const w = windowsNow(), n = w.length, cols = S.mode === 'year' ? 6 : n <= 6 ? 3 : n <= 12 ? 4 : n <= 20 ? 5 : 6;
  const names = [...new Set(db.tenants.map(t => t.property).filter(Boolean))];
  const ok = Street.mount(el, {cols, windows: w.map(({id, label, state}) => ({id, label, state})), sign: names.length === 1 && names[0].length < 22 ? names[0] : db.settings.brand, light: db.settings.light, day: isDay(), pick: pickWindow, say: 'A building with a lit window for each rent paid'});
  if (!ok) { el.className = 'glass flat'; el.innerHTML = `<div class="windows" style="margin:0">${w.map(x => `<button class="${x.state ? 'lit' : ''}" data-act="win" data-id="${x.id}">${esc(x.label)}</button>`).join('') || '<p class="sub">Save a tenant to see their window here.</p>'}</div>`; }
}
/* The receipt leans with your finger, or with the phone if it has a motion sensor */
let lean = null, base = null;
function setLean(x, y) { const t = $('.tilt'); if (!t) return; t.style.setProperty('--rx', (-y * 7).toFixed(2) + 'deg'); t.style.setProperty('--ry', (x * 11).toFixed(2) + 'deg'); t.style.setProperty('--gx', (50 + x * 60).toFixed(1) + '%'); t.style.setProperty('--on', Math.min(1, Math.hypot(x, y) * 1.4).toFixed(2)); }
document.addEventListener('pointerdown', e => { const t = e.target.closest('.tilt'); if (t && !db.settings.light) lean = t; });
document.addEventListener('pointermove', e => { if (!lean) return; const b = lean.getBoundingClientRect(); setLean(Math.max(-1, Math.min(1, (e.clientX - b.left) / b.width * 2 - 1)), Math.max(-1, Math.min(1, (e.clientY - b.top) / Math.min(b.height, innerHeight) * 2 - 1))); });
['pointerup', 'pointercancel'].forEach(n => document.addEventListener(n, () => { if (lean) { lean = null; setLean(0, 0); } }));
addEventListener('deviceorientation', e => {
  if (e.gamma == null || lean || S.screen !== 'show' || db.settings.light) return;
  if (!base) base = {g: e.gamma, b: e.beta}; base.g += (e.gamma - base.g) * .01; base.b += (e.beta - base.b) * .01;
  const c = v => Math.max(-1, Math.min(1, v / 26)); setLean(c(e.gamma - base.g), c(e.beta - base.b) * .5);
});

/* form fields; data-k is a path into the object being edited */
const get = (o, k) => k.split('.').reduce((a, p) => a == null ? a : a[p], o);
function set(o, k, v) { const p = k.split('.'), l = p.pop(); p.reduce((a, q) => a[q] == null || typeof a[q] !== 'object' ? (a[q] = {}) : a[q], o)[l] = v; }
const target = () => S.screen === 'settings' ? db.settings : S.screen === 'tenant' ? S.t : ed && ed.r;
const f = (o, k, label, x = {}) => `<label class="f"><span>${label}</span><input class="in ${x.cls || ''}" data-k="${k}" value="${esc(get(o, k))}" type="${x.type || 'text'}" ${x.mode ? `inputmode="${x.mode}"` : ''} ${x.ph ? `placeholder="${esc(x.ph)}"` : ''} ${x.list ? `list="${x.list}"` : ''} autocomplete="off" ${x.cap ? `autocapitalize="${x.cap}"` : ''}>${x.hint ? `<small>${x.hint}</small>` : ''}</label>`;
const pickBox = (o, k, label, opts) => `<label class="f"><span>${label}</span><select class="in" data-k="${k}">${opts.map(([v, t]) => `<option value="${esc(v)}" ${String(get(o, k)) === String(v) ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select></label>`;
const area = (o, k, label, ph) => `<label class="f"><span>${label}</span><textarea class="in" rows="2" data-k="${k}" placeholder="${esc(ph || '')}">${esc(get(o, k))}</textarea></label>`;
function rowsEditor(o) {
  return `<div id="rows">${o.rows.map((w, i) => {
    const nm = w.k === 'x' ? 'Your own line' : w.k === 'rent' ? 'Monthly rent' : FIELDS[w.k];
    return `<div class="rw"><span class="sw"><input type="checkbox" data-k="rows.${i}.on" ${w.on ? 'checked' : ''} aria-label="Show ${esc(w.label || nm)}"><i></i></span><input class="in" data-k="rows.${i}.label" value="${esc(w.label)}" placeholder="${esc(w.k === 'x' ? 'Name, such as Deposit' : nm)}" aria-label="Wording for ${esc(nm)}">${w.k === 'x' ? `<span class="val"><input class="in" data-k="rows.${i}.value" value="${esc(w.value)}" placeholder="What it says" aria-label="What this line says"><button type="button" data-act="delRow" data-i="${i}" class="round" aria-label="Remove this line">${icon('x')}</button></span>` : ''}</div>`;
  }).join('')}</div><button type="button" class="btn glass wide" style="margin-top:10px" data-act="addRow">Add your own line</button>`;
}
const years = y => { const a = []; const c = new Date().getFullYear(); for (let i = Math.min(+y, c - 6); i <= Math.max(+y, c + 6); i++) a.push([i, i]); return a; };
function edit() {
  const r = ed.r, yr = r.cycle === 'yearly', names = [...new Set(db.tenants.map(t => t.tenant).filter(Boolean))], props = [...new Set(db.tenants.map(t => t.property).filter(Boolean))];
  const open = S.open || {};
  return headBar(ed.isNew ? 'New receipt' : 'Edit receipt') + `
  <section class="glass">${h2('rent', 'Rent')}${seg('cycle', [['monthly', 'Monthly'], ['yearly', 'Yearly']], r.cycle)}
  <div class="two">${pickBox(r, 'month', yr ? 'Year starts in' : 'Month', MONTHS.map((m, i) => [i, m]))}${pickBox(r, 'year', 'Year', years(r.year))}</div>
  ${f(r, 'amount', `Amount received (${esc(db.settings.currency)})`, {mode: 'decimal', cls: 'money', ph: '0'})}
  <div class="two">${f(r, 'rent', yr ? 'Yearly rent' : 'Monthly rent', {mode: 'decimal', ph: 'Same'})}${f(r, 'arrears', 'Arrears owed', {mode: 'decimal', ph: '0'})}</div>
  <div class="two">${yr ? '' : pickBox(r, 'months', 'Months covered', Array.from({length: 11}, (_, i) => [i + 1, i + 1]))}${f(r, 'rentNote', 'Word after the rent', {ph: 'None'})}</div>
  ${yr ? '<div class="f"><span>Months paid</span><div class="windows" id="lit" style="margin-top:0"></div><small>Worked out from the amount. Tap a month to change it.</small></div>' : ''}</section>
  <section class="glass">${h2('home', 'Tenant and house')}
  ${f(r, 'tenant', 'Tenant', {ph: 'Mr. or Ms. and full name', list: 'names', cap: 'words'})}<datalist id="names">${names.map(n => `<option value="${esc(n)}">`).join('')}</datalist>
  <div class="two">${f(r, 'phone', 'Phone', {type: 'tel', ph: '07'})}${f(r, 'house', 'House No.')}</div>
  ${f(r, 'property', 'Property', {list: 'props', cap: 'words', ph: 'Building and town'})}<datalist id="props">${props.map(n => `<option value="${esc(n)}">`).join('')}</datalist></section>
  <section class="glass">${h2('pay', 'Payment')}
  <div class="two">${f(r, 'date', 'Paid on', {type: 'date'})}${f(r, 'time', 'Time', {type: 'time'})}</div>
  <div class="two">${f(r, 'method', 'Paid by', {list: 'ways'})}${f(r, 'code', 'M-Pesa code', {cap: 'characters'})}</div><datalist id="ways"><option value="M-Pesa"><option value="Cash"><option value="Bank transfer"><option value="Cheque"></datalist>
  <div class="two">${f(r, 'number', 'Receipt No.')}${f(r, 'by', 'Received by', {cap: 'words'})}</div>
  ${f(r, 'note', 'Note')}</section>
  <section class="glass"><details data-d="rows" ${open.rows ? 'open' : ''}><summary>${tok('lines')}Lines on the receipt</summary><small class="hint">Switch a line on or off, or type your own wording. Empty lines are left out.</small>${rowsEditor(r)}</details></section>
  <section class="glass"><details data-d="text" ${open.text ? 'open' : ''}><summary>${tok('text')}Change any wording</summary><small class="hint">The pale text is what the receipt says now. Type over it to change it.</small>
  ${f(r, 'text.title', 'Heading')}${f(r, 'text.words', 'Amount in words')}
  ${yr ? '' : `<div class="two">${f(r, 'text.paidHead', 'Lit window')}${f(r, 'text.paidSub', 'Under it')}</div><div class="two">${f(r, 'text.nextHead', 'Dark window')}${f(r, 'text.nextSub', 'Under it')}</div>`}
  <div class="two">${f(r, 'text.wallLeft', 'Wall, left')}${f(r, 'text.wallRight', 'Wall, right')}</div>${area(r, 'footer', 'Line at the bottom', 'None')}${r.look && r.look !== 'classic' ? `<div class="line"><b>Stamp and receipt number strip</b><span class="sw"><input type="checkbox" data-k="stamp" ${r.noStamp ? '' : 'checked'} aria-label="Stamp and receipt number strip"><i></i></span></div>` : ''}</details></section>
  <section class="glass">${h2('eye', 'Preview')}<div class="tilt"><div class="paper" id="mini"></div></div></section>`;
}
let lt;
function live() { // refresh the preview and the automatic wording
  clearTimeout(lt); lt = setTimeout(() => {
    if (S.screen !== 'edit') return;
    const r = ed.r, a = Receipt.auto(r, db.settings), m = $('#mini'); if (m) m.innerHTML = Receipt.svg(r, db.settings).svg;
    $$('[data-k^="text."]').forEach(i => { i.placeholder = a[i.dataset.k.slice(5)] || 'Empty'; });
    const ar = $('[data-k="arrears"]'); if (ar) ar.placeholder = money(Receipt.arrears(Object.assign({}, r, {arrears: ''})));
    const L = $('#lit'); if (L) L.innerHTML = Receipt.monthStates(r).map((s, i) => `<button type="button" class="${s ? 'lit' : ''}" aria-pressed="${!!s}" data-act="lit" data-i="${i}">${MONTHS[(+r.month + i) % 12].slice(0, 3)}</button>`).join('');
    if (ed.isNew) { db.draft = r; saveSoon(); }
  }, 120);
}
function show() {
  const r = db.receipts.find(x => x.id === S.id); if (!r) { S.screen = 'home'; return home(); }
  return headBar(r.number || 'Receipt', `<button class="round glass" data-act="more" aria-label="More">${icon('more')}</button>`) +
  `<div class="looks" role="group" aria-label="Receipt design">${drawLook.names.map(([k, t]) => `<button data-act="look" data-look="${k}" aria-pressed="${(r.look || 'classic') === k}"><i>${Receipt.svg(Object.assign({}, r, {look: k}), db.settings).svg}</i>${t}</button>`).join('')}</div><div class="${S.born ? 'slot' : ''}"><div class="tilt"><div class="paper">${Receipt.svg(r, db.settings).svg}<div class="acts"><button data-act="pdf">Save PDF</button><button data-act="wa">WhatsApp</button><button data-act="jpg">Save JPG</button></div></div></div></div>
  <div style="margin-top:26px">${seg('page', [['receipt', 'Receipt size PDF'], ['a4', 'A4 PDF']], db.settings.page)}</div>`;
}
function tenant() {
  const t = S.t;
  const n = new Date(), p = t.isNew ? 0 : paidFor(t, n.getFullYear(), n.getMonth()).s;
  return headBar(t.isNew ? 'Add a tenant' : t.tenant || 'Tenant') + `<div class="porch">${door(t.house || '', p, 'xl')}</div>` + (t.isNew ? '' : `<button class="btn gold wide" style="margin-bottom:14px" data-act="receiptFor">New receipt for ${esc(t.tenant)}</button>`) +
  `<section class="glass">${f(t, 'tenant', 'Name', {cap: 'words', ph: 'Mr. or Ms. and full name'})}<div class="two">${f(t, 'phone', 'Phone', {type: 'tel'})}${f(t, 'house', 'House No.')}</div>${f(t, 'property', 'Property', {cap: 'words'})}
  <div class="f"><span>Pays rent</span>${seg('tcycle', [['monthly', 'Monthly'], ['yearly', 'Yearly']], t.cycle)}</div>${f(t, 'rent', `Rent (${esc(db.settings.currency)})`, {mode: 'decimal'})}</section>` +
  (t.isNew ? '' : '<button class="btn glass wide" data-act="delTenant">Remove tenant</button>');
}
function settings() {
  const s = db.settings;
  return `<header class="top"><h1>Settings</h1></header>
  <section class="glass">${h2('shop', 'Your business')}${f(s, 'brand', 'Name on the receipt', {cap: 'words'})}
  <div class="logo">${s.logo ? `<img src="${esc(s.logo)}" alt="Your logo">` : MARK}<button class="btn glass" data-act="logo">${s.logo ? 'Change logo' : 'Use my own logo'}</button>${s.logo ? '<button class="btn" data-act="noLogo">Remove</button>' : ''}</div>
  ${f(s, 'by', 'Received by', {cap: 'words', ph: 'Your name or agent'})}${area(s, 'footer', 'Line at the bottom', 'Something not right? Call 07...')}</section>
  <section class="glass">${h2('pay', 'New receipts')}<div class="two">${f(s, 'prefix', 'Number starts with')}${f(s, 'next', 'Next number', {mode: 'numeric'})}</div>
  <div class="two">${f(s, 'currency', 'Currency')}${f(s, 'unit', 'In words')}</div><div class="two">${f(s, 'rentNote', 'Word after the rent', {ph: 'None'})}${f(s, 'method', 'Usually paid by')}</div>
  <details style="margin-top:20px" data-d="rows" ${(S.open || {}).rows ? 'open' : ''}><summary>Lines on every new receipt</summary><small class="hint">Switch on Paid on, Receipt No. or M-Pesa code to print them.</small>${rowsEditor(s)}</details></section>
  <section class="glass">${h2('safe', 'Keep it safe')}<p class="hint" style="margin:0 0 14px">Everything is stored only on this phone. If the app is removed or the phone is lost, only a backup brings it back.</p>
  <div class="stack"><button class="btn gold" data-act="backup">Save a backup</button><button class="btn glass" data-act="restore">Bring back a backup</button><button class="btn glass" data-act="pin">${s.pin ? 'Change or remove the PIN' : 'Lock the app with a PIN'}</button></div></section>
  <section class="glass">${h2('eye', 'Light or dark')}${seg('theme', [['day', 'Light'], ['night', 'Dark'], ['auto', 'Phone']], s.theme)}<small class="hint">Phone follows your phone's own setting.</small></section>
  <section class="glass"><div class="line" style="margin:0">${tok('glass')}<span style="flex:1"><b>Lighter effects</b><small class="hint" style="margin:2px 0 0">Turn on if the app feels slow.</small></span><span class="sw"><input type="checkbox" data-k="light" ${s.light ? 'checked' : ''} aria-label="Lighter effects"><i></i></span></div></section>`;
}

/* ---------- actions ---------- */
const autoNumber = () => db.settings.prefix + pad(Math.max(1, parseInt(db.settings.next, 10) || 1), db.settings.digits);
function newReceipt(t) {
  const s = db.settings, d = new Date();
  const r = {id: uid(), cycle: 'monthly', year: d.getFullYear(), month: d.getMonth(), months: 1, amount: '', rent: '', arrears: '', rentNote: s.rentNote, tenant: '', phone: '', house: '', property: '',
    date: today(), time: pad(d.getHours(), 2) + ':' + pad(d.getMinutes(), 2), method: s.method, code: '', by: s.by, number: autoNumber(), note: '', footer: s.footer, look: s.look, lit: null, text: {}, rows: clone(s.rows)};
  if (t) fillTenant(r, t);
  startEdit(r, true);
}
function fillTenant(r, t) { ['tenant', 'phone', 'house', 'property', 'cycle'].forEach(k => { r[k] = t[k] || r[k]; }); r.rent = t.rent || ''; if (!num(r.amount)) r.amount = t.rent || ''; if (r.cycle === 'yearly') r.month = 0; }
function startEdit(r, isNew) { ed = {r, isNew, base: JSON.stringify(r)}; S.open = {}; go('edit'); }
function fail(k, m) {
  const i = $(`[data-k="${k}"]`); if (!i) return toast(m);
  i.classList.add('bad'); let e = i.parentNode.querySelector('.err'); if (!e) { e = document.createElement('div'); e.className = 'err'; i.after(e); } e.textContent = m;
  i.scrollIntoView({block: 'center', behavior: 'smooth'}); i.focus({preventScroll: true});
}
function saveReceipt() {
  const r = ed.r;
  if (!num(r.amount)) return fail('amount', 'Enter the amount received');
  if (!r.tenant.trim()) return fail('tenant', 'Enter the tenant’s name');
  if (!r.date) return fail('date', 'Choose the date it was paid');
  if (r.number.trim() && db.receipts.some(x => x.id !== r.id && x.number === r.number.trim())) return fail('number', 'Another receipt already has this number');
  r.number = r.number.trim(); r.tenant = r.tenant.trim();
  const i = db.receipts.findIndex(x => x.id === r.id); if (i < 0) db.receipts.push(r); else db.receipts[i] = r;
  if (ed.isNew) {
    if (r.number === autoNumber()) db.settings.next = (parseInt(db.settings.next, 10) || 1) + 1;
    const same = db.tenants.find(t => t.tenant.toLowerCase() === r.tenant.toLowerCase() && (t.house || '') === (r.house || ''));
    if (!same) db.tenants.push({id: uid(), tenant: r.tenant, phone: r.phone, house: r.house, property: r.property, cycle: r.cycle, rent: r.rent || r.amount});
  }
  db.draft = null; clearTimeout(st);
  if (!save()) return;
  const fresh = ed.isNew; ed = null; go('show', {id: r.id});
  if (fresh && !db.settings.light) { S.born = true; draw(); }
}
function leave() {
  if (S.screen === 'edit') {
    const out = () => { const id = ed.r.id, n = ed.isNew; ed = null; db.draft = null; clearTimeout(st); save(); go(n ? 'home' : 'show', {id}); };
    if (JSON.stringify(ed.r) === ed.base) return out();
    return sheet(ed.isNew ? 'Leave without saving?' : 'Drop your changes?', 'What you typed will be lost.', [{t: 'Keep editing', gold: 1}, {t: ed.isNew ? 'Leave' : 'Drop changes', f: out}]);
  }
  if (S.screen === 'tenant') return go('tenants');
  if (S.screen === 'show') return go('home');
}
window.onBack = () => { // the phone's Back button
  if (!$('#lock').hidden) return false;
  if (!$('#sheet').hidden) { $('#sheet').hidden = true; return true; }
  if (S.screen === 'home') { if (S.q) { S.q = ''; draw(); return true; } return false; }
  if (TABS.includes(S.screen)) { go('home'); return true; }
  leave(); return true;
};
const cur = () => db.receipts.find(x => x.id === S.id);
const fileName = r => ['Receipt', r.number, r.tenant, Receipt.periodLabel(+r.year, +r.month, Receipt.span(r)).replace(/–/g, 'to')].filter(Boolean).join(' ').replace(/[^\p{L}\p{N} ._-]/gu, '').replace(/\s+/g, ' ').trim();
let busy = false;
async function out(kind) {
  if (busy) return; busy = true; const b = $$('.acts button,#actions button'); b.forEach(x => { x.disabled = true; });
  try {
    const r = cur(), s = db.settings, n = fileName(r); toast(kind === 'print' ? 'Opening the printer' : 'Making the receipt');
    await new Promise(f => setTimeout(f, 60));
    if (kind === 'pdf') toast(await native('saveFile', n + '.pdf', 'application/pdf', await Receipt.pdf(r, s, s.page)));
    if (kind === 'jpg') toast(await native('saveFile', n + '.jpg', 'image/jpeg', await Receipt.jpg(r, s)));
    if (kind === 'wa') toast(await native('share', n + '.jpg', 'image/jpeg', await Receipt.jpg(r, s), 'com.whatsapp'));
    if (kind === 'share') toast(await native('share', n + '.pdf', 'application/pdf', await Receipt.pdf(r, s, s.page), ''));
    if (kind === 'print') toast(await native('print', n + '.pdf', 'application/pdf', await Receipt.pdf(r, s, 'a4')));
  } catch (e) { toast(e.message || 'That did not work. Try again.'); }
  busy = false; b.forEach(x => { x.disabled = false; });
}
function nextFrom(r) {
  const n = clone(r), x = Receipt.nextStart(r), d = new Date();
  Object.assign(n, {id: uid(), year: x.year, month: x.month, number: autoNumber(), date: today(), time: pad(d.getHours(), 2) + ':' + pad(d.getMinutes(), 2), code: '', arrears: '', lit: null, text: {}});
  startEdit(n, true);
}
function csv() {
  const q = v => { v = String(v == null ? '' : v); if (/^[=+\-@\t]/.test(v)) v = "'" + v; return '"' + v.replace(/"/g, '""') + '"'; };
  const l = db.receipts.filter(r => paidIn(r, S.y, S.mode === 'month' ? S.m : null)).sort((a, b) => a.date.localeCompare(b.date));
  const rows = [['Receipt No.', 'Paid on', 'Tenant', 'Phone', 'House', 'Property', 'Rent for', 'Amount', 'Arrears', 'Paid by', 'Code', 'Received by']].concat(l.map(r => [r.number, r.date, r.tenant, r.phone, r.house, r.property, Receipt.periodLabel(+r.year, +r.month, Receipt.span(r)), num(r.amount), Receipt.arrears(r), r.method, r.code, r.by]));
  rows.push(['Total', '', '', '', '', '', '', sum(l), '', '', '', '']);
  native('saveFile', `Receipts ${S.mode === 'month' ? MONTHS[S.m] + ' ' : ''}${S.y}.csv`, 'text/csv', utf8('\ufeff' + rows.map(r => r.map(q).join(',')).join('\r\n'))).then(toast, e => toast(e.message));
}
async function hash(pin, salt) { if (!(window.crypto && crypto.subtle)) { let h = 5381; for (const c of (salt + ':' + pin).repeat(500)) h = (Math.imul(h, 33) ^ c.charCodeAt(0)) >>> 0; return 'x' + h; } const b = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(salt + ':' + pin)); return [...new Uint8Array(b)].map(x => pad(x.toString(16), 2)).join(''); }
function pinSheet() {
  const s = $('#sheet');
  s.innerHTML = `<form class="glass"><h2>${db.settings.pin ? 'Change the PIN' : 'Choose a PIN'}</h2><p>You need it each time you open Makao. Save a backup first: a forgotten PIN can't be recovered.</p><input class="in" type="password" inputmode="numeric" aria-label="New PIN" placeholder="4 numbers or more" autocomplete="off"><div class="stack" style="margin-top:14px"><button class="btn gold">Save PIN</button>${db.settings.pin ? '<button type="button" class="btn glass" data-off>Remove the PIN</button>' : ''}<button type="button" class="btn" data-no>Cancel</button></div></form>`;
  s.innerHTML = s.innerHTML.replace('<form class="glass">', '<div class="glass"><form>').replace('</form>', '</form></div>');
  s.hidden = false; $('input', s).focus();
  s.onclick = e => { if (e.target === s || e.target.closest('[data-no]')) s.hidden = true; if (e.target.closest('[data-off]')) { db.settings.pin = ''; save(); s.hidden = true; draw(); toast('PIN removed'); } };
  $('form', s).onsubmit = async e => { e.preventDefault(); const v = $('input', s).value; if (!/^\d{4,}$/.test(v)) return toast('Use at least 4 numbers'); db.settings.salt = uid(); db.settings.pin = await hash(v, db.settings.salt); save(); s.hidden = true; draw(); toast('PIN saved'); };
}
function lock() {
  if (!db.settings.pin) return; const l = $('#lock'); if (!l.hidden) return;
  l.innerHTML = `<form class="glass">${door('', 0, 'xl')}<h1 style="margin-top:10px">${esc(db.settings.brand)}</h1><input class="in" type="password" inputmode="numeric" placeholder="PIN" aria-label="PIN" autocomplete="off"><button class="btn gold wide">Open</button></form>`;
  l.hidden = false;
  $('form', l).onsubmit = async e => { e.preventDefault(); const i = $('input', l); if (await hash(i.value, db.settings.salt) === db.settings.pin) { $('.door', l).classList.replace('s0', 's1'); i.blur(); setTimeout(() => { l.hidden = true; l.innerHTML = ''; }, db.settings.light ? 0 : 650); } else { i.value = ''; toast('Wrong PIN'); } };
}
let away = 0;
document.addEventListener('visibilitychange', () => { if (document.hidden) { away = Date.now(); clearTimeout(st); save(); } else if (away && Date.now() - away > 60000) lock(); });

const pickFile = $('#pick'); let picked;
function choose(accept, fn) { picked = fn; pickFile.value = ''; pickFile.accept = accept; pickFile.click(); }
pickFile.onchange = () => { if (pickFile.files[0] && picked) picked(pickFile.files[0]); };
function setLogo(file) {
  const u = URL.createObjectURL(file), im = new Image();
  im.onload = () => { const k = Math.min(1, 480 / im.height, 1200 / im.width), c = document.createElement('canvas'); c.width = Math.max(1, Math.round(im.width * k)); c.height = Math.max(1, Math.round(im.height * k)); c.getContext('2d').drawImage(im, 0, 0, c.width, c.height); db.settings.logo = c.toDataURL('image/png'); db.settings.logoW = Math.min(240, Math.round(54 * c.width / c.height)); URL.revokeObjectURL(u); save(); draw(); };
  im.onerror = () => toast('That file is not a picture this phone can open'); im.src = u;
}
function restore(file) {
  file.text().then(t => { const d = normal(JSON.parse(t));
    sheet('Replace what is here?', `The backup has ${d.receipts.length} receipts and ${d.tenants.length} tenants. It replaces the ${db.receipts.length} receipts on this phone.`, [{t: 'Keep what is here', gold: 1}, {t: 'Replace', f: () => { d.settings.pin = db.settings.pin; d.settings.salt = db.settings.salt; d.draft = null; db = d; save(); paint(); go('home'); toast('Backup brought back'); }}]);
  }).catch(() => toast('That file is not a Makao backup'));
}
const act = {
  theme: () => { db.settings.theme = isDay() ? 'night' : 'day'; save(); paint(); bars(); street(); $('[data-act=theme]').outerHTML = themeButton(); },
  look: b => { const r = cur(); r.look = db.settings.look = b.dataset.look; if (!save()) return; const y = scrollY; S.born = false; draw(); scrollTo(0, y); if (!db.settings.light) { const p = $('.tilt'); p.classList.add('turn'); setTimeout(() => p.classList.remove('turn'), 600); } $(`[data-look="${r.look}"]`).focus({preventScroll: true}); },
  tab: b => go(b.dataset.tab), back: leave, new: () => newReceipt(), save: saveReceipt, edit: () => startEdit(clone(cur()), false),
  open: b => go('show', {id: b.dataset.id}), pdf: () => out('pdf'), jpg: () => out('jpg'), wa: () => out('wa'), print: () => out('print'), csv,
  win: b => pickWindow(b.dataset.id),
  month: b => { S.mode = 'month'; S.m = +b.dataset.m; draw(); },
  step: b => { const d = +b.dataset.d; if (S.mode === 'year') S.y += d; else { const t = S.y * 12 + S.m + d; S.y = Math.floor(t / 12); S.m = t % 12; } S.q = ''; draw(); },
  seg: b => {
    const g = b.parentNode, v = b.dataset.v, n = g.dataset.seg; $$('button', g).forEach((x, i) => { x.setAttribute('aria-pressed', x === b); if (x === b) g.style.setProperty('--at', i); });
    const later = fn => setTimeout(fn, 260);
    if (n === 'mode') { S.mode = v; S.q = ''; later(() => S.screen === 'home' && draw()); }
    if (n === 'cycle' && ed.r.cycle !== v) { ed.r.cycle = v; ed.r.lit = null; ed.r.month = v === 'yearly' ? 0 : new Date().getMonth(); ed.r.months = 1; later(() => { if (S.screen === 'edit') { const y = scrollY; draw(); scrollTo(0, y); } }); }
    if (n === 'tcycle') S.t.cycle = v;
    if (n === 'theme') { db.settings.theme = v; save(); paint(); bars(); }
    if (n === 'page') { db.settings.page = v; save(); }
  },
  lit: b => { const a = Receipt.monthStates(ed.r).map(x => x ? 1 : 0); a[b.dataset.i] = a[b.dataset.i] ? 0 : 1; ed.r.lit = a; live(); },
  addRow: () => { target().rows.push({k: 'x', label: '', value: '', on: true}); reRows(); $$('#rows .rw').pop().querySelector('.in').focus(); }, delRow: b => { target().rows.splice(+b.dataset.i, 1); reRows(); },
  newTenant: () => go('tenant', {t: {id: uid(), isNew: true, tenant: '', phone: '', house: '', property: '', rent: '', cycle: 'monthly'}}),
  tenant: b => go('tenant', {t: clone(db.tenants.find(t => t.id === b.dataset.id))}),
  saveTenant: () => { const t = clone(S.t); if (!t.tenant.trim()) return fail('tenant', 'Enter the tenant’s name'); delete t.isNew; const i = db.tenants.findIndex(x => x.id === t.id); if (i < 0) db.tenants.push(t); else db.tenants[i] = t; if (save()) { go('tenants'); toast('Tenant saved'); } },
  delTenant: () => sheet('Remove ' + S.t.tenant + '?', 'Their receipts stay.', [{t: 'Keep', gold: 1}, {t: 'Remove', f: () => { db.tenants = db.tenants.filter(t => t.id !== S.t.id); save(); go('tenants'); }}]),
  receiptFor: () => newReceipt(S.t),
  more: () => { const r = cur(); sheet(r.number || 'Receipt', '', [{t: 'New receipt for the next ' + (r.cycle === 'yearly' ? 'year' : 'month'), gold: 1, f: () => nextFrom(r)}, {t: 'Share the PDF', f: () => out('share')},
    {t: 'Delete receipt', f: () => sheet('Delete this receipt?', 'This can’t be undone.', [{t: 'Keep', gold: 1}, {t: 'Delete', f: () => { db.receipts = db.receipts.filter(x => x.id !== r.id); save(); go('home'); }}])}, {t: 'Close'}]); },
  logo: () => choose('image/*', setLogo), noLogo: () => { db.settings.logo = ''; db.settings.logoW = 54; save(); draw(); },
  backup: () => { const d = clone(db); d.settings.pin = d.settings.salt = ''; d.draft = null; native('saveFile', 'Makao backup ' + today() + '.json', 'application/json', utf8(JSON.stringify(d))).then(toast, e => toast(e.message)); },
  restore: () => choose('*/*', restore), pin: pinSheet
};
function reRows() { S.open = {rows: 1}; const w = $('#rows'); w.nextElementSibling.remove(); w.outerHTML = rowsEditor(target()); if (S.screen === 'settings') saveSoon(); else live(); }
document.addEventListener('click', e => { const b = e.target.closest('[data-act]'); if (b && act[b.dataset.act]) act[b.dataset.act](b); });
document.addEventListener('input', e => {
  const i = e.target; if (i.id === 'q') { S.q = i.value; $('#list').innerHTML = listHTML(); return; }
  const k = i.dataset.k; if (!k) return;
  const o = target(); if (k === 'stamp') { o.noStamp = !i.checked; return live(); } set(o, k, i.type === 'checkbox' ? i.checked : i.value);
  if (i.classList.contains('bad')) { i.classList.remove('bad'); const x = i.parentNode.querySelector('.err'); if (x) x.remove(); }
  if (S.screen === 'settings') { saveSoon(); if (k === 'light') bars(); return; }
  if (S.screen === 'edit') {
    if (k === 'amount' || k === 'rent' || k === 'month') ed.r.lit = null;
    if (k === 'tenant' && ed.isNew) { const t = db.tenants.filter(t => t.tenant === i.value); if (t.length === 1 && !ed.r.house && !ed.r.phone) { fillTenant(ed.r, t[0]); draw(); return; } }
    live();
  }
});
document.addEventListener('toggle', e => { const d = e.target.dataset && e.target.dataset.d; if (d) (S.open = S.open || {})[d] = e.target.open; }, true);
addEventListener('resize', () => bars());

db = load(); paint();
Receipt.loadFonts().then(() => {
  lock();
  if (db.draft && db.draft.rows && (db.draft.amount || db.draft.tenant)) { startEdit(db.draft, true); ed.base = ''; toast('Picked up where you left off'); } else draw();
  if (damaged) toast('The saved records could not be read. Bring back a backup from Settings.');
});
})();
