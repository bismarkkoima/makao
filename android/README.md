# Makao Receipts for Android

Writes the Makao rent receipt on a phone, with no internet. Records stay on that phone.

- Monthly receipts show a lit window for the month paid and a dark one for the next. Yearly receipts show all twelve months.
- Every line can be changed, switched off or added: names, dates, amounts, wording and logo.
- Four receipt designs: Sunset, Daylight, Night and the classic one from the website.
- Light and dark mode, or follow the phone.
- Saves a PDF or a JPG, prints on A4, and shares to WhatsApp.
- The home screen is a 3D building: each window is a tenant, or a month, and lights up when its rent is paid. Drag to turn it, tap a window to open it.
- Totals by month or year, a tenant list, a spreadsheet export, backups and an optional PIN.

It does not sync with the Makao website: receipts written here are separate records.

## Build
    KEYSTORE=/path/to/key.jks KEYPASS=... ./build.sh
`build.sh` lists the packages it needs. Never commit the signing key. Android only installs an update that is signed with the same key.

## Files
- `assets/receipt.js` draws the receipt once as SVG, and makes the JPG and PDF from it.
- `assets/looks.js` holds the three illustrated designs.
- `assets/app.js`, `assets/app.css` are the screens.
- `scene/scene.js` is the 3D building (three.js). After changing it, run `npm install && npm run build`.
- `src/` is the Android part: storing, saving, sharing and printing.

To look at it on a computer, open `assets/index.html` in Chrome.

## Licences
jsPDF, svg2pdf.js and three.js are MIT. The Archivo font is SIL OFL 1.1. Their licences are in `assets/lib`.
