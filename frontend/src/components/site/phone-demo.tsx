"use client";

/** The digital profile a QR code opens, shown on a phone with fictional details. Three views that mirror what the real
 * profile page (src/app/p) offers: profile and contact actions, saving the contact, and the company brochure. */
import { Download, FileText, Globe, Link2, Mail, MapPin, MessageCircle, Phone, UserPlus } from "lucide-react";
import { useId, useState } from "react";

import { cn } from "@/lib/utils";

const VIEWS = [
  { key: "profile", title: "One page with every way to reach you", body: "Call, email, website, directions and professional links, each as one tap. Your photo, designation and company sit at the top." },
  { key: "contact", title: "Saved to contacts in one tap", body: "Visitors download your details as a contact card (vCard) that opens in their phone's address book." },
  { key: "brochure", title: "Your company brochure, attached", body: "If you provide one, visitors can view your brochure on the spot or download it for later." },
] as const;
type View = (typeof VIEWS)[number]["key"];

/** A drawn portrait: no real person is shown. */
function Portrait() {
  return (
    <svg viewBox="0 0 96 96" className="mx-auto size-24 rounded-full ring-2 ring-[#c9a961]" aria-hidden>
      <rect width="96" height="96" fill="#3a2317" />
      <circle cx="30" cy="20" r="46" fill="#795035" opacity=".45" />
      <path d="M12 100c2-24 17-33 36-33s34 9 36 33z" fill="#14100d" />
      <path d="M38 66l10 12 10-12-3-8H41z" fill="#e9e2d8" />
      <path d="M40 52h16v12c-2 5-14 5-16 0z" fill="#a8734f" />
      <ellipse cx="48" cy="41" rx="15" ry="18" fill="#bd8660" />
      <path d="M32 42c-3-22 8-28 18-27 12 0 17 10 14 27-2-9-5-13-9-15-7 4-16 3-19 4-2 2-3 6-4 11z" fill="#17100c" />
    </svg>
  );
}

const ACTIONS = [[Phone, "Call"], [MessageCircle, "WhatsApp"], [Mail, "Email"], [Globe, "Website"], [MapPin, "Directions"], [Link2, "LinkedIn"]] as const;

function Screen({ view }: { view: View }) {
  return (
    <div key={view} className="view-in flex h-full flex-col bg-[#0b0b0c] px-5 pb-5 pt-11 text-[#e6d3a3]">
      {view === "profile" && (
        <div className="text-center">
          <Portrait />
          <p className="mt-4 text-xl font-semibold text-[#c9a961]">Aarav Mehta</p>
          <p className="mt-1 text-sm">Managing Director</p>
          <p className="text-sm text-[#bba985]">Northline Interiors</p>
          <div className="mt-5 flex h-10 items-center justify-center gap-2 rounded-lg bg-[#c9a961] text-sm font-semibold text-[#0b0b0c]"><UserPlus className="size-4" aria-hidden /> Save contact</div>
          <ul className="mt-3 grid grid-cols-3 gap-2 text-[0.7rem]">
            {ACTIONS.map(([Icon, label]) => (
              <li key={label} className="flex flex-col items-center gap-1.5 rounded-lg border border-[#c9a961]/30 py-3"><Icon className="size-4 text-[#c9a961]" aria-hidden />{label}</li>
            ))}
          </ul>
          <p className="mt-4 text-left text-xs leading-relaxed text-[#bba985]"><span className="font-semibold text-[#e6d3a3]">About</span><br />Residential and workplace interiors, from first sketch to handover.</p>
        </div>
      )}
      {view === "contact" && (
        <div className="m-auto w-full rounded-2xl bg-[#f4f1ec] p-5 text-[#1d1712]">
          <p className="text-center text-xs text-[#6b5848]">New contact</p>
          <p className="mt-3 text-center text-lg font-semibold">Aarav Mehta</p>
          <p className="text-center text-xs text-[#6b5848]">Managing Director, Northline Interiors</p>
          <dl className="mt-4 divide-y divide-[#1d1712]/10 text-sm">
            {[["mobile", "+91 00000 00000"], ["email", "aarav@example.com"], ["website", "www.example.com"], ["address", "14 Lake Road, Pune"]].map(([k, v]) => (
              <div key={k} className="py-2"><dt className="text-[0.7rem] text-[#6b5848]">{k}</dt><dd>{v}</dd></div>
            ))}
          </dl>
          <div className="mt-3 flex h-10 items-center justify-center rounded-lg bg-[#28150c] text-sm font-semibold text-[#f4f1ec]">Save</div>
        </div>
      )}
      {view === "brochure" && (
        <div className="my-auto">
          <p className="text-base font-semibold text-[#c9a961]">Company Brochure</p>
          <div className="mt-4 bg-[#e9e2d8] p-5 text-[#28150c] shadow-lg">
            <p className="font-display text-2xl font-extrabold leading-tight tracking-[-0.03em]">Rooms with a long view</p>
            <div className="mt-4 grid h-28 grid-cols-[2fr_1fr] gap-1.5"><div className="bg-[#795035]" /><div className="grid gap-1.5"><div className="bg-[#28150c]" /><div className="bg-[#b99a7c]" /></div></div>
            <p className="mt-4 text-xs">Northline Interiors, selected work</p>
          </div>
          <div className="mt-4 grid grid-cols-2 gap-2 text-xs font-semibold">
            <div className="flex h-10 items-center justify-center gap-1.5 rounded-lg bg-[#c9a961] text-[#0b0b0c]"><FileText className="size-4" aria-hidden /> View</div>
            <div className="flex h-10 items-center justify-center gap-1.5 rounded-lg border border-[#c9a961]/60"><Download className="size-4" aria-hidden /> Download</div>
          </div>
        </div>
      )}
      <p className="mt-auto pt-3 text-center text-[0.65rem] text-[#a08f6b]">Powered by Sofzenix</p>
    </div>
  );
}

export function PhoneDemo() {
  const [view, setView] = useState<View>("profile");
  const id = useId();
  return (
    <div className="grid items-center gap-12 md:grid-cols-[1fr_20rem] lg:gap-24">
      <div>
        <h2 data-reveal className="max-w-[16ch] font-display text-[2.4rem] font-extrabold leading-[1.04] tracking-[-0.035em] text-ivory sm:text-5xl lg:text-[3.75rem]">A scan opens your digital profile</h2>
        <p className="mt-5 max-w-[52ch] text-lg leading-relaxed text-ivory/80">It opens in the phone&apos;s browser. Visitors need no app and no account.</p>
        <ul className="mt-10" aria-label="Explore the sample profile">
          {VIEWS.map((x) => (
            <li key={x.key} className="border-t border-ivory/15 last:border-b">
              <button type="button" aria-pressed={view === x.key} aria-controls={`${id}-phone`} onClick={() => setView(x.key)}
                      className="group w-full py-5 text-left outline-none focus-visible:ring-2 focus-visible:ring-bronze-light">
                <span className={cn("block font-display text-2xl font-bold tracking-[-0.02em] transition-colors", view === x.key ? "text-ivory" : "text-ivory/70 group-hover:text-ivory")}>{x.title}</span>
                <span className={cn("mt-2 block max-w-[56ch] leading-relaxed", view === x.key ? "text-ivory/80" : "text-ivory/65")}>{x.body}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
      <figure data-reveal className="mx-auto w-full max-w-[19rem]">
        <div className="phone-float">
        <div id={`${id}-phone`} role="img" aria-label={{ profile: "Sample digital profile on a phone: portrait, name, designation, company, save contact and six contact actions", contact: "Sample contact ready to be saved on a phone", brochure: "Sample company brochure on a phone with view and download buttons" }[view]}
             className="relative aspect-[9/18.6] overflow-hidden rounded-[2.8rem] bg-[#0b0b0c] shadow-[0_50px_90px_-30px_rgba(0,0,0,.9),inset_0_0_0_2px_#5b4636] ring-[7px] ring-[#171310]">
          <span aria-hidden className="absolute left-1/2 top-3 z-10 h-5 w-20 -translate-x-1/2 rounded-full bg-black" />
          <Screen view={view} />
        </div>
        </div>
        <figcaption className="mt-6 text-center text-sm text-ivory/70">Sample profile. The person and company are fictional.</figcaption>
      </figure>
    </div>
  );
}
