"""Makao's rules: the database, money, months, balances and receipts."""
import csv
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

NAIROBI = timezone(timedelta(hours=3))
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY, username TEXT NOT NULL UNIQUE COLLATE NOCASE,
  name TEXT NOT NULL, password TEXT NOT NULL,
  role TEXT NOT NULL CHECK (role IN ('admin', 'reviewer')));
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  csrf TEXT NOT NULL, expires TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS login_failures (who TEXT NOT NULL, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS tenants (
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, phone TEXT NOT NULL,
  property TEXT NOT NULL, unit TEXT NOT NULL,
  rent INTEGER NOT NULL CHECK (rent > 0),
  start TEXT NOT NULL, ended TEXT,
  opening INTEGER NOT NULL DEFAULT 0 CHECK (opening >= 0));
CREATE TABLE IF NOT EXISTS charges (
  tenant_id INTEGER NOT NULL REFERENCES tenants(id), month TEXT NOT NULL,
  amount INTEGER NOT NULL, PRIMARY KEY (tenant_id, month));
CREATE TABLE IF NOT EXISTS payments (
  id INTEGER PRIMARY KEY AUTOINCREMENT, token TEXT NOT NULL UNIQUE,
  form_key TEXT NOT NULL UNIQUE, tenant_id INTEGER NOT NULL REFERENCES tenants(id),
  amount INTEGER NOT NULL CHECK (amount > 0), method TEXT NOT NULL,
  reference TEXT NOT NULL DEFAULT '', paid_at TEXT NOT NULL, created TEXT NOT NULL,
  receipt TEXT NOT NULL, cancelled TEXT, cancel_reason TEXT, corrected TEXT,
  counts INTEGER NOT NULL DEFAULT 1, month TEXT, old_number TEXT NOT NULL DEFAULT '');
CREATE UNIQUE INDEX IF NOT EXISTS one_mpesa_code
  ON payments(reference) WHERE reference <> '' AND cancelled IS NULL;
CREATE TABLE IF NOT EXISTS reminders (
  tenant_id INTEGER NOT NULL REFERENCES tenants(id), month TEXT NOT NULL,
  message_id INTEGER REFERENCES messages(id), PRIMARY KEY (tenant_id, month));
CREATE TABLE IF NOT EXISTS files (
  payment_id INTEGER PRIMARY KEY REFERENCES payments(id), type TEXT NOT NULL, data BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS history (
  id INTEGER PRIMARY KEY, at TEXT NOT NULL, who TEXT NOT NULL, action TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '', payment_id INTEGER);
CREATE TRIGGER IF NOT EXISTS history_no_change BEFORE UPDATE ON history
  BEGIN SELECT RAISE(ABORT, 'history cannot be changed'); END;
CREATE TRIGGER IF NOT EXISTS history_no_delete BEFORE DELETE ON history
  BEGIN SELECT RAISE(ABORT, 'history cannot be deleted'); END;
CREATE TABLE IF NOT EXISTS year_links (
  id INTEGER PRIMARY KEY, tenant_id INTEGER NOT NULL REFERENCES tenants(id), year TEXT NOT NULL,
  token TEXT NOT NULL UNIQUE, asked TEXT, UNIQUE (tenant_id, year));
CREATE TABLE IF NOT EXISTS messages (
  id INTEGER PRIMARY KEY, tenant_id INTEGER REFERENCES tenants(id),
  kind TEXT NOT NULL, phone TEXT NOT NULL, body TEXT NOT NULL,
  status TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', created TEXT NOT NULL);
"""

REMINDER_DAY = 5
SAMPLE_REMINDER = ("Hello {name}, {amount} rent is due for {home}. {pay} "
                   "If you have paid, please ignore this. {business} {contact}")
DEFAULT_SETTINGS = {"business": "Makao", "contact": "", "pay_how": "", "reminder": SAMPLE_REMINDER}


class Problem(Exception):
    """Something the person can fix; the message is shown to them."""


def connect(path):
    db = sqlite3.connect(path, isolation_level=None, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def create(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    db = connect(path)
    db.execute("PRAGMA journal_mode = WAL")
    db.executescript(SCHEMA)
    db.close()


# ---- time and months ("2026-12") ----

def now():
    return datetime.now(NAIROBI)


def stamp(when):
    return when.strftime("%Y-%m-%dT%H:%M:%S")


def this_month():
    return now().strftime("%Y-%m")


def add_months(month, count):
    index = int(month[:4]) * 12 + int(month[5:7]) - 1 + count
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def reminder_today():
    return now().day == REMINDER_DAY


def next_reminder_day():
    month = this_month() if now().day <= REMINDER_DAY else add_months(this_month(), 1)
    return f"{REMINDER_DAY} {month_name(month)}"


def month_name(month):
    return f"{MONTHS[int(month[5:7]) - 1]} {month[:4]}"


def month_range(first, last):
    if first == last:
        return month_name(first)
    if first[:4] == last[:4]:
        return f"{MONTHS[int(first[5:7]) - 1]} to {month_name(last)}"
    return f"{month_name(first)} to {month_name(last)}"


def day_text(value, with_time=False):
    d = datetime.fromisoformat(value)
    text = f"{d.day} {MONTHS[d.month - 1][:3]} {d.year}"
    if with_time:
        text += f", {d.hour % 12 or 12}:{d.minute:02d} {'am' if d.hour < 12 else 'pm'}"
    return text


# ---- money, kept as whole cents ----

def money(cents):
    whole, part = divmod(abs(cents), 100)
    return f"KES {whole:,}" + (f".{part:02d}" if part else "")


def parse_money(text, label, allow_zero=False):
    cleaned = re.sub(r"(?i)kes|ksh|[\s,]", "", text or "")
    try:
        value = Decimal(cleaned)
    except InvalidOperation:
        raise Problem(f"{label}: enter an amount such as 13500.")
    if not value.is_finite() or value < 0 or (value == 0 and not allow_zero):
        raise Problem(f"{label}: enter an amount above zero.")
    if value > 100_000_000:
        raise Problem(f"{label}: that amount is too large.")
    if value != value.quantize(Decimal("0.01")):
        raise Problem(f"{label}: use at most two decimal places.")
    return int(value * 100)


SMALL = ("zero one two three four five six seven eight nine ten eleven twelve thirteen "
         "fourteen fifteen sixteen seventeen eighteen nineteen").split()
TENS = "- - twenty thirty forty fifty sixty seventy eighty ninety".split()


def number_words(n):
    if n < 20:
        return SMALL[n]
    if n < 100:
        return TENS[n // 10] + (f"-{SMALL[n % 10]}" if n % 10 else "")
    if n < 1000:
        return f"{SMALL[n // 100]} hundred" + (f" and {number_words(n % 100)}" if n % 100 else "")
    size, name = (1000, "thousand") if n < 1_000_000 else (1_000_000, "million")
    rest = n % size
    joiner = " and " if 0 < rest < 100 else " "
    return f"{number_words(n // size)} {name}" + (joiner + number_words(rest) if rest else "")


def money_words(cents):
    whole, part = divmod(cents, 100)
    text = number_words(whole) + (" shilling" if whole == 1 else " shillings")
    if part:
        text += f" and {number_words(part)} cent" + ("" if part == 1 else "s")
    return text[0].upper() + text[1:]


def parse_phone(text):
    digits = re.sub(r"[\s()\-+]", "", text or "")
    match = re.fullmatch(r"(?:254|0)?([17]\d{8})", digits)
    if not match:
        raise Problem("Phone: enter a Kenyan mobile number such as 0712 345 678.")
    return "+254" + match.group(1)


# ---- people who can sign in ----

def hash_password(password):
    salt = secrets.token_bytes(16)
    key = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1)
    return f"{salt.hex()}${key.hex()}"


def check_password(password, stored):
    salt, key = stored.split("$")
    found = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1)
    return hmac.compare_digest(found.hex(), key)


def add_user(db, username, name, password, role="admin"):
    username, name = username.strip(), name.strip()
    if not re.fullmatch(r"[A-Za-z0-9._@-]{3,60}", username):
        raise Problem("Username: use 3 or more letters or numbers, with no spaces.")
    if not name:
        raise Problem("Enter the name to show on receipts.")
    if len(password) < 10:
        raise Problem("Password: use at least 10 characters.")
    if role not in ("admin", "reviewer"):
        raise Problem("Choose what this person can do.")
    try:
        db.execute("INSERT INTO users (username, name, password, role) VALUES (?, ?, ?, ?)",
                   (username, name, hash_password(password), role))
    except sqlite3.IntegrityError:
        raise Problem("That username already exists.")


# ---- settings ----

def settings(db):
    return {**DEFAULT_SETTINGS, **{r["key"]: r["value"] for r in db.execute("SELECT * FROM settings")}}


def save_settings(db, values):
    for key in DEFAULT_SETTINGS:
        db.execute("INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                   (key, values[key]))


# ---- rent ----

def bill_months(db, upto=None):
    """Charge each tenant's rent for every month up to now. Months already charged never change."""
    upto = upto or this_month()
    for t in db.execute("SELECT t.*, (SELECT MAX(month) FROM charges WHERE tenant_id = t.id) AS last FROM tenants t").fetchall():
        month = add_months(t["last"], 1) if t["last"] else t["start"]
        end = min(upto, t["ended"]) if t["ended"] else upto
        while month <= end:
            db.execute("INSERT OR IGNORE INTO charges VALUES (?, ?, ?)", (t["id"], month, t["rent"]))
            month = add_months(month, 1)


def allocate(tenant, charges, paid):
    """Put payments against the oldest debt first, then against months still to come.

    Returns (amount covering the earlier balance, {month: (covered, rent)}).
    """
    left = paid
    opening = min(tenant["opening"], left)
    left -= opening
    cover = {}
    for month in sorted(charges):
        part = min(charges[month], left)
        cover[month] = (part, charges[month])
        left -= part
    month = add_months(max(charges), 1) if charges else tenant["start"]
    while left > 0 and len(cover) < 600 and not (tenant["ended"] and month > tenant["ended"]):
        part = min(tenant["rent"], left)
        cover[month] = (part, tenant["rent"])
        left -= part
        month = add_months(month, 1)
    return opening, cover


def account(db, tenant):
    """Where a tenant stands today. A negative balance means they have paid ahead."""
    charges = {r["month"]: r["amount"] for r in
               db.execute("SELECT month, amount FROM charges WHERE tenant_id = ?", (tenant["id"],))}
    paid = db.execute("SELECT COALESCE(SUM(amount), 0) FROM payments WHERE tenant_id = ? AND counts = 1 AND cancelled IS NULL",
                      (tenant["id"],)).fetchone()[0]
    opening, cover = allocate(tenant, charges, paid)
    return {"charges": charges, "paid": paid, "opening": opening, "cover": cover,
            "balance": tenant["opening"] + sum(charges.values()) - paid}


def state(cover, month):
    part, rent = cover.get(month, (0, 0))
    return "" if not part else "paid" if part >= rent else "part"


def year_windows(cover, year, touched=()):
    return [{"label": MONTHS[i][:3], "state": state(cover, f"{year}-{i + 1:02d}"),
             "now": f"{year}-{i + 1:02d}" in touched} for i in range(12)]


# ---- receipts ----
#
# A receipt keeps its own copy of the names on it. The parts that depend on other payments
# (which months it covers, what is still owed) are worked out again whenever a payment for
# that tenant is added, corrected or cancelled, in the order the money was paid.

def log(db, who, action, detail="", payment_id=None):
    db.execute("INSERT INTO history (at, who, action, detail, payment_id) VALUES (?, ?, ?, ?, ?)",
               (stamp(now()), who, action, detail, payment_id))


def two_windows(tenant, cover, touched, due, balance):
    """The two big windows on a receipt: what this payment paid, and what comes next."""
    full = [m for m in touched if state(cover, m) == "paid"]
    part = [m for m in touched if state(cover, m) == "part"]
    if full:
        first = ["paid", "Paid", month_range(full[0], full[-1])]
    elif part:
        first = ["part", "Part paid", month_name(part[0])]
    else:
        first = ["paid", "Paid", "Earlier balance"]
    if full and part:
        return [first, ["part", "Part paid", month_name(part[0])]]
    if balance > 0:
        return [first, ["", "Still owed", money(balance)]]
    if part:
        return [first, ["", "Rest due", month_name(part[0])]]
    paid = [m for m in cover if state(cover, m) == "paid"]
    after = add_months(paid[-1] if paid else due, 1)
    if tenant["ended"] and after > tenant["ended"]:
        return [first]
    return [first, ["", "Next rent", month_name(after)]]


def work_out(tenant, charges, paid_before, payment):
    if not payment["counts"]:
        month = payment["month"]
        return {"heading": f"{month_name(month)} rent received", "period": f"{month_name(month)} rent",
                "year": month[:4], "windows": year_windows({month: (1, 1)}, month[:4], [month]),
                "record": "Past receipt, added for the records", "balance": None,
                "rent": None, "pair": [["paid", "Paid", month_name(month)]]}
    due = payment["paid_at"][:7]
    _, before = allocate(tenant, charges, paid_before)
    _, cover = allocate(tenant, charges, paid_before + payment["amount"])
    touched = [m for m in cover if cover[m][0] > before.get(m, (0, 0))[0]]
    balance = (tenant["opening"] + sum(a for m, a in charges.items() if m <= due)
               - paid_before - payment["amount"])
    if not touched:
        period, year = "Earlier balance payment", due[:4]
    else:
        period, year = f"{month_range(touched[0], touched[-1])} rent", touched[-1][:4]
        if len(touched) == 1 and state(cover, touched[0]) == "part":
            period = f"Part of {period}"
        elif len(touched) == 1 and before.get(touched[0], (0, 0))[0]:
            period = f"Rest of {period}"
    full = [m for m in cover if state(cover, m) == "paid"]
    if balance > 0:
        record = f"{money(balance)} is still owed"
    elif full and full[-1] > due:
        record = f"Paid ahead to {month_name(full[-1])}"
    elif len(full) > 1:
        record = f"Every month paid since {month_name(full[0])}"
    else:
        record = "Nothing owed"
    return {"heading": period + " received", "period": period, "year": year,
            "windows": year_windows(cover, year, touched), "record": record, "balance": balance,
            "rent": cover[touched[-1]][1] if touched else None, "pair": two_windows(tenant, cover, touched, due, balance)}


def refresh_receipts(db, tenant_id):
    tenant = db.execute("SELECT * FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
    charges = account(db, tenant)["charges"]
    paid = 0
    for p in db.execute("SELECT * FROM payments WHERE tenant_id = ? AND cancelled IS NULL ORDER BY paid_at, id",
                        (tenant_id,)).fetchall():
        receipt = {**json.loads(p["receipt"]), **work_out(tenant, charges, paid, p)}
        db.execute("UPDATE payments SET receipt = ? WHERE id = ?", (json.dumps(receipt), p["id"]))
        if p["counts"]:
            paid += p["amount"]


class changing:
    """All of the work inside succeeds together, or none of it is saved."""

    def __init__(self, db):
        self.db = db

    def __enter__(self):
        self.db.execute("BEGIN IMMEDIATE")

    def __exit__(self, kind, error, trace):
        if self.db.in_transaction:
            self.db.execute("ROLLBACK" if kind else "COMMIT")


def insert_payment(db, tenant, form_key, p):
    """Add one payment. Call inside `changing`, then refresh_receipts."""
    if p.get("old_number") and db.execute(
            "SELECT 1 FROM payments WHERE old_number = ? AND tenant_id = ? AND cancelled IS NULL",
            (p["old_number"], tenant["id"])).fetchone():
        raise Problem(f"Old receipt {p['old_number']} is already saved for {tenant['name']}.")
    info = settings(db)
    receipt = {"tenant": tenant["name"], "home": f"{tenant['property']}, {tenant['unit']}",
               "received_by": p["received_by"], "business": info["business"], "contact": info["contact"]}
    try:
        return db.execute(
            "INSERT INTO payments (token, form_key, tenant_id, amount, method, reference, paid_at, created,"
            " receipt, counts, month, old_number) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (secrets.token_urlsafe(16), form_key, tenant["id"], p["amount"], p["method"], p["reference"],
             p["paid_at"], stamp(now()), json.dumps(receipt), p.get("counts", 1), p.get("month"),
             p.get("old_number", ""))).lastrowid
    except sqlite3.IntegrityError as error:
        if "reference" not in str(error):
            raise
        raise Problem(f"M-Pesa code {p['reference']} is already on another payment.")


def record_payment(db, tenant_id, form_key, p, who, upload=None):
    """Save a payment. Sending the same form twice returns the first payment. Returns (id, is_new)."""
    with changing(db):
        row = db.execute("SELECT id FROM payments WHERE form_key = ?", (form_key,)).fetchone()
        if row:
            return row["id"], False
        tenant = db.execute("SELECT * FROM tenants WHERE id = ?", (tenant_id,)).fetchone()
        payment_id = insert_payment(db, tenant, form_key, p)
        if upload:
            attach(db, payment_id, upload)
        refresh_receipts(db, tenant_id)
        log(db, who, f"Recorded {receipt_number(payment_id)}",
            f"{money(p['amount'])} from {tenant['name']}", payment_id)
        return payment_id, True


def correct_payment(db, payment_id, p, names, reason, who):
    """Change a saved receipt, keeping what it said before in the history."""
    if not reason:
        raise Problem("Say why you are correcting this receipt.")
    with changing(db):
        old = db.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
        if old["cancelled"]:
            raise Problem("A cancelled receipt can't be corrected.")
        receipt = json.loads(old["receipt"])
        rows = [("Amount", money(old["amount"]), money(p["amount"])),
                ("Paid on", day_text(old["paid_at"], True), day_text(p["paid_at"], True)),
                ("Method", old["method"], p["method"]), ("Code", old["reference"], p["reference"]),
                ("Tenant", receipt["tenant"], names["tenant"]), ("Home", receipt["home"], names["home"]),
                ("Received by", receipt["received_by"], names["received_by"])]
        if not old["counts"]:
            rows.append(("Month", month_name(old["month"]), month_name(p["month"])))
        changes = [f"{label}: {a or 'none'} changed to {b or 'none'}" for label, a, b in rows if a != b]
        if not changes:
            raise Problem("Nothing was changed.")
        try:
            db.execute("UPDATE payments SET amount = ?, paid_at = ?, method = ?, reference = ?, month = ?,"
                       " receipt = ?, corrected = ? WHERE id = ?",
                       (p["amount"], p["paid_at"], p["method"], p["reference"],
                        old["month"] if old["counts"] else p["month"],
                        json.dumps({**receipt, **names}), stamp(now()), payment_id))
        except sqlite3.IntegrityError:
            raise Problem(f"M-Pesa code {p['reference']} is already on another payment.")
        refresh_receipts(db, old["tenant_id"])
        log(db, who, f"Corrected {receipt_number(payment_id)}", "; ".join(changes) + f". Reason: {reason}", payment_id)


def cancel_payment(db, payment_id, reason, who):
    if not reason:
        raise Problem("Say why you are cancelling this receipt.")
    with changing(db):
        done = db.execute("UPDATE payments SET cancelled = ?, cancel_reason = ? WHERE id = ? AND cancelled IS NULL",
                          (stamp(now()), reason, payment_id)).rowcount
        if done:
            row = db.execute("SELECT * FROM payments WHERE id = ?", (payment_id,)).fetchone()
            refresh_receipts(db, row["tenant_id"])
            log(db, who, f"Cancelled {receipt_number(payment_id)}", f"{money(row['amount'])}. Reason: {reason}", payment_id)


def attach(db, payment_id, data):
    """Keep a photo or PDF of the original. The type is read from the file itself, not its name."""
    kinds = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG\r\n\x1a\n": "image/png", b"%PDF-": "application/pdf"}
    kind = next((k for start, k in kinds.items() if data.startswith(start)), None)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        kind = "image/webp"
    if not kind:
        raise Problem("Original receipt: upload a JPG, PNG, WebP or PDF file.")
    db.execute("INSERT INTO files VALUES (?, ?, ?) ON CONFLICT(payment_id) DO UPDATE"
               " SET type = excluded.type, data = excluded.data", (payment_id, kind, data))


# ---- past receipts from a spreadsheet ----

COLUMNS = ["phone", "unit", "amount", "date", "month", "method", "mpesa_code", "old_number", "received_by"]


def parse_day(text):
    text = (text or "").strip()
    for pattern in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            pass
    raise Problem(f"date '{text}' should look like 14/03/2025.")


def parse_month(text, fallback=""):
    text = (text or "").strip() or fallback
    match = re.fullmatch(r"(\d{4})-(\d{1,2})", text) or re.fullmatch(r"(\d{1,2})/(\d{4})", text)
    if match:
        a, b = match.groups()
        year, month = (a, b) if len(a) == 4 else (b, a)
        if 1 <= int(month) <= 12 and 2000 <= int(year) <= 2100:
            return f"{year}-{int(month):02d}"
    raise Problem(f"month '{text}' should look like 03/2025.")


def read_past_receipts(db, text, counts):
    """Returns ([(tenant, payment)], [problems]) without saving anything."""
    lines = text.lstrip("\ufeff").splitlines()
    delimiter = ";" if lines and lines[0].count(";") > lines[0].count(",") else ","
    reader = csv.DictReader(lines, delimiter=delimiter)
    reader.fieldnames = [(f or "").strip().lower().replace(" ", "_") for f in reader.fieldnames or []]
    missing = [c for c in ("phone", "amount", "date") if c not in reader.fieldnames]
    if missing:
        return [], [f"The first row must name the columns. Missing: {', '.join(missing)}."]
    tenants = db.execute("SELECT * FROM tenants").fetchall()
    found, problems, codes = [], [], set()
    for number, row in enumerate(reader, 2):
        row = {k: (v or "").strip() for k, v in row.items() if k and isinstance(v, (str, type(None)))}
        if not any(row.values()):
            continue
        try:
            if number > 2001:
                raise Problem("upload at most 2,000 receipts at a time.")
            phone = parse_phone(row["phone"])
            unit = row.get("unit", "").lower()
            match = [t for t in tenants if t["phone"] == phone and (not unit or t["unit"].lower() == unit)]
            if not match:
                raise Problem(f"no tenant has the phone {row['phone']}" + (f" and unit {row['unit']}." if unit else ". Add the tenant first."))
            if len(match) > 1:
                raise Problem("more than one tenant has this phone. Fill in the unit column.")
            day = parse_day(row["date"])
            if day.date() > now().date():
                raise Problem("the date is in the future.")
            code = row.get("mpesa_code", "").upper()
            if code and (code in codes or db.execute(
                    "SELECT 1 FROM payments WHERE reference = ? AND cancelled IS NULL", (code,)).fetchone()):
                raise Problem(f"M-Pesa code {code} is already used.")
            codes.add(code)
            method = row.get("method", "") or ("M-Pesa" if code else "Cash")
            found.append((match[0], {
                "amount": parse_money(row["amount"], "amount"), "method": method[:30], "reference": code[:30],
                "paid_at": day.strftime("%Y-%m-%dT12:00:00"), "received_by": row.get("received_by", "")[:80],
                "month": parse_month(row.get("month"), day.strftime("%Y-%m")), "counts": int(counts),
                "old_number": row.get("old_number", "")[:40]}))
        except Problem as problem:
            problems.append(f"Row {number}: {problem}")
    if not found and not problems:
        problems.append("There are no receipts in this file.")
    return found, problems


# ---- all receipts for a year ----
#
# A tenant asks from any receipt; only an admin can send the link. `asked` is set while a request is waiting.

def receipt_years(db, tenant_id):
    """Years this tenant has receipts for, newest first."""
    return [r[0] for r in db.execute("SELECT DISTINCT substr(paid_at, 1, 4) FROM payments WHERE tenant_id = ? AND cancelled IS NULL"
                                     " ORDER BY 1 DESC", (tenant_id,))]


def year_receipts(db, tenant_id, year):
    return db.execute("SELECT * FROM payments WHERE tenant_id = ? AND cancelled IS NULL AND substr(paid_at, 1, 4) = ? ORDER BY paid_at, id",
                      (tenant_id, year)).fetchall()


def year_link(db, tenant_id, year):
    db.execute("INSERT INTO year_links (tenant_id, year, token) VALUES (?, ?, ?) ON CONFLICT DO NOTHING",
               (tenant_id, year, secrets.token_urlsafe(16)))
    return db.execute("SELECT * FROM year_links WHERE tenant_id = ? AND year = ?", (tenant_id, year)).fetchone()


def ask_for_year(db, tenant, year):
    """Asking again while a request is waiting changes nothing."""
    if year not in receipt_years(db, tenant["id"]):
        raise Problem("There are no receipts for that year.")
    with changing(db):
        link = year_link(db, tenant["id"], year)
        if not link["asked"]:
            db.execute("UPDATE year_links SET asked = ? WHERE id = ?", (stamp(now()), link["id"]))
            log(db, tenant["name"], f"Asked for {year} receipts", f"{tenant['property']}, {tenant['unit']}")


def year_answered(db, tenant_id, year):
    db.execute("UPDATE year_links SET asked = NULL WHERE tenant_id = ? AND year = ?", (tenant_id, year))


def year_months(db, tenant, year):
    """The year's twelve windows. Months with no rent and no receipt are 'none'."""
    cover = account(db, tenant)["cover"]
    kept = {r[0] for r in db.execute("SELECT month FROM payments WHERE tenant_id = ? AND counts = 0 AND cancelled IS NULL", (tenant["id"],))}
    months = [f"{year}-{i:02d}" for i in range(1, 13)]
    return [(MONTHS[i][:3], "paid" if m in kept else state(cover, m) if m in cover else "none") for i, m in enumerate(months)]


def already_uploaded(db, form_key):
    return bool(db.execute("SELECT 1 FROM payments WHERE form_key = ?", (form_key + ":0",)).fetchone())


def save_past_receipts(db, found, form_key, who):
    with changing(db):
        if already_uploaded(db, form_key):
            return 0
        for number, (tenant, p) in enumerate(found):
            insert_payment(db, tenant, f"{form_key}:{number}", p)
        for tenant_id in {t["id"] for t, _ in found}:
            refresh_receipts(db, tenant_id)
        log(db, who, f"Uploaded {len(found)} past receipts", f"Total {money(sum(p['amount'] for _, p in found))}")
        return len(found)


def receipt_number(payment_id):
    return f"RCPT-{payment_id:06d}"
