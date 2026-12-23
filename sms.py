"""Sending texts through Africa's Talking.

Modes, set in config.ini:
  phone    opens the messages app on your own phone, ready to send on your airtime or SMS bundle
  test     nothing leaves this computer; messages are only written to the log
  sandbox  Africa's Talking's simulator
  live     real texts, paid from your SMS credit
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request

import core

URLS = {"sandbox": "https://api.sandbox.africastalking.com/version1/messaging",
        "live": "https://api.africastalking.com/version1/messaging"}


def parts(body):
    """How many texts the phone company will charge for."""
    single, joined = (160, 153) if body.isascii() else (70, 67)
    return 1 if len(body) <= single else -(-len(body) // joined)


def deliver(config, phone, body):
    """Returns (status, detail)."""
    if config["mode"] == "phone":
        return "failed", "Texts are set to go from your phone. Open the receipt or reminder and tap the text button"
    if config["mode"] == "test":
        return "test", "Test mode: not sent"
    if config["mode"] == "live" and not config["base_url"].startswith("https://"):
        return "failed", "Set base_url to your https website address in config.ini first"
    fields = {"username": config["username"], "to": phone, "message": body}
    if config["sender"]:
        fields["from"] = config["sender"]
    request = urllib.request.Request(
        URLS[config["mode"]], urllib.parse.urlencode(fields).encode(),
        {"apiKey": config["api_key"], "Accept": "application/json",
         "Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            data = json.load(response)["SMSMessageData"]
        if not data.get("Recipients"):
            return "failed", str(data.get("Message", "No recipient accepted"))[:200]
        result = data["Recipients"][0]
        if int(result["statusCode"]) in (100, 101, 102):
            return "sent", f"Cost {result.get('cost', 'unknown')}"
        return "failed", str(result.get("status", "Rejected"))[:200]
    except urllib.error.HTTPError as error:
        return "failed", f"SMS service refused it (error {error.code}). Check the username and API key"
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        # The text may have gone out before the connection dropped, so never resend by itself.
        return "unknown", "No clear answer from the SMS service. Check its dashboard before resending"


def send(db, config, tenant, kind, body, reminder_month=None):
    row = db.execute(
        "INSERT INTO messages (tenant_id, kind, phone, body, status, detail, created) VALUES (?, ?, ?, ?, 'unknown', 'Sending', ?)",
        (tenant["id"], kind, tenant["phone"], body, core.stamp(core.now()))).lastrowid
    if reminder_month:
        db.execute("UPDATE reminders SET message_id = ? WHERE tenant_id = ? AND month = ?", (row, tenant["id"], reminder_month))
    status, detail = deliver(config, tenant["phone"], body)
    db.execute("UPDATE messages SET status = ?, detail = ? WHERE id = ?", (status, detail, row))
    return status


def receipt_text(config, payment):
    r = json.loads(payment["receipt"])
    owed = f"Balance {core.money(r['balance'])}. " if r["balance"] and r["balance"] > 0 else ""
    return (f"{r['business']}: {core.money(payment['amount'])} received. {r['period']}, {r['home']}. "
            f"{owed}Receipt: {config['base_url']}/r/{payment['token']}")


def year_text(config, info, tenant, link):
    return (f"{info['business']}: all your {link['year']} rent receipts, {tenant['property']}, {tenant['unit']}: "
            f"{config['base_url']}/y/{link['token']}")


SLOTS = ("name", "amount", "home", "month", "pay", "business", "contact")


def check_template(text):
    unknown = [w for w in re.findall(r"\{([^{}]*)\}", text) if w not in SLOTS]
    if unknown:
        raise core.Problem(f"Reminder message: {{{unknown[0]}}} isn't one of the words Makao can fill in.")
    if "{amount}" not in text:
        raise core.Problem("Reminder message: include {amount} so tenants know what they owe.")


def reminder_text(info, tenant, balance):
    values = {"name": tenant["name"].split()[0], "amount": core.money(balance), "home": f"{tenant['property']}, {tenant['unit']}",
              "month": core.month_name(core.this_month()), "pay": info["pay_how"].rstrip(".") + "." if info["pay_how"] else "",
              "business": info["business"], "contact": info["contact"]}
    text = re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), m.group(0)), info["reminder"])
    return " ".join(text.split())


def owing(db):
    """Everyone who owes rent: [(tenant, balance, this month's reminder status or None)]."""
    rows = []
    for t in db.execute("SELECT t.*, r.month AS reminded, m.status AS sms_status FROM tenants t"
                        " LEFT JOIN reminders r ON r.tenant_id = t.id AND r.month = ? LEFT JOIN messages m ON m.id = r.message_id"
                        " ORDER BY t.name COLLATE NOCASE", (core.this_month(),)).fetchall():
        balance = core.account(db, t)["balance"]
        if balance > 0:
            rows.append((t, balance, (t["sms_status"] or "unknown") if t["reminded"] else None))
    return rows


def send_reminders(db, config, retry_failed=False):
    """Text everyone who owes, once each, and only on the reminder day. Returns how many were handled."""
    if not core.reminder_today() or config["mode"] == "phone":
        return 0
    core.bill_months(db)
    info, month, count = core.settings(db), core.this_month(), 0
    for tenant, balance, status in owing(db):
        if not core.reminder_today():
            break
        if status == "failed" and retry_failed:
            db.execute("DELETE FROM reminders WHERE tenant_id = ? AND month = ?"
                       " AND message_id IN (SELECT id FROM messages WHERE status = 'failed')", (tenant["id"], month))
        # Only one run can claim a tenant for the month, so nobody is texted twice.
        if db.execute("INSERT OR IGNORE INTO reminders (tenant_id, month) VALUES (?, ?)", (tenant["id"], month)).rowcount:
            send(db, config, tenant, "Reminder", reminder_text(info, tenant, balance), month)
            count += 1
    return count


def phone_link(config, phone, body):
    """Opens the messages app with the text written. The demo leaves the number out."""
    return f"sms:{'' if config['demo'] else phone}?body={urllib.parse.quote(body)}"


def whatsapp_link(config, phone, body):
    return f"https://wa.me/{'' if config['demo'] else phone.lstrip('+')}?text={urllib.parse.quote(body)}"


def note_opened(db, tenant, kind, body):
    row = db.execute("INSERT INTO messages (tenant_id, kind, phone, body, status, detail, created) VALUES (?, ?, ?, ?, 'phone', ?, ?)",
                     (tenant["id"], kind, tenant["phone"], body, "Makao can't see whether Send was tapped", core.stamp(core.now()))).lastrowid
    if kind == "Reminder":
        db.execute("INSERT INTO reminders VALUES (?, ?, ?) ON CONFLICT DO UPDATE SET message_id = excluded.message_id",
                   (tenant["id"], core.this_month(), row))
