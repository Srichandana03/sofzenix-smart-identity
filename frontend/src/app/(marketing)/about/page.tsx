import { BadgeCheck, Eye, Printer, ShieldCheck } from "lucide-react";
import type { Metadata } from "next";

import { CtaBand, FeatureGrid, Section } from "@/components/public/marketing";
import { PageHero, SitePage } from "@/components/public/site";

export const metadata: Metadata = {
  title: "About",
  description: "Sofzenix builds smart digital identity: digital visiting cards, resume cards and print-ready PVC cards.",
};

export default function AboutPage() {
  return (
    <SitePage>
      <PageHero eyebrow="About Sofzenix" title="Identity that you share on your terms.">
        <p>
          Sofzenix brings your professional identity together: a digital visiting card for clients, a digital resume for
          employers, and a premium PVC card in your pocket — all connected by a QR code that you control.
        </p>
      </PageHero>
      <Section title="What we believe">
        <FeatureGrid columns={4} items={[
          { icon: Eye, title: "You decide what is seen", body: "Public, unlisted or private profiles, with privacy per field. A QR code never unlocks more than you allow." },
          { icon: BadgeCheck, title: "Reviewed before published", body: "Every profile and card design is checked by the Sofzenix team before it goes live or to print." },
          { icon: Printer, title: "What you approve is printed", body: "The same layout engine draws your preview and the production file, so the card matches the proof." },
          { icon: ShieldCheck, title: "Security by default", body: "Modern password hashing, multi-factor authentication for staff, signed private files and audit logs." },
        ]} />
      </Section>
      <Section title="Who it is for" tone="white">
        <div className="grid gap-6 md:grid-cols-3">
          {[
            ["Professionals & business owners", "Share contact details, services, hours and directions from one link or tap."],
            ["Job seekers & employees", "A structured resume with a downloadable PDF that always respects your privacy choices."],
            ["Companies", "Verified workspaces with branding, departments, invitations, bulk import and bulk card orders."],
          ].map(([t, b]) => (
            <div key={t} className="rounded-2xl bg-background p-6">
              <h3 className="font-semibold">{t}</h3>
              <p className="mt-2 text-sm text-muted-foreground">{b}</p>
            </div>
          ))}
        </div>
      </Section>
      <Section title="Roadmap">
        <p className="max-w-2xl text-muted-foreground">
          NFC-enabled cards and native mobile apps are planned future enhancements. Today, every card uses a secure QR code
          that works with any phone camera.
        </p>
      </Section>
      <CtaBand />
    </SitePage>
  );
}
