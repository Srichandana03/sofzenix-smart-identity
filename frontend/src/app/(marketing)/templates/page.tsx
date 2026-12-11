import type { Metadata } from "next";

import { CtaBand, Section } from "@/components/public/marketing";
import { PageHero, SitePage } from "@/components/public/site";
import { TemplatesGallery } from "@/components/public/templates-gallery";

export const metadata: Metadata = {
  title: "PVC card templates",
  description: "Ten double-sided CR80 PVC card templates for visiting cards and resume cards, landscape and portrait.",
};

export default function TemplatesPage() {
  return (
    <SitePage>
      <PageHero eyebrow="Card templates" title="Ten templates, front and back.">
        <p>
          Every template is a CR80 card (85.60 × 53.98 mm) with a functional QR code. Pick colours and fonts and choose which
          details to show; the previews below use sample data.
        </p>
      </PageHero>
      <Section title="Browse the collection" intro="Previews are drawn by the same engine that produces the print files.">
        <TemplatesGallery />
      </Section>
      <CtaBand title="Design your card in minutes." body="Create a profile, pick a template and approve your proof." />
    </SitePage>
  );
}
