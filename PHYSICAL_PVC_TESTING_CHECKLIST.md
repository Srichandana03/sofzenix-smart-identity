# Physical visiting card test checklist

Automated checks prove the **files** are right. Only a printed card in real hands proves the **card** is right.
This checklist covers the printed test. **No card has been printed or scanned yet.**

## What the automated tests already prove (digital files only)

| Check | Evidence |
|---|---|
| Front and back PNG: 1012 × 638 px at 300 DPI (85.60 × 53.98 mm, CR80), black edges, no white pixels | `backend/tests/test_physical_cards.py` |
| The QR on the back decodes (independent reader, zxing-cpp) to `{PUBLIC_WEB_URL}/q/<token>` | `backend/tests/test_physical_cards.py`, `backend/tests/test_branded_qr_domain.py` |
| Gold-on-black QR contrast ≥ 7:1, quiet zone kept | `backend/tests/test_signature.py` |
| "powered by / Sofzenix" in the bottom-left corner; long names shrink to fit | `backend/tests/test_physical_cards.py` |
| The QR stays the same after the client's details change | `backend/tests/test_physical_cards.py`, `frontend/e2e/revised.spec.ts` |
| Production refuses QR addresses that are http, localhost, an IP address or a local/test name | `backend/tests/test_branded_qr_domain.py` |

Known limitation: some older or basic scanner apps cannot read inverted (light-on-dark) QR codes. The card uses gold
modules on black. The physical test below must confirm the phones your clients use.

## Before printing

- [ ] The website runs on the permanent `https://` domain (`docs/PRODUCTION_DEPLOYMENT.md`), and the card preview
      says the QR on the back decodes to `https://<your domain>/q/…`.
- [ ] The client's details are published (the card is made from the published details).
- [ ] Card files made on a local or test address are deleted and downloaded again.

## Print a test card

Use **Print Visiting Card** (or the downloaded PNG files) with: Scale 100% / Actual size, Margins None, Background
graphics on, and the card printer's CR80 card.

- [ ] Card size 85.60 × 53.98 mm; front and back aligned; no white edge.
- [ ] Gold colour acceptable under daylight and indoor light; black is solid.
- [ ] Name, designation and company crisp and centred; "powered by / Sofzenix" bottom-left on the back.

## QR scan test (record each result)

Scan the test card with each phone, at arm's length and at 15 cm, in daylight, indoor light and dim light, straight
and at about 30 degrees:

| Phone / OS | Camera app | Google Lens / other | Distance | Light | Angle | Opens the client's page? |
|---|---|---|---|---|---|---|
| iPhone (iOS 17+) | | | | | | |
| Samsung (Android 13+) | | | | | | |
| Budget Android (Xiaomi/Redmi, Realme) | | | | | | |
| Older Android (Android 9-10) | | | | | | |

- [ ] The phone shows your Sofzenix domain before opening, and the page opens over HTTPS (padlock).
- [ ] The scan appears in the dashboard's "QR scans, last 30 days".
- [ ] After unpublishing the client, the scan no longer shows their details; publishing again restores them.

## Sign-off

If any phone in the target list fails on the gold-on-black QR, stop before printing in volume. Changing the approved
card appearance needs the owner's approval.

| Role | Name | Date | Result |
|---|---|---|---|
| Printer | | | |
| Sofzenix | | | |
