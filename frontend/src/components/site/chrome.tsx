"use client";

/** Header and footer of the public website (single-administrator scope). Sections live on the homepage, so every menu
 * entry is an in-page link that also works from the privacy and terms pages. */
import { Menu, X } from "lucide-react";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/app/auth-provider";
import { cn } from "@/lib/utils";

export const SECTIONS = [
  { href: "/#home", label: "Home" },
  { href: "/#cards", label: "Our Cards" },
  { href: "/#features", label: "Features" },
  { href: "/#how-it-works", label: "How It Works" },
  { href: "/#about", label: "About" },
  { href: "/#contact", label: "Contact" },
];

const focus = "outline-none focus-visible:ring-2 focus-visible:ring-bronze-light focus-visible:ring-offset-2 focus-visible:ring-offset-noir";
export const solidButton = cn("press inline-flex min-h-12 items-center justify-center gap-2 bg-ivory px-6 text-[0.95rem] font-semibold text-noir transition-colors duration-200 hover:bg-white", focus);
export const lineButton = cn("press inline-flex min-h-12 items-center justify-center gap-2 border border-ivory/35 px-6 text-[0.95rem] font-semibold text-ivory transition-colors duration-200 hover:border-ivory hover:bg-ivory/10", focus);

/** The official Sofzenix logo, scaled only (public/branding). */
export function BrandLogo({ className }: { className?: string }) {
  return (
    <Link href="/#home" aria-label="Sofzenix IT Solutions, home" className={cn("inline-block shrink-0", focus, className)}>
      {/* eslint-disable-next-line @next/next/no-img-element -- static pre-sized file */}
      <img src="/branding/sofzenix-logo-gold-sm.webp" alt="Sofzenix IT Solutions" width={363} height={224} className="h-full w-auto" />
    </Link>
  );
}

export function PremiumHeader() {
  const { me } = useAuth();
  const [open, setOpen] = useState(false);
  const menu = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = menu.current;
    if (!d) return;
    if (open && !d.open) d.showModal();
    if (!open && d.open) d.close();
  }, [open]);
  useEffect(() => {
    // the menu belongs to narrow screens: close it when the window grows past its breakpoint
    const wide = window.matchMedia("(min-width: 1100px)");
    const close = () => wide.matches && setOpen(false);
    wide.addEventListener("change", close);
    return () => wide.removeEventListener("change", close);
  }, []);
  const signIn = me ? { href: "/admin", label: "Go to dashboard" } : { href: "/login", label: "Admin Sign In" };
  return (
    <header className="sticky top-0 z-40 border-b border-ivory/10 bg-noir/95 text-ivory">
      <div className="mx-auto flex h-[4.5rem] max-w-[108rem] items-center gap-6 px-5 sm:px-8">
        <BrandLogo className="h-12" />
        <nav aria-label="Main" className="mx-auto hidden min-[1100px]:block">
          <ul className="flex gap-7 text-sm text-ivory/80">
            {SECTIONS.map((s) => (
              <li key={s.href}><Link href={s.href} className={cn("block py-2 transition-colors hover:text-white", focus)}>{s.label}</Link></li>
            ))}
          </ul>
        </nav>
        <div className="ml-auto flex items-center gap-3 min-[1100px]:ml-0">
          <Link href={signIn.href} className={cn("hidden whitespace-nowrap px-2 py-2 text-sm text-ivory/80 hover:text-white sm:block", focus)}>{signIn.label}</Link>
          <Link href="/#get-your-card" className={cn(solidButton, "min-h-11 whitespace-nowrap px-4 text-sm sm:px-5")}>Get Your Card</Link>
          <button type="button" aria-label="Open menu" aria-expanded={open} onClick={() => setOpen(true)}
                  className={cn("grid size-11 place-items-center min-[1100px]:hidden", focus)}>
            <Menu className="size-6" aria-hidden />
          </button>
        </div>
      </div>
      <dialog ref={menu} aria-label="Menu" onClose={() => setOpen(false)}
              className="m-0 h-dvh max-h-none w-screen max-w-none bg-noir text-ivory backdrop:bg-noir">
        <div className="flex h-[4.5rem] items-center justify-between px-5 sm:px-8">
          <BrandLogo className="h-12" />
          <button type="button" aria-label="Close menu" onClick={() => setOpen(false)} className={cn("grid size-11 place-items-center", focus)}>
            <X className="size-6" aria-hidden />
          </button>
        </div>
        <nav aria-label="Mobile" className="px-5 pt-6 sm:px-8">
          <ul>
            {[...SECTIONS, signIn].map((s) => (
              <li key={s.href} className="border-b border-ivory/10">
                <Link href={s.href} onClick={() => setOpen(false)} className={cn("block py-4 font-display text-2xl font-bold tracking-[-0.02em]", focus)}>{s.label}</Link>
              </li>
            ))}
          </ul>
          <Link href="/#get-your-card" onClick={() => setOpen(false)} className={cn(solidButton, "mt-8 w-full")}>Get Your Card</Link>
        </nav>
      </dialog>
    </header>
  );
}

export function PremiumFooter() {
  const link = cn("inline-block py-1.5 text-ivory/75 transition-colors hover:text-white", focus);
  return (
    <footer className="bg-noir text-sm text-ivory/75">
      <div className="mx-auto grid max-w-[108rem] gap-10 px-5 py-14 sm:grid-cols-2 sm:px-8 lg:grid-cols-[2fr_1fr_1fr]">
        <div>
          <BrandLogo className="h-20" />
          <p className="mt-5 max-w-sm leading-relaxed">Visiting cards with a digital profile and a permanent QR code, prepared by Sofzenix IT Solutions.</p>
        </div>
        <nav aria-label="Footer">
          <p className="font-medium text-ivory">Explore</p>
          <ul className="mt-3">
            {SECTIONS.slice(1, 5).map((s) => <li key={s.href}><Link href={s.href} className={link}>{s.label}</Link></li>)}
          </ul>
        </nav>
        <nav aria-label="Company and legal">
          <p className="font-medium text-ivory">Sofzenix</p>
          <ul className="mt-3">
            <li><a href="https://www.sofzenix.com/" target="_blank" rel="noopener noreferrer" className={link}>www.sofzenix.com<span className="sr-only"> (opens in a new tab)</span></a></li>
            <li><Link href="/#contact" className={link}>Contact</Link></li>
            <li><Link href="/privacy" className={link}>Privacy</Link></li>
            <li><Link href="/terms" className={link}>Terms</Link></li>
            <li><Link href="/login" className={link}>Admin Sign In</Link></li>
          </ul>
        </nav>
      </div>
      <p className="mx-auto max-w-[108rem] border-t border-ivory/10 px-5 py-6 text-xs text-ivory/65 sm:px-8">© Sofzenix IT Solutions. People and companies shown on sample cards are fictional.</p>
    </footer>
  );
}
