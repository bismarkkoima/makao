# Makao

Rent records, receipts and SMS for a small rental business. Needs only Python 3.10 or newer.

## Try it with made-up data
    python app.py demo
Open http://127.0.0.1:8001. The sign-in page shows the demo username and password. Demo data resets each time it starts.
`python app.py demo 5th` opens it as if today were the 5th, to see reminder day.

## Use it for real
    python app.py
The first time, it asks you to create the admin who will sign in. Then open http://127.0.0.1:8000.
Go to More, Settings first: add the business name, contact phone and how to pay.

Other commands: `python app.py adduser` adds another admin, `python app.py backup` saves a copy of all records in `backups/`.
Copy backups somewhere other than this computer. They contain tenants' personal details, so keep them private.

## Who can do what
- **Admin:** everything, including correcting receipts and giving people access.
- **Reviewer:** can open every record page, but can't change anything.
Every correction, cancellation and access change is listed under More, History, and can't be edited through the website.

## Rent rules
- Each month's rent is charged on the 1st. A new rent amount starts the next month.
- Payments cover the oldest unpaid month first. Anything extra counts towards coming months.
- Past receipts are kept for records only, unless you choose to count them as payments.

## All receipts for a year
Any receipt has "All receipts for (year), Request" at the bottom. The request shows on Makao's home page; press Send to text or
WhatsApp the tenant one link with every receipt they got that year. It goes to the phone number saved for that tenant, so
someone who only has one receipt can't see the rest. You can also make it yourself from the tenant's page without a request.

## Reminders and SMS
Reminders go to tenants who owe rent, only on the **5th** of the month (Kenyan time). Change the wording under More, Settings.

**From your own phone (default).** On the 5th, open Makao on your phone, go to Reminders and tap "Text from my phone" beside each
tenant. Your messages app opens with the text written; tap Send. It uses your airtime or SMS bundle.

**Automatic.** Phone airtime can't be used without someone tapping Send, so this uses an SMS service:
1. Open an Africa's Talking account and add credit.
2. Copy `config.example.ini` to `config.ini`, and fill in the username and API key yourself.
3. Try `mode = sandbox` first, then `mode = live`. Live texts need `base_url` to be your https address.
4. Texts go out from 9 am on the 5th while `python app.py` is running. On a web host, add a cron job instead:
   `0 9 5 * * python app.py remind` (use 6 instead of 9 if the host's clock is UTC).
If the site is off for the whole of the 5th, that month's reminders are not sent late. Never share `config.ini`.

## Put it online
Choose a host that runs Python apps (cPanel with "Setup Python App", or PythonAnywhere). Upload this folder without `data/`,
set the startup file to `passenger_wsgi.py` and the entry point to `application`, set `base_url` in `config.ini`, turn on
https, then run `python app.py adduser` in the host's terminal. Check that `data/` and `config.ini` can't be opened in a browser.

## Tests
    python tests.py

## Font

The site loads the Archivo font from Google Fonts. Without internet access to Google they fall back to the
device's own font and still work. The receipts tenants open do the same.

## Android app
An offline receipt maker for phones is in `android/`. See `android/README.md`.
