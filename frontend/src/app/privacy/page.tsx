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
          <li>The Sofzenix administrator&apos;s account: name, email and a salted Argon2id password hash.</li>
          <li>Visit and QR scan statistics. Visitors are counted with a daily-rotating hash; IP addresses are not stored with them.</li>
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
