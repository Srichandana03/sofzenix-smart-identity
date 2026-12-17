import type { Metadata } from "next";

import { LegalPage } from "@/components/public/legal";
import { COMMERCE_ENABLED } from "@/lib/features";

export const metadata: Metadata = { title: "Privacy" };

export default function PrivacyPage() {
  if (!COMMERCE_ENABLED) return (
    <LegalPage title="Privacy">
      <section>
        <h2>What we store</h2>
        <ul>
          <li>Client details that Sofzenix enters from a client&apos;s visiting card (name, designation, company, contact
            details and address), and the uploaded card images.</li>
          <li>Optional files a client provides to Sofzenix for their profile: a photograph and a company brochure.</li>
          <li>Details sent through the website form (see below).</li>
          <li>The Sofzenix administrator&apos;s account: name, email and a salted Argon2id password hash.</li>
          <li>Visit and QR scan statistics. Visitors are counted with a daily-rotating hash; IP addresses are not stored with them.</li>
        </ul>
      </section>
      <section id="website-form">
        <h2>Website form (&ldquo;Get Your Card&rdquo;)</h2>
        <ul>
          <li>We store the details you type in the form, the card design you choose, your notes, and when you agreed to
            this notice.</li>
          <li>We use them to review your request, contact you about it and prepare your card and digital profile.</li>
          <li>Only the Sofzenix administrator can see them. Sending the form publishes nothing: your profile becomes
            public only after Sofzenix has reviewed and published it. Your notes are never published.</li>
          <li>To limit spam we keep a scrambled code derived from your network address that changes every day. The address
            itself is not stored.</li>
          <li>Details are kept until Sofzenix deletes them. Contact Sofzenix through{" "}
            <a href="https://www.sofzenix.com/" className="underline underline-offset-4">www.sofzenix.com</a> to have yours
            corrected or deleted.</li>
        </ul>
      </section>
      <section>
        <h2>Who can see a client&apos;s details</h2>
        <ul>
          <li>Only details that Sofzenix has published are shown. Changes stay private until they are published.</li>
          <li>Visitors do not need an account. Opening a link or scanning a QR code shows only the published details.</li>
          <li>Uploaded card images and unpublished details are visible only to the Sofzenix administrator.</li>
        </ul>
      </section>
      <section>
        <h2>Changes and removal</h2>
        <ul>
          <li>Contact Sofzenix to correct, unpublish or remove a client&apos;s details.</li>
        </ul>
      </section>
    </LegalPage>
  );
  return (
    <LegalPage title="Privacy">
      <section>
        <h2>What we store</h2>
        <ul>
          <li>Account details: name, email, optional phone, a salted Argon2id password hash, and your consent record.</li>
          <li>Profile content you enter, uploaded photos, logos and resume files (images are re-encoded to remove location metadata).</li>
          <li>Orders, shipping addresses and payment references. Card numbers never reach our servers; the payment provider handles them.</li>
          <li>Visit and QR scan statistics. Visitors are counted with a daily-rotating hash; IP addresses are not stored with them.</li>
        </ul>
      </section>
      <section>
        <h2>Who can see your profile</h2>
        <ul>
          <li>Only content approved by Sofzenix is published. Edits stay private until approved.</li>
          <li>You choose public, unlisted, private or disabled visibility, and per-field rules (public, private, hidden).</li>
          <li>Possessing a QR code or link never grants more access than your settings allow. Restrictions apply immediately.</li>
          <li>Company administrators manage only the company-issued profiles they create, never your personal profiles.</li>
        </ul>
      </section>
      <section>
        <h2>Your choices</h2>
        <ul>
          <li>Disable profiles, revoke QR codes and access grants, and delete profiles that have no printed orders.</li>
          <li>Contact Sofzenix support to export or erase your account data.</li>
        </ul>
      </section>
    </LegalPage>
  );
}
