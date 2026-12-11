import { Building2 } from "lucide-react";
import type { Metadata } from "next";

import { CheckList, CtaBand, Section } from "@/components/public/marketing";
import { PricingTable } from "@/components/public/pricing-live";
import { PageHero, SitePage } from "@/components/public/site";
import { ButtonLink } from "@/components/public/button-link";

export const metadata: Metadata = { title: "Pricing", description: "Free digital profiles. PVC card pricing with volume discounts." };

export default function PricingPage() {
  return (
    <SitePage>
      <PageHero eyebrow="Pricing" title="Digital profiles are free. Pay only for printed cards.">
        <p>Volume pricing applies automatically. All payments are verified by our server before printing starts.</p>
      </PageHero>
      <Section title="PVC card prices">
        <PricingTable />
      </Section>
      <Section title="For companies" tone="white">
        <div className="grid gap-8 md:grid-cols-[1fr_auto] md:items-center">
          <div className="flex gap-4">
            <Building2 className="mt-1 size-8 shrink-0 text-gold-ink" aria-hidden />
            <CheckList items={[
              "Verified company workspace with branding and departments",
              "Invite employees or import them from CSV / Excel",
              "Bulk QR codes and bulk card orders with volume pricing",
              "Company-wide analytics and spend reporting",
            ]} />
          </div>
          <div className="flex flex-wrap gap-3">
            <ButtonLink size="lg" className="h-11 px-5" href="/register/company">Register your company</ButtonLink>
            <ButtonLink size="lg" variant="outline" className="h-11 px-5" href="/contact?topic=corporate">Talk to sales</ButtonLink>
          </div>
        </div>
      </Section>
      <CtaBand />
    </SitePage>
  );
}
