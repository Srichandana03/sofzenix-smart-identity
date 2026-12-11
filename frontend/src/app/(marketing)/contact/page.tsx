import { Building2, LifeBuoy, Printer } from "lucide-react";
import type { Metadata } from "next";
import { Suspense } from "react";

import { ContactForm } from "@/components/public/contact-form";
import { PageHero, SitePage } from "@/components/public/site";

export const metadata: Metadata = { title: "Contact", description: "Talk to Sofzenix about digital cards, company plans and PVC printing." };

export default function ContactPage() {
  return (
    <SitePage>
      <PageHero eyebrow="Contact" title="Let’s talk.">
        <p>Questions about company plans, bulk orders or printing? Send us a message and the Sofzenix team will get back to you.</p>
      </PageHero>
      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-14 lg:grid-cols-[1fr_20rem]">
        <section aria-labelledby="form-h" className="relative rounded-2xl border bg-white p-6 sm:p-8">
          <h2 id="form-h" className="mb-6 text-xl font-semibold">Send a message</h2>
          <Suspense fallback={null}><ContactForm /></Suspense>
        </section>
        <aside className="space-y-4">
          {[
            { icon: Building2, t: "Companies", b: "Verified workspaces, bulk import and volume pricing for teams of any size." },
            { icon: Printer, t: "Printing & delivery", b: "Order status, tracking and reprints are visible in your dashboard." },
            { icon: LifeBuoy, t: "Account help", b: "Signed in? Your dashboard notifications show approvals and order updates." },
          ].map((x) => (
            <div key={x.t} className="rounded-2xl border bg-white p-5">
              <x.icon className="size-5 text-gold-ink" aria-hidden />
              <p className="mt-2 font-medium">{x.t}</p>
              <p className="text-sm text-muted-foreground">{x.b}</p>
            </div>
          ))}
        </aside>
      </div>
    </SitePage>
  );
}
