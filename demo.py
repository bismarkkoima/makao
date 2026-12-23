"""Made-up data for trying Makao: `python app.py demo`. Never used by the real site."""
import os
import secrets

import core

USER, PASSWORD = "demo", "makao-demo-window"


def pretend_reminder_day():
    """Show the demo as if today were the latest 5th, at 10 am."""
    today = core.now()
    month = core.this_month() if today.day >= core.REMINDER_DAY else core.add_months(core.this_month(), -1)
    pretend = today.replace(year=int(month[:4]), day=core.REMINDER_DAY, month=int(month[5:]), hour=10, minute=0)
    core.now = lambda: pretend


def prepare(config):
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "demo.db")
    for end in ("", "-wal", "-shm"):
        if os.path.exists(path + end):
            os.remove(path + end)
    core.create(path)
    db = core.connect(path)
    db.execute("PRAGMA synchronous = OFF")  # made-up data, so speed matters more than safety
    core.add_user(db, USER, "Sample Agent", PASSWORD)
    core.save_settings(db, {**core.DEFAULT_SETTINGS, "business": "Makao", "contact": "+254 700 000 000", "pay_how": "Pay by M-Pesa to 0700 000 000"})
    month = core.this_month()
    place, rent = "Makao House", 14000
    people = [  # name, unit, months lived there, share of this month paid
        ("Peter Mwangi", "001", 11, 1), ("Faith Achieng", "002", 6, 0.5), ("Lucy Njeri", "003", 9, 1),
        ("John Kiprono", "004", 5, 0), ("Mary Atieno", "005", 11, 1), ("Grace Wanjiru", "006", 9, 1),
        ("Kevin Maina", "007", 8, 1), ("Esther Chebet", "008", 11, 2), ("Paul Mutua", "009", 11, 0),
        ("Samuel Kariuki", "010", 10, 0.4), ("Ruth Wambui", "011", 7, 1), ("Brian Otieno", "012", 3, 1)]
    for n, (name, unit, back, latest) in enumerate(people):
        tenant = db.execute("INSERT INTO tenants (name, phone, property, unit, rent, start) VALUES (?, ?, ?, ?, ?, ?)",
                            (name, f"+2547000000{n:02d}", place, unit, rent * 100, core.add_months(month, -back))).lastrowid
        core.bill_months(db)
        for i in range(back + 1):
            share = latest if i == back else 0 if name == "Paul Mutua" and i == back - 1 else 1
            if share:
                m = core.add_months(month, i - back)
                day = min(core.now().day, 1 + n * 5 % 11) if i == back else 1 + (n * 7 + i) % 14
                core.record_payment(db, tenant, secrets.token_hex(16), {
                    "amount": int(rent * 100 * share), "method": "Cash" if n % 6 == 5 else "M-Pesa", "reference": "" if n % 6 == 5 else f"DEMO{n:02d}{i:02d}XY",
                    "paid_at": f"{m}-{day:02d}T00:05:00" if i == back else f"{m}-{day:02d}T10:30:00", "received_by": "Sample Agent"}, "Sample Agent")
    asker = db.execute("SELECT * FROM tenants WHERE name = 'Samuel Kariuki'").fetchone()
    core.ask_for_year(db, asker, core.receipt_years(db, asker["id"])[0])
    db.close()
    return {**config, "database": path, "mode": "phone", "base_url": "http://127.0.0.1:8001", "demo": (USER, PASSWORD)}
