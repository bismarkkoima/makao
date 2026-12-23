"""Run with: python tests.py"""
import io
import json
import os
import re
import tempfile
import unittest
from unittest import mock
from urllib.parse import urlencode

import app as web
import core
import sms

PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) + b"\r\n--tricky\r\n"


class Browser:
    def __init__(self, app):
        self.app, self.cookie, self.csrf = app, "", ""

    def send(self, method, path, body=b"", kind="application/x-www-form-urlencoded", **extra):
        path, _, query = path.partition("?")
        env = {"REQUEST_METHOD": method, "PATH_INFO": path, "QUERY_STRING": query, "HTTP_HOST": "makao.test", "REMOTE_ADDR": "1.1.1.1",
               "CONTENT_LENGTH": str(len(body)), "CONTENT_TYPE": kind, "wsgi.input": io.BytesIO(body), "HTTP_COOKIE": self.cookie, **extra}
        out = {}
        self.raw = b"".join(self.app(env, lambda status, headers: out.update(status=int(status[:3]), headers=dict(headers))))
        self.status, self.headers, self.text = out["status"], out["headers"], self.raw.decode("utf-8", "replace")
        if "Set-Cookie" in self.headers:
            self.cookie = self.headers["Set-Cookie"].split(";")[0]
        found = re.search(r'name="csrf" value="([^"]+)"', self.text)
        if found:
            self.csrf = found.group(1)
        return self

    def get(self, path):
        return self.send("GET", path)

    def post(self, path, files=None, csrf=None, **form):
        form = {"csrf": self.csrf if csrf is None else csrf, **form}
        if files is None:
            return self.send("POST", path, urlencode(form, doseq=True).encode())
        body = b"".join(f'--XX\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in form.items())
        for k, v in files.items():
            body += f'--XX\r\nContent-Disposition: form-data; name="{k}"; filename="f"\r\n\r\n'.encode() + v + b"\r\n"
        return self.send("POST", path, body + b"--XX--\r\n", "multipart/form-data; boundary=XX")

    def login(self, name, password="long-password"):
        self.post("/login", username=name, password=password)
        self.get("/more")
        return self


class MakaoTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.config = {"database": os.path.join(self.folder.name, "t.db"), "base_url": "https://makao.test", "mode": "test",
                       "username": "u", "api_key": "k", "sender": "", "demo": False}
        self.app = web.make_app(self.config)
        self.db = core.connect(self.config["database"])
        core.add_user(self.db, "boss", "Boss", "long-password")
        core.add_user(self.db, "looker", "Looker", "long-password", "reviewer")
        self.boss = Browser(self.app).login("boss")
        self.month = core.this_month()

    def tearDown(self):
        self.db.close()
        self.folder.cleanup()

    def tenant(self, back=0, rent="10000", phone="0712345678", unit="A1", **more):
        self.boss.post("/tenants/new", name=more.pop("name", "Ann Tenant"), phone=phone, property="Court", unit=unit, rent=rent,
                       start=core.add_months(self.month, -back), opening=more.pop("opening", "0"))
        self.assertEqual(self.boss.status, 303, self.boss.text)
        return int(re.search(r"\d+", self.boss.headers["Location"]).group())

    def pay(self, tenant, amount="10000", key=None, when=None, files=None, **more):
        form = {"form_key": key or os.urandom(16).hex(), "amount": amount, "method": "Cash", "reference": "",
                "paid_at": when or core.now().strftime("%Y-%m-%dT%H:%M"), **more}
        return self.boss.post(f"/tenants/{tenant}/pay", files=files, **form)

    def receipt(self, number):
        return json.loads(self.db.execute("SELECT receipt FROM payments WHERE id = ?", (number,)).fetchone()[0])

    def balance(self, tenant):
        return core.account(self.db, self.db.execute("SELECT * FROM tenants WHERE id = ?", (tenant,)).fetchone())["balance"]

    # rent rules

    def test_oldest_month_is_paid_first(self):
        t = self.tenant(back=2)
        self.pay(t, "15000")
        r = self.receipt(1)
        self.assertEqual(r["heading"], f"{core.month_range(core.add_months(self.month, -2), core.add_months(self.month, -1))} rent received")
        self.assertEqual(r["balance"], 1500000)
        self.pay(t, "15000")
        self.assertEqual(self.receipt(2)["balance"], 0)
        self.assertIn("Every month paid since", self.receipt(2)["record"])

    def test_part_and_ahead(self):
        t = self.tenant()
        self.pay(t, "4000.50")
        self.assertTrue(self.receipt(1)["heading"].startswith("Part of"))
        self.assertEqual(self.balance(t), 599950)
        self.pay(t, "5999.50")
        self.assertTrue(self.receipt(2)["heading"].startswith("Rest of"))
        self.pay(t, "10000")
        self.assertEqual(self.balance(t), -1000000)
        self.assertEqual(self.receipt(3)["record"], f"Paid ahead to {core.month_name(core.add_months(self.month, 1))}")

    def test_receipt_windows(self):
        t = self.tenant()
        name = lambda n: core.month_name(core.add_months(self.month, n))
        self.pay(t, "4000")
        self.assertEqual(self.receipt(1)["pair"], [["part", "Part paid", name(0)], ["", "Still owed", "KES 6,000"]])
        self.pay(t, "6000")
        self.assertEqual(self.receipt(2)["pair"], [["paid", "Paid", name(0)], ["", "Next rent", name(1)]])
        self.pay(t, "15000")
        self.assertEqual(self.receipt(3)["pair"], [["paid", "Paid", name(1)], ["part", "Part paid", name(2)]])
        self.pay(t, "1000")
        self.assertEqual(self.receipt(4)["pair"], [["part", "Part paid", name(2)], ["", "Rest due", name(2)]])

    def test_receipt_page_details(self):
        t = self.tenant()
        self.pay(t)
        token = self.db.execute("SELECT token FROM payments WHERE id = 1").fetchone()[0]
        self.db.execute("UPDATE tenants SET phone = '+254700123456'")
        text = Browser(self.app).get(f"/r/{token}").text
        for words in ("0700 123 456", "KES 10,000 flat", "Nil (0)", "Next rent"):
            self.assertIn(words, text)
        self.boss.post("/receipts/1/cancel", reason="Never arrived")
        text = Browser(self.app).get(f"/r/{token}").text
        self.assertIn("<b>Cancelled</b>", text)
        self.assertNotIn("<b>Paid</b>", text)

    def test_year_request(self):
        t, other = self.tenant(back=2), self.tenant(phone="0712345679", unit="A2", name="Bob Other")
        self.pay(t), self.pay(t), self.pay(other)
        self.pay(t)
        self.boss.post("/receipts/4/cancel", reason="Twice")
        token = self.db.execute("SELECT token FROM payments WHERE id = 1").fetchone()[0]
        year, guest = self.month[:4], Browser(self.app)
        self.assertNotIn("Receipt requests", self.boss.get("/").text)
        self.assertEqual(guest.post(f"/r/{token}/year", year="1999").status, 400)
        for _ in range(2):
            self.assertEqual(guest.post(f"/r/{token}/year", year=year).status, 303)
        link = self.db.execute("SELECT token FROM year_links WHERE asked IS NOT NULL").fetchall()
        self.assertEqual(len(link), 1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM history WHERE action LIKE 'Asked%'").fetchone()[0], 1)
        text = guest.get(f"/r/{token}").text
        self.assertIn(f"You asked for all {year} receipts", text)
        self.assertNotIn(link[0][0], text)
        self.assertIn("Receipt requests", self.boss.get("/").text)
        self.assertIn(link[0][0], self.boss.get(f"/tenants/{t}/year/{year}").text)
        self.assertEqual(guest.get(f"/tenants/{t}/year/{year}").status, 303)
        csrf = self.db.execute("SELECT csrf FROM sessions").fetchone()[0]
        self.boss.post(f"/texted/{t}", kind="Year", year=year, csrf=csrf)
        self.assertEqual(self.boss.status, 204)
        self.assertNotIn("Receipt requests", self.boss.get("/").text)
        text = guest.get(f"/y/{link[0][0]}").text
        self.assertIn("KES 20,000", text)
        self.assertIn("RCPT-000002", text)
        self.assertNotIn("RCPT-000003", text)
        self.assertNotIn("RCPT-000004", text)
        self.assertNotIn("Bob Other", text)
        self.assertEqual(guest.get("/y/" + "x" * 22).status, 404)

    def test_earlier_debt(self):
        t = self.tenant(opening="3000")
        self.assertEqual(self.balance(t), 1300000)
        self.pay(t, "3000")
        self.assertEqual(self.receipt(1)["heading"], "Earlier balance payment received")

    def test_rent_change_starts_next_month(self):
        t = self.tenant()
        self.boss.post(f"/tenants/{t}/edit", name="Ann", phone="0712345678", property="Court", unit="A1", rent="12000",
                       start=self.month, opening="0", ended="")
        self.assertEqual(self.balance(t), 1000000)
        core.bill_months(self.db, core.add_months(self.month, 1))
        self.assertEqual(self.balance(t), 2200000)

    def test_moving_out_stops_rent(self):
        t = self.tenant(back=2)
        self.boss.post(f"/tenants/{t}/edit", name="Ann", phone="0712345678", property="Court", unit="A1", rent="10000",
                       start=core.add_months(self.month, -2), opening="0", ended=core.add_months(self.month, -1))
        self.assertEqual(self.balance(t), 2000000)

    def test_late_entry_reorders_receipts(self):
        t, last = self.tenant(back=1), core.add_months(self.month, -1)
        self.pay(t, "10000")
        self.pay(t, "10000", when=f"{last}-05T10:00")
        self.assertEqual(self.receipt(2)["heading"], f"{core.month_name(last)} rent received")
        self.assertEqual(self.receipt(1)["heading"], f"{core.month_name(self.month)} rent received")
        self.assertEqual(self.receipt(2)["balance"], 0)

    # payments

    def test_double_tap_saves_once(self):
        t, key = self.tenant(), "ab" * 16
        self.pay(t, key=key, text="1")
        self.pay(t, key=key, text="1")
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM payments").fetchone()[0], 1)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM messages").fetchone()[0], 1)

    def test_mpesa_code_used_once(self):
        t = self.tenant()
        self.pay(t, method="M-Pesa", reference="tle4x7q2rs")
        self.assertEqual(self.boss.status, 303)
        self.pay(t, method="M-Pesa", reference="TLE4X7Q2RS")
        self.assertEqual(self.boss.status, 400)
        self.assertIn("already on another payment", self.boss.text)

    def test_bad_amounts(self):
        t = self.tenant()
        for amount in ("", "abc", "-5", "0", "1.234", "NaN", "Infinity", "1e30"):
            self.assertEqual(self.pay(t, amount).status, 400, amount)
        self.assertEqual(self.pay(t, when="2999-01-01T10:00").status, 400)

    # corrections

    def test_correction_keeps_history(self):
        t = self.tenant()
        self.pay(t, "9000")
        form = dict(amount="10000", method="Cash", reference="", paid_at=core.now().strftime("%Y-%m-%dT%H:%M"), tenant="Ann T", home="Court, A1", received_by="Boss")
        self.assertEqual(self.boss.post("/receipts/1/correct", **form, reason="").status, 400)
        self.boss.post("/receipts/1/correct", **form, reason="Typed wrong")
        self.assertEqual(self.boss.status, 303)
        self.assertEqual(self.balance(t), 0)
        page = self.boss.get("/receipts/1").text
        self.assertIn("KES 9,000 changed to KES 10,000", page)
        self.assertIn("Typed wrong", page)
        token = self.db.execute("SELECT token FROM payments WHERE id = 1").fetchone()[0]
        self.assertIn("Corrected on", Browser(self.app).get(f"/r/{token}").text)
        with self.assertRaises(Exception):
            self.db.execute("DELETE FROM history")

    def test_cancel(self):
        t = self.tenant()
        self.pay(t)
        self.boss.post("/receipts/1/cancel", reason="Never arrived")
        self.assertEqual(self.balance(t), 1000000)
        token = self.db.execute("SELECT token FROM payments WHERE id = 1").fetchone()[0]
        self.assertIn("not proof of payment", Browser(self.app).get(f"/r/{token}").text)

    # uploads

    def csv(self, rows, counts="0", confirm=True):
        sheet = "phone,amount,date,month,mpesa_code,old_number\n" + rows
        self.boss.post("/upload", files={"sheet": sheet.encode()}, counts=counts)
        if self.boss.status == 200 and confirm and 'name="confirm"' in self.boss.text:
            key = re.search(r'form_key" value="(\w+)', self.boss.text).group(1)
            for _ in range(2):  # a double tap must not save twice
                self.boss.post("/upload", form_key=key, confirm="1", counts=counts, sheet_text=sheet)
        return self.boss

    def test_past_receipts_for_records(self):
        t = self.tenant()
        self.csv("712345678,9000,14/03/2024,,QWE1234567,17\n0712345678,9000,2024-04-14,04/2024,,18\n")
        self.assertEqual(self.boss.status, 303)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM payments").fetchone()[0], 2)
        self.assertEqual(self.balance(t), 1000000)
        self.assertEqual(self.receipt(1)["heading"], "March 2024 rent received")
        self.assertIsNone(self.receipt(1)["balance"])

    def test_past_receipts_that_count(self):
        t = self.tenant(back=1)
        self.csv(f"0712345678,10000,{core.add_months(self.month, -1)}-03,,,\n", counts="1")
        self.assertEqual(self.balance(t), 1000000)

    def test_bad_rows_save_nothing(self):
        self.tenant()
        self.csv("0712345678,9000,14/03/2024,,,\n0799999999,9000,14/03/2024,,,\n0712345678,x,14/03/2024,,,\n0712345678,5,31/02/2024,,,\n")
        for text in ("Row 3", "Row 4", "Row 5"):
            self.assertIn(text, self.boss.text)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM payments").fetchone()[0], 0)

    def test_original_file(self):
        t = self.tenant()
        self.pay(t, files={"original": PNG})
        self.assertEqual(self.boss.get("/receipts/1/original").raw, PNG)
        self.assertEqual(self.boss.headers["Content-Type"], "image/png")
        self.assertEqual(Browser(self.app).get("/receipts/1/original").status, 303)
        self.assertEqual(self.boss.post("/receipts/1/original", files={"original": b"<script>alert(1)</script>"}).status, 400)
        self.assertEqual(self.pay(t, files={"original": b"nope"}).status, 400)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM payments").fetchone()[0], 1)

    # access

    def test_strangers_and_reviewers(self):
        t = self.tenant()
        self.pay(t)
        paths = ["/", f"/tenants/{t}", "/receipts", "/receipts/1", "/messages", "/more", "/history"]
        admin_only = ["/tenants/new", f"/tenants/{t}/edit", f"/tenants/{t}/pay", "/reminders", "/upload", "/people", "/settings", "/receipts/1/correct", "/receipts.csv"]
        stranger, looker = Browser(self.app), Browser(self.app).login("looker")
        for path in paths + admin_only:
            self.assertEqual(stranger.get(path).headers.get("Location"), "/login", path)
        for path in paths:
            self.assertEqual(looker.get(path).status, 200, path)
        for path in admin_only:
            self.assertEqual(looker.get(path).status, 403, path)
        for path in ["/receipts/1/cancel", "/receipts/1/original", "/people", f"/tenants/{t}/pay", "/"]:
            self.assertEqual(looker.post(path, reason="x").status, 403, path)

    def test_people(self):
        self.boss.post("/people", action="add", name="New", username="newbie", password="long-password", role="reviewer")
        new = Browser(self.app).login("newbie")
        self.assertEqual(new.get("/").status, 200)
        me = self.db.execute("SELECT id FROM users WHERE username = 'boss'").fetchone()[0]
        self.assertEqual(self.boss.post("/people", action="remove", id=me).status, 400)
        other = self.db.execute("SELECT id FROM users WHERE username = 'newbie'").fetchone()[0]
        self.boss.post("/people", action="remove", id=other)
        self.assertEqual(new.get("/").status, 303)

    def test_forged_forms_and_guessing(self):
        self.assertEqual(self.boss.post("/settings", csrf="wrong", business="X").status, 403)
        self.assertEqual(self.boss.send("POST", "/login", b"", HTTP_ORIGIN="https://evil.test").status, 403)
        guesser = Browser(self.app)
        for _ in range(8):
            guesser.post("/login", username="boss", password="wrong")
        guesser.post("/login", username="boss", password="long-password")
        self.assertIn("Too many attempts", guesser.text)

    def test_names_cannot_inject_code(self):
        t = self.tenant(name="<script>x</script>")
        self.pay(t)
        token = self.db.execute("SELECT token FROM payments WHERE id = 1").fetchone()[0]
        for path in ["/", f"/tenants/{t}", "/receipts", "/history", "/reminders", f"/r/{token}", "/receipts?q=<script>x"]:
            self.assertNotIn("<script>x", self.boss.get(path).text, path)

    def test_password_change(self):
        second = Browser(self.app).login("boss")
        self.boss.post("/password", old="long-password", new="another-password")
        self.assertEqual(self.boss.get("/").status, 200)
        self.assertEqual(second.get("/").status, 303)

    # texts

    def on_day(self, day, hour=10):
        return mock.patch("core.now", return_value=core.now().replace(day=day, hour=hour))

    def statuses(self):
        return [r["status"] for r in self.db.execute("SELECT status FROM messages ORDER BY id")]

    def test_reminders_only_on_the_5th(self):
        self.tenant()
        for day in (1, 4, 6, 28):
            with self.on_day(day):
                self.assertEqual(self.boss.post("/reminders").status, 400, day)
                self.assertEqual(sms.send_reminders(self.db, self.config), 0)
                self.assertIn("Next: 5 ", self.boss.get("/reminders").text)
        self.assertEqual(self.statuses(), [])
        with self.on_day(5):
            self.assertEqual(sms.send_reminders(self.db, self.config), 1)
            self.assertEqual(sms.send_reminders(self.db, self.config), 0)
            self.boss.post("/reminders")
        self.assertEqual(self.statuses(), ["test"])

    def test_paid_tenants_are_not_reminded(self):
        t = self.tenant()
        self.pay(t)
        with self.on_day(5):
            self.assertEqual(sms.send_reminders(self.db, self.config), 0)

    def test_failed_reminder_retries_only_when_asked(self):
        self.tenant()
        with self.on_day(5), mock.patch("sms.deliver", return_value=("failed", "No credit")):
            sms.send_reminders(self.db, self.config)
            sms.send_reminders(self.db, self.config)
        self.assertEqual(self.statuses(), ["failed"])
        with self.on_day(5):
            self.boss.post("/reminders")
        self.assertEqual(self.statuses(), ["failed", "test"])

    def test_phone_mode(self):
        self.config["mode"] = "phone"
        t = self.tenant()
        with self.on_day(6):
            self.assertNotIn("sms:", self.boss.get("/reminders").text)
            self.assertEqual(self.boss.post(f"/texted/{t}", kind="Reminder").status, 400)
        with self.on_day(5):
            self.assertIn("sms:+254712345678?body=Hello%20Ann", self.boss.get("/reminders").text)
            self.assertEqual(self.boss.post(f"/texted/{t}", kind="Reminder").status, 204)
            self.assertIn("opened on phone", self.boss.get("/reminders").text)
            self.assertEqual(sms.send_reminders(self.db, self.config), 0)
        self.pay(t)
        page = self.boss.get("/receipts/1").text
        self.assertIn("sms:+254712345678?body=Makao", page)
        self.assertIn("kind=\"Receipt&amp;payment=1\"", page)
        self.assertEqual(self.boss.post(f"/texted/{t}", kind="Receipt", payment="1").status, 204)
        self.assertEqual(self.statuses(), ["phone", "phone"])

    def test_reminder_template(self):
        save = lambda text: self.boss.post("/settings", business="Makao", contact="0700 000 000", pay_how="Pay by M-Pesa to 0700 000 000", reminder=text)
        self.assertEqual(save("Pay {amout} {amount}").status, 400)
        self.assertEqual(save("Please pay").status, 400)
        self.assertEqual(save(core.SAMPLE_REMINDER).status, 303)
        text = sms.reminder_text(core.settings(self.db), {"name": "Grace Wanjiru", "property": "Sample Court", "unit": "2B-4"}, 1350000)
        self.assertEqual(text, "Hello Grace, KES 13,500 rent is due for Sample Court, 2B-4. Pay by M-Pesa to 0700 000 000. "
                               "If you have paid, please ignore this. Makao 0700 000 000")
        self.assertEqual(sms.parts(text), 1)

    def test_sms_answers(self):
        live = {**self.config, "mode": "live"}
        def answer(data):
            return mock.patch("urllib.request.urlopen", return_value=io.BytesIO(json.dumps(data).encode()))
        with answer({"SMSMessageData": {"Recipients": [{"statusCode": 101, "cost": "KES 0.8"}]}}) as sent:
            self.assertEqual(sms.deliver(live, "+254712345678", "Hi")[0], "sent")
            self.assertIn(b"to=%2B254712345678", sent.call_args[0][0].data)
        with answer({"SMSMessageData": {"Recipients": [{"statusCode": 405, "status": "InsufficientBalance"}]}}):
            self.assertEqual(sms.deliver(live, "+254712345678", "Hi"), ("failed", "InsufficientBalance"))
        with mock.patch("urllib.request.urlopen", side_effect=TimeoutError):
            self.assertEqual(sms.deliver(live, "+254712345678", "Hi")[0], "unknown")
        self.assertEqual(sms.deliver({**live, "base_url": "http://127.0.0.1"}, "+254712345678", "Hi")[0], "failed")

    def test_floors_come_from_unit_names(self):
        import scene
        self.assertEqual([scene.floor_of(u) for u in ("2B-4", "304", "1204", "G2", "3a", "A1", "Shop 1")], [2, 3, 12, 0, 3, None, None])
        self.assertEqual([scene.floor_of(u) for u in ("001", "003", "004", "08", "009", "010", "012")], [0, 0, 1, 2, 2, 3, 3])

    def test_live_preview_and_search(self):
        t = self.tenant(back=1)
        last = core.month_name(core.add_months(self.month, -1))
        self.assertIn(f"{last} rent", self.boss.get(f"/tenants/{t}/preview?amount=10000").text)
        self.assertIn("every month paid", self.boss.get(f"/tenants/{t}/preview?amount=20000").text)
        self.assertIn("Enter an amount", self.boss.get(f"/tenants/{t}/preview?amount=x").text)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM payments").fetchone()[0], 0)
        self.pay(t)
        self.assertIn("RCPT-000001", self.boss.get("/find?q=rcpt-000001").text)
        self.assertIn(f"/tenants/{t}", self.boss.get("/find?q=ann").text)
        looker = Browser(self.app).login("looker")
        self.assertNotIn("/people", looker.get("/find?q=").text)
        self.assertEqual(looker.get(f"/tenants/{t}/preview?amount=1").status, 403)
        self.assertEqual(Browser(self.app).get("/find?q=ann").status, 303)

    def test_statement_ends_at_the_balance(self):
        t = self.tenant(back=1, opening="500")
        self.pay(t, "12000")
        page = self.boss.get(f"/tenants/{t}").text
        self.assertEqual(re.search(r'<td class="n">([^<]*)</td></tr>', page).group(1), core.money(self.balance(t))[4:])

    def test_every_page_loads(self):
        t = self.tenant()
        self.pay(t, text="1")
        for path in ["/", "/tenants/new", f"/tenants/{t}", f"/tenants/{t}/edit", f"/tenants/{t}/pay", "/receipts", "/receipts/1", "/receipts/1/correct",
                     "/receipts.csv", "/upload", "/upload/template.csv", "/reminders", "/messages", "/more", "/history", "/people", "/password", "/settings"]:
            self.assertEqual(self.boss.get(path).status, 200, path)
        self.assertEqual(self.boss.get("/nope").status, 404)


if __name__ == "__main__":
    unittest.main()
