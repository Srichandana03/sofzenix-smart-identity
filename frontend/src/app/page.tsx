import type { Metadata } from "next";
import Image from "next/image";
import {
  BadgeCheck, Building2, CreditCard, Eye, FileUser, IdCard, Lock, Printer, QrCode, ShieldCheck, Upload, Users,
} from "lucide-react";

import { Pricing, SampleCards } from "@/components/public/landing-live";
import { SiteFooter, SiteHeader } from "@/components/public/site";
import { ButtonLink } from "@/components/public/button-link";
import { COMMERCE_ENABLED } from "@/lib/features";

export const metadata: Metadata = { alternates: { canonical: "/" } };

const STEPS = [
  { icon: IdCard, title: "Build your profile", body: "Create a digital visiting card or a structured resume card with the details you choose to share." },
  { icon: BadgeCheck, title: "Get it approved", body: "Sofzenix reviews every profile before it goes live. Your approved version stays online while you edit." },
  { icon: QrCode, title: "Share by QR or link", body: "Each profile gets secure QR codes that you can disable, revoke or replace at any time." },
  { icon: Printer, title: "Order PVC cards", body: "Design front and back, approve the proof, and we print and deliver CR80 PVC cards." },
];

const SPECS = [
  ["Size", "CR80 · 85.60 × 53.98 mm (landscape or portrait)"],
  ["Thickness", "0.76 mm PVC, rounded corners"],
  ["Sides", "Double-sided full colour"],
  ["Resolution", "300 DPI minimum, vector text and QR"],
  ["Print files", "Trim PDF, bleed PDF (3 mm), A4 imposition, 300 DPI PNG"],
  ["Finish", "Matte or glossy"],
];

function CommerceHome() {
  return (
    <div className="flex min-h-screen flex-col">
      <SiteHeader />
      <main id="main" className="flex-1">
        {/* hero */}
        <section className="overflow-x-clip bg-[#111827] text-white">
          <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 py-16 md:grid-cols-2 md:py-24">
            <div>
              <p className="text-sm font-semibold uppercase tracking-wider text-gold">Smart digital identity</p>
              <h1 className="mt-3 text-4xl font-semibold leading-tight sm:text-5xl">
                One identity. Digital, printed, and always under your control.
              </h1>
              <p className="mt-5 max-w-xl text-lg text-slate-300">
                Digital visiting cards, resume cards and premium PVC cards with secure QR codes — for professionals and the
                companies they work for.
              </p>
              <div className="mt-8 flex flex-wrap gap-3">
                <ButtonLink size="lg" className="h-11 bg-gold px-5 text-[#111827] hover:bg-gold/90" href="/register">
                  Create your card
                </ButtonLink>
                <ButtonLink size="lg" variant="outline" className="h-11 border-white/30 bg-transparent px-5 text-white hover:bg-white/10 hover:text-white" href="/register/company">
                  Register a company
                </ButtonLink>
              </div>
            </div>
            <SampleCards />
          </div>
        </section>

        {/* card types */}
        <section id="features" className="mx-auto max-w-6xl px-4 py-16">
          <h2 className="text-3xl font-semibold">Two cards, one account</h2>
          <div className="mt-8 grid gap-6 md:grid-cols-2">
            <div className="rounded-2xl border bg-white p-6">
              <IdCard className="size-8 text-gold-ink" aria-hidden />
              <h3 className="mt-3 text-xl font-semibold">Digital visiting card</h3>
              <p className="mt-2 text-muted-foreground">
                Call, email and WhatsApp in one tap, save to contacts, business hours, services and products, gallery and maps.
              </p>
            </div>
            <div className="rounded-2xl border bg-white p-6">
              <FileUser className="size-8 text-gold-ink" aria-hidden />
              <h3 className="mt-3 text-xl font-semibold">Digital resume card</h3>
              <p className="mt-2 text-muted-foreground">
                Experience, education, skills, projects, certifications and languages, with a generated PDF resume that respects
                your privacy choices.
              </p>
            </div>
          </div>
        </section>

        {/* how it works */}
        <section className="border-y bg-white">
          <div className="mx-auto max-w-6xl px-4 py-16">
            <h2 className="text-3xl font-semibold">How it works</h2>
            <ol className="mt-8 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
              {STEPS.map((s, i) => (
                <li key={s.title} className="rounded-2xl bg-background p-5">
                  <span className="text-sm font-semibold text-gold-ink">Step {i + 1}</span>
                  <s.icon className="mt-2 size-6" aria-hidden />
                  <h3 className="mt-2 font-semibold">{s.title}</h3>
                  <p className="mt-1 text-sm text-muted-foreground">{s.body}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>

        {/* privacy */}
        <section className="mx-auto grid max-w-6xl gap-10 px-4 py-16 md:grid-cols-2">
          <div>
            <h2 className="text-3xl font-semibold">Privacy you can see</h2>
            <p className="mt-3 text-muted-foreground">
              A QR code is only a pointer. Scanning it never unlocks more than you allow, and restrictive changes apply
              immediately — on your page, your saved contact file and your downloadable resume.
            </p>
          </div>
          <ul className="grid gap-4 sm:grid-cols-2">
            {[
              { icon: Eye, t: "Public, unlisted, private or off", b: "Choose who can find and open your profile." },
              { icon: Lock, t: "Field-level controls", b: "Hide your phone, show your skills — per field." },
              { icon: ShieldCheck, t: "Access requests", b: "Approve, expire or revoke access for individual viewers." },
              { icon: QrCode, t: "Replaceable QR codes", b: "Lost a card? Revoke its code and issue a new one." },
            ].map((x) => (
              <li key={x.t} className="rounded-2xl border bg-white p-4">
                <x.icon className="size-5 text-gold-ink" aria-hidden />
                <p className="mt-2 font-medium">{x.t}</p>
                <p className="text-sm text-muted-foreground">{x.b}</p>
              </li>
            ))}
          </ul>
        </section>

        {/* companies */}
        <section id="companies" className="bg-[#111827] text-white">
          <div className="mx-auto max-w-6xl px-4 py-16">
            <h2 className="text-3xl font-semibold">Built for companies</h2>
            <p className="mt-3 max-w-2xl text-slate-300">
              Verified organisations manage branding, departments and employee cards from one place. Employees keep their
              personal profiles when they move on.
            </p>
            <ul className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {[
                { icon: Building2, t: "Company branding", b: "Your colours and logo on every company card." },
                { icon: Users, t: "Invitations & directory", b: "Single-use, expiring invitations and a searchable team list." },
                { icon: Upload, t: "Bulk import", b: "CSV or Excel upload with preview, validation and row errors." },
                { icon: CreditCard, t: "Bulk orders", b: "Volume pricing and company-wide spend reporting." },
              ].map((x) => (
                <li key={x.t} className="rounded-2xl bg-white/5 p-5 ring-1 ring-white/10">
                  <x.icon className="size-5 text-gold" aria-hidden />
                  <p className="mt-2 font-medium">{x.t}</p>
                  <p className="text-sm text-slate-300">{x.b}</p>
                </li>
              ))}
            </ul>
            <ButtonLink className="mt-8 h-11 bg-gold px-5 text-[#111827] hover:bg-gold/90" href="/register/company">
              Register your company
            </ButtonLink>
          </div>
        </section>

        {/* print specs */}
        <section id="print" className="mx-auto max-w-6xl px-4 py-16">
          <h2 className="text-3xl font-semibold">Print-ready PVC cards</h2>
          <p className="mt-3 max-w-2xl text-muted-foreground">
            The same layout engine draws your on-screen preview and the production PDF, so what you approve is what we print.
            Printing starts only after payment is verified and your design is approved.
          </p>
          <dl className="mt-8 grid gap-px overflow-hidden rounded-2xl border bg-border sm:grid-cols-2">
            {SPECS.map(([k, v]) => (
              <div key={k} className="bg-white p-4">
                <dt className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{k}</dt>
                <dd className="mt-1 text-sm">{v}</dd>
              </div>
            ))}
          </dl>
          <div className="mt-6 flex flex-wrap gap-3">
            <ButtonLink variant="outline" className="h-10" href="/templates">Browse all 10 templates</ButtonLink>
            <ButtonLink variant="ghost" className="h-10" href="/pricing">See full pricing</ButtonLink>
          </div>
        </section>

        {/* pricing */}
        <section id="pricing" className="border-t bg-white">
          <div className="mx-auto max-w-6xl px-4 py-16">
            <h2 className="text-3xl font-semibold">Card pricing</h2>
            <p className="mt-3 text-muted-foreground">Digital profiles are free. You pay only for printed PVC cards.</p>
            <div className="mt-8"><Pricing /></div>
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-4 py-16 text-center">
          <h2 className="text-3xl font-semibold">Ready to share who you are?</h2>
          <div className="mt-6 flex flex-wrap justify-center gap-3">
            <ButtonLink size="lg" className="h-11 px-5" href="/register">Get started free</ButtonLink>
            <ButtonLink size="lg" variant="outline" className="h-11 px-5" href="/login">Sign in</ButtonLink>
          </div>
        </section>
      </main>
      <SiteFooter />
    </div>
  );
}

/** Final client scope: visitors only open published client details (link or QR); the administrator signs in. */
function IdentityHome() {
  return (
    <div className="flex min-h-screen flex-col bg-[#0b0b0c] text-[#e6d3a3]">
      <SiteHeader />
      <main id="main" className="flex-1">
        <section className="mx-auto grid max-w-5xl gap-10 px-4 py-16 md:grid-cols-[1.2fr_1fr] md:items-center">
          <div className="min-w-0">
            <p className="text-sm font-semibold uppercase tracking-[0.2em] text-[#c9a961]">Sofzenix Smart Digital Identity</p>
            <h1 className="mt-4 text-4xl font-semibold leading-tight text-[#c9a961] sm:text-5xl">
              Digital visiting cards with a QR code.
            </h1>
            <p className="mt-5 max-w-xl text-lg text-[#bba985]">
              Scan a Sofzenix QR code or open a client&apos;s link to see their published details: call, WhatsApp, email,
              get directions or save the contact. No app, account or payment is needed.
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <ButtonLink size="lg" className="h-11 bg-[#c9a961] px-5 text-[#0b0b0c] hover:bg-[#c9a961]/90" href="/login">
                Administrator sign in
              </ButtonLink>
            </div>
          </div>
          {/* Company branding: the original Sofzenix IT Solutions logo and company QR code, recoloured gold on black
              (public/branding, made by backend/scripts/company_branding.py from references/company-branding). */}
          <div aria-label="Sofzenix IT Solutions" role="group"
               className="mx-auto flex w-full max-w-sm flex-col items-center gap-8 rounded-2xl border border-[#c9a961]/35 bg-[#121212] px-8 py-10 shadow-[0_0_0_1px_#0b0b0c,0_24px_60px_-30px_rgba(201,169,97,0.35)]">
            <Image src="/branding/sofzenix-logo-gold.png" alt="Sofzenix IT Solutions logo" width={1326} height={818}
                   unoptimized priority className="h-auto w-full max-w-[16rem]" />
            <Image src="/branding/sofzenix-company-qr-gold.png" alt="Sofzenix company QR code (opens www.sofzenix.com)"
                   width={330} height={330} unoptimized
                   className="h-auto w-full max-w-[13.75rem] rounded-lg ring-1 ring-[#2a2414]" />
          </div>
        </section>
        <section aria-label="About the platform" className="mx-auto max-w-5xl px-4 pb-16">
          <ul className="grid gap-3 text-sm md:grid-cols-3">
            {[
              { icon: IdCard, t: "Digital visiting cards", d: "Contact actions and company details from each client's card." },
              { icon: QrCode, t: "Stable QR codes", d: "Each client keeps their QR code. Updates appear without reprinting." },
              { icon: ShieldCheck, t: "Managed by Sofzenix", d: "Only published details are visible. No sign-up for visitors." },
            ].map((x) => (
              <li key={x.t} className="flex gap-3 rounded-xl border border-[#2a2414] bg-[#121212] p-4">
                <x.icon className="mt-0.5 size-5 shrink-0 text-[#c9a961]" aria-hidden />
                <div><p className="font-medium text-[#e6d3a3]">{x.t}</p><p className="text-[#8f8162]">{x.d}</p></div>
              </li>
            ))}
          </ul>
        </section>
      </main>
      <SiteFooter />
    </div>
  );
}

export default function Home() {
  return COMMERCE_ENABLED ? <CommerceHome /> : <IdentityHome />;
}
