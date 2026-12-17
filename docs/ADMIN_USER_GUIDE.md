# Administrator user guide — Sofzenix Smart Digital Identity Platform

This guide is for the administrator who manages clients day to day. Creating the administrator account on a new
server is described in [`ADMIN_SETUP.md`](ADMIN_SETUP.md).

Menu: **Dashboard · Add Client · Customer Submissions · Manage Clients · QR Codes · Settings · Logout**.

## 1. Sign in and sign out

1. Open `https://<your domain>/login`.
2. Enter the administrator email and password, then click **Sign in**. The dashboard opens directly, with no
   verification code.
3. A wrong email or password shows "Invalid email or password". Several wrong attempts in a row are blocked for a
   short time.
4. **Logout** (bottom of the menu) ends the session on this device. **Settings → Sign out of all devices** ends every
   session, for example if a phone or laptop is lost.

Sessions renew themselves while you work. After a long break you are asked to sign in again. Administrator pages
cannot be opened without signing in.

The **Dashboard** shows real figures from the database: clients, published profiles, active QR codes and QR scans in
the last 30 days. A new installation shows 0 until the first client is saved.

## 2. Add a client

1. **Add Client** opens an empty form. Type the client's details: only the **Full name** is required, and every field
   left empty stays hidden on the public profile.
2. Choose a **card design** if the client asked for one, and add a photo or brochure if wanted (sections 3 and 4).
3. Click **Save client** (section 5).

Clients who fill in the form on the website arrive in **Customer Submissions** instead, with their details already
typed in.

Clients saved earlier from an uploaded card keep their card images and the text read from them. These are shown
read-only under **Visiting card images uploaded earlier** on the client page.

## 3. Optional personal photo

In the **Profile photo (optional)** section:

- **Upload photo**: PNG, JPG or JPEG, up to 5 MB. Hidden data such as GPS location is removed. Colours are not changed.
- The **photo editor** opens with the whole photo inside the circle. Nothing is cut automatically.
  - Drag the photo with the mouse or a finger to position it.
  - Zoom with the slider, the **−**/**+** buttons, the mouse wheel or two fingers.
  - **Fit whole photo** shows all of it again, and **Reset** returns to where you started.
  - The round preview on the right shows exactly what visitors will see.
  - Space around a photo that does not fill the circle stays transparent. The background is never removed,
    replaced, blurred or retouched.
- **Apply photo** keeps your choice, and **Cancel** leaves the current photo unchanged.
- **Adjust photo** opens the editor again on the original. Photos uploaded before the editor existed open as they
  were saved. If the original is no longer stored, the page asks you to upload the photo again.
- The original photograph is kept privately for these adjustments. Only the positioned photo is ever shown publicly.
- Use **Replace photo** to choose another, or **Remove photo** to show no photo.
- On the public profile, the photo appears above the name in a round gold frame. Without a photo, nothing is shown:
  no empty circle or placeholder.

## 4. Optional company brochure

In the **Company brochure (optional)** section:

- **Upload brochure**: one brochure per client, as a PDF (several pages are fine), PNG, JPG or JPEG, up to **2 MB**.
  The file is kept exactly as uploaded: it is not compressed, converted or recoloured.
- The box shows the file name, type and size. **Preview brochure** opens it in a new tab. **Replace brochure**
  uploads a different file, and **Remove brochure** takes it away.
- Some files are refused for safety, each with a message explaining why:
  - PDFs with scripts, attachments, embedded media, automatic actions or forms (XFA);
  - password-protected or encrypted PDFs;
  - damaged files;
  - other file types such as SVG, Word documents or programs.

  Export the brochure again as a standard PDF (for example **Save as PDF** or **Print to PDF**) and upload it again.
- These checks reduce risk but cannot guarantee that a file is free of every kind of harmful content. Upload
  brochures only from sources you trust.

On the public profile, a **Company Brochure** section appears below the contact details with **View Brochure**
(opens in the phone's or browser's own viewer) and **Download Brochure**. Without a brochure the section is hidden.

## 5. Save and publish

1. **Save client** stores the details, the photo and the brochure. The client's unique
   link and QR code exist from this moment.
2. **Publish** makes the details visible to anyone who opens the link or scans the QR code.
3. To change details later, open the client, edit, then click **Save changes** and **Publish changes**.
   - Saved changes stay private until you publish them. The page shows "Saved changes are not published yet".
   - The link and QR code never change when you edit details, the photo or the brochure.
4. **Unpublish** hides the public profile, and **Deactivate** switches the link and QR code off. Both can be reversed.
   **Delete** removes the client and its files permanently, after which the link and QR code stop working.

## 6. Manage clients

**Manage Clients** lists every client, with search by name, company, email or phone. Open a client to view or edit
the details, open the public profile, and download the QR code or visiting cards.

## 7. QR codes

- **QR Codes** lists every client's QR code. On a client's page, **QR code (PNG)** downloads the gold-on-black QR,
  and **Verify QR** checks the file with an independent reader.
- The **QR resolver URL** row shows the address inside the QR code. It must start with your permanent `https://`
  domain before you print anything ([`QR_CODE_GUIDE.md`](QR_CODE_GUIDE.md)).
- Scanning the QR opens the client's published profile. Each scan is counted on the dashboard.

## 8. Public digital profile

**Open public profile** shows what visitors see on a phone, tablet or computer. Depending on what you entered,
visitors see:

- the photo, name, designation and company;
- **Call Now**, WhatsApp, **Send Email**, Website, **Get Directions**, LinkedIn and other links;
- the about text;
- **Save Contact** (adds the client to the phone's contacts);
- Share;
- the **Company Brochure** section.

Visitors do not need to sign in. Only published details are shown.

## 9. Physical visiting card

On the client's page, after publishing:

- **Preview Visiting Card** shows the front (gold name, designation and company on black) and the back (the client's
  QR with "powered by / Sofzenix"). The line under the preview confirms that the QR on the back was read by an
  independent reader and shows its address.
- **Download Front (PNG)** and **Download Back (PNG)** save 1012 × 638 px, 300 DPI images (85.60 × 53.98 mm).
  **Download Both Cards** saves a ZIP with both images.
- **Print Visiting Card** opens a print view (front, back or both). In the print dialog, choose Scale 100% / Actual
  size, Margins None, Background graphics on, and your card printer's CR80 card.
- The card never shows the photo or the brochure. Editing details keeps the same QR code, so publish changes first,
  then download or print again.
- Test-print one card and scan it with several phones before printing a batch
  ([`../PHYSICAL_PVC_TESTING_CHECKLIST.md`](../PHYSICAL_PVC_TESTING_CHECKLIST.md)).

### Choosing a card design

**Physical card design** on the client's page offers Signature Black & Gold (the default), Luxury Black, Sleek Silver,
Aura White, Royal Gold and Customized in four colours. Choose one, **Save changes**, then **Publish changes**. The
preview, PNG and ZIP downloads and the print page use the published design. The QR code and link never change, so
cards already printed keep working.

## 10. Customer submissions

Customers can send their details through the **Get Your Card** form on the website. Nothing they send is public.

1. The **Dashboard** and the menu show how many submissions are new. Open **Customer Submissions** to search by name,
   company, phone, email or reference, or to filter by status.
2. Open a submission. The customer's details are already filled in, in the same form you use for clients. Correct
   them, add a photo, brochure or card images, and change the card design if needed. The customer's notes are only
   for you. **What the customer sent** always shows the original text.
3. Choose one:
   - **Save review** keeps your corrections without creating a client (status **Under Review**).
   - **Approve and create client** creates the client record with its link and QR code, not yet public (**Approved**).
   - **Approve and publish** does the same and publishes it (**Published**).
   - **Reject** closes it without creating a client. **Reopen** undoes this.
4. After approval, continue on the client's page. One submission creates one client, even if you click twice.

A note appears if the same email address is used by another client or submission. **Delete submission** removes only
the submission: the client, profile and QR code created from it stay. If you delete the client instead, the submission
returns to **Under Review**.

## 11. Settings

**Settings** shows the administrator account and has these options:

- **Change password**: at least 12 characters, with letters and numbers.
- **Sign out of all devices**.
