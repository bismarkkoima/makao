/* Illustrated receipts. Same words and rules as the classic one, richer picture. Plain shapes only, so the PDF stays sharp. */
(function () {
'use strict';
const LOOKS = {
  dusk: {sky: ['#0c2838', '#1d5360', '#d9805c', '#f8c67c'], at: [0, .4, .68, .9], ink: '#ffffff', soft: '#d3e6e4', far: '#8d5a5c', mid: '#4a4a5c', near: '#1f3e48', pin: '#ffd98a', star: 26, orb: ['#ffe3a3', 602, 505, 74], brick: '#a9563f', side: '#7a3a2c', cap: '#d07a5c', capSide: '#95503b', roof: '#5c2f26', walk: '#5d7f80', kerb: '#9fbcb6', road: '#17303a', leaf: '#2e7a68', leaf2: '#4a9d83', lamp: 1},
  day: {sky: ['#6fbfd6', '#a9dbe3', '#e2f1e4', '#fdeecb'], at: [0, .38, .66, .9], ink: '#07343c', soft: '#124a52', far: '#a9cfc2', mid: '#7fb5ab', near: '#4f8f86', pin: '#dff3ee', star: 0, orb: ['#ffd257', 640, 440, 52], brick: '#cb6a4d', side: '#98482f', cap: '#eb9a78', capSide: '#b8664a', roof: '#7c4031', walk: '#c5d5c9', kerb: '#f2f5ea', road: '#48626a', leaf: '#3a9b6f', leaf2: '#63bd8a', lamp: 0},
  night: {sky: ['#070d24', '#13234c', '#2f3b74', '#6a558c'], at: [0, .4, .7, .92], ink: '#ffffff', soft: '#cfd6f3', far: '#2c3768', mid: '#202a57', near: '#141c42', pin: '#ffd98a', star: 60, orb: ['#f4efd9', 640, 446, 46], brick: '#83434a', side: '#552a38', cap: '#a96166', capSide: '#703b47', roof: '#3b1f2d', walk: '#434d7c', kerb: '#7b86b8', road: '#11173a', leaf: '#23586a', leaf2: '#347a86', lamp: 1}
};
const ICON = {
  tenant: '<circle cx="0" cy="-4" r="4.5"/><path d="M-8 9a8 7.500 0 0 1 16 0"/>', phone: '<path d="M-5-9H5V9H-5zM-1.500 5.500h3"/>', house: '<path d="M-7 9V-2a7 7 0 0 1 14 0V9zM-2 9V3h4v6"/>', property: '<path d="M-8 9V-8H3V9M3-2h5V9M-10 9h20M-4-4h3M-4 1h3"/>',
  rent: '<path d="M-9-6H9V6H-9z"/><circle r="2.700"/>', arrears: '<circle r="9"/><path d="M0-5V0l4 2.500"/>', paidOn: '<path d="M-8-7H8V9H-8zM-8-2H8M-4-10v4M4-10v4"/>', number: '<path d="M-3-9L-5 9M5-9L3 9M-9-3H9M-9 4H9"/>', method: '<path d="M-10-7H10V7H-10zM-10-2H10"/>',
  code: '<path d="M-4-6L-9 0l5 6M4-6L9 0l-5 6"/>', by: '<path d="M-8 9H8M-7 4L4-8l4 3.500L-3 7z"/>', note: '<path d="M-7-9H7V9H-7zM-3-4h6M-3 0h6"/>', x: '<path d="M0-8V8M-8 0H8"/>'
};
const TINT = ['#1f7a6c', '#c9643f', '#b57a16', '#35688f', '#7a5190', '#4d7d3a'];

window.drawLook = function (r, s, name, h) {
  const {T, R, fit, wrap, width, pick, auto, monthStates, rows, id, MONTHS, dateText, part, amt, cur} = h, C = LOOKS[name], a = auto(r, s), P = k => pick(r, a, k), HEAD = 1084;
  const G = (n, l) => `<linearGradient id="${id}${n}" x1="0" y1="0" x2="${l.x || 0}" y2="${l.x ? 0 : 1}">${l.s.map(([o, c]) => `<stop offset="${o}" stop-color="${c}"/>`).join('')}</linearGradient>`;
  const poly = (p, f, x) => `<path fill="${f}" d="M${p.map(q => q.join(' ')).join('L')}Z"${x || ''}/>`, circ = (x, y, q, f, o) => `<circle cx="${x}" cy="${y}" r="${q}" fill="${f}"${o ? ` fill-opacity="${o}"` : ''}/>`;
  const stroke = (d, c, w, o) => `<path d="${d}" fill="none" stroke="${c}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"${o ? ` stroke-opacity="${o}"` : ''}/>`;
  const defs = G('s', {s: C.sky.map((c, i) => [C.at[i], c])}) + G('w', {s: [[0, '#efab3d'], [1, '#ffe7ae']]}) + G('p', {s: [[0, '#123b39'], [.42, '#0d2c2b'], [.42, '#f0b952'], [1, '#ffe7ae']]}) + G('d', {s: [[0, '#1c5653'], [1, '#0b2927']]})
    + G('b', {s: [[0, C.cap], [.05, C.brick], [1, C.brick]]}) + G('t', {x: 1, s: [[0, '#4b7d78'], [.35, '#245250'], [1, '#0a2422']]}) + G('v', {s: [[0, '#ffffff'], [1, '#d3ddd8']]}) + G('g', {s: [[0, '#ffe2a0'], [1, '#d9943a']]});
  let o = `<rect width="780" height="${HEAD}" fill="url(#${id}s)"/>`, seed = 7; const rnd = () => (seed = seed * 16807 % 2147483647) / 2147483647;

  // sky
  for (let i = 0; i < C.star; i++) o += circ((rnd() * 780).toFixed(0), (rnd() * 480 + 10).toFixed(0), (rnd() * 1.5 + .8).toFixed(1), '#ffffff', (rnd() * .45 + .25).toFixed(2));
  const [oc, ox, oy, or] = C.orb; o += circ(ox, oy, or * 1.9, oc, .1) + circ(ox, oy, or * 1.42, oc, .16) + circ(ox, oy, or, oc);
  if (name === 'night') o += circ(ox - 14, oy - 10, 9, '#d9d3ba') + circ(ox + 14, oy + 13, 12, '#d9d3ba') + circ(ox + 16, oy - 18, 5, '#d9d3ba');
  const cloud = (x, y, k, op) => `<path transform="translate(${x} ${y}) scale(${k})" fill="#ffffff" fill-opacity="${op}" d="M0 30a17 17 0 0 1 8-32 28 28 0 0 1 52-9 22 22 0 0 1 35 12 15 15 0 0 1 3 29z"/>`;
  o += name === 'day' ? cloud(30, 440, 1.15, .95) + cloud(420, 415, .8, .85) + cloud(690, 540, .9, .8) : cloud(36, 452, 1, .13) + cloud(676, 560, 1.05, .12);
  if (name !== 'night') for (const [x, y, k] of [[250, 424, 1], [282, 410, .75], [224, 408, .6]]) o += stroke(`M${x - 11 * k} ${y - 5 * k}Q${x - 5 * k} ${y - 9 * k} ${x} ${y}Q${x + 5 * k} ${y - 9 * k} ${x + 11 * k} ${y - 5 * k}`, C.ink, 2.4 * k, .7);
  // the escarpment and the town
  o += `<path fill="${C.far}" d="M0 730L60 676 128 700 214 640 300 690 420 628 520 676 610 640 700 690 780 652V1000H0Z"/><path fill="${C.mid}" d="M0 800L90 748 190 780 330 730 480 778 640 734 780 782V1000H0Z"/>`;
  for (const [x, y, w] of [[-10, 840, 62], [700, 806, 50], [744, 856, 46]]) { o += R(x, y, w, 160, C.near); for (let i = 0; i < 12; i++) if (rnd() > .42) o += R(x + 10 + (i % 3) * (w - 24) / 2.6, y + 14 + Math.floor(i / 3) * 24, 7, 11, C.pin); }

  // heading
  const L = 48, RT = 732;
  if (s.logo) o += `<image x="48" y="40" width="${s.logoW || 54}" height="54" preserveAspectRatio="xMinYMid meet" href="${h.esc(s.logo)}"/>`;
  else o += `<path fill="${name === 'day' ? '#0b5c48' : '#ffffff'}" d="M48 94V64A18 18 0 0 1 66 46V94Z"/><path fill="#e0a23c" d="M66 46A18 18 0 0 1 84 64V94H66Z"/>`;
  const bx = s.logo ? 66 + (s.logoW || 54) : 102, brand = s.brand || '';
  o += T(bx, 83, 'X7', fit(brand, 'X7', 40, RT - bx), C.ink, brand) + T(L, 175, 'X6', fit(P('title'), 'X6', 40, RT - L), C.ink, P('title'));
  const cw = width(cur, 'XK', 43.2) + 14, as = fit(amt, 'XA', 132, RT - L - cw), ax = +(L + cw).toFixed(1);
  if (name !== 'day') for (let i = 5; i > 0; i--) o += T(ax + i * .7, 298 + i * 1.3, 'XA', as, name === 'night' ? '#4d5b9b' : '#3f7f80', amt);
  else for (let i = 5; i > 0; i--) o += T(ax + i * .7, 298 + i * 1.3, 'XA', as, '#4d98a3', amt);
  o += T(L, 251, 'XK', 43.2, C.soft, cur) + T(ax, 298, 'XA', as, C.ink, amt);
  let wz = 30, wl = wrap(P('words'), 'R4', wz, RT - L); if (wl.length > 2) { wz = fit(P('words'), 'R4', 30, (RT - L) * 1.85); wl = wrap(P('words'), 'R4', wz, RT - L); }
  wl.forEach((t, i) => { o += T(L, 356 + i * wz * 1.2, 'R4', wz, C.soft, t); });

  // ground first, then the building stands on it
  const X0 = 60, X1 = 640, Y0 = 548, Y1 = 992, DX = 66, DY = -36;
  o += R(0, 956, 780, 60, C.walk) + R(0, 1010, 780, 8, C.kerb) + R(0, 1018, 780, HEAD - 1018, C.road);
  for (let x = 14; x < 780; x += 92) o += R(x, 1050, 50, 5, '#f0dfae');
  o += poly([[X0 + 10, Y1], [X1, Y1], [X1 + DX + 44, Y1 + DY + 24], [X1 + DX, Y1 + DY - 6]], '#000000', ' fill-opacity=".22"');
  // roof things sit behind the front parapet
  o += poly([[X0, Y0], [X0 + DX, Y0 + DY], [X1 + DX, Y0 + DY], [X1, Y0]], C.roof);
  const tank = (x, y, k) => `<g transform="translate(${x} ${y}) scale(${k})"><path fill="#0b2624" d="M-26 0V-18H-31V-25H31V-18H26V0H20V-18H-20V0Z"/><path fill="url(#${id}t)" d="M-25-25V-62Q-25-68-19-71L-9-75V-83H9V-75L19-71Q25-68 25-62V-25Z"/>${[-34, -45, -56].map(v => R(-25, v, 50, 3, '#5f928b')).join('')}</g>`;
  o += tank(150, 538, 1.12) + tank(610, 532, 1);
  o += stroke('M300 536V470M452 536V470', '#0b2624', 5) + stroke('M300 476Q376 494 452 476', '#0b2624', 2.6);
  o += `<path fill="#f3dcb6" d="M322 482l28 3-1 34q-13 5-27 0z"/><path fill="#d2603f" d="M362 486h20l2 26q-12 4-22 0z"/><path fill="#7fc0ad" d="M398 485l32-4 1 26q-16 6-32 2z"/>`;
  o += `<g transform="translate(520 528)"><path fill="#dfe9e4" d="M-20-34q-3 26 27 32 12 1 18-4z"/>${stroke('M2-18L20-34M-2-4V12', '#dfe9e4', 3.2)}</g>`;
  // walls, with a few bricks picked out
  o += poly([[X1, Y0], [X1 + DX, Y0 + DY], [X1 + DX, Y1 + DY], [X1, Y1]], C.side) + R(X0, Y0, X1 - X0, Y1 - Y0, `url(#${id}b)`);
  for (let i = 0; i < 34; i++) { const x = X0 + 6 + Math.floor(rnd() * 22) * 25, y = Y0 + 34 + Math.floor(rnd() * 23) * 18; if (x < X1 - 26) o += `<rect x="${x}" y="${y}" width="20" height="8" rx="1.500" fill="${rnd() > .5 ? '#ffffff' : '#000000'}" fill-opacity=".09"/>`; }
  for (const y of [636, 740]) o += poly([[X1 + 20, y - 11], [X1 + 48, y - 26], [X1 + 48, y + 34], [X1 + 20, y + 49]], '#123b39') + stroke(`M${X1 + 20} ${y + 9}L${X1 + 48} ${y - 6}M${X1 + 20} ${y + 28}L${X1 + 48} ${y + 13}`, '#3b7a72', 3) + poly([[X1 + 15, y + 52], [X1 + 53, y + 32], [X1 + 53, y + 39], [X1 + 15, y + 59]], C.cap);
  // parapet and sign board
  o += poly([[X1 + 9, Y0 - 12], [X1 + DX + 9, Y0 + DY - 12], [X1 + DX + 9, Y0 + DY + 14], [X1 + 9, Y0 + 14]], C.capSide) + poly([[X0 - 9, Y0 - 12], [X0 - 3, Y0 - 17], [X1 + 15, Y0 - 17], [X1 + 9, Y0 - 12]], '#ffffff', ' fill-opacity=".28"') + R(X0 - 9, Y0 - 12, X1 - X0 + 18, 26, C.cap) + R(X0, Y0 + 14, X1 - X0, 7, '#000000" fill-opacity=".2');
  // windows
  const shape = (x, y, w, q) => { const c = w / 2; return `M${x} ${y + q}V${y + c}A${c} ${c} 0 0 1 ${x + w} ${y + c}V${y + q}Z`; };
  const win = (x, y, w, q, st, d) => {
    let z = ''; if (st) z += `<path fill="#ffcf73" fill-opacity=".13" d="${shape(x - d * 2.4, y - d * 2.4, w + d * 4.8, q + d * 3)}"/><path fill="#ffcf73" fill-opacity=".2" d="${shape(x - d * 1.1, y - d * 1.1, w + d * 2.2, q + d * 1.6)}"/>`;
    z += `<path fill="${C.side}" d="${shape(x, y, w, q)}"/><path fill="url(#${id}${st === 1 ? 'w' : st === 2 ? 'p' : 'd'})" d="${shape(x + d, y + d * .8, w - d, q - d * .8)}"/>`;
    return z + R(x - d * .9, y + q, w + d * 1.8, d * 1.1, C.cap) + R(x - d * .9, y + q, w + d * 1.8, d * .35, '#ffffff" fill-opacity=".35');
  };
  if (r.cycle === 'yearly') {
    monthStates(r).forEach((st, i) => { const x = 82 + (i % 6) * 91.6, y = 584 + (i < 6 ? 0 : 112); o += win(x, y, 78, 88, st, 5) + T(x + 41.5, y + 77, 'R6', 25, st ? '#1d2a1c' : '#d3e3dd', MONTHS[(+r.month + i) % 12].slice(0, 3), 'middle'); });
  } else {
    const bars = (x, c, op) => stroke(`M${x + 125} 594V674M${x + 14} 674H${x + 236}M${x + 125} 674L${x + 58} 618M${x + 125} 674L${x + 192} 618`, c, 3.5, op);
    const st = part ? 2 : 1; o += win(82, 582, 240, 194, st, 10) + bars(82, '#a3651c', .38);
    o += win(378, 582, 240, 194, 0, 10) + bars(378, '#6fb0a7', .3) + `<path fill="#9fd4cb" fill-opacity=".1" d="M404 776L520 592 562 602 456 776Z"/>`;
    const say = (cx, t, u, c) => T(cx, 718, 'R6', fit(t, 'R6', 36, 205), c, t, 'middle') + T(cx, 754, 'R4', fit(u, 'R4', 28, 208), c, u, 'middle');
    o += say(207, P('paidHead'), P('paidSub'), '#1d2a1c') + say(503, P('nextHead'), P('nextSub'), '#d9e9e4');
  }
  // name board, awnings, shop windows and the door
  const wr = P('wallRight'), ww = P('wallLeft'), rs = fit(wr, 'R6', 27, 230), ls = fit(ww, 'R6', 27, 512 - width(wr, 'R6', rs) - 24);
  o += R(74, 807, 552, 44, '#000000" fill-opacity=".25') + `<rect x="70" y="802" width="560" height="44" rx="6" fill="#0d302d"/><rect x="74" y="806" width="552" height="36" rx="4" fill="none" stroke="#e0b765" stroke-width="1.600"/>` + T(94, 834, 'R6', ls, '#ffe3a6', ww) + T(606, 834, 'R6', rs, '#ffe3a6', wr, 'end');
  for (const x of [84, 416]) {
    o += R(x + 6, 896, 188, 74, C.side) + R(x + 12, 900, 182, 66, `url(#${id}g)`) + stroke(`M${x + 73} 900V966M${x + 134} 900V966`, '#8f5a22', 4) + R(x, 968, 200, 8, C.cap);
    for (let k = 0; k < 8; k++) { const f = k % 2 ? '#fff3dc' : '#cc5b3e', q = x + k * 25, i = x + 8 + k * 23; o += `<path fill="${f}" d="M${i} 862H${i + 23}L${q + 25} 896A12.500 12.500 0 0 1 ${q} 896Z"/>`; }
    o += R(x + 8, 862, 184, 6, '#000000" fill-opacity=".16');
  }
  o += `<path fill="${C.side}" d="${shape(300, 860, 100, 132)}"/><path fill="#17695d" d="${shape(308, 867, 92, 125)}"/><path fill="url(#${id}g)" d="M322 920V912A32 32 0 0 1 386 912V920Z"/>${stroke('M354 881V920', '#17695d', 4)}<rect x="322" y="932" width="26" height="46" rx="3" fill="#0f5148"/><rect x="360" y="932" width="26" height="46" rx="3" fill="#0f5148"/>${circ(391, 942, 4.5, '#f3c76b')}` + R(288, 988, 124, 9, C.kerb) + R(280, 997, 140, 9, C.cap);
  // potted plants, tree, lamp, matatu
  for (const x of [276, 424]) o += circ(x - 6, 964, 10, C.leaf) + circ(x + 6, 962, 11, C.leaf2) + circ(x, 954, 9, C.leaf) + `<path fill="#d2734f" d="M${x - 11} 972H${x + 11}L${x + 8} 994H${x - 8}Z"/>`;
  o += `<g transform="translate(-16 8)"><path fill="#4b3329" d="M28 1008L33 910 14 880 20 877 36 900 50 868 56 871 41 912 44 1008Z"/><ellipse cx="36" cy="866" rx="66" ry="21" fill="${C.leaf}"/><ellipse cx="8" cy="852" rx="46" ry="17" fill="${C.leaf2}"/><ellipse cx="62" cy="848" rx="40" ry="15" fill="${C.leaf2}"/><ellipse cx="34" cy="836" rx="38" ry="14" fill="${C.leaf}"/></g>`;
  o += stroke('M744 1008V838Q744 818 722 818', '#0c2526', 7) + `<path fill="#0c2526" d="M706 818H738L732 808H712Z"/>` + (C.lamp ? circ(722, 824, 40, '#ffdf96', .12) + circ(722, 824, 24, '#ffdf96', .25) : '') + circ(722, 823, 9, C.lamp ? '#fff3cf' : '#f4f1e2');
  o += `<ellipse cx="596" cy="1064" rx="104" ry="8" fill="#000000" fill-opacity=".35"/><path fill="url(#${id}v)" d="M498 1052V986Q498 966 518 966H650Q668 966 677 982L692 1010Q698 1016 698 1026V1052Z"/>${R(498, 1022, 200, 11, '#e8a93a')}${R(498, 1035, 200, 4, '#1f7a6c')}<path fill="#1b4a4c" d="M512 978H546V1010H512ZM553 978H590V1010H553ZM597 978H634V1010H597ZM641 978H652Q662 978 667 987L678 1010H641Z"/><path fill="#ffffff" fill-opacity=".22" d="M516 978H528L518 1010H512V986ZM566 978H578L566 1010H555ZM610 978H622L610 1010H599Z"/>${[540, 654].map(x => circ(x, 1054, 17, '#0b1a1e') + circ(x, 1054, 8, '#b9c7c5')).join('')}${circ(693, 1032, 5, '#fff0bf')}${C.lamp ? poly([[697, 1028], [780, 1012], [780, 1066], [697, 1038]], '#fff0bf', ' fill-opacity=".2"') : ''}`;

  // the paper, torn along a scalloped edge
  let y = HEAD - 13, sc = `M0 ${HEAD}`; for (let x = 0; x < 780; x += 26) sc += `A13 13 0 0 1 ${x + 26} ${HEAD}`;
  let body = `<path fill="#fffdf8" d="${sc}V${HEAD + 4}H0Z"/>`; y = HEAD + 16;
  rows.forEach(([lb, v, k], i) => {
    if (i) body += `<path d="M104 ${y.toFixed(1)}H732" stroke="#cfdad3" stroke-width="2" stroke-dasharray="2 8" stroke-linecap="round" fill="none"/>`;
    const c = TINT[i % 6], lz = fit(lb, 'R4', 30, 270), ln = wrap(v, 'R6', 32, 628 - width(lb, 'R4', lz) - 28);
    body += `<rect x="48" y="${y + 27}" width="40" height="44" rx="12" fill="${c}"/><rect x="48" y="${y + 23}" width="40" height="43" rx="12" fill="${c}" fill-opacity=".8"/><g transform="translate(68 ${y + 44.5}) scale(1.050)" fill="none" stroke="#ffffff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${ICON[k] || ICON.x}</g>` + T(104, y + 56, 'R4', lz, '#52665f', lb);
    ln.forEach((t, j) => { body += T(732, y + 57 + j * 39, 'R6', 32, '#10261f', t, 'end'); }); y += 92 + (ln.length - 1) * 39;
  });
  // tear-off stub with the stamp
  const when = dateText(r.date, r.time), no = String(r.number || '').trim();
  if (!r.noStamp) {
    y += 18; body += R(0, y, 780, 214, '#f1eadb') + `<path d="M34 ${y}H746" stroke="#a9b5a8" stroke-width="3" stroke-dasharray="3 11" stroke-linecap="round" fill="none"/><path fill="#c8d6cf" d="M0 ${y - 17}A17 17 0 0 1 0 ${y + 17}ZM780 ${y - 17}A17 17 0 0 0 780 ${y + 17}Z"/>`;
    let q = y + 58; for (const [t, v] of [['Receipt No.', no], ['Paid on', when]]) if (v) { body += T(48, q, 'R4', 24, '#5f6b5c', t) + T(48, q + 36, 'R6', fit(v, 'R6', 31, 400), '#10261f', v); q += 82; }
    const red = part ? '#a3650f' : '#b3402b', wd = part ? 'PART PAID' : 'PAID', sub = P('paidSub');
    body += `<g transform="translate(608 ${y + 107}) rotate(-11)"><circle r="85" fill="none" stroke="${red}" stroke-width="6"/><circle r="74" fill="none" stroke="${red}" stroke-width="2"/><path fill="${red}" d="M-12-30V-45A12 12 0 0 1 0-57V-30Z"/><path fill="${red}" fill-opacity=".55" d="M0-57A12 12 0 0 1 12-45V-30H0Z"/>${stroke('M-52-16H52M-52 26H52', red, 2.5)}` + T(0, 18, 'X7', fit(wd, 'X7', 38, 122), red, wd, 'middle') + T(0, 49, 'R6', fit(sub, 'R6', 21, 104), red, sub, 'middle') + '</g>';
    y += 214;
  } else y += 14;
  return {o, body, y, defs, paper: '#fffdf8'};
};
window.drawLook.names = [['dusk', 'Sunset'], ['day', 'Daylight'], ['night', 'Night'], ['classic', 'Classic']];
})();
