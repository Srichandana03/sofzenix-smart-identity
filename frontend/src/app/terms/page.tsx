import type { Metadata } from "next";

import { LegalPage } from "@/components/public/legal";
import { COMMERCE_ENABLED } from "@/lib/features";

export const metadata: Metadata = { title: "Terms" };

export default function TermsPage() {
  if (!COMMERCE_ENABLED) return (
    <LegalPage title="Terms of use">
      <section>
        <h2>Requesting a card</h2>
        <ul>
          <li>The &ldquo;Get Your Card&rdquo; form sends a request to Sofzenix. It is not an order and no payment is taken on
            this website. Sofzenix reviews each request and may contact you or decline it.</li>
          <li>Send only details you are entitled to share, and only for yourself or someone who has asked you to.</li>
          <li>Pictures of cards on this website are samples. People and companies shown on them are fictional, and printed
            colours can differ slightly from a screen.</li>
        </ul>
      </section>
      <section>
        <h2>Client details</h2>
        <ul>
          <li>Each client&apos;s page shows the details Sofzenix has published from their visiting card. Please tell Sofzenix
            if anything is incorrect.</li>
          <li>Sofzenix may correct, unpublish or remove details that are inaccurate, misleading or unlawful.</li>
        </ul>
      </section>
      <section>
        <h2>Links and QR codes</h2>
        <ul>
          <li>Each client keeps the same link and QR code. Updated details appear without reprinting the card.</li>
          <li>Administration of this site is restricted to Sofzenix.</li>
        </ul>
      </section>
    </LegalPage>
  );
  return (
    <LegalPage title="Terms of use">
      <section>
        <h2>Your account and content</h2>
        <ul>
          <li>Provide accurate information and keep your password and authenticator codes private.</li>
          <li>You are responsible for the content you publish. Sofzenix may reject, suspend or remove profiles that are misleading, unlawful or impersonate others.</li>
        </ul>
      </section>
      <section>
        <h2>Printed cards</h2>
        <ul>
          <li>Cards are printed from the design proof you approve. Check spelling, contact details and colours before approving.</li>
          <li>Printing starts only after payment is verified and the design is approved. Paid orders can be cancelled through support.</li>
          <li>Prices include GST as shown at checkout. Refunds for defective cards are handled through reprints or refunds.</li>
        </ul>
      </section>
      <section>
        <h2>Companies</h2>
        <ul>
          <li>Companies must be verified before inviting employees or placing bulk orders, and may only upload data they are entitled to share.</li>
        </ul>
      </section>
    </LegalPage>
  );
}
