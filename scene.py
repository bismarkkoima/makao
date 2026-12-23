"""The pictures: the street of buildings, the rent ledger and the collections chart."""
import json
import re

import core
from core import money, month_name
from markup import NONE, Html, html

SAY = {"paid": "paid", "part": "part paid", "": "not paid", "none": "not charged"}

# Nairobi at dusk, far away: office blocks, the round KICC tower and a mast.
SKYLINE = Html(
    '<svg class="skyline" viewBox="0 0 1440 220" preserveAspectRatio="xMidYMax slice" aria-hidden="true">'
    '<path class="far" d="M0 220V150h54v-26h48v40h40V96h58v52h36v-22h70v36h44V84l20-14 20 14v78h52v-40h62v24h40V72h16V52h6v20h16v88h56v-30h70v44h38'
    'V104h64v36h46V88h52v62h60v-34h44v46h52V62l14-10V22h4v30l14 10v96h58v-36h66v28h48v-54h56v72h44v-40h50V220z"/>'
    '<path class="near" d="M0 220v-34h90v-22h70v30h110v-44h64v26h96v-16h52v32h120V98h-8q-2-12 16-15l6-9h28l6 9q18 3 16 15h-8v98h86v-38h74v24h120v-32h58v40h96'
    'v-26h80v20h110v-40h66v30h70v-18h60V220z"/></svg>')

TANK = Html('<svg class="tank" viewBox="0 0 34 40" aria-hidden="true"><path d="M4 40V30M30 40V30M2 30h30" stroke="currentColor" stroke-width="3" fill="none"/>'
            '<path fill="currentColor" d="M5 11q0-3 3-4l5-2V2h8v3l5 2q3 1 3 4v19H5z"/><path d="M5 15h24M5 20h24M5 25h24" stroke="#2c4742" stroke-width="1.5"/></svg>')
DISH = Html('<svg class="dish" viewBox="0 0 30 30" aria-hidden="true"><path fill="currentColor" d="M4 3q-3 13 8 19 6 3 12 0z"/>'
            '<path d="M13 13 22 5M14 22v8M8 30h12" stroke="currentColor" stroke-width="2" fill="none"/></svg>')
LINE = Html('<svg class="line" viewBox="0 0 70 26" aria-hidden="true"><path d="M2 26V3M68 26V3M2 6q33 8 66 0" stroke="currentColor" stroke-width="2" fill="none"/>'
            '<path fill="#e9c9a4" d="M11 8h11v13H11z"/><path fill="#b95f49" d="M27 9.500h8v10h-8z"/><path fill="#7fb3a4" d="M42 9h13v9H42z"/></svg>')
ROOFS = [(TANK, TANK, DISH), (LINE, TANK), (DISH, TANK), (TANK, LINE)]


HOUSES_PER_FLOOR = 3  # for houses numbered straight through from the ground floor: 001, 002, 003, then 004 on the first
LEVELS = ("Ground", "First", "Second", "Third", "Fourth", "Fifth")


def floor_of(unit):
    """2B-4 is on floor 2, 304 on floor 3, G2 on the ground, 008 (or 8) on floor 2. None when the name doesn't say."""
    unit = unit.strip().upper()
    if re.match(r"G(F|\d|-|$)", unit):
        return 0
    if re.fullmatch(r"0\d\d|\d{1,2}", unit) and int(unit):
        return (int(unit) - 1) // HOUSES_PER_FLOOR
    match = re.match(r"(\d)[A-Z]", unit) or re.fullmatch(r"(\d{1,2})\d\d", unit)
    return int(match.group(1)) if match else None


def floors(units):
    """Split a property's units into rows, top floor first."""
    levels = [floor_of(t["unit"]) for t, _ in units]
    if None in levels:
        width = 3 if len(units) <= 9 else 5
        rows = [units[i:i + width] for i in range(0, len(units), width)]
    else:
        rows = []
        for level in sorted(set(levels)):
            same = [u for u, l in zip(units, levels) if l == level]
            rows += [same[i:i + 6] for i in range(0, len(same), 6)]
    return rows[::-1]


def building(name, units, month, index):
    paid, rows = 0, []
    named = all(floor_of(t["unit"]) is not None for t, _ in units)
    for row in floors(units):
        cells = []
        for t, a in row:
            s = core.state(a["cover"], month)
            paid += s == "paid"
            owed = f"{money(a['balance'])} owed" if a["balance"] > 0 else f"{money(a['balance'])} paid ahead" if a["balance"] < 0 else "Nothing owed"
            cells.append(html('<li class="win {s}"><a href="/tenants/{i}" data-panel data-tip="{n}" data-tip2="{o}"><span>{u}</span><span class="sr">, {n}, {say}</span></a></li>',
                              s=s, i=t["id"], n=t["name"], o=owed, u=t["unit"], say=SAY[s]))
        level = floor_of(row[0][0]["unit"]) if named else None
        label = html('<span class="level">{l}</span>', l=LEVELS[level] if level < len(LEVELS) else f"Floor {level}") if named else NONE
        rows.append(html('<div class="storey">{l}<ol class="floor">{c}</ol></div>', l=label, c=cells))
    return html('<section class="building c{c}"><div class="roof">{r}</div><div class="facade">{f}</div>'
                '<div class="shopfront"><i class="door"></i><div><h2>{n}</h2><p>{p} of {t} paid</p></div></div></section>',
                c=index % 4, r=list(ROOFS[index % 4]), f=rows, n=name, p=paid, t=len(units))


def street(rows, month):
    places = {}
    for t, a in rows:
        if month in a["charges"]:
            places.setdefault(t["property"], []).append((t, a))
    return html('<div class="street" tabindex="0" role="group" aria-label="Your properties">{b}</div>',
                b=[building(n, u, month, i) for i, (n, u) in enumerate(places.items())])


def backdrop():
    """The street with nobody's details in it, for the sign-in page."""
    pattern = ["1101", "1011", "0111"], ["111", "101", "110", "111"], ["10111", "11011"]
    blocks = [html('<div class="building c{c}"><div class="roof">{r}</div><div class="facade">{f}</div><div class="shopfront"><i class="door"></i></div></div>',
                   c=i, r=list(ROOFS[i]), f=[html('<div class="floor">{w}</div>', w=[Html(f'<i class="win {"paid" if x == "1" else ""}"></i>') for x in row]) for row in rows])
              for i, rows in enumerate(pattern)]
    return html('<div class="backdrop" aria-hidden="true">{s}<div class="street">{b}</div></div>', s=SKYLINE, b=blocks)


# ---- the ledger ----

def ledger(rows, admin):
    current = core.this_month()
    months = [core.add_months(current, i - 11) for i in range(12)]
    head = [html('<th class="m" scope="col"><abbr title="{f}">{s}</abbr></th>', f=month_name(m), s=core.MONTHS[int(m[5:]) - 1][:3]) for m in months]
    lines, owing = [], 0
    for t, a in rows:
        owing += a["balance"] > 0
        cells = []
        for m in months:
            s = core.state(a["cover"], m) if m in a["charges"] else "none"
            cells.append(html('<td class="m"><i class="mini {s}" title="{f}: {say}">{l}</i><span class="sr">{say}</span></td>',
                              s=s or "unpaid", f=month_name(m), say=SAY[s], l=core.MONTHS[int(m[5:]) - 1][0]))
        b = a["balance"]
        lines.append(html(
            '<tr data-name="{key}" data-balance="{b}" data-place="{p}" data-status="{st}"><th scope="row"><a href="/tenants/{i}" data-panel>{n}</a><small>{p}, {u}</small></th>'
            '{c}<td class="bal {cl}"><b>{bm}</b><small>{bt}</small></td><td class="act">{act}</td></tr>',
            key=f"{t['name']} {t['unit']} {t['property']}".lower(), b=b, p=t["property"], st="owing" if b > 0 else "clear", i=t["id"], n=t["name"], u=t["unit"],
            c=cells, cl="owes" if b > 0 else "", bm=money(b) if b else "Paid up", bt="owed" if b > 0 else "paid ahead" if b < 0 else "",
            act=html('<a class="button small" href="/tenants/{i}/pay">Record<span class="sr"> payment from {n}</span></a>', i=t["id"], n=t["name"]) if admin else NONE))
    places = sorted({t["property"] for t, _ in rows}, key=str.lower)
    pick = html('<label class="sr" for="place">Property</label><select id="place"><option value="">All properties</option>{o}</select>',
                o=[html("<option>{p}</option>", p=p) for p in places]) if len(places) > 1 else NONE
    return html(
        '<section class="ledger" id="ledger"><div class="ledger-top"><h2>Rent ledger</h2><div class="filters"><div class="seg" role="group" aria-label="Show">'
        '<button type="button" data-show="" aria-pressed="true">All {n}</button><button type="button" data-show="owing" aria-pressed="false">Owing {o}</button>'
        '<button type="button" data-show="clear" aria-pressed="false">Paid up {c}</button></div>{pick}'
        '<label class="sr" for="who">Find a tenant</label><input id="who" type="search" placeholder="Name or unit"></div></div>'
        '<div class="ledger-scroll"><table><thead><tr><th scope="col" aria-sort="none"><button type="button" data-sort="name">Tenant</button></th>{h}'
        '<th scope="col" class="bal" aria-sort="descending"><button type="button" data-sort="balance">Balance</button></th><th class="act"><span class="sr">Action</span></th></tr></thead>'
        '<tbody>{l}</tbody></table></div><p class="empty" hidden>No tenant matches that.</p></section>',
        n=len(rows), o=owing, c=len(rows) - owing, pick=pick, h=head, l=lines)


# ---- collections, day by day ----

def running(db, month):
    days, total, out = {}, 0, []
    for day, amount in db.execute("SELECT CAST(substr(paid_at, 9, 2) AS INTEGER), SUM(amount) FROM payments"
                                  " WHERE counts = 1 AND cancelled IS NULL AND substr(paid_at, 1, 7) = ? GROUP BY 1", (month,)):
        days[day] = amount
    for day in range(1, 32):
        total += days.get(day, 0)
        out.append(total)
    return out


def chart(db):
    today, month = core.now().day, core.this_month()
    last = core.add_months(month, -1)
    now, then = running(db, month)[:today], running(db, last)
    top = max(now[-1], then[-1], 100)
    step = next(s for s in (n * 10 ** p for p in range(2, 12) for n in (1, 2, 2.5, 5)) if top / s <= 3)
    high = step * -(-top // step)
    x = lambda day: 44 + (day - 1) * (310 / 30)
    y = lambda v: 150 - v / high * 132
    def path(values):
        d = f"M{x(1):.1f} {y(values[0]):.1f}"
        for i in range(1, len(values)):
            d += f"H{x(i + 1):.1f}V{y(values[i]):.1f}"
        return d
    short = lambda cents: f"{cents / 1e8:g}m" if cents >= 1e8 else f"{cents / 1e5:g}k" if cents >= 1e5 else f"{cents / 100:g}"
    ticks, v = [], 0
    while v <= high:
        ticks.append(html('<path class="grid" d="M44 {y}H354"/><text x="36" y="{t}" text-anchor="end">{s}</text>', y=f"{y(v):.1f}", t=f"{y(v) + 4:.1f}", s=short(v)))
        v += step
    names = core.MONTHS[int(month[5:]) - 1], core.MONTHS[int(last[5:]) - 1]
    rows = [html("<tr><td>{d}</td><td>{a}</td><td>{b}</td></tr>", d=d, a=money(now[d - 1]) if d <= today else "", b=money(then[d - 1])) for d in range(1, 32)]
    return html(
        '<section class="chart" data-now="{jn}" data-then="{jt}" data-high="{high}"><h2>Money in, day by day</h2>'
        '<ul class="keys"><li><i class="k1"></i>{a}<b data-v1>{va}</b></li><li><i class="k2"></i>{b}<b data-v2>{vb}</b></li></ul><p class="when" data-when>Up to day {day}</p>'
        '<svg viewBox="0 0 360 176" role="img" aria-label="{a}: {va} by day {day}. {b}: {vb} by the same day.">{ticks}'
        '<path class="s2" d="{p2}"/><path class="s1" d="{p1}"/><circle class="dot" cx="{cx}" cy="{cy}" r="4.500"/><path class="cross" d="M0 14V150"/>'
        '<text x="44" y="170">1</text><text x="{m}" y="170" text-anchor="middle">15</text><text x="354" y="170" text-anchor="end">31</text></svg>'
        '<details><summary>Show the numbers</summary><table><tr><th>Day</th><th>{a}</th><th>{b}</th></tr>{rows}</table></details></section>',
        jn=json.dumps(now), jt=json.dumps(then), high=int(high), a=names[0], b=names[1], va=money(now[-1]), vb=money(then[today - 1]), day=today, ticks=ticks,
        p1=path(now), p2=path(then), cx=f"{x(today):.1f}", cy=f"{y(now[-1]):.1f}", m=f"{x(15):.1f}", rows=rows)
