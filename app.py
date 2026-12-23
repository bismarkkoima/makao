"""Makao website. Run `python app.py` and open http://127.0.0.1:8000"""
import configparser
import csv
import getpass
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
import traceback
from datetime import datetime, timedelta
from http.cookies import CookieError, SimpleCookie
from socketserver import ThreadingMixIn
from urllib.parse import parse_qsl, urlsplit
from wsgiref.simple_server import WSGIServer, make_server

import core
import scene
import sms
from core import Problem, day_text, money, month_name, receipt_number
from markup import NONE, Html, html

HERE = os.path.dirname(os.path.abspath(__file__))
MAX_UPLOAD = 8 * 1024 * 1024
STATIC = {"app.css": "text/css", "receipt.css": "text/css", "app.js": "text/javascript", "receipt.js": "text/javascript"}
METHODS = ["M-Pesa", "Cash", "Bank transfer", "Cheque"]
NO_ACCOUNT = core.hash_password(secrets.token_hex(16))

NOTES = {"dismissed": "Request dismissed.",
    "saved": "Saved.", "paid": "Payment saved.", "paid-sent": "Payment saved and receipt texted.",
    "paid-test": "Payment saved. SMS is in test mode, so no text was sent.",
    "paid-failed": "Payment saved, but the text did not go out. See Messages.",
    "paid-unknown": "Payment saved. We could not confirm the text went out. See Messages.",
    "corrected": "Receipt corrected.", "cancelled": "Receipt cancelled.",
    "reminded": "Reminders handled. See the result of each one below.",
    "uploaded": "Past receipts uploaded.", "person": "Access updated.", "password": "Password changed.",
}


# ---- small tools ----

def load_config(path=None):
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(path or os.path.join(HERE, "config.ini"), encoding="utf-8")
    get = lambda section, key, default="": parser.get(section, key, fallback=default).strip()
    config = {"database": get("site", "database") or os.path.join(HERE, "data", "makao.db"),
              "base_url": (get("site", "base_url") or "http://127.0.0.1:8000").rstrip("/"),
              "mode": get("sms", "mode", "phone"), "username": get("sms", "username"),
              "api_key": get("sms", "api_key"), "sender": get("sms", "sender"), "demo": False}
    if config["mode"] not in ("phone", "test", "sandbox", "live"):
        raise SystemExit("config.ini: sms mode must be phone, test, sandbox or live")
    return config


class Reply(Exception):
    def __init__(self, body=b"", status="200 OK", kind="text/html; charset=utf-8", headers=()):
        self.body = body.encode() if isinstance(body, str) else body
        self.status, self.kind, self.headers = status, kind, list(headers)


def go(path, note=None, headers=()):
    return Reply(status="303 See Other", headers=[("Location", path + (f"?note={note}" if note else "")), *headers])


def read_multipart(body, content_type):
    match = re.search(r'boundary="?([^";]+)"?', content_type)
    form, files = {}, {}
    if not match:
        return form, files
    for piece in (b"\r\n" + body).split(b"\r\n--" + match.group(1).encode())[1:]:
        head, mark, data = piece.partition(b"\r\n\r\n")
        if not mark:
            continue
        head = head.decode("utf-8", "replace")
        name = re.search(r'[; ]name="([^"]*)"', head)
        if name and "filename=" in head:
            if data:
                files[name.group(1)] = data
        elif name:
            form[name.group(1)] = data.decode("utf-8", "replace")
    return form, files


class Request:
    def __init__(self, env, config, db):
        self.env, self.config, self.db = env, config, db
        self.method, self.path = env["REQUEST_METHOD"], env.get("PATH_INFO", "/")
        self.query = dict(parse_qsl(env.get("QUERY_STRING", "")))
        self.form, self.files, self.many = {}, {}, []
        self.user = self.csrf = None
        cookies = SimpleCookie()
        try:
            cookies.load(env.get("HTTP_COOKIE", ""))
        except CookieError:
            pass
        self.session = cookies["makao"].value if "makao" in cookies else ""
        if self.session:
            row = db.execute("SELECT u.*, s.csrf FROM sessions s JOIN users u ON u.id = s.user_id"
                             " WHERE s.token_hash = ? AND s.expires > ?",
                             (digest(self.session), core.stamp(core.now()))).fetchone()
            if row:
                self.user, self.csrf = row, row["csrf"]

    def read_body(self):
        size = int(self.env.get("CONTENT_LENGTH") or 0)
        if size > MAX_UPLOAD + 100_000:
            raise Reply(message_page("That file is too large", "Upload a file smaller than 8 MB."), "413 Content Too Large")
        body, kind = self.env["wsgi.input"].read(size), self.env.get("CONTENT_TYPE", "")
        if kind.startswith("multipart/form-data"):
            self.form, self.files = read_multipart(body, kind)
        else:
            self.many = parse_qsl(body.decode("utf-8", "replace"), keep_blank_values=True, max_num_fields=5000)
            self.form = dict(self.many)

    def text(self, key, limit=200):
        return " ".join(self.form.get(key, "").split())[:limit]

    def need(self, key, label):
        value = self.text(key)
        if not value:
            raise Problem(f"{label}: this can't be empty.")
        return value

    def form_key(self):
        key = self.form.get("form_key", "")
        if not re.fullmatch(r"[0-9a-f]{32}", key):
            raise Problem("This form has expired. Please fill it in again.")
        return key

    @property
    def admin(self):
        return bool(self.user) and self.user["role"] == "admin"


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


ROUTES = []


def route(pattern, who="signed-in"):
    """who: public, signed-in (reviewers may look), or admin."""
    def keep(function):
        ROUTES.append((re.compile(pattern), who, function))
        return function
    return keep


# ---- page pieces ----

MARK = Html('<svg viewBox="0 0 18 24" aria-hidden="true"><path fill="currentColor" d="M0 24V9a9 9 0 0 1 18 0v15z"/>'
            '<path fill="#cf9f4e" d="M9 0a9 9 0 0 1 9 9v15H9z"/></svg>')

FONT = "https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..800&display=swap"
BARE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><meta name="robots" content="noindex"><meta name="theme-color" content="#0a2c30">
<title>{title} | Makao</title><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin><link rel="stylesheet" href="{font}">
<link rel="stylesheet" href="{css}"></head><body>{body}<script src="{js}"></script></body></html>"""

ICONS = {"Home": "M4 21V10a8 8 0 0 1 16 0v11zM12 2v19M4 12h16", "Receipts": "M5 2h14v20l-3-2-2 2-2-2-2 2-2-2-3 2zM9 8h6M9 13h6",
         "Messages": "M3 4h18v13H10l-5 4v-4H3zM8 10h8", "More": "M4 6h16M4 12h16M4 18h10", "Search": "M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM15 15l6 6"}


def icon(name):
    return html('<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="{d}"/></svg>', d=ICONS[name])


def bare(title, body):
    return html(BARE, css=asset("app.css"), js=asset("app.js"), title=title, body=body, font=FONT)


def message_page(title, text):
    return bare(title, html('<main class="gate">{b}<div class="gate-box"><p class="brand">{m}Makao</p><h1>{title}</h1><p>{text}</p><p><a class="button" href="/">Go to the home page</a></p></div></main>',
                            b=scene.backdrop(), m=MARK, title=title, text=text))


def page(r, title, body, hero=NONE, error=None, aside=NONE, kind=""):
    """hero sits on the dusk sky beside the title; aside becomes a second column on wide screens."""
    section = "/" + r.path.strip("/").split("/")[0]
    section = {"/tenants": "/", "/reminders": "/messages", "/upload": "/receipts"}.get(section, section)
    if section not in ("/", "/receipts", "/messages"):
        section = "/more"
    nav = [html('<a href="{u}"{on}>{i}<span>{t}</span></a>', u=u, t=t, i=icon(t), on=Html(' aria-current="page"') if section == u else NONE)
           for u, t in (("/", "Home"), ("/receipts", "Receipts"), ("/messages", "Messages"), ("/more", "More"))]
    note = NOTES.get(r.query.get("note", ""))
    main = html('<div class="cols"><div>{b}</div><aside>{a}</aside></div>', b=body, a=aside) if aside else body
    return Reply(bare(title, html(
        '<a class="skip" href="#main">Skip to content</a><header class="sky {kind}">{line}<div class="bar"><a class="brand" href="/">{mark}Makao</a><nav aria-label="Main">{nav}</nav>'
        '<button class="find" type="button" id="find">{s}<span>Search</span><kbd>Ctrl K</kbd></button></div><div class="hero"><h1>{title}</h1>{hero}</div></header>'
        '<main id="main" class="{kind}">{note}{error}{main}</main><dialog id="palette" aria-label="Search"><form method="dialog"><label class="sr" for="ask">Search tenants, receipts and pages</label>'
        '<input id="ask" type="search" autocomplete="off" placeholder="Tenant, unit, receipt or M-Pesa code"></form><div id="found" aria-live="polite"></div></dialog>'
        '<dialog id="panel" aria-label="Tenant details"><div class="panel-bar"><a class="full" href="/">Open full page</a><button type="button" class="close">Close</button></div><div id="panel-body"></div></dialog>'
        '<div id="tip" role="presentation" hidden><b></b><span></span></div>',
        kind=kind, line=scene.SKYLINE, mark=MARK, nav=nav, s=icon("Search"), title=title, hero=hero, main=main,
        note=html('<p class="note" role="status">{n}</p>', n=note) if note else NONE,
        error=html('<p class="error" role="alert">{e}</p>', e=error) if error else NONE)),
        "400 Bad Request" if error else "200 OK")


def form(r, action, body, button, files=False, danger=False):
    return html('<form method="post" action="{a}"{enc}><input type="hidden" name="csrf" value="{c}">{b}'
                '<button class="button{d}">{t}</button></form>', a=action, c=r.csrf or "", b=body, t=button,
                enc=Html(' enctype="multipart/form-data"') if files else NONE, d=" danger" if danger else "")


def field(label, name, value="", hint="", kind="text", extra=""):
    return html('<label class="field"><span>{l}</span><input name="{n}" type="{k}" value="{v}"{x}>{h}</label>',
                l=label, n=name, v=value, k=kind, x=Html(" " + extra if extra else ""),
                h=html("<small>{h}</small>", h=hint) if hint else NONE)


def choice(label, name, options, value=""):
    return html('<label class="field"><span>{l}</span><select name="{n}">{o}</select></label>', l=label, n=name, o=[
        html('<option value="{v}"{s}>{t}</option>', v=v, t=t, s=Html(" selected") if v == value else NONE) for v, t in options])


def windows(items):
    return html('<ol class="windows">{w}</ol>', w=[
        html('<li class="{s}{n}">{l}<span class="sr"> {say}</span></li>', s=w["state"], n=" now" if w["now"] else "", l=w["label"],
             say={"paid": "paid", "part": "part paid", "": "not paid"}[w["state"]]) for w in items])


def key_field():
    return html('<input type="hidden" name="form_key" value="{k}">', k=secrets.token_hex(16))


def standing(balance):
    if balance > 0:
        return html('<b class="owes">{m} owed</b>', m=money(balance))
    return html("<b>{t}</b>", t=f"{money(balance)} ahead" if balance < 0 else "Paid up")


def get_tenant(r, tenant_id):
    row = r.db.execute("SELECT * FROM tenants WHERE id = ?", (int(tenant_id),)).fetchone()
    if not row:
        raise Reply(message_page("Tenant not found", "Check the link and try again."), "404 Not Found")
    return row


def get_payment(r, payment_id):
    row = r.db.execute("SELECT * FROM payments WHERE id = ?", (int(payment_id),)).fetchone()
    if not row:
        raise Reply(message_page("Receipt not found", "Check the link and try again."), "404 Not Found")
    return row


# ---- signing in ----

@route(r"/login", "public")
def login(r):
    error, name = None, r.text("username", 60)
    if r.method == "POST":
        who = f"{name.lower()}|{r.env.get('REMOTE_ADDR', '')}"
        since = core.stamp(core.now() - timedelta(minutes=15))
        r.db.execute("DELETE FROM login_failures WHERE at < ?", (since,))
        tries = r.db.execute("SELECT COUNT(*) FROM login_failures WHERE who = ?", (who,)).fetchone()[0]
        if tries >= 8:
            error = "Too many attempts. Wait 15 minutes and try again."
        else:
            user = r.db.execute("SELECT * FROM users WHERE username = ?", (name,)).fetchone()
            good = core.check_password(r.form.get("password", "")[:200], user["password"] if user else NO_ACCOUNT)
            if user and good:
                r.db.execute("DELETE FROM login_failures WHERE who = ?", (who,))
                raise go("/", headers=[("Set-Cookie", start_session(r, user["id"]))])
            r.db.execute("INSERT INTO login_failures VALUES (?, ?)", (who, core.stamp(core.now())))
            error = "That username or password is not right."
    body = html('<main class="gate">{back}<div class="gate-box"><p class="brand">{mark}Makao</p><h1>Rent, at a glance.</h1>{demo}{error}'
                '<form method="post" action="/login">{u}{p}<button class="button">Sign in</button></form></div></main>', mark=MARK, back=scene.backdrop(),
                error=html('<p class="error" role="alert">{e}</p>', e=error) if error else NONE,
                demo=html('<p class="note">Demo with made-up data. Username <b>{u}</b>, password <b>{p}</b></p>',
                          u=r.config["demo"][0], p=r.config["demo"][1]) if r.config["demo"] else NONE,
                u=field("Username", "username", name, extra='autocomplete="username" autocapitalize="none" required'),
                p=field("Password", "password", kind="password", extra='autocomplete="current-password" required'))
    return Reply(bare("Sign in", body), "400 Bad Request" if error else "200 OK")


def start_session(r, user_id):
    token, moment = secrets.token_urlsafe(32), core.now()
    r.db.execute("DELETE FROM sessions WHERE expires < ?", (core.stamp(moment),))
    r.db.execute("INSERT INTO sessions VALUES (?, ?, ?, ?)",
                 (digest(token), user_id, secrets.token_urlsafe(24), core.stamp(moment + timedelta(days=14))))
    secure = "; Secure" if r.config["base_url"].startswith("https://") else ""
    return f"makao={token}; Path=/; HttpOnly; SameSite=Lax; Max-Age=1209600{secure}"


@route(r"/logout")
def logout(r):
    if r.method == "POST":
        r.db.execute("DELETE FROM sessions WHERE token_hash = ?", (digest(r.session),))
    return go("/login", headers=[("Set-Cookie", "makao=; Path=/; HttpOnly; Max-Age=0")])


# ---- home ----

def asks(r):
    """Tenants waiting for all their receipts for a year."""
    waiting = r.db.execute("SELECT y.*, t.name, t.property, t.unit FROM year_links y JOIN tenants t ON t.id = y.tenant_id"
                           " WHERE y.asked IS NOT NULL ORDER BY y.asked").fetchall() if r.admin else []
    return html('<section class="asks"><h2>Receipt requests</h2><ul>{l}</ul></section>', l=[
        html('<li><span><b>{n}</b><small>{h}. All {y} receipts, asked {d}</small></span><a class="button" href="/tenants/{i}/year/{y}">Send</a></li>',
             n=w["name"], h=f"{w['property']}, {w['unit']}", y=w["year"], d=day_text(w["asked"]), i=w["tenant_id"]) for w in waiting]) if waiting else NONE


@route(r"/")
def home(r):
    month, rows = core.this_month(), []
    for t in r.db.execute("SELECT * FROM tenants ORDER BY property COLLATE NOCASE, unit COLLATE NOCASE").fetchall():
        a = core.account(r.db, t)
        if not (t["ended"] and t["ended"] < month and a["balance"] <= 0):
            rows.append((t, a))
    if not rows:
        return page(r, "Your street is empty", NONE, html('<p class="lead">Every tenant you add becomes a window in a building here. It lights up when their rent is paid.</p>{b}',
                    b=Html('<p><a class="button light" href="/tenants/new">Add your first tenant</a></p>') if r.admin else NONE), kind="home vacant")
    due = sum(a["charges"].get(month, 0) for _, a in rows)
    got = sum(a["cover"].get(month, (0, 0))[0] for _, a in rows if month in a["charges"])
    states = [core.state(a["cover"], month) for _, a in rows if month in a["charges"]]
    keys = [html('<li><i class="mini {s}"></i><b>{n}</b> {t}</li>', s=s or "unpaid", n=states.count(s), t=t)
            for s, t in (("paid", "paid"), ("part", "part paid"), ("", "not paid"))]
    hero = html('<div class="tally">{got}<p class="of">of {due} rent collected</p><progress max="{d}" value="{g}">{pc}</progress>'
                '<ul class="legend">{k}</ul></div>{street}', got=big_money(got), due=money(due), d=due or 1, g=got, pc=f"{got * 100 // (due or 1)}%", k=keys, street=scene.street(rows, month))
    rows.sort(key=lambda x: -x[1]["balance"])
    owing = [a["balance"] for _, a in rows if a["balance"] > 0]
    today = core.reminder_today()
    remind = html('<section class="remind{on}"><p class="big">{day}</p><div><h2>{t}</h2><p>{x}</p>{b}</div></section>', on=" on" if today else "", day="5th",
                  t="Reminder day is today" if today else f"Next reminders: {core.next_reminder_day()}",
                  x=f"{len(owing)} {'tenant owes' if len(owing) == 1 else 'tenants owe'} {money(sum(owing))} in all." if owing else "Nobody owes rent right now.",
                  b=html('<a class="{c}" href="/reminders">{t}</a>', c="button" if today and owing else "", t=f"Remind {len(owing)} who owe" if today and owing else "See the messages") if r.admin else NONE)
    latest = r.db.execute("SELECT p.*, t.name FROM payments p JOIN tenants t ON t.id = p.tenant_id WHERE p.cancelled IS NULL ORDER BY p.paid_at DESC, p.id DESC LIMIT 6").fetchall()
    recent = html('<section class="recent"><h2>Latest receipts</h2><ul>{l}</ul><a href="/receipts">All receipts</a></section>', l=[
        html('<li><a href="/receipts/{i}"><span>{n}</span><b>{m}</b><small>{d}, {w}</small></a></li>', i=p["id"], n=p["name"], m=money(p["amount"]), d=day_text(p["paid_at"]), w=p["method"])
        for p in latest]) if latest else NONE
    tools = Html('<div class="tools"><a class="button" href="/tenants/new">Add tenant</a><a class="button plain" href="/upload">Upload past receipts</a></div>') if r.admin else NONE
    return page(r, month_name(month), html("{q}{t}{l}", q=asks(r), t=tools, l=scene.ledger(rows, r.admin)), hero, aside=html("{a}{b}{c}", a=remind, b=scene.chart(r.db), c=recent), kind="home")


@route(r"/find")
def find(r):
    """Results for the quick search box."""
    text = r.query.get("q", "").strip().lower()[:60]
    pages = [("/", "Home"), ("/receipts", "Receipts"), ("/messages", "Messages"), ("/history", "History"), ("/password", "Change my password")]
    if r.admin:
        pages += [("/tenants/new", "Add tenant"), ("/reminders", "Reminders"), ("/upload", "Upload past receipts"), ("/people", "People and access"), ("/settings", "Settings")]
    hits = [("Pages", u, t, "") for u, t in pages if text in t.lower()]
    if text:
        people = r.db.execute("SELECT * FROM tenants WHERE instr(lower(name || ' ' || unit || ' ' || property || ' ' || phone), ?) ORDER BY name LIMIT 6", (text,))
        found = [("Tenants", f"/tenants/{t['id']}", t["name"], f"{t['property']}, {t['unit']}") for t in people]
        found += [("Receipts", f"/receipts/{p['id']}", f"{receipt_number(p['id'])}, {money(p['amount'])}", f"{p['name']}, {day_text(p['paid_at'])}") for p in
                  search_receipts(r.db, text, 5)]
        hits = found + hits
    groups = {}
    for group, url, title, more in hits:
        groups.setdefault(group, []).append(html('<li><a href="{u}"><b>{t}</b><span>{m}</span></a></li>', u=url, t=title, m=more))
    return Reply(html("{g}", g=[html("<h2>{n}</h2><ul>{i}</ul>", n=n, i=i) for n, i in groups.items()] or Html("<p>Nothing found. Try a name, unit or code.</p>")))


# ---- tenants ----

def tenant_fields(v, locked=False):
    return html("{a}{b}{c}{d}{e}{f}{g}{h}",
                a=field("Full name", "name", v.get("name", ""), extra="required"),
                b=field("Phone", "phone", v.get("phone", ""), "Receipts and reminders are texted here.", "tel", "required"),
                c=field("Property", "property", v.get("property", ""), "Spell it the same way for every tenant in the building.", extra="required"),
                d=field("House or unit", "unit", v.get("unit", ""), extra="required"),
                e=field("Monthly rent (KES)", "rent", v.get("rent", ""),
                        "If you change it, the new rent starts next month." if v.get("id") else "", extra='inputmode="decimal" required'),
                f=NONE if locked else field("First month to charge", "start", v.get("start", core.this_month()),
                                            "Makao charges rent from this month on.", "month", "required"),
                g=NONE if locked else field("Owed from before (KES)", "opening", v.get("opening", "0"),
                                            "Unpaid rent from before that month. Leave 0 if none.", extra='inputmode="decimal"'),
                h=field("Last month, if moving out", "ended", v.get("ended", ""), "Leave empty while they live there.", "month") if v.get("id") else NONE)


def read_tenant(r, locked=False):
    t = {"name": r.need("name", "Full name"), "phone": core.parse_phone(r.form.get("phone")),
         "property": r.need("property", "Property"), "unit": r.need("unit", "House or unit"),
         "rent": core.parse_money(r.form.get("rent"), "Monthly rent"),
         "ended": core.parse_month(r.form["ended"]) if r.form.get("ended") else None}
    if not locked:
        t["start"] = core.parse_month(r.form.get("start"))
        t["opening"] = core.parse_money(r.form.get("opening") or "0", "Owed from before", allow_zero=True)
        if not core.add_months(core.this_month(), -120) <= t["start"] <= core.add_months(core.this_month(), 24):
            raise Problem("First month to charge: choose a month within the last 10 years or next 2 years.")
    return t


@route(r"/tenants/new", "admin")
def tenant_new(r):
    error = None
    if r.method == "POST":
        try:
            t = read_tenant(r)
            with core.changing(r.db):
                new = r.db.execute("INSERT INTO tenants (name, phone, property, unit, rent, start, opening) VALUES (?, ?, ?, ?, ?, ?, ?)",
                                   (t["name"], t["phone"], t["property"], t["unit"], t["rent"], t["start"], t["opening"])).lastrowid
                core.bill_months(r.db)
                core.log(r.db, r.user["name"], "Added tenant", f"{t['name']}, {t['property']} {t['unit']}, rent {money(t['rent'])}")
            return go(f"/tenants/{new}", "saved")
        except Problem as problem:
            error = problem
    return page(r, "Add tenant", form(r, "/tenants/new", tenant_fields(r.form), "Add tenant"), error=error)


@route(r"/tenants/(\d+)/edit", "admin")
def tenant_edit(r, tenant_id):
    old, error = get_tenant(r, tenant_id), None
    locked = bool(r.db.execute("SELECT 1 FROM payments WHERE tenant_id = ? AND counts = 1", (old["id"],)).fetchone())
    values = {**dict(old), "rent": money(old["rent"])[4:], "opening": money(old["opening"])[4:], "ended": old["ended"] or ""}
    if r.method == "POST":
        values.update(r.form)
        try:
            t = {**dict(old), **read_tenant(r, locked)}
            if t["ended"] and t["ended"] < t["start"]:
                raise Problem("Last month: this is before the first month charged.")
            with core.changing(r.db):
                r.db.execute("UPDATE tenants SET name = ?, phone = ?, property = ?, unit = ?, rent = ?, start = ?, opening = ?, ended = ? WHERE id = ?",
                             (t["name"], t["phone"], t["property"], t["unit"], t["rent"], t["start"], t["opening"], t["ended"], old["id"]))
                if not locked and t["start"] != old["start"]:
                    r.db.execute("DELETE FROM charges WHERE tenant_id = ?", (old["id"],))
                if t["ended"]:
                    r.db.execute("DELETE FROM charges WHERE tenant_id = ? AND month > ?", (old["id"], t["ended"]))
                core.bill_months(r.db)
                core.refresh_receipts(r.db, old["id"])
                changes = [f"{k}: {old[k] or 'none'} changed to {t[k] or 'none'}" if k not in ("rent", "opening") else
                           f"{k}: {money(old[k])} changed to {money(t[k])}" for k in old.keys() if old[k] != t[k]]
                if changes:
                    core.log(r.db, r.user["name"], f"Edited tenant {old['name']}", "; ".join(changes))
            return go(f"/tenants/{old['id']}", "saved")
        except Problem as problem:
            error = problem
    return page(r, f"Edit {old['name']}", form(r, r.path, tenant_fields(values, locked), "Save changes"), error=error)


def receipt_list(rows, show="tenant"):
    if not rows:
        return Html("<p>No receipts yet.</p>")
    items = []
    for p in rows:
        d = json.loads(p["receipt"])
        items.append(html('<li{c}><a href="/receipts/{i}"><span><b>{t}</b><small>{n}, {day}{x}</small></span><b>{m}</b></a></li>',
                          i=p["id"], t=d[show], n=receipt_number(p["id"]), day=day_text(p["paid_at"]), m=money(p["amount"]),
                          c=Html(' class="gone"') if p["cancelled"] else NONE,
                          x=", cancelled" if p["cancelled"] else ", for records only" if not p["counts"] else ""))
    return html('<ul class="list">{i}</ul>', i=items)


def statement(db, t):
    """Every charge and payment in date order with the balance after each, newest first."""
    lines = [(t["start"] + "-01", 0, "Owed from before Makao", t["opening"], 0, None)] if t["opening"] else []
    for c in db.execute("SELECT * FROM charges WHERE tenant_id = ?", (t["id"],)):
        lines.append((c["month"] + "-01", 1, f"{month_name(c['month'])} rent", c["amount"], 0, None))
    for p in db.execute("SELECT * FROM payments WHERE tenant_id = ? AND counts = 1 AND cancelled IS NULL", (t["id"],)):
        lines.append((p["paid_at"][:10], 2, f"{p['method']} {p['reference']}".strip(), 0, p["amount"], p["id"]))
    balance, rows = 0, []
    for day, _, what, charged, paid, number in sorted(lines, key=lambda l: (l[0], l[1], l[5] or 0)):
        balance += charged - paid
        rows.append(html('<tr class="{c}"><td>{d}</td><th scope="row">{w}{n}</th><td class="n">{a}</td><td class="n in">{p}</td><td class="n">{b}</td></tr>', c="pay" if paid else "charge", d=day_text(day), w=what,
                         n=html(' <a href="/receipts/{i}">{r}</a>', i=number, r=receipt_number(number)) if number else NONE, a=money(charged)[4:] if charged else "",
                         p=money(paid)[4:] if paid else "", b=("-" if balance < 0 else "") + money(balance)[4:]))
    return html('<div class="scroll"><table class="statement"><thead><tr><th>Date</th><th>What</th><th class="n">Charged</th><th class="n">Paid</th><th class="n">Balance</th></tr></thead><tbody>{r}</tbody></table></div>', r=rows[::-1])


@route(r"/tenants/(\d+)")
def tenant_view(r, tenant_id):
    t = get_tenant(r, tenant_id)
    a, year = core.account(r.db, t), core.this_month()[:4]
    hero = html('<div class="tally"><p class="lead">{h}</p>{b}<p class="of">{w}</p></div><div class="wall">{win}<p>{y}</p></div>', h=f"{t['property']}, {t['unit']}",
                b=big_money(a["balance"]), w="owed today" if a["balance"] > 0 else "paid ahead" if a["balance"] < 0 else "owed, all paid up", y=year,
                win=windows(core.year_windows(a["cover"], year)))
    tools = html('<div class="tools"><a class="button" href="/tenants/{i}/pay">Record payment</a>{rem}<a class="button plain" href="/tenants/{i}/edit">Edit tenant</a></div>', i=t["id"],
                 rem=Html('<a class="button plain" href="/reminders">Send reminder</a>') if a["balance"] > 0 and core.reminder_today() else NONE) if r.admin else NONE
    facts = [("Phone", t["phone"]), ("Monthly rent", money(t["rent"])), ("Charged from", month_name(t["start"]))]
    if t["ended"]:
        facts.append(("Last month", month_name(t["ended"])))
    other = r.db.execute("SELECT * FROM payments WHERE tenant_id = ? AND (counts = 0 OR cancelled IS NOT NULL) ORDER BY paid_at DESC", (t["id"],)).fetchall()
    sent = r.db.execute("SELECT * FROM messages WHERE tenant_id = ? ORDER BY id DESC LIMIT 4", (t["id"],)).fetchall()
    years = core.receipt_years(r.db, t["id"])
    aside = html("<h2>Details</h2>{f}{y}{m}{o}", f=fact_list(facts),
                 y=html('<h2>Receipts for a year</h2><div class="tools">{b}</div>', b=[
                     html('<a class="button plain" href="/tenants/{i}/year/{y}">{y}</a>', i=t["id"], y=y) for y in years]) if years else NONE,
                 m=html("<h2>Latest texts</h2>{b}", b=[bubble(m["body"], f"{day_text(m['created'])}, {SAID[m['status']].lower()}") for m in sent]) if sent else NONE,
                 o=html("<h2>Past and cancelled receipts</h2>{l}", l=receipt_list(other)) if other else NONE)
    return page(r, t["name"], html("{t}<h2>Statement</h2>{s}", t=tools, s=statement(r.db, t)), hero, aside=aside, kind="tenant")


def asset(name):
    """The address changes whenever the file does, so nobody is left with an old saved copy."""
    return f"/static/{name}?v={int(os.path.getmtime(os.path.join(HERE, 'static', name)))}"


def big_money(cents):
    return html('<p class="amount"><i>KES</i>{m}</p>', m=money(cents)[4:])


def bubble(text, under):
    return html('<div class="sms"><p>{t}</p><small>{u}</small></div>', t=text, u=under)


@route(r"/tenants/(\d+)/year/(\d{4})")
def tenant_year(r, tenant_id, year):
    t = get_tenant(r, tenant_id)
    if r.method == "POST":
        core.year_answered(r.db, t["id"], year)
        return go(f"/tenants/{t['id']}", "dismissed")
    found = core.year_receipts(r.db, t["id"], year)
    if not found:
        raise Problem("There are no receipts for that year.")
    tools = extra = NONE
    if r.admin:
        link = core.year_link(r.db, t["id"], year)
        text = sms.year_text(r.config, core.settings(r.db), t, link)
        kind = f"Year&year={year}"
        tools = html('<div class="tools">{s}{w}<a class="button plain" href="/y/{k}">Open</a></div>', s=phone_button(r, t, kind, text, "Text from my phone"),
                     w=phone_button(r, t, kind, text, "WhatsApp", True, sms.whatsapp_link), k=link["token"])
        extra = html("<h2>What they will get</h2>{b}{f}", b=bubble(text, f"{sms.parts(text)} SMS"),
                     f=html("<p>{n} asked for these on {d}.</p>{f}", n=t["name"], d=day_text(link["asked"]),
                            f=form(r, r.path, NONE, "Dismiss request", danger=True)) if link["asked"] else NONE)
    return page(r, f"{year} receipts", html("{t}{l}", t=tools, l=receipt_list(found, "period")),
                html('<div class="tally"><p class="lead">{n}, {h}</p>{a}<p class="of">received on {c}</p></div>', n=t["name"], h=f"{t['property']}, {t['unit']}",
                     a=big_money(sum(p["amount"] for p in found)), c=how_many(len(found))), aside=extra, kind="year")


def house(unit):
    return f"House {unit}" if re.match(r"G?\d", unit) else unit


def help_line(contact):
    return html('<p class="help">Something not right? Call <a href="tel:{t}">{c}</a></p>', c=contact, t=re.sub(r"[^\d+]", "", contact)) if contact else NONE


def how_many(count):
    return f"{count} receipt{'' if count == 1 else 's'}"


def local_phone(phone):
    """+254700000099 as people here write it: 0700 000 099."""
    n = "0" + phone[4:] if phone.startswith("+254") else phone
    return f"{n[:4]} {n[4:7]} {n[7:]}" if len(n) == 10 else n


def fact_list(facts):
    return html("<dl>{f}</dl>", f=[html("<div><dt>{a}</dt><dd>{b}</dd></div>", a=a, b=b) for a, b in facts])


# ---- payments and receipts ----

def payment_fields(v, month=False):
    return html("{a}{b}{c}{d}{m}", a=field("Amount (KES)", "amount", v.get("amount", ""), extra='inputmode="decimal" required'),
                b=choice("How it was paid", "method", [(m, m) for m in METHODS] + (
                    [(v["method"], v["method"])] if v.get("method") and v["method"] not in METHODS else []), v.get("method", "M-Pesa")),
                c=field("M-Pesa or bank code", "reference", v.get("reference", ""), "Needed for M-Pesa. Leave empty for cash.", extra='autocapitalize="characters"'),
                d=field("Paid on", "paid_at", v.get("paid_at", core.now().strftime("%Y-%m-%dT%H:%M")), kind="datetime-local", extra="required"),
                m=field("Rent for which month", "month", v.get("month") or "", kind="month", extra="required") if month else NONE)


def read_payment(r, month=False):
    try:
        when = datetime.fromisoformat(r.form.get("paid_at", "")).replace(tzinfo=None)
    except ValueError:
        raise Problem("Paid on: choose a date and time.")
    if when > core.now().replace(tzinfo=None) + timedelta(minutes=10):
        raise Problem("Paid on: this is in the future.")
    p = {"amount": core.parse_money(r.form.get("amount"), "Amount"), "method": r.text("method", 30) or "Cash",
         "reference": re.sub(r"\s", "", r.form.get("reference", "")).upper()[:30], "paid_at": core.stamp(when),
         "month": core.parse_month(r.form.get("month")) if month else None}
    if p["method"] == "M-Pesa" and not re.fullmatch(r"[A-Z0-9]{8,12}", p["reference"]):
        raise Problem("M-Pesa code: enter the code from the M-Pesa message, such as TLE4X7Q2RS.")
    return p


@route(r"/tenants/(\d+)/pay", "admin")
def pay(r, tenant_id):
    t, error = get_tenant(r, tenant_id), None
    if r.method == "POST":
        try:
            p = {**read_payment(r), "received_by": r.user["name"]}
            payment_id, new = core.record_payment(r.db, t["id"], r.form_key(), p, r.user["name"], r.files.get("original"))
            note = "paid"
            if new and r.form.get("text") and r.config["mode"] != "phone":
                note += "-" + sms.send(r.db, r.config, t, "Receipt", sms.receipt_text(r.config, get_payment(r, payment_id)))
            return go(f"/receipts/{payment_id}", note)
        except Problem as problem:
            error = problem
    balance = core.account(r.db, t)["balance"]
    values = r.form or {"amount": money(balance if balance > 0 else t["rent"])[4:]}
    body = html('{k}{f}{o}{t}', k=key_field(), f=payment_fields(values), o=original_field(),
                t=Html("<p>After saving, you can text the receipt from your phone.</p>") if r.config["mode"] == "phone" else
                html('<label class="tick"><input type="checkbox" name="text" value="1" checked> Text the receipt to {p}</label>', p=t["phone"]))
    try:
        preview = payment_preview(r.db, t, core.parse_money(values.get("amount"), "Amount"))
    except Problem as problem:
        preview = html("<p>{p}</p>", p=problem)
    return page(r, f"Payment from {t['name']}", form(r, r.path, body, "Save payment", files=True), error=error, kind="pay",
                aside=html('<div class="wall live" data-preview="/tenants/{i}/preview" aria-live="polite">{p}</div>', i=t["id"], p=preview))


def payment_preview(db, t, amount):
    a = core.account(db, t)
    said = core.work_out(t, a["charges"], a["paid"], {"counts": 1, "amount": amount, "paid_at": core.stamp(core.now())})
    return html("<h2>{m} covers</h2><p class=\"covers\">{p}</p>{w}<p>{r}</p>", m=money(amount), p=said["period"], w=windows(said["windows"]), r=f"After this, {said['year']}: {said['record'][0].lower()}{said['record'][1:]}.")


@route(r"/tenants/(\d+)/preview", "admin")
def pay_preview(r, tenant_id):
    t = get_tenant(r, tenant_id)
    try:
        return Reply(payment_preview(r.db, t, core.parse_money(r.query.get("amount"), "Amount")))
    except Problem:
        return Reply(Html('<p class="covers">Enter an amount to see which months it pays for.</p>'))


def original_field():
    return field("Photo or PDF of the original (optional)", "original", kind="file",
                 hint="Only people who sign in can see it.", extra='accept="image/jpeg,image/png,image/webp,application/pdf"')


@route(r"/receipts")
def receipts(r):
    find = r.query.get("q", "").strip()[:60]
    rows = search_receipts(r.db, find, 200)
    year = core.this_month()[:4]
    total, count = r.db.execute("SELECT COALESCE(SUM(amount), 0), COUNT(*) FROM payments WHERE cancelled IS NULL AND counts = 1 AND substr(paid_at, 1, 4) = ?", (year,)).fetchone()
    tools = Html('<div class="tools"><a class="button" href="/upload">Upload past receipts</a><a class="button plain" href="/receipts.csv">Download all</a></div>') if r.admin else NONE
    search = html('<form class="search" action="/receipts"><label class="sr" for="q">Search receipts</label>'
                  '<input id="q" name="q" type="search" value="{q}" placeholder="Name, unit, M-Pesa code or number"><button class="button plain">Search</button></form>', q=find)
    lines = [html('<tr{c}><td><a href="/receipts/{i}">{n}</a></td><th scope="row">{t}<small>{h}</small></th><td>{d}</td><td>{m}<small>{code}</small></td><td>{s}</td><td class="n"><b>{a}</b></td></tr>',
                  c=Html(' class="gone"') if p["cancelled"] else NONE, i=p["id"], n=receipt_number(p["id"]), t=json.loads(p["receipt"])["tenant"], h=json.loads(p["receipt"])["home"],
                  d=day_text(p["paid_at"]), m=p["method"], code=p["reference"], a=money(p["amount"]),
                  s="Cancelled" if p["cancelled"] else "Records only" if not p["counts"] else "Corrected" if p["corrected"] else "") for p in rows]
    table = html('<div class="scroll"><table class="receipts"><thead><tr><th>Receipt</th><th>Tenant</th><th>Paid on</th><th>How</th><th>Note</th><th class="n">Amount</th></tr></thead><tbody>{l}</tbody></table></div>', l=lines) if rows else Html("<p>No receipts found.</p>")
    return page(r, "Receipts", html('<div class="between">{s}{t}</div>{l}{more}', t=tools, s=search, l=table,
                                   more=Html("<p>Showing the latest 200. Search to find older ones.</p>") if len(rows) == 200 else NONE),
                html('<div class="tally">{t}<p class="of">received in {y}, on {n} receipts</p></div>', t=big_money(total), y=year, n=count))


def search_receipts(db, find, limit):
    number = re.fullmatch(r"(?:RCPT-)?0*(\d{1,9})", find, re.I)
    return db.execute(
        "SELECT p.*, t.name FROM payments p JOIN tenants t ON t.id = p.tenant_id WHERE ? = '' OR p.id = ? OR p.old_number = ?"
        " OR p.reference = upper(?) OR instr(lower(t.name || ' ' || t.unit || ' ' || t.property), lower(?))"
        " ORDER BY p.paid_at DESC, p.id DESC LIMIT ?",
        (find, int(number.group(1)) if number else -1, find, find, find, limit)).fetchall()


@route(r"/receipts\.csv", "admin")
def receipts_csv(r):
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["receipt", "tenant", "home", "amount", "paid_on", "method", "code", "received_by", "old_number", "status"])
    safe = lambda text: "'" + text if text[:1] in ("=", "+", "-", "@", "\t") else text  # stop Excel running text as a formula
    for p in r.db.execute("SELECT * FROM payments ORDER BY id"):
        d = json.loads(p["receipt"])
        writer.writerow([receipt_number(p["id"]), safe(d["tenant"]), safe(d["home"]), f"{p['amount'] / 100:.2f}", p["paid_at"],
                         safe(p["method"]), safe(p["reference"]), safe(d["received_by"]), safe(p["old_number"]),
                         "cancelled" if p["cancelled"] else "counted" if p["counts"] else "records only"])
    return Reply("\ufeff" + out.getvalue(), kind="text/csv; charset=utf-8",
                 headers=[("Content-Disposition", 'attachment; filename="makao-receipts.csv"')])


@route(r"/receipts/(\d+)")
def receipt_view(r, payment_id):
    p = get_payment(r, payment_id)
    d = json.loads(p["receipt"])
    has_file = r.db.execute("SELECT 1 FROM files WHERE payment_id = ?", (p["id"],)).fetchone()
    facts = [("Tenant", d["tenant"]), ("Home", d["home"]), ("Paid on", day_text(p["paid_at"], True)), ("Method", p["method"]),
             ("Code", p["reference"] or "None"), ("Received by", d["received_by"] or "Not recorded")]
    if p["old_number"]:
        facts.append(("Old receipt number", p["old_number"]))
    if p["cancelled"]:
        facts.append(("Cancelled", f"{day_text(p['cancelled'])}: {p['cancel_reason']}"))
    tools = html('<div class="tools"><a class="button" href="/r/{t}" target="_blank">Open receipt</a>{s}{f}{e}</div>', t=p["token"],
                 s=phone_button(r, get_tenant(r, p["tenant_id"]), f"Receipt&payment={p['id']}", sms.receipt_text(r.config, p), "Text from my phone", True)
                 if r.admin and r.config["mode"] == "phone" and not p["cancelled"] else NONE,
                 f=html('<a class="button plain" href="/receipts/{i}/original" target="_blank">See original</a>', i=p["id"]) if has_file else NONE,
                 e=html('<a class="button plain" href="/receipts/{i}/correct">Correct</a>', i=p["id"]) if r.admin and not p["cancelled"] else NONE)
    past = r.db.execute("SELECT * FROM history WHERE payment_id = ? ORDER BY id DESC", (p["id"],)).fetchall()
    extra = NONE
    if r.admin and not p["cancelled"]:
        extra = html("<h2>{h}</h2>{a}<h2>Cancel this receipt</h2><p>Use this when a payment never happened or was entered twice. "
                     "The receipt stays on record, marked as cancelled.</p>{c}", h="Replace the original" if has_file else "Attach the original",
                     a=form(r, f"/receipts/{p['id']}/original", original_field(), "Upload", files=True),
                     c=form(r, f"/receipts/{p['id']}/cancel", field("Reason", "reason", extra="required"), "Cancel receipt", danger=True))
    return page(r, receipt_number(p["id"]), html('{t}{f}<p><a href="/tenants/{i}">Open tenant</a></p><h2>History</h2>{h}', t=tools, f=fact_list(facts), i=p["tenant_id"], h=history_list(past)),
                html('<div class="tally"><p class="lead">{h}</p>{a}</div><div class="wall">{w}<p>{y}</p></div>', h=d["heading"], a=big_money(p["amount"]), w=windows(d["windows"]), y=d["year"]),
                aside=extra, kind="tenant")


@route(r"/receipts/(\d+)/correct", "admin")
def receipt_correct(r, payment_id):
    p, error = get_payment(r, payment_id), None
    d = json.loads(p["receipt"])
    old = not p["counts"]
    values = {**dict(p), **d, "amount": money(p["amount"])[4:], "paid_at": p["paid_at"][:16]}
    if r.method == "POST":
        values.update(r.form)
        try:
            names = {"tenant": r.need("tenant", "Tenant name"), "home": r.need("home", "Home"), "received_by": r.text("received_by")}
            core.correct_payment(r.db, p["id"], read_payment(r, month=old), names, r.text("reason"), r.user["name"])
            return go(f"/receipts/{p['id']}", "corrected")
        except Problem as problem:
            error = problem
    body = html("{a}{b}{c}{d}{e}", a=payment_fields(values, month=old),
                b=field("Tenant name on receipt", "tenant", values["tenant"], extra="required"),
                c=field("Home on receipt", "home", values["home"], extra="required"),
                d=field("Received by", "received_by", values["received_by"]),
                e=field("Why are you correcting it?", "reason", r.text("reason"), "This is kept in the history.", extra="required"))
    return page(r, f"Correct {receipt_number(p['id'])}", form(r, r.path, body, "Save correction"), error=error)


@route(r"/receipts/(\d+)/cancel", "admin")
def receipt_cancel(r, payment_id):
    p = get_payment(r, payment_id)
    if r.method == "POST":
        core.cancel_payment(r.db, p["id"], r.text("reason"), r.user["name"])
    return go(f"/receipts/{p['id']}", "cancelled")


@route(r"/receipts/(\d+)/original")
def receipt_original(r, payment_id):
    p = get_payment(r, payment_id)
    if r.method == "POST":
        if "original" not in r.files:
            raise Problem("Choose a photo or PDF first.")
        with core.changing(r.db):
            core.attach(r.db, p["id"], r.files["original"])
            core.log(r.db, r.user["name"], f"Attached the original to {receipt_number(p['id'])}", payment_id=p["id"])
        return go(f"/receipts/{p['id']}", "saved")
    row = r.db.execute("SELECT * FROM files WHERE payment_id = ?", (p["id"],)).fetchone()
    if not row:
        raise Reply(message_page("No original attached", "Nothing was uploaded for this receipt."), "404 Not Found")
    return Reply(row["data"], kind=row["type"], headers=[("Content-Disposition", "inline"), ("Cache-Control", "private, no-store")])


@route(r"/upload", "admin")
def upload(r):
    problems, preview = [], NONE
    counts = r.form.get("counts") == "1"
    if r.method == "POST":
        if r.form.get("confirm") and core.already_uploaded(r.db, r.form_key()):
            return go("/receipts", "uploaded")
        data = r.files.get("sheet")
        if data:
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = data.decode("cp1252", "replace")
        else:
            text = r.form.get("sheet_text", "")
        if data and (b"\0" in data or data[:2] == b"PK"):
            found, problems = [], ["This looks like an Excel file. In Excel choose File, Save As, CSV, then upload that file."]
        elif not text.strip():
            found, problems = [], ["Choose a CSV file first."]
        else:
            found, problems = core.read_past_receipts(r.db, text, counts)
        if not problems and r.form.get("confirm"):
            core.save_past_receipts(r.db, found, r.form_key(), r.user["name"])
            return go("/receipts", "uploaded")
        if not problems:
            rows = [html("<tr><td>{d}</td><td>{t}</td><td>{m}</td><td>{a}</td></tr>", d=day_text(p["paid_at"]), t=t["name"],
                         m=month_name(p["month"]), a=money(p["amount"])) for t, p in found[:100]]
            hidden = html('{k}<input type="hidden" name="confirm" value="1"><input type="hidden" name="counts" value="{c}">'
                          '<textarea name="sheet_text" hidden>\n{t}</textarea>', k=key_field(), c="1" if counts else "0", t=text)
            preview = html('<h2>Check before saving</h2><p>{n} receipts, {total} in all. {c}</p><div class="scroll"><table><tr><th>Date</th><th>Tenant</th>'
                           '<th>Month</th><th>Amount</th></tr>{r}</table></div>{x}{f}', n=len(found), total=money(sum(p["amount"] for _, p in found)),
                           c="They will reduce what tenants owe." if counts else "They will not change what tenants owe.", r=rows,
                           x=html("<p>Showing the first 100.</p>") if len(found) > 100 else NONE, f=form(r, "/upload", hidden, f"Save {len(found)} receipts"))
    if preview:
        return page(r, "Upload past receipts", preview)
    errors = html('<div class="error" role="alert"><p>Nothing was saved. Fix these and upload again:</p><ul>{p}</ul></div>',
                  p=[html("<li>{p}</li>", p=p) for p in problems[:30]]) if problems else NONE
    body = html('<label class="field"><span>Receipts file (CSV)</span><input type="file" name="sheet" accept=".csv,text/csv" required></label>'
                '<fieldset><legend>Should these change what tenants owe?</legend>'
                '<label class="tick"><input type="radio" name="counts" value="0"{no}> No, keep them for records only</label>'
                '<label class="tick"><input type="radio" name="counts" value="1"{yes}> Yes, count them as payments</label>'
                '<small>Choose Yes only if Makao already charges rent for the months these receipts cover.</small></fieldset>',
                no=NONE if counts else Html(" checked"), yes=Html(" checked") if counts else NONE)
    return page(r, "Upload past receipts", html(
        '{e}<p>Fill in one row per receipt, using the <a href="/upload/template.csv">template file</a>. Each phone number must belong to a tenant '
        'you have already added. You can check everything before it is saved.</p>{f}<p>To keep a photo or PDF of a paper receipt, open the receipt '
        'after uploading and choose the file under "Attach the original".</p>', e=errors, f=form(r, "/upload", body, "Check file", files=True)))


@route(r"/upload/template\.csv", "admin")
def upload_template(r):
    return Reply(",".join(core.COLUMNS) + "\n0712345678,2B-4,13500,14/03/2025,03/2025,M-Pesa,TCE1AB2CD3,0042,Agent name\n",
                 kind="text/csv; charset=utf-8", headers=[("Content-Disposition", 'attachment; filename="past-receipts.csv"')])


@route(r"/r/([\w-]{20,30})", "public")
def public_receipt(r, token):
    p = r.db.execute("SELECT * FROM payments WHERE token = ?", (token,)).fetchone()
    if not p:
        raise Reply(message_page("Receipt not found", "Check that you copied the whole link."), "404 Not Found")
    d = json.loads(p["receipt"])
    phone = r.db.execute("SELECT phone FROM tenants WHERE id = ?", (p["tenant_id"],)).fetchone()[0]
    place, _, unit = d["home"].rpartition(", ")
    facts = [("Tenant", d["tenant"]), ("Phone", local_phone(phone))]
    facts += [("House No.", unit), ("Property", place)] if place else [("Home", d["home"])]
    if d["rent"]:
        facts.append(("Monthly rent", f"{money(d['rent'])} flat"))
    if d["balance"] is not None:
        facts.append(("Arrears owed", money(d["balance"]) if d["balance"] > 0 else "Nil (0)"))
        if d["balance"] < 0:
            facts.append(("Paid ahead", money(d["balance"])))
    facts += [("Paid on", day_text(p["paid_at"], p["counts"])), ("Paid by", p["method"])]
    if p["reference"]:
        facts.append(("M-Pesa code" if p["method"] == "M-Pesa" else "Code", p["reference"]))
    if d["received_by"]:
        facts.append(("Received by", d["received_by"]))
    pair = [["", "Cancelled", d["pair"][0][2]]] if p["cancelled"] else d["pair"]
    status = NONE
    if p["cancelled"]:
        status = html('<p class="cancelled">Cancelled on {d}. This is not proof of payment.</p>', d=day_text(p["cancelled"]))
    elif p["corrected"]:
        status = html('<p class="corrected">Corrected on {d}</p>', d=day_text(p["corrected"]))
    whole, _, part = money(p["amount"])[4:].partition(".")
    return Reply(html("""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><meta name="robots" content="noindex, nofollow">
<title>Receipt {num} | {biz}</title><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin><link rel="stylesheet" href="{font}">
<link rel="stylesheet" href="{css}"></head><body>
<main class="receipt" data-share="{share}">{status}<section class="sky" aria-label="Payment">{line}<div class="top"><div class="brand">{mark}<span>{biz}</span></div>
<button class="copy" id="copy-number" type="button" title="Copy receipt number">{num}</button></div>
<h1>{heading}</h1><p class="amount{long}"><i>KES</i>{amount}</p><p class="words">{words}</p>
<div class="house"><div class="roof">{roof}</div><ol class="pair">{pair}</ol><p class="door-name"><span>{place}</span><span>{unit}</span></p></div></section>{facts}</main>
<div class="after">{ask}{help}<div class="actions"><button class="button" id="print" type="button">Save PDF</button>
<a class="button" id="whatsapp" href="https://wa.me/" target="_blank" rel="noopener noreferrer">WhatsApp</a>
<button class="button" id="share" type="button">Share link</button></div></div>
<div class="toast" id="toast" role="status"></div><script src="{js}"></script></body></html>""",
        css=asset("receipt.css"), js=asset("receipt.js"), font=FONT, line=scene.SKYLINE, roof=[scene.TANK, scene.LINE, scene.TANK],
        pair=[html('<li class="{s}"><b>{a}</b>{b}</li>', s=a, a=b, b=c) for a, b, c in pair],
        place=place or d["home"], unit=house(unit) if place else "", long=" long" if len(whole + part) > 8 else "",
        ask=NONE if p["cancelled"] else year_form(r.db, p),
        num=receipt_number(p["id"]), biz=d["business"], mark=MARK, status=status, heading=d["heading"],
        amount=whole + ("." + part if part else ""), words=core.money_words(p["amount"]),
        facts=fact_list(facts), share=f"{d['business']} receipt {receipt_number(p['id'])}: {money(p['amount'])}, {d['period']}.",
        help=help_line(d["contact"])))


def year_form(db, p):
    """On a receipt: ask for every receipt of a year. The link is sent to the tenant's own phone, never shown here."""
    asked = {y["year"]: y["asked"] for y in db.execute("SELECT * FROM year_links WHERE tenant_id = ? AND asked IS NOT NULL", (p["tenant_id"],))}
    left = [y for y in core.receipt_years(db, p["tenant_id"]) if y not in asked]
    sent = [html('<p class="asked" role="status">You asked for all {y} receipts on {d}. The link will come to your phone.</p>', y=y, d=day_text(d)) for y, d in sorted(asked.items())]
    ask = html('<form method="post" action="/r/{t}/year"><label for="year">All receipts for</label><select id="year" name="year">{o}</select><button>Request</button></form>',
               t=p["token"], o=[html('<option>{y}</option>', y=y) for y in left]) if left else NONE
    return html('<section class="ask" id="ask">{s}{a}</section>', s=sent, a=ask)


@route(r"/r/([\w-]{20,30})/year", "public")
def ask_year(r, token):
    row = r.db.execute("SELECT t.* FROM payments p JOIN tenants t ON t.id = p.tenant_id WHERE p.token = ? AND p.cancelled IS NULL", (token,)).fetchone()
    if not row:
        raise Reply(message_page("Receipt not found", "Check that you copied the whole link."), "404 Not Found")
    if r.method == "POST":
        core.ask_for_year(r.db, row, r.text("year", 4))
    return go(f"/r/{token}#ask")


@route(r"/y/([\w-]{20,30})", "public")
def public_year(r, token):
    link = r.db.execute("SELECT * FROM year_links WHERE token = ?", (token,)).fetchone()
    if not link:
        raise Reply(message_page("Receipts not found", "Check that you copied the whole link."), "404 Not Found")
    t, year, info = get_tenant(r, link["tenant_id"]), link["year"], core.settings(r.db)
    found = core.year_receipts(r.db, t["id"], year)
    total = money(sum(p["amount"] for p in found))
    say = {"paid": "paid", "part": "part paid", "": "not paid", "none": "no rent charged"}
    rows = [html('<li><a href="/r/{t}"><span><b>{w}</b><small>{d}, {m}</small><small>{n}</small></span><b>{a}</b></a></li>', t=p["token"], w=json.loads(p["receipt"])["period"],
                 d=day_text(p["paid_at"]), m=f"{p['method']} {p['reference']}".strip(), n=receipt_number(p["id"]), a=money(p["amount"])[4:]) for p in found]
    return Reply(html("""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><meta name="robots" content="noindex, nofollow">
<title>{year} rent receipts | {biz}</title><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin><link rel="stylesheet" href="{font}">
<link rel="stylesheet" href="{css}"></head><body class="yearly">
<main class="receipt" data-share="{share}"><section class="sky" aria-label="Year">{line}<div class="top"><div class="brand">{mark}<span>{biz}</span></div></div>
<h1>Rent received in {year}</h1><p class="amount{long}"><i>KES</i>{amount}</p><p class="words">On {count}</p>
<div class="house"><div class="roof">{roof}</div><ol class="months">{months}</ol><p class="door-name"><span>{place}</span><span>{unit}</span></p></div></section>
{facts}<section class="all"><h2>All {year} receipts</h2><ul>{rows}</ul><p class="total"><span>Total</span><b>{total}</b></p></section></main>
<div class="after">{help}<div class="actions"><button class="button" id="print" type="button">Save PDF</button>
<a class="button" id="whatsapp" href="https://wa.me/" target="_blank" rel="noopener noreferrer">WhatsApp</a>
<button class="button" id="share" type="button">Share link</button></div></div>
<div class="toast" id="toast" role="status"></div><script src="{js}"></script></body></html>""",
        font=FONT, css=asset("receipt.css"), js=asset("receipt.js"), year=year, biz=info["business"], line=scene.SKYLINE, mark=MARK,
        share=f"{info['business']}: all {year} rent receipts, {t['name']}, {total}.", amount=total[4:], long=" long" if len(total) > 13 else "", total=total,
        count=how_many(len(found)), roof=[scene.TANK, scene.LINE, scene.TANK], rows=rows, place=t["property"], unit=house(t["unit"]),
        months=[html('<li class="{s}">{m}<span class="sr"> {w}</span></li>', s=k, m=m, w=say[k]) for m, k in core.year_months(r.db, t, year)],
        facts=fact_list([("Tenant", t["name"]), ("Phone", local_phone(t["phone"])), ("House No.", t["unit"]), ("Property", t["property"])]), help=help_line(info["contact"])))


# ---- messages ----

def phone_button(r, tenant, kind, body, label, plain=False, link=sms.phone_link):
    return html('<a class="button{p}" href="{h}" data-log="/texted/{i}" data-kind="{k}" data-csrf="{c}">{l}</a>', p=" plain" if plain else "",
                h=link(r.config, tenant["phone"], body), i=tenant["id"], k=kind, c=r.csrf, l=label)


@route(r"/texted/(\d+)", "admin")
def texted(r, tenant_id):
    """Notes that a text was opened in the phone's messages app."""
    tenant = get_tenant(r, tenant_id)
    if r.method == "POST":
        if r.form.get("kind") == "Reminder":
            balance = core.account(r.db, tenant)["balance"]
            if not core.reminder_today() or balance <= 0:
                raise Problem(f"Reminders go out on {core.next_reminder_day()}.")
            sms.note_opened(r.db, tenant, "Reminder", sms.reminder_text(core.settings(r.db), tenant, balance))
        elif r.form.get("kind") == "Year":
            year = r.form.get("year", "")
            if year not in core.receipt_years(r.db, tenant["id"]):
                raise Problem("There are no receipts for that year.")
            sms.note_opened(r.db, tenant, "Year", sms.year_text(r.config, core.settings(r.db), tenant, core.year_link(r.db, tenant["id"], year)))
            core.year_answered(r.db, tenant["id"], year)
        else:
            payment = r.db.execute("SELECT * FROM payments WHERE id = ? AND tenant_id = ?",
                                   (int(r.form.get("payment") or 0), tenant["id"])).fetchone()
            if not payment:
                raise Problem("Receipt not found.")
            sms.note_opened(r.db, tenant, "Receipt", sms.receipt_text(r.config, payment))
    return Reply(status="204 No Content")


SAID = {"sent": "Sent", "test": "Test only", "failed": "Failed", "unknown": "Not confirmed", "phone": "Opened on phone"}


@route(r"/reminders", "admin")
def reminders(r):
    today, phone = core.reminder_today(), r.config["mode"] == "phone"
    if r.method == "POST":
        if not today:
            raise Problem(f"Reminders only go out on the {core.REMINDER_DAY}th. The next ones are on {core.next_reminder_day()}.")
        sms.send_reminders(r.db, r.config, retry_failed=True)
        return go("/messages", "reminded")
    info, rows = core.settings(r.db), sms.owing(r.db)
    if today:
        intro = ("Today is reminder day. Tap a button to open the message on your phone, then tap Send. It uses your airtime or SMS bundle."
                 if phone else "Today is reminder day. Texts go out by themselves from 9 am, once to each tenant who owes.")
    else:
        intro = f"Reminders only go out on the {core.REMINDER_DAY}th of each month. Next: {core.next_reminder_day()}."
    items = []
    for t, balance, status in rows:
        text = sms.reminder_text(info, t, balance)
        items.append(html('<article class="talk"><h3>{n}<small>{h}</small></h3>{m}{b}</article>', n=t["name"], h=f"{t['property']}, {t['unit']}", m=bubble(text, 
f"{sms.parts(text)} SMS" + (f". This month: {SAID[status].lower()}" if status else "")),
                          b=html('<div class="tools">{b}</div>', b=phone_button(r, t, "Reminder", text, "Open again" if status else "Text from my phone", bool(status)))
                          if today and phone else NONE))
    left = [1 for _, _, status in rows if status in (None, "failed")]
    return page(r, "Reminders", html('{m}<p>{i}</p><p><a href="/settings">Change the message</a></p>{h}{l}{f}', m=mode_note(r), i=intro,
        h=html("<h2>{t}</h2>", t="Who owes today" if today else "Who would get one if it were today") if rows else NONE,
        l=html('<div class="talks">{i}</div>', i=items) if items else Html("<p>Nobody owes rent right now.</p>"),
        f=form(r, "/reminders", NONE, f"Send {len(left)} now") if today and not phone and left else NONE))


def mode_note(r):
    return {"phone": NONE, "test": Html('<p class="note">SMS is in test mode: messages are listed here but never sent.</p>'),
            "sandbox": Html("<p class=\"note\">SMS is in sandbox mode: messages go to Africa's Talking's simulator, not real phones.</p>")}.get(r.config["mode"], NONE)


@route(r"/messages")
def messages(r):
    rows = r.db.execute("SELECT m.*, t.name FROM messages m LEFT JOIN tenants t ON t.id = m.tenant_id ORDER BY m.id DESC LIMIT 200").fetchall()
    return page(r, "Messages", html("{m}{l}", m=mode_note(r), l=[
        html('<div class="talks">{t}</div>', t=[html('<article class="talk"><h3>{n}<small>{k}, {d}</small></h3>{b}<p class="{c}">{s}. {x}</p></article>', n=m["name"], b=bubble(m["body"], ""),
             k=m["kind"], d=day_text(m["created"], True), s=SAID[m["status"]], x=m["detail"], c="owes" if m["status"] in ("failed", "unknown") else "quiet") for m in rows]) if rows
        else Html("<p>No messages yet. Receipts and reminders you text will be listed here.</p>")]),
        html('<p class="lead">{t}</p>', t=f"Next reminders: {core.next_reminder_day()}") if not core.reminder_today() else Html('<p class="lead"><a href="/reminders">Today is reminder day. Send reminders</a></p>'))


# ---- more: people, history, settings ----

@route(r"/more")
def more(r):
    links = [("/upload", "Upload past receipts", "Add old receipts from a spreadsheet"), ("/people", "People", "Give someone access, or remove it"),
             ("/settings", "Settings", "Business name, contact and how to pay")] if r.admin else []
    links += [("/history", "History", "Who changed what, and when"), ("/password", "Change my password", "")]
    return page(r, "More", html('<p>Signed in as {n}. {w}</p><ul class="list">{l}</ul>{o}', n=r.user["name"],
                                w="You can change everything." if r.admin else "You can look at everything but not change it.",
                                l=[html('<li><a href="{u}"><span><b>{t}</b><small>{d}</small></span></a></li>', u=u, t=t, d=d) for u, t, d in links],
                                o=form(r, "/logout", NONE, "Sign out")))


def history_list(rows):
    if not rows:
        return Html("<p>Nothing recorded yet.</p>")
    return html('<ul class="history">{l}</ul>', l=[html("<li><b>{a}</b><span>{d}</span><small>{w}, {t}</small></li>", a=h["action"],
                                                      d=h["detail"], w=h["who"], t=day_text(h["at"], True)) for h in rows])


@route(r"/history")
def history(r):
    return page(r, "History", history_list(r.db.execute("SELECT * FROM history ORDER BY id DESC LIMIT 300").fetchall()))


ROLES = [("reviewer", "Reviewer: can look, can't change anything"), ("admin", "Admin: can change everything")]


@route(r"/people", "admin")
def people(r):
    error = None
    if r.method == "POST":
        try:
            action, me = r.form.get("action"), r.user["name"]
            with core.changing(r.db):
                if action == "add":
                    core.add_user(r.db, r.form.get("username", ""), r.text("name", 80), r.form.get("password", ""), r.form.get("role"))
                    core.log(r.db, me, f"Gave {r.text('name', 80)} access", f"As {r.form['role']}")
                else:
                    person = r.db.execute("SELECT * FROM users WHERE id = ?", (int(r.form.get("id", "0")),)).fetchone()
                    if not person:
                        raise Problem("That person no longer has access.")
                    if person["id"] == r.user["id"]:
                        raise Problem("You can't change your own access. Ask another admin.")
                    if action == "remove":
                        r.db.execute("DELETE FROM users WHERE id = ?", (person["id"],))
                        core.log(r.db, me, f"Removed access for {person['name']}")
                    elif action == "role" and r.form.get("role") in dict(ROLES):
                        r.db.execute("UPDATE users SET role = ? WHERE id = ?", (r.form["role"], person["id"]))
                        core.log(r.db, me, f"Changed access for {person['name']}", f"Now {r.form['role']}")
            return go("/people", "person")
        except Problem as problem:
            error = problem
    cards = []
    for u in r.db.execute("SELECT * FROM users ORDER BY name COLLATE NOCASE").fetchall():
        hidden = lambda action: html('<input type="hidden" name="id" value="{i}"><input type="hidden" name="action" value="{a}">', i=u["id"], a=action)
        other = "admin" if u["role"] == "reviewer" else "reviewer"
        controls = html('<div class="tools">{a}{b}</div>', a=form(r, "/people", html('{h}<input type="hidden" name="role" value="{o}">', h=hidden("role"), o=other), f"Make {other}"),
                        b=form(r, "/people", hidden("remove"), "Remove access", danger=True)) if u["id"] != r.user["id"] else Html("<small>This is you</small>")
        cards.append(html('<article class="text"><span><b>{n}</b><span>{u}, {r}</span>{c}</span></article>', n=u["name"], u=u["username"], r=u["role"], c=controls))
    new = r.form if error and r.form.get("action") == "add" else {}
    body = html('<input type="hidden" name="action" value="add">{a}{b}{c}{d}', a=field("Their name", "name", new.get("name", ""), "Shown on receipts they record.", extra="required"),
                b=field("Username", "username", new.get("username", ""), extra='autocapitalize="none" autocomplete="off" required'),
                c=field("First password", "password", "", "At least 10 characters. Ask them to change it after signing in.", "password", 'autocomplete="new-password" required'),
                d=choice("What they can do", "role", ROLES, new.get("role", "reviewer")))
    return page(r, "People", html("{c}<h2>Give someone access</h2>{f}", c=cards, f=form(r, "/people", body, "Give access")), error=error)


@route(r"/password")
def password(r):
    error = None
    if r.method == "POST":
        new = r.form.get("new", "")[:200]
        if not core.check_password(r.form.get("old", "")[:200], r.user["password"]):
            error = "Your current password is not right."
        elif len(new) < 10:
            error = "New password: use at least 10 characters."
        else:
            r.db.execute("UPDATE users SET password = ? WHERE id = ?", (core.hash_password(new), r.user["id"]))
            r.db.execute("DELETE FROM sessions WHERE user_id = ? AND token_hash <> ?", (r.user["id"], digest(r.session)))
            return go("/more", "password")
    return page(r, "Change my password", form(r, "/password", html("{a}{b}", a=field("Current password", "old", kind="password", extra='autocomplete="current-password" required'),
                b=field("New password", "new", hint="At least 10 characters.", kind="password", extra='autocomplete="new-password" required')), "Change password"), error=error)


@route(r"/settings", "admin")
def settings(r):
    error, values = None, core.settings(r.db)
    if r.method == "POST":
        new = {"business": r.text("business", 40), "contact": r.text("contact", 40), "pay_how": r.text("pay_how", 120),
               "reminder": r.text("reminder", 480)}
        try:
            if not new["business"]:
                raise Problem("Business name: this can't be empty.")
            sms.check_template(new["reminder"])
            with core.changing(r.db):
                core.save_settings(r.db, new)
                core.log(r.db, r.user["name"], "Changed settings", "; ".join(f"{k}: {values[k] or 'none'} changed to {new[k] or 'none'}" for k in new if new[k] != values[k]))
            return go("/settings", "saved")
        except Problem as problem:
            error, values = problem, new
    sample = sms.reminder_text(values, {"name": "Grace Wanjiru", "property": "Makao House", "unit": "006"}, 1400000)
    return page(r, "Settings", form(r, "/settings", html("{a}{b}{c}{d}", a=field("Business name", "business", values["business"], "Shown on new receipts and texts.", extra="required"),
                b=field("Contact phone", "contact", values["contact"], "Tenants call this if something is wrong.", "tel"),
                c=field("How to pay", "pay_how", values["pay_how"], "Added to reminders, such as: Pay by M-Pesa to 0712 345 678."),
                d=html('<label class="field"><span>Reminder message, sent on the {day}th</span><textarea name="reminder" rows="5" maxlength="480" required>\n{v}</textarea>'
                       '<small>Makao fills in: {slots}</small></label>', day=core.REMINDER_DAY, v=values["reminder"],
                       slots=" ".join("{" + x + "}" for x in sms.SLOTS))), "Save settings"), error=error,
                aside=html('<h2>How the reminder looks</h2><div data-sample="{j}">{b}</div>', b=bubble(sample, f"{sms.parts(sample)} SMS"),
                           j=json.dumps({"name": "Grace", "amount": "KES 14,000", "home": "Makao House, 006", "month": month_name(core.this_month())})))


# ---- the web server side ----

def respond(r):
    for pattern, who, function in ROUTES:
        match = pattern.fullmatch(r.path)
        if not match:
            continue
        if r.method not in ("GET", "HEAD", "POST"):
            raise Reply(message_page("Not allowed", "That action isn't available."), "405 Method Not Allowed")
        if who != "public" and not r.user:
            raise go("/login")
        own = r.path in ("/logout", "/password")
        if who == "admin" and not r.admin or who == "signed-in" and r.method == "POST" and not own and not r.admin:
            raise Reply(message_page("You can look, but not change this", "Ask an admin if you need more access."), "403 Forbidden")
        if r.method == "POST":
            origin = r.env.get("HTTP_ORIGIN")
            if origin and origin != "null" and urlsplit(origin).netloc != r.env.get("HTTP_HOST"):
                raise Reply(message_page("Request blocked", "That form came from another website."), "403 Forbidden")
            r.read_body()
            if r.user and who != "public" and not hmac.compare_digest(r.form.get("csrf", "").encode(), r.csrf.encode()):
                raise Reply(message_page("This page has expired", "Go back, refresh the page and try again."), "403 Forbidden")
        if r.user:
            core.bill_months(r.db)
        return function(r, *match.groups())
    raise Reply(message_page("Page not found", "Check the link and try again."), "404 Not Found")


def make_app(config):
    core.create(config["database"])

    def application(env, start_response):
        db = None
        try:
            name = env.get("PATH_INFO", "").removeprefix("/static/")
            if env.get("PATH_INFO", "").startswith("/static/") and name in STATIC:
                with open(os.path.join(HERE, "static", name), "rb") as file:
                    reply = Reply(file.read(), kind=STATIC[name] + "; charset=utf-8", headers=[("Cache-Control", "max-age=300")])
            else:
                db = core.connect(config["database"])
                reply = respond(Request(env, config, db))
        except Reply as early:
            reply = early
        except Problem as problem:
            reply = Reply(message_page("That didn't work", str(problem)), "400 Bad Request")
        except Exception:
            traceback.print_exc()
            reply = Reply(message_page("Something went wrong", "Nothing was lost. Go back and try again."), "500 Internal Server Error")
        finally:
            if db:
                db.close()
        headers = [("Content-Type", reply.kind), ("Content-Length", str(len(reply.body))), ("X-Content-Type-Options", "nosniff"),
                   ("Referrer-Policy", "same-origin"), ("X-Frame-Options", "DENY"),
                   ("Content-Security-Policy", "default-src 'none'; style-src 'self' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; script-src 'self'; img-src 'self' data:; connect-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'")]
        if not any(k == "Cache-Control" for k, _ in reply.headers):
            headers.append(("Cache-Control", "no-store"))
        start_response(reply.status, headers + reply.headers)
        return [b"" if env["REQUEST_METHOD"] == "HEAD" else reply.body]
    return application


class Server(ThreadingMixIn, WSGIServer):
    daemon_threads = True


def watch_reminders(config):
    """While the site runs, send the month's reminders on the reminder day from 9 am."""
    while True:
        db = core.connect(config["database"])
        try:
            if core.now().hour >= 9:
                sms.send_reminders(db, config)
        except Exception:
            traceback.print_exc()
        finally:
            db.close()
        time.sleep(60)


def main():
    command, config = (sys.argv[1] if len(sys.argv) > 1 else "serve"), load_config()
    if command == "demo":
        import demo
        if sys.argv[2:] == ["5th"]:
            demo.pretend_reminder_day()
        config = demo.prepare(config)
    app = make_app(config)
    db = core.connect(config["database"])
    if command == "backup":
        os.makedirs(os.path.join(HERE, "backups"), exist_ok=True)
        target = os.path.join(HERE, "backups", core.now().strftime("makao-%Y-%m-%d-%H%M%S.db"))
        copy = sqlite3.connect(target)
        db.backup(copy)
        copy.close()
        print(f"Backup saved: {target}")
        return
    if command == "remind":
        print(f"{sms.send_reminders(db, config)} reminders handled. They only go out on the {core.REMINDER_DAY}th.")
        return
    if command == "adduser" or command == "serve" and not db.execute("SELECT 1 FROM users").fetchone():
        print("Create an admin who can sign in to Makao.")
        try:
            core.add_user(db, input("Username: "), input("Name shown on receipts: "), getpass.getpass("Password (10 or more characters): "))
        except Problem as problem:
            raise SystemExit(str(problem))
        print("Saved.")
        if command == "adduser":
            return
    elif command not in ("serve", "demo"):
        raise SystemExit("Use: python app.py [demo | adduser | backup | remind]")
    db.close()
    if config["mode"] != "phone":
        threading.Thread(target=watch_reminders, args=(config,), daemon=True).start()
    port = 8001 if command == "demo" else 8000
    print(f"Makao is running at http://127.0.0.1:{port}  (press Ctrl+C to stop)", flush=True)
    try:
        make_server("127.0.0.1", port, app, server_class=Server).serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
