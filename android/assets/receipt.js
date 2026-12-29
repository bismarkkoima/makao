/* Receipt drawing: one SVG is the source for the screen, the JPG and the PDF. */
(function () {
'use strict';
const MONTHS = ['January','February','March','April','May','June','July','August','September','October','November','December'];
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = v => { const n = parseFloat(String(v == null ? '' : v).replace(/[^0-9.]/g, '')); return isFinite(n) ? Math.round(n * 100) / 100 : 0; };
const money = n => (Math.round(n * 100) % 100 ? n.toLocaleString('en-US', {minimumFractionDigits: 2, maximumFractionDigits: 2}) : Math.round(n).toLocaleString('en-US'));

const ONES = 'zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(' ');
const TENS = '  twenty thirty forty fifty sixty seventy eighty ninety'.split(' ');
function below1000(n) {
  const out = [], h = Math.floor(n / 100), r = n % 100;
  if (h) out.push(ONES[h] + ' hundred');
  if (r) { if (h) out.push('and'); out.push(r < 20 ? ONES[r] : TENS[Math.floor(r / 10)] + (r % 10 ? '-' + ONES[r % 10] : '')); }
  return out.join(' ');
}
function intWords(n) {
  if (!n) return 'zero';
  const out = [];
  for (const [v, w] of [[1e9, 'billion'], [1e6, 'million'], [1e3, 'thousand']]) {
    if (n >= v) { const q = Math.floor(n / v); out.push((q >= 1000 ? intWords(q) : below1000(q)) + ' ' + w); n %= v; }
  }
  if (n) out.push((out.length && n < 100 ? 'and ' : '') + below1000(n));
  return out.join(' ');
}
function amountWords(a, unit) {
  const c = Math.round(a * 100), whole = Math.floor(c / 100), cents = c % 100;
  const s = intWords(whole) + ' ' + (unit || 'shillings') + (cents ? ' and ' + intWords(cents) + ' cents' : '') + ' only';
  return s[0].toUpperCase() + s.slice(1);
}

const span = r => r.cycle === 'yearly' ? 12 : Math.max(1, Math.min(11, parseInt(r.months, 10) || 1));
function periodLabel(y, m, n) { // m is 0-11
  if (n === 1) return MONTHS[m] + ' ' + y;
  if (n === 12 && m === 0) return String(y);
  const e = m + n - 1, ey = y + Math.floor(e / 12), S = i => MONTHS[i % 12].slice(0, 3);
  return ey === y ? S(m) + ' – ' + S(e) + ' ' + y : S(m) + ' ' + y + ' – ' + S(e) + ' ' + ey;
}
function nextStart(r) { const t = +r.year * 12 + +r.month + span(r); return {year: Math.floor(t / 12), month: t % 12}; }
function dateText(d, t) {
  const p = /^(\d{4})-(\d\d)-(\d\d)$/.exec(d || ''); if (!p) return '';
  let s = +p[3] + ' ' + MONTHS[+p[2] - 1].slice(0, 3) + ' ' + p[1];
  const q = /^(\d\d):(\d\d)/.exec(t || '');
  if (q) s += ', ' + ((+q[1] % 12) || 12) + ':' + q[2] + (+q[1] < 12 ? ' am' : ' pm');
  return s;
}
function due(r) { const rent = num(r.rent); return rent ? rent * (r.cycle === 'yearly' ? 1 : span(r)) : num(r.amount); }
function arrears(r) { return String(r.arrears || '').trim() !== '' ? num(r.arrears) : Math.max(0, Math.round((due(r) - num(r.amount)) * 100) / 100); }

/* Yearly windows: 1 lit, 2 half lit, 0 dark. Worked out from the amount unless the admin tapped the months. */
function monthStates(r) {
  if (Array.isArray(r.lit) && r.lit.length === 12) return r.lit.map(v => v ? 1 : 0);
  const d = due(r), q = d ? Math.min(12, num(r.amount) / d * 12) : 0, full = Math.floor(q + 1e-6);
  return Array.from({length: 12}, (_, i) => i < full ? 1 : i === full && q - full > 0.01 ? 2 : 0);
}

/* Every line of text the app works out by itself. The admin can override each one. */
function auto(r, s) {
  const nx = nextStart(r), n = span(r), p = periodLabel(+r.year, +r.month, n);
  return {
    title: p + ' rent received',
    words: amountWords(num(r.amount), s.unit),
    paidHead: num(r.amount) < due(r) ? 'Part paid' : 'Paid',
    paidSub: p,
    nextHead: 'Next rent',
    nextSub: periodLabel(nx.year, nx.month, n),
    wallLeft: r.property || '',
    wallRight: r.house ? 'House ' + r.house : ''
  };
}
const pick = (r, a, k) => (r.text && String(r.text[k] || '').trim()) || a[k];

const FIELDS = {
  tenant: 'Tenant', phone: 'Phone', house: 'House No.', property: 'Property', rent: '', arrears: 'Arrears owed',
  paidOn: 'Paid on', number: 'Receipt No.', method: 'Paid by', code: 'M-Pesa code', by: 'Received by', note: 'Note'
};
const DEFAULT_ROWS = Object.keys(FIELDS).map((k, i) => ({k, label: '', on: i < 6}));
const rowLabel = (row, r) => row.label || (row.k === 'rent' ? (r.cycle === 'yearly' ? 'Yearly rent' : 'Monthly rent') : FIELDS[row.k]) || '';
function rowValue(row, r, s) {
  const cur = s.currency || 'KES';
  switch (row.k) {
    case 'x': return row.value || '';
    case 'rent': { const v = num(r.rent) || num(r.amount); return v ? cur + ' ' + money(v) + (r.rentNote ? ' ' + r.rentNote : '') : ''; }
    case 'arrears': { const v = arrears(r); return v ? cur + ' ' + money(v) : 'Nil (0)'; }
    case 'paidOn': return dateText(r.date, r.time);
    default: return r[row.k] || '';
  }
}

const ctx = document.createElement('canvas').getContext('2d');
function width(str, font, size) { ctx.font = '100px ' + font; return ctx.measureText(str).width * size / 100; }
const fit = (str, font, size, max) => { const w = width(str, font, size); return w > max ? size * max / w : size; };
function wrap(str, font, size, max) {
  const lines = []; let cur = '';
  for (let word of String(str).split(/\s+/)) {
    while (width(word, font, size) > max && word.length > 1) { // very long single word
      let i = word.length; while (i > 1 && width(word.slice(0, i), font, size) > max) i--;
      if (cur) { lines.push(cur); cur = ''; }
      lines.push(word.slice(0, i)); word = word.slice(i);
    }
    const t = cur ? cur + ' ' + word : word;
    if (width(t, font, size) > max) { lines.push(cur); cur = word; } else cur = t;
  }
  if (cur) lines.push(cur);
  return lines;
}
let plain = false; // PDF text is set without kerning, so work out where it starts the same way
function T(x, y, font, size, fill, str, anchor) {
  if (plain && anchor) { ctx.fontKerning = 'none'; x = +(x - width(str, font, size) / (anchor === 'end' ? 1 : 2)).toFixed(2); ctx.fontKerning = 'auto'; anchor = ''; }
  return tag(x, y, font, size, fill, str, anchor);
}
const tag = (x, y, font, size, fill, str, anchor) =>
  `<text x="${x}" y="${y}" font-family="${font}" font-size="${+size.toFixed(2)}" fill="${fill}"${anchor ? ` text-anchor="${anchor}"` : ''}>${esc(str)}</text>`;
const R = (x, y, w, h, f) => `<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="${f}"/>`;
const tank = x => `<g transform="translate(${x} 0)">
<path fill="#08201e" d="M104.7 448.7H120V455L130.5 459Q135 461 135 466V499H141V504.5H139.7V521H134.2V504.5H90.3V521H84.8V504.5H83.7V499H89.6V466Q89.6 461 94 459L104.7 455Z"/>
${R(89.6, 472, 45.4, 3, '#2c4742')}${R(89.6, 481.5, 45.4, 3, '#2c4742')}${R(89.6, 491, 45.4, 3, '#2c4742')}</g>`;
const arch = (x, fill) => `<path fill="${fill}" d="M${x} 779V711A140 140 0 0 1 ${x + 140} 571H${x + 150}A140 140 0 0 1 ${x + 290} 711V779Z"/>` + R(x, 779, 290, 8, '#c08a78');

let uid = 0;
function svg(r, s) {
  const id = 'g' + (++uid), a = auto(r, s), P = k => pick(r, a, k), W = 780, L = 48, RT = 732;
  const amt = money(num(r.amount)), cur = s.currency || 'KES';
  let body = '', y = 904;
  const lines = r.rows.filter(w => w.on).map(w => [rowLabel(w, r), rowValue(w, r, s), w.k]).filter(w => String(w[1]).trim());
  const rich = r.look && r.look !== 'classic' ? drawLook(r, s, r.look, {T, R, fit, wrap, width, pick, auto, monthStates, rows: lines, id, MONTHS, dateText, esc, part: num(r.amount) < due(r), amt, cur}) : null;
  if (rich) return finish(rich.o, rich.body, rich.y, rich.defs, rich.paper);
  // header
  let o = `<rect width="780" height="904" fill="url(#${id}s)"/>`;
  if (s.logo) o += `<image x="48" y="40" width="${s.logoW || 54}" height="54" preserveAspectRatio="xMinYMid meet" href="${esc(s.logo)}"/>`;
  else o += `<path fill="#fff" d="M48 94V64A18 18 0 0 1 66 46V94Z"/><path fill="#cf9f4e" d="M66 46A18 18 0 0 1 84 64V94H66Z"/>`;
  const bx = s.logo ? 48 + (s.logoW || 54) + 18 : 102, brand = s.brand || '';
  o += T(bx, 83, 'X7', fit(brand, 'X7', 40, RT - bx), '#fff', brand);
  o += T(L, 175, 'X6', fit(P('title'), 'X6', 40, RT - L), '#fff', P('title'));
  const cw = width(cur, 'XK', 43.2) + 14, as = fit(amt, 'XA', 120, RT - L - cw);
  o += T(L, 254, 'XK', 43.2, '#cfe0d9', cur) + T(+(L + cw).toFixed(1), 295, 'XA', as, '#fff', amt);
  const wl = wrap(P('words'), 'R4', 30, RT - L);
  if (wl.length < 3) wl.forEach((t, i) => { o += T(L, 354 + i * 36, 'R4', 30, '#cfe0d9', t); });
  else { const z = fit(P('words'), 'R4', 30, (RT - L) * 1.9); wrap(P('words'), 'R4', z, RT - L).forEach((t, i) => { o += T(L, 354 + i * z * 1.2, 'R4', z, '#cfe0d9', t); }); }
  // street
  o += R(11, 770, 37, 104, '#2b5f5a') + R(0, 822, 48, 52, '#17443f') + R(732, 762, 48, 112, '#2b5f5a') + R(732, 808, 34, 66, '#17443f') + R(766, 863, 14, 11, '#17443f');
  o += R(0, 874, 780, 6, '#51706a') + R(0, 880, 780, 24, '#0a1f1d');
  o += tank(0) + tank(555);
  o += R(322, 475, 4, 46, '#08201e') + R(454, 475, 4, 46, '#08201e') + '<path d="M325 481Q390 497 455 481" fill="none" stroke="#08201e" stroke-width="3.6"/>';
  o += R(342, 485, 22, 26, '#e9c9a4') + R(374, 488, 16, 20, '#b95f49') + R(404, 487, 26, 18, '#7fb3a4');
  // building: two windows for a monthly receipt, the twelve months for a yearly one
  o += R(48, 521, 684, 359, '#8c4d3a') + R(48, 521, 684, 14, '#b3664d');
  const part = num(r.amount) < due(r);
  if (r.cycle === 'yearly') {
    const st = monthStates(r);
    for (let i = 0; i < 12; i++) {
      const x = 80 + (i % 6) * 105.6, wy = 561 + (i < 6 ? 0 : 128), w = 92, m = (+r.month + i) % 12;
      const f = st[i] === 1 ? `url(#${id}w)` : st[i] === 2 ? `url(#${id}p)` : '#0e2b27';
      o += `<path fill="${f}" d="M${x} ${wy + 102}V${wy + 46}A46 46 0 0 1 ${x + w} ${wy + 46}V${wy + 102}Z"/>` + R(x, wy + 102, w, 6, '#c08a78');
      o += T(x + w / 2, wy + 88, 'R6', 28, st[i] ? '#1d2a1c' : '#d3e3dd', MONTHS[m].slice(0, 3), 'middle');
    }
  } else {
    o += arch(84, `url(#${id}${part ? 'p' : 'w'})`) + arch(406, '#0e2b27');
    const win = (cx, h, t, c) => T(cx, 711, 'R6', fit(h, 'R6', 36, 250), c, h, 'middle') + T(cx, 752, 'R4', fit(t, 'R4', 30, 262), c, t, 'middle');
    o += win(229, P('paidHead'), P('paidSub'), '#1d2a1c') + win(551, P('nextHead'), P('nextSub'), '#d3e3dd');
  }
  const wr = P('wallRight'), wls = P('wallLeft'), rs = fit(wr, 'R6', 30, 280);
  const ls = fit(wls, 'R6', 30, 612 - width(wr, 'R6', rs) - 24);
  o += T(84, 843, 'R6', ls, '#fff', wls) + T(696, 843, 'R6', rs, '#fff', wr, 'end');
  // rows
  y = 918;
  lines.forEach(([lb, v], i) => {
    if (i) body += R(48, +(y - 1).toFixed(1), 684, 2, '#d7e2dd');
    const lsz = fit(lb, 'R4', 32, 330), lw = width(lb, 'R4', lsz), ln = wrap(v, 'R6', 32, 684 - lw - 32);
    body += T(48, +(y + 65).toFixed(1), 'R4', lsz, '#52665f', lb);
    ln.forEach((t, j) => { body += T(732, +(y + 65 + j * 40).toFixed(1), 'R6', 32, '#10261f', t, 'end'); });
    y += 106.4 + (ln.length - 1) * 40;
  });
  return finish(o, body, y + 16, '', '#ffffff');

  function finish(o, body, end, defs, paper) {
  let H = Math.ceil(end);
  const foot = (r.footer != null ? r.footer : s.footer) || '';
  if (foot.trim()) {
    const fl = wrap(foot, 'R4', 27, 684), fh = 44 + fl.length * 36;
    body += R(0, H, 780, fh, '#d6dfda');
    fl.forEach((t, i) => { body += T(48, H + 47 + i * 36, 'R4', 27, '#3f544d', t); });
    H += fh;
  }
  return {w: W, h: H, svg: `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 780 ${H}" width="780" height="${H}">
<defs>${defs || `<linearGradient id="${id}s" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0a2c30"/><stop offset="0.58" stop-color="#1c5351"/><stop offset="1" stop-color="#957c58"/></linearGradient>
<linearGradient id="${id}p" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#0e2b27"/><stop offset="0.42" stop-color="#0e2b27"/><stop offset="0.42" stop-color="#f0b952"/><stop offset="1" stop-color="#ffdc92"/></linearGradient>
<linearGradient id="${id}w" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#f0b952"/><stop offset="1" stop-color="#ffdd93"/></linearGradient>`}</defs>
<rect width="780" height="${H}" fill="${paper}"/>${o}${body}</svg>`};
  }
}

/* ---------- export ---------- */
async function jpg(r, s) { // 2340 px wide, 600 dots per inch at 3.9 inches
  const d = svg(r, s), k = 3;
  const css = '<style>' + Object.keys(FONTS).map(n => `@font-face{font-family:${n};src:url(data:font/ttf;base64,${FONTS[n]})}`).join('') + '</style>';
  const src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(d.svg.replace('<defs>', css + '<defs>'));
  const im = new Image();
  await new Promise((ok, no) => { im.onload = ok; im.onerror = () => no(new Error('The image could not be drawn')); im.src = src; });
  if (im.decode) await im.decode().catch(() => {});
  const c = document.createElement('canvas'); c.width = d.w * k; c.height = d.h * k;
  const g = c.getContext('2d');
  // The first draw can happen before embedded fonts are ready on some phones, so draw, wait, draw again.
  g.drawImage(im, 0, 0, c.width, c.height);
  await new Promise(f => setTimeout(f, 250));
  g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.drawImage(im, 0, 0, c.width, c.height);
  const url = c.toDataURL('image/jpeg', 0.95); c.width = c.height = 1;
  if (!url.startsWith('data:image/jpeg')) throw new Error('This receipt is too long for one image. Save a PDF instead.');
  const bin = atob(url.split(',')[1]);
  return btoa(bin.slice(0, 13) + '\x01\x02\x58\x02\x58' + bin.slice(18)); // tag as 600 dpi
}
async function pdf(r, s, page) {
  plain = true; let d; try { d = svg(r, s); } finally { plain = false; }
  const box = document.createElement('div');
  box.style.cssText = 'position:absolute;left:-9999px;top:0;width:780px'; box.innerHTML = d.svg; document.body.appendChild(box);
  try {
    const rw = 99.06, rh = rw * d.h / d.w; // 3.9 in wide keeps the phone proportions
    const a4 = page === 'a4', W = a4 ? 210 : rw, H = a4 ? 297 : rh;
    const doc = new jspdf.jsPDF({unit: 'mm', format: [W, H], orientation: W > H ? 'l' : 'p', compress: true, putOnlyUsedFonts: true});
    for (const n in FONTS) { doc.addFileToVFS(n + '.ttf', FONTS[n]); doc.addFont(n + '.ttf', n, 'normal'); }
    doc.setProperties({title: 'Rent receipt ' + (r.number || ''), author: s.brand || ''});
    const k = a4 ? Math.min(281 / rh, 150 / rw) : 1, w = rw * k, h = rh * k;
    await svg2pdf.svg2pdf(box.firstElementChild, doc, {x: (W - w) / 2, y: (H - h) / 2, width: w, height: h});
    return doc.output('datauristring').split('base64,')[1];
  } finally { box.remove(); }
}
async function loadFonts() {
  for (const n in FONTS) {
    const f = new FontFace(n, Uint8Array.from(atob(FONTS[n]), c => c.charCodeAt(0)));
    document.fonts.add(await f.load());
  }
}
window.Receipt = {MONTHS, FIELDS, DEFAULT_ROWS, esc, num, money, span, periodLabel, nextStart, dateText, due, arrears, auto, monthStates, rowLabel, rowValue, svg, jpg, pdf, loadFonts, amountWords};
})();
