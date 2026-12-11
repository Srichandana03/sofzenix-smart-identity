import { Clock, Globe, ImageIcon, MapPin, MessageCircle, Phone, QrCode, Share2, UserPlus, Wrench } from "lucide-react";
import type { Metadata } from "next";

import { CheckList, CtaBand, FeatureGrid, Section } from "@/components/public/marketing";
import { PageHero, SitePage } from "@/components/public/site";
import { ButtonLink } from "@/components/public/button-link";

export const metadata: Metadata = {
  title: "Digital visiting cards",
  description: "A mobile digital visiting card with one-tap call, email and WhatsApp, save-to-contacts, services, hours and maps.",
};

export default function VisitingCardsPage() {
  return (
    <SitePage>
      <PageHero eyebrow="Digital visiting card" title="Your business card, always up to date."
                actions={<>
                  <ButtonLink size="lg" className="h-11 bg-gold px-5 text-[#111827] hover:bg-gold/90" href="/register">Create your visiting card</ButtonLink>
                  <ButtonLink size="lg" variant="outline" className="h-11 border-white/30 bg-transparent px-5 text-white hover:bg-white/10 hover:text-white" href="/p/vikram-rao-demo03">See an example</ButtonLink>
                </>}>
        <p>Clients scan your QR code or open your link and reach you in one tap — then save your details straight to their phone.</p>
      </PageHero>
      <Section title="Everything a client needs">
        <FeatureGrid items={[
          { icon: Phone, title: "Call & email", body: "One-tap actions on every phone, with clicks counted in your analytics." },
          { icon: MessageCircle, title: "WhatsApp", body: "Start a chat instantly with your business number." },
          { icon: UserPlus, title: "Save contact", body: "A standard vCard file that works with iPhone and Android contacts." },
          { icon: Wrench, title: "Services & products", body: "Show what you offer with short descriptions." },
          { icon: Clock, title: "Business hours", body: "Let people know when to reach you." },
          { icon: MapPin, title: "Address & directions", body: "Open your location in maps with one tap." },
          { icon: ImageIcon, title: "Gallery", body: "Photos of your work, shop or products." },
          { icon: Globe, title: "Website & social links", body: "Link your website, portfolio and social profiles." },
          { icon: Share2, title: "Share anywhere", body: "Native sharing on mobile, or copy your link." },
        ]} />
      </Section>
      <Section title="How it works" tone="white">
        <div className="grid gap-10 md:grid-cols-2">
          <CheckList items={[
            "Fill in your details — name, designation and at least one contact method are required.",
            "Save drafts and preview exactly what visitors will see.",
            "Submit for review. Sofzenix approves it, and your approved version stays live while you edit.",
            "Share your QR code or link, and order matching PVC cards whenever you like.",
          ]} />
          <div className="rounded-2xl bg-[#111827] p-6 text-white">
            <QrCode className="size-8 text-gold" aria-hidden />
            <p className="mt-3 text-lg font-semibold">Your QR code never changes when you edit your card.</p>
            <p className="mt-2 text-sm text-slate-300">Printed cards keep working after every update. Lost a card? Revoke its code and issue a new one.</p>
          </div>
        </div>
      </Section>
      <CtaBand />
    </SitePage>
  );
}
