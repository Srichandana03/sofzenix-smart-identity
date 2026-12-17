/** The public homepage: a visiting card collection, the digital profile behind the QR code and the submission form. */
import { BookOpenText, Contact, ImagePlus, Link2, PencilLine, Printer, QrCode, Smartphone } from "lucide-react";
import Link from "next/link";

import { CardChoiceProvider } from "@/components/site/choice";
import { lineButton, PremiumFooter, PremiumHeader, solidButton } from "@/components/site/chrome";
import { Collection } from "@/components/site/collection";
import { HeroDepth, RevealOnScroll } from "@/components/site/motion";
import { PhoneDemo } from "@/components/site/phone-demo";
import { SubmissionForm } from "@/components/site/submission-form";
import { cn } from "@/lib/utils";

const wrap = "mx-auto max-w-[108rem] px-5 sm:px-8";
const title = "font-display text-[2.4rem] font-extrabold leading-[1.04] tracking-[-0.035em] text-balance sm:text-5xl lg:text-[3.75rem]";

const FEATURES = [
  { icon: Smartphone, t: "Digital business profile", d: "Name, designation, company, address and contact actions on one clear page." },
  { icon: QrCode, t: "A QR code of your own", d: "The code on your card stays the same for as long as your profile is active." },
  { icon: PencilLine, t: "Details that can change", d: "Moved office or changed number? Sofzenix updates the profile and the printed code still works." },
  { icon: Contact, t: "Contact saving", d: "Visitors save you to their phone as a contact card (vCard)." },
  { icon: ImagePlus, t: "Professional photo", d: "An optional portrait on your digital profile." },
  { icon: BookOpenText, t: "Company brochure", d: "An optional brochure that visitors can view or download." },
  { icon: Link2, t: "Website and professional links", d: "LinkedIn, Instagram, your portfolio and your company website." },
  { icon: Printer, t: "Prepared for print", d: "Front and back are produced at card size in 300 DPI, matched to your design." },
];

const STEPS = [
  { t: "Choose your card", d: "Pick a design from the collection. You can change your mind later." },
  { t: "Send your details", d: "Fill in the form with what you want people to see." },
  { t: "Sofzenix reviews and prepares", d: "The team checks your details and contacts you if something is missing." },
  { t: "Your profile and QR card are created", d: "Once approved, your digital profile goes live and your card artwork carries its QR code." },
];

const FAQ = [
  { q: "What happens after I send the form?", a: "The Sofzenix team reviews your details, contacts you if something is unclear, and prepares your profile and card. Nothing is published before that review." },
  { q: "Do people need an app to open my profile?", a: "No. They scan the QR code with their phone camera, and your profile opens in the browser. They do not need an account." },
  { q: "Can my details change after the card is printed?", a: "Yes. The QR code leads to your profile, not to fixed text, so Sofzenix can update your number, address or links and the same card keeps working. Text printed on the card itself, such as your designation, stays as printed." },
  { q: "Can I have a different colour?", a: "The customized design comes in espresso, midnight navy, forest green and burgundy. If you have another colour in mind, describe it in your notes and the team will tell you what is possible." },
  { q: "How do I add my photo or company brochure?", a: "Mention it in your notes. The Sofzenix team will ask you for the files and add them to your profile. For safety, the website form does not accept uploads." },
  { q: "Who can see the details I send?", a: "Only the Sofzenix administrator, until your profile is approved and published. Your notes are never published." },
  { q: "Do I need an account or a password?", a: "No. Send the form and keep your reference number. Sofzenix manages your profile for you." },
];

/** From 1200 px the text sits on the dark left third of the picture (the cards start at 37% of its width, which the
 * headline size and the height limit respect); below that the picture is shown above the text. */
function Hero() {
  return (
    <section id="home" className="bg-noir text-ivory">
      <div className="relative isolate overflow-hidden">
        <HeroDepth targetId="hero-image" />
        <picture>
          <source media="(min-width: 640px)" srcSet="/cards/hero-wide.webp" width={2048} height={1152} />
          <img id="hero-image" src="/cards/hero-tall.webp" width={864} height={691} fetchPriority="high" alt="Sofzenix visiting cards in Luxury Black, front with the Sofzenix logo and back with the Sofzenix QR code, on a dark plinth beside a Royal Gold card"
               className="hero-image block h-auto w-full sm:max-[1199px]:h-[max(20rem,46dvh)] sm:max-[1199px]:object-cover sm:max-[1199px]:object-[80%_58%] min-[1200px]:absolute min-[1200px]:inset-y-0 min-[1200px]:right-0 min-[1200px]:-z-10 min-[1200px]:h-full min-[1200px]:w-[min(100%,125rem)] min-[1200px]:object-cover min-[1200px]:object-[50%_62%] min-[2000px]:[mask-image:linear-gradient(to_right,transparent,black_15%)]" />
        </picture>
        <div aria-hidden className="hero-sheen pointer-events-none absolute inset-0 -z-[5] min-[1200px]:z-0" />
        <div className={cn(wrap, "relative pb-14 pt-10 min-[1200px]:flex min-[1200px]:min-h-[min(50rem,calc(56vw-4rem))] min-[1200px]:flex-col min-[1200px]:justify-center min-[1200px]:py-10")}>
          <h1 className="hero-in max-w-[11ch] font-display text-[2.6rem] font-extrabold leading-[1.0] tracking-[-0.04em] text-balance sm:text-6xl min-[1200px]:text-[clamp(3.25rem,4.5vw,4.9rem)]">
            A visiting card that opens your world</h1>
          <p className="hero-in mt-6 max-w-[38ch] text-lg font-medium leading-relaxed text-ivory/85 [--d:160ms] min-[1200px]:max-w-[34ch]">
            Choose a card design and send us your details. Sofzenix prepares your card, your digital profile and the QR code that joins them.</p>
          <div className="hero-in mt-9 flex flex-wrap gap-3 [--d:320ms]">
            <Link href="/#get-your-card" className={solidButton}>Get Your Card</Link>
            <Link href="/#cards" className={lineButton}>Explore Cards</Link>
          </div>
        </div>
      </div>
      <ul className={cn(wrap, "grid border-t border-ivory/15 text-sm text-ivory/85 sm:grid-cols-3")}>
        {["Scan once, every contact detail at hand", "Update your profile without reprinting the code", "No app and no account for your visitors"].map((t, i) => (
          <li key={t} data-reveal="fade" style={{ "--i": i } as React.CSSProperties} className="border-ivory/15 py-4 max-sm:border-b sm:py-6 sm:pr-6 sm:not-first:border-l sm:not-first:pl-6">{t}</li>
        ))}
      </ul>
    </section>
  );
}

export function PremiumHome() {
  return (
    <CardChoiceProvider>
      <div className="site-root flex min-h-screen flex-col bg-noir">
        <RevealOnScroll />
        <PremiumHeader />
        <main id="main" className="flex-1">
          <Hero />

          <section id="cards" aria-labelledby="cards-title" className="bg-noir py-24 text-ivory lg:py-36">
            <div className={wrap}>
              <div className="mb-14 grid gap-5 lg:mb-20 lg:grid-cols-2 lg:items-end">
                <h2 id="cards-title" data-reveal className={cn(title, "max-w-[14ch]")}>The card collection</h2>
                <p data-reveal style={{ "--i": 1 } as React.CSSProperties} className="max-w-[52ch] text-lg leading-relaxed text-ivory/80 lg:justify-self-end">Your card carries your name, designation and company on the front and your own QR code on the back. The pictures show each design with Sofzenix branding; open one to see both sides.</p>
              </div>
              <Collection />
            </div>
          </section>

          <section id="digital-profile" aria-label="Digital profile" className="overflow-hidden bg-cocoa py-24 lg:py-36">
            <div className={wrap}><PhoneDemo /></div>
          </section>

          <section id="features" aria-labelledby="features-title" className="bg-noir py-24 text-ivory lg:py-36">
            <div className={wrap}>
              <h2 id="features-title" data-reveal className={cn(title, "max-w-[17ch]")}>What comes with every card</h2>
              <ul className="mt-14 grid gap-x-12 sm:grid-cols-2 lg:mt-20 lg:grid-cols-4">
                {FEATURES.map((f, i) => (
                  <li key={f.t} style={{ "--i": i % 4 } as React.CSSProperties} className="rise border-t border-ivory/15 pb-12 pt-6">
                    <f.icon className="feature-icon size-7 text-bronze-light" strokeWidth={1.5} aria-hidden />
                    <h3 className="mt-5 text-lg font-bold tracking-[-0.01em]">{f.t}</h3>
                    <p className="mt-2 leading-relaxed text-ivory/75">{f.d}</p>
                  </li>
                ))}
              </ul>
            </div>
          </section>

          <section id="how-it-works" aria-labelledby="how-title" className="bg-cocoa py-24 text-ivory lg:py-36">
            <div className={cn(wrap, "grid gap-14 lg:grid-cols-[1fr_1.4fr] lg:gap-24")}>
              <div>
                <h2 id="how-title" data-reveal className={cn(title, "max-w-[12ch] lg:sticky lg:top-32")}>From your details to your card</h2>
              </div>
              <ol>
                {STEPS.map((s, i) => (
                  <li key={s.t} style={{ "--i": i } as React.CSSProperties} className="rise grid grid-cols-[3.5rem_1fr] gap-x-4 border-t border-ivory/20 py-8 last:border-b sm:grid-cols-[6rem_1fr]">
                    <span aria-hidden className="font-display text-4xl font-extrabold leading-none tracking-[-0.04em] text-bronze-light sm:text-5xl">{String(i + 1).padStart(2, "0")}</span>
                    <div>
                      <h3 className="font-display text-2xl font-bold tracking-[-0.025em] sm:text-3xl">{s.t}</h3>
                      <p className="mt-2 max-w-[48ch] leading-relaxed text-ivory/80">{s.d}</p>
                    </div>
                  </li>
                ))}
              </ol>
            </div>
          </section>

          <section id="get-your-card" aria-labelledby="form-heading" className="bg-ivory py-24 text-noir lg:py-32">
            <div className={cn(wrap, "grid gap-12 lg:grid-cols-[1fr_2fr] lg:gap-20")}>
              <div>
                <div className="lg:sticky lg:top-32">
                  <h2 id="form-heading" tabIndex={-1} data-reveal className={cn(title, "max-w-[10ch] text-cocoa outline-none")}>Get your card</h2>
                  <p className="mt-5 max-w-[40ch] text-lg leading-relaxed text-cocoa/90">Send us your details once. The Sofzenix team reviews them and prepares your profile and card.</p>
                </div>
              </div>
              <SubmissionForm />
            </div>
          </section>

          <section id="about" aria-labelledby="about-title" className="bg-noir py-24 text-ivory lg:py-36">
            <div className={cn(wrap, "grid items-center gap-14 lg:grid-cols-[1.4fr_1fr] lg:gap-24")}>
              <div>
                <h2 id="about-title" data-reveal className={cn(title, "max-w-[16ch]")}>Prepared by people, at Sofzenix IT Solutions</h2>
                <p className="mt-6 max-w-[56ch] text-lg leading-relaxed text-ivory/80">Sofzenix manages every profile on this platform. A person checks your details before they go live, keeps your QR code working and makes the changes you ask for.</p>
                <div id="contact" className="mt-12 border-t border-ivory/15 pt-8">
                  <h3 className="font-display text-3xl font-bold tracking-[-0.025em]">Contact</h3>
                  <p className="mt-3 max-w-[52ch] leading-relaxed text-ivory/80">To ask for a card, use the form above and put any question in the notes. For everything else about the company, visit our website.</p>
                  <div className="mt-6 flex flex-wrap gap-3">
                    <a href="https://www.sofzenix.com/" target="_blank" rel="noopener noreferrer" className={lineButton}>Visit www.sofzenix.com<span className="sr-only"> (opens in a new tab)</span></a>
                  </div>
                </div>
              </div>
              {/* The company's original logo and QR code (public/branding), unchanged. */}
              <div role="group" aria-label="Sofzenix IT Solutions" data-reveal className="mx-auto w-full max-w-sm border border-ivory/15 px-8 py-12 text-center">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src="/branding/sofzenix-logo-gold.png" alt="Sofzenix IT Solutions logo" width={1326} height={818} loading="lazy" className="mx-auto h-auto w-full max-w-[15rem]" />
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src="/branding/sofzenix-company-qr-gold.png" alt="Sofzenix company QR code (opens www.sofzenix.com)" width={330} height={330} loading="lazy" className="mx-auto mt-10 h-auto w-full max-w-[13.75rem]" />
                <p className="mt-4 text-sm text-ivory/75">Scan to open www.sofzenix.com</p>
              </div>
            </div>
          </section>

          <section id="faq" aria-labelledby="faq-title" className="border-t border-ivory/10 bg-noir py-24 text-ivory lg:py-32">
            <div className={cn(wrap, "grid gap-12 lg:grid-cols-[1fr_2fr] lg:gap-20")}>
              <h2 id="faq-title" data-reveal className={cn(title, "max-w-[10ch]")}>Questions, answered</h2>
              <div>
                {FAQ.map((f) => (
                  <details key={f.q} className="faq group border-t border-ivory/15 last:border-b">
                    <summary className="flex cursor-pointer list-none items-start justify-between gap-6 py-6 text-lg font-semibold outline-none focus-visible:ring-2 focus-visible:ring-bronze-light [&::-webkit-details-marker]:hidden">
                      {f.q}<span aria-hidden className="text-2xl font-light leading-none text-bronze-light transition-transform duration-200 group-open:rotate-45">+</span>
                    </summary>
                    <p className="max-w-[62ch] pb-7 leading-relaxed text-ivory/80">{f.a}</p>
                  </details>
                ))}
              </div>
            </div>
          </section>
        </main>
        <PremiumFooter />
      </div>
    </CardChoiceProvider>
  );
}
